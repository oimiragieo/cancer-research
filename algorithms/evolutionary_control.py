"""Conceptual mathematical oncology ODE & resistance-scaling models (pure Python stdlib).

Implements three idealized mechanistic toy models with full pre-cast validation,
pre-clamp finiteness guards, exact horizon stepping, and explicit dual-agent exposure
accounting:
1. Lotka-Volterra sensitive/resistant adaptive-therapy competition ODE (Gatenby / Zhang)
2. Goldie-Coldman multi-target pre-existing resistance scaling with cross-resistance rho
3. Tumor-Effector-TME exhaustion ODE comparing neoadjuvant vs adjuvant vs late-bulky IO

Within-model sensitivity & conceptual exploration only -- NOT medical or dosing advice.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from typing import Any


def _as_real_float(
    value: Any,
    name: str,
    *,
    min_val: float | None = None,
    max_val: float | None = None,
    strict_min: bool = False,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite real number, got {type(value).__name__}")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{name} must be finite, got {out}")
    if min_val is not None:
        if strict_min and out <= min_val:
            raise ValueError(f"{name} must be > {min_val}, got {out}")
        if (not strict_min) and out < min_val:
            raise ValueError(f"{name} must be >= {min_val}, got {out}")
    if max_val is not None and out > max_val:
        raise ValueError(f"{name} must be <= {max_val}, got {out}")
    return out


def _as_positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive int, got {value!r}")
    return value


def _check_finite_before_clamp(*values: float, ctx: str) -> None:
    for v in values:
        if not math.isfinite(v):
            raise ValueError(f"Non-finite state encountered in {ctx}: {values!r}")


@dataclass(frozen=True)
class LotkaVolterraWorld:
    world_id: str
    split: str  # calibration | heldout | adversarial (in-repo developer benchmark worlds)
    months: int = 60
    dt: float = 0.1
    s0: float = 0.65
    r0: float = 0.03
    k_cap: float = 1.0
    r_s: float = 0.30
    r_r: float = 0.22
    alpha_sr: float = 1.60
    alpha_rs: float = 0.50
    delta_s: float = 0.55
    delta_r: float = 0.02
    dual_delta_r: float = 0.42
    cross_resistance_rho: float = 0.0
    dual_exposure_multiplier: float = 2.0  # Explicit dual-agent toxicity/burden cost

    def __post_init__(self) -> None:
        if not isinstance(self.world_id, str) or not self.world_id.strip():
            raise ValueError("world_id must be a non-empty string")
        valid_splits = {"calibration", "heldout", "adversarial"}
        if self.split not in valid_splits:
            raise ValueError(f"split must be one of {sorted(valid_splits)}, got {self.split!r}")
        _as_positive_int(self.months, "months")
        _as_real_float(self.dt, "dt", min_val=1e-4, max_val=1.0)
        _as_real_float(self.s0, "s0", min_val=0.0)
        _as_real_float(self.r0, "r0", min_val=0.0)
        _as_real_float(self.k_cap, "k_cap", min_val=0.0, strict_min=True)
        _as_real_float(self.r_s, "r_s", min_val=0.0)
        _as_real_float(self.r_r, "r_r", min_val=0.0)
        _as_real_float(self.alpha_sr, "alpha_sr", min_val=0.0)
        _as_real_float(self.alpha_rs, "alpha_rs", min_val=0.0)
        _as_real_float(self.delta_s, "delta_s", min_val=0.0)
        _as_real_float(self.delta_r, "delta_r", min_val=0.0)
        _as_real_float(self.dual_delta_r, "dual_delta_r", min_val=0.0)
        _as_real_float(self.cross_resistance_rho, "cross_resistance_rho", min_val=0.0, max_val=1.0)
        _as_real_float(
            self.dual_exposure_multiplier,
            "dual_exposure_multiplier",
            min_val=1.0,
            max_val=5.0,
        )


@dataclass(frozen=True)
class ControlPolicySpec:
    policy_id: str
    mode: str  # untreated | mtd_continuous | adaptive_threshold | dual_target | dual_adaptive
    pause_fraction: float = 0.50
    resume_fraction: float = 0.90
    intensity: float = 1.0

    def __post_init__(self) -> None:
        if not isinstance(self.policy_id, str) or not self.policy_id.strip():
            raise ValueError("policy_id must be a non-empty string")
        valid_modes = {
            "untreated",
            "mtd_continuous",
            "adaptive_threshold",
            "dual_target",
            "dual_adaptive",
        }
        if self.mode not in valid_modes:
            raise ValueError(f"mode must be one of {sorted(valid_modes)}, got {self.mode!r}")
        pf = _as_real_float(self.pause_fraction, "pause_fraction", min_val=0.05, max_val=0.95)
        rf = _as_real_float(self.resume_fraction, "resume_fraction", min_val=0.10, max_val=1.50)
        if pf >= rf:
            raise ValueError(f"pause_fraction ({pf}) must be < resume_fraction ({rf})")
        _as_real_float(self.intensity, "intensity", min_val=0.0, max_val=1.0)


def simulate_lotka_volterra(
    world: LotkaVolterraWorld,
    policy: ControlPolicySpec,
) -> dict[str, float | int | bool | str]:
    """Deterministic RK4 integration with exact horizon stepping and pre-clamp finite guards."""
    s = float(world.s0)
    r = float(world.r0)
    baseline = s + r
    n_steps = max(1, int(round(world.months / world.dt)))
    dt = float(world.months) / float(n_steps)

    treating = policy.mode != "untreated"
    is_dual = policy.mode in {"dual_target", "dual_adaptive"}
    is_adaptive = policy.mode in {"adaptive_threshold", "dual_adaptive"}
    exp_mult = world.dual_exposure_multiplier if is_dual else 1.0

    eff_delta_r = (
        world.delta_r + (1.0 - world.cross_resistance_rho) * world.dual_delta_r
        if is_dual
        else world.delta_r
    )

    def deriv(sv: float, rv: float, u_val: float) -> tuple[float, float]:
        ds = (
            world.r_s * sv * (1.0 - (sv + world.alpha_rs * rv) / world.k_cap)
            - world.delta_s * u_val * sv
        )
        dr = (
            world.r_r * rv * (1.0 - (world.alpha_sr * sv + rv) / world.k_cap)
            - eff_delta_r * u_val * rv
        )
        _check_finite_before_clamp(ds, dr, ctx="lotka_volterra.deriv")
        return ds, dr

    def _is_progressed(b_val: float, r_val: float) -> bool:
        return b_val >= 0.90 * world.k_cap or r_val >= 0.55 * world.k_cap

    progressed = _is_progressed(baseline, r)
    time_to_progression = 0.0 if progressed else float(world.months)
    cum_exposure = 0.0
    cum_agent_burden = 0.0
    peak_burden = baseline

    for step_idx in range(n_steps):
        burden = s + r
        if is_adaptive:
            if treating and burden <= policy.pause_fraction * baseline:
                treating = False
            elif (not treating) and burden >= policy.resume_fraction * baseline:
                treating = True
        elif policy.mode == "untreated":
            treating = False
        else:
            treating = True

        u = policy.intensity if treating else 0.0
        cum_exposure += u * dt
        cum_agent_burden += exp_mult * u * dt

        k1_s, k1_r = deriv(s, r, u)
        s2_raw, r2_raw = s + 0.5 * dt * k1_s, r + 0.5 * dt * k1_r
        _check_finite_before_clamp(s2_raw, r2_raw, ctx="lotka_volterra.k2")
        k2_s, k2_r = deriv(max(0.0, s2_raw), max(0.0, r2_raw), u)

        s3_raw, r3_raw = s + 0.5 * dt * k2_s, r + 0.5 * dt * k2_r
        _check_finite_before_clamp(s3_raw, r3_raw, ctx="lotka_volterra.k3")
        k3_s, k3_r = deriv(max(0.0, s3_raw), max(0.0, r3_raw), u)

        s4_raw, r4_raw = s + dt * k3_s, r + dt * k3_r
        _check_finite_before_clamp(s4_raw, r4_raw, ctx="lotka_volterra.k4")
        k4_s, k4_r = deriv(max(0.0, s4_raw), max(0.0, r4_raw), u)

        s_next_raw = s + (dt / 6.0) * (k1_s + 2.0 * k2_s + 2.0 * k3_s + k4_s)
        r_next_raw = r + (dt / 6.0) * (k1_r + 2.0 * k2_r + 2.0 * k3_r + k4_r)
        _check_finite_before_clamp(s_next_raw, r_next_raw, ctx="lotka_volterra.update")

        s = max(0.0, s_next_raw)
        r = max(0.0, r_next_raw)

        new_burden = s + r
        if new_burden > peak_burden:
            peak_burden = new_burden
        if (not progressed) and _is_progressed(new_burden, r):
            progressed = True
            time_to_progression = round((step_idx + 1) * dt, 6)

    final_burden = s + r
    final_res_frac = 0.0 if final_burden <= 1e-12 else r / final_burden
    return {
        "world_id": world.world_id,
        "policy_id": policy.policy_id,
        "simulated_months": round(n_steps * dt, 6),
        "final_burden": final_burden,
        "final_sensitive": s,
        "final_resistant": r,
        "final_resistant_frac": final_res_frac,
        "peak_burden": peak_burden,
        "time_to_progression_months": time_to_progression,
        "progressed": progressed,
        "controlled": (not progressed) and final_burden < 0.75 * world.k_cap,
        "eradicated": final_burden < 1e-3,
        "cumulative_exposure_months": cum_exposure,
        "cumulative_agent_burden_months": cum_agent_burden,
    }


def goldie_coldman_escape_prob(
    n0: float,
    mu: float = 1e-6,
    k_targets: int = 1,
    cross_resistance_rho: float = 0.0,
) -> dict[str, float | int]:
    """Analytical Goldie-Coldman pre-existing resistance probability with cross-resistance rho."""
    n0_f = _as_real_float(n0, "n0", min_val=0.0)
    mu_f = _as_real_float(mu, "mu", min_val=0.0, max_val=1.0)
    k_i = _as_positive_int(k_targets, "k_targets")
    rho_f = _as_real_float(cross_resistance_rho, "cross_resistance_rho", min_val=0.0, max_val=1.0)

    p_eff = mu_f if k_i == 1 else (rho_f * mu_f + (1.0 - rho_f) * (mu_f**k_i))
    lam = n0_f * p_eff
    if lam > 700.0:
        p_escape = 1.0
        p_extinction = 0.0
    else:
        p_escape = -math.expm1(-lam)
        p_extinction = math.exp(-lam)
    return {
        "n0": n0_f,
        "mu": mu_f,
        "k_targets": k_i,
        "cross_resistance_rho": rho_f,
        "expected_resistant_clones": lam,
        "escape_probability": p_escape,
        "extinction_upper_bound": p_extinction,
    }


@dataclass(frozen=True)
class TumorImmuneParams:
    months: int = 36
    dt: float = 0.05
    t0: float = 0.25
    e0: float = 0.06
    x0: float = 0.08
    r_t: float = 0.28
    k_t: float = 1.0
    kill_e: float = 1.15
    prime_rate: float = 1.20
    k_prime: float = 0.10
    exhaust_rate: float = 1.35
    k_exhaust: float = 0.45
    tme_drag: float = 0.28
    resection_residual_frac: float = 0.02

    def __post_init__(self) -> None:
        _as_positive_int(self.months, "months")
        _as_real_float(self.dt, "dt", min_val=1e-4, max_val=0.5)
        _as_real_float(self.t0, "t0", min_val=0.0)
        _as_real_float(self.e0, "e0", min_val=0.0)
        _as_real_float(self.x0, "x0", min_val=0.0, max_val=1.0)
        _as_real_float(self.r_t, "r_t", min_val=0.0)
        _as_real_float(self.k_t, "k_t", min_val=0.0, strict_min=True)
        _as_real_float(self.kill_e, "kill_e", min_val=0.0)
        _as_real_float(self.prime_rate, "prime_rate", min_val=0.0)
        _as_real_float(self.k_prime, "k_prime", min_val=0.0, strict_min=True)
        _as_real_float(self.exhaust_rate, "exhaust_rate", min_val=0.0)
        _as_real_float(self.k_exhaust, "k_exhaust", min_val=0.0, strict_min=True)
        _as_real_float(self.tme_drag, "tme_drag", min_val=0.0)
        _as_real_float(
            self.resection_residual_frac,
            "resection_residual_frac",
            min_val=0.0,
            max_val=1.0,
        )


def simulate_tumor_immune_timing(
    params: TumorImmuneParams,
    timing_mode: str,
) -> dict[str, float | bool | str]:
    """Compare neoadjuvant IO priming vs adjuvant-only IO vs late-bulky IO (exact-horizon RK4)."""
    valid = {"neoadjuvant_priming", "adjuvant_only", "late_bulky_io", "surgery_only"}
    if timing_mode not in valid:
        raise ValueError(f"timing_mode must be one of {sorted(valid)}, got {timing_mode!r}")

    n_steps = max(1, int(round(params.months / params.dt)))
    dt = float(params.months) / float(n_steps)
    resect_step = int(round(1.5 / dt)) if timing_mode == "neoadjuvant_priming" else -1

    if timing_mode in {"adjuvant_only", "surgery_only"}:
        t_val = params.t0 * params.resection_residual_frac
    elif timing_mode == "late_bulky_io":
        t_val = min(0.95 * params.k_t, max(0.85 * params.k_t, params.t0 * 3.0))
    else:
        t_val = params.t0

    e_val = params.e0
    x_val = params.x0
    peak_effector = e_val

    def deriv(tv: float, ev: float, xv: float, io_on: bool) -> tuple[float, float, float]:
        io_boost = 1.35 if io_on else 0.40
        exh_relief = 0.78 if io_on else 1.25
        eff_kill = params.kill_e * ev * (1.0 - 0.92 * xv)
        dt_dt = params.r_t * tv * (1.0 - tv / params.k_t) - eff_kill * tv

        hill_prime = tv / (params.k_prime + tv)
        hill_bulky = (tv * tv) / (params.k_exhaust * params.k_exhaust + tv * tv)
        priming = io_boost * params.prime_rate * hill_prime * (1.0 - 0.85 * xv) * ev
        exh_loss = exh_relief * params.exhaust_rate * hill_bulky * ev
        de_dt = priming - exh_loss - params.tme_drag * ev
        dx_dt = exh_relief * 1.10 * hill_bulky * (1.0 - xv) - 0.20 * (1.0 - hill_bulky) * xv
        _check_finite_before_clamp(dt_dt, de_dt, dx_dt, ctx="tumor_immune.deriv")
        return dt_dt, de_dt, dx_dt

    def _advance(
        tv: float, ev: float, xv: float, k: tuple[float, float, float], h: float, ctx: str
    ) -> tuple[float, float, float]:
        t_r = tv + h * k[0]
        e_r = ev + h * k[1]
        x_r = xv + h * k[2]
        _check_finite_before_clamp(t_r, e_r, x_r, ctx=ctx)
        return max(0.0, t_r), max(0.0, e_r), min(1.0, max(0.0, x_r))

    for step_idx in range(n_steps):
        if step_idx == resect_step:
            t_val *= params.resection_residual_frac

        io_active = timing_mode != "surgery_only"
        k1 = deriv(t_val, e_val, x_val, io_active)
        t2, e2, x2 = _advance(t_val, e_val, x_val, k1, 0.5 * dt, "tumor_immune.k2")
        k2 = deriv(t2, e2, x2, io_active)
        t3, e3, x3 = _advance(t_val, e_val, x_val, k2, 0.5 * dt, "tumor_immune.k3")
        k3 = deriv(t3, e3, x3, io_active)
        t4, e4, x4 = _advance(t_val, e_val, x_val, k3, dt, "tumor_immune.k4")
        k4 = deriv(t4, e4, x4, io_active)

        t_raw = t_val + (dt / 6.0) * (k1[0] + 2.0 * k2[0] + 2.0 * k3[0] + k4[0])
        e_raw = e_val + (dt / 6.0) * (k1[1] + 2.0 * k2[1] + 2.0 * k3[1] + k4[1])
        x_raw = x_val + (dt / 6.0) * (k1[2] + 2.0 * k2[2] + 2.0 * k3[2] + k4[2])
        _check_finite_before_clamp(t_raw, e_raw, x_raw, ctx="tumor_immune.update")

        t_val = max(0.0, t_raw)
        e_val = max(0.0, e_raw)
        x_val = min(1.0, max(0.0, x_raw))
        if e_val > peak_effector:
            peak_effector = e_val

    return {
        "timing_mode": timing_mode,
        "simulated_months": round(n_steps * dt, 6),
        "final_tumor_burden": t_val,
        "final_effector_pool": e_val,
        "peak_effector_pool": peak_effector,
        "final_exhaustion": x_val,
        "durable_control": t_val < 0.05,
    }


BENCHMARK_WORLDS: tuple[LotkaVolterraWorld, ...] = (
    # Developer-authored calibration & evaluation sensitivity worlds
    LotkaVolterraWorld(
        world_id="cal_strong_comp",
        split="calibration",
        alpha_sr=1.80,
        r_r=0.20,
        cross_resistance_rho=0.0,
    ),
    LotkaVolterraWorld(
        world_id="cal_mod_comp",
        split="calibration",
        alpha_sr=1.45,
        r_r=0.23,
        cross_resistance_rho=0.05,
    ),
    LotkaVolterraWorld(
        world_id="cal_high_r0",
        split="calibration",
        s0=0.60,
        r0=0.06,
        alpha_sr=1.70,
        cross_resistance_rho=0.0,
    ),
    LotkaVolterraWorld(
        world_id="held_classic_adaptive",
        split="heldout",
        alpha_sr=1.65,
        r_r=0.21,
        cross_resistance_rho=0.0,
    ),
    LotkaVolterraWorld(
        world_id="held_partial_cross",
        split="heldout",
        alpha_sr=1.55,
        r_r=0.22,
        cross_resistance_rho=0.20,
    ),
    LotkaVolterraWorld(
        world_id="held_fast_resistant",
        split="heldout",
        alpha_sr=1.75,
        r_r=0.26,
        cross_resistance_rho=0.0,
    ),
    # Adversarial falsification controls
    LotkaVolterraWorld(
        world_id="adv_correlated_escape",
        split="adversarial",
        alpha_sr=1.50,
        r_r=0.24,
        cross_resistance_rho=0.85,
    ),
    LotkaVolterraWorld(
        world_id="adv_zero_competition",
        split="adversarial",
        alpha_sr=0.0,
        r_r=0.22,
        cross_resistance_rho=0.90,
    ),
)

BASELINE_POLICIES: dict[str, ControlPolicySpec] = {
    "untreated": ControlPolicySpec(policy_id="untreated", mode="untreated"),
    "mtd_continuous": ControlPolicySpec(policy_id="mtd_continuous", mode="mtd_continuous"),
    "adaptive_threshold": ControlPolicySpec(
        policy_id="adaptive_threshold",
        mode="adaptive_threshold",
        pause_fraction=0.50,
        resume_fraction=0.90,
    ),
    "dual_target": ControlPolicySpec(policy_id="dual_target", mode="dual_target"),
    "dual_adaptive": ControlPolicySpec(
        policy_id="dual_adaptive",
        mode="dual_adaptive",
        pause_fraction=0.45,
        resume_fraction=0.85,
    ),
}


def run_benchmark_snapshot() -> dict[str, Any]:
    lv_results = {
        pid: [simulate_lotka_volterra(w, pol) for w in BENCHMARK_WORLDS]
        for pid, pol in BASELINE_POLICIES.items()
    }
    gc_table = [
        goldie_coldman_escape_prob(n0=n0, mu=1e-6, k_targets=k, cross_resistance_rho=rho)
        for n0 in (1e4, 1e6, 1e9, 1e11)
        for (k, rho) in ((1, 0.0), (2, 0.0), (2, 0.10))
    ]
    timing_params = TumorImmuneParams()
    timing_results = {
        mode: simulate_tumor_immune_timing(timing_params, mode)
        for mode in ("neoadjuvant_priming", "adjuvant_only", "late_bulky_io", "surgery_only")
    }
    return {
        "disclaimer": (
            "Within-model conceptual sensitivity benchmarks only -- NOT medical or dosing advice."
        ),
        "lotka_volterra": lv_results,
        "goldie_coldman_scaling": gc_table,
        "tumor_immune_timing": timing_results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run mathematical oncology within-model sensitivity simulations"
    )
    parser.add_argument("--json", action="store_true", help="Print full JSON report")
    args = parser.parse_args(argv)
    snap = run_benchmark_snapshot()
    if args.json:
        print(json.dumps(snap, indent=2))
    else:
        print("=== Within-Model Evolutionary Control Sensitivity (Evaluation Worlds) ===")
        for pid, rows in snap["lotka_volterra"].items():
            held = [r for r in rows if r["world_id"].startswith("held_")]
            avg_ttp = sum(float(r["time_to_progression_months"]) for r in held) / len(held)
            avg_b = sum(float(r["final_burden"]) for r in held) / len(held)
            avg_exp = sum(float(r["cumulative_agent_burden_months"]) for r in held) / len(held)
            print(
                f"  {pid:20s} | eval avg_TTP={avg_ttp:5.1f}mo | "
                f"avg_burden={avg_b:.4f} | agent_months={avg_exp:5.1f}"
            )
        print("\n=== Tumor-Immune Timing Sensitivity ===")
        for mode, res in snap["tumor_immune_timing"].items():
            print(
                f"  {mode:22s} | final_T={res['final_tumor_burden']:.4f} | "
                f"peak_E={res['peak_effector_pool']:.4f} | durable_control={res['durable_control']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
