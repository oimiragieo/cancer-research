"""Exact rational worked witnesses & boundary counterexamples (`fractions.Fraction`).

Before running floating-point ODE simulations or heuristic sweeps, each witness
verifies a concrete positive worked example and boundary counterexample in exact
arbitrary-precision rational arithmetic (zero floating-point error).

Note on scope: W02 and W03 use exact rational Bernoulli/Union bounds over the stated
(N0, mu, rho) parameter regimes; W01, W04, W05, and W06 are exact rational worked
examples illustrating toy model mechanisms and boundary failures -- NOT universal
clinical theorems or medical advice.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from fractions import Fraction


@dataclass(frozen=True)
class WitnessResult:
    witness_id: str
    title: str
    witness_kind: str  # exact_rational_bound | exact_worked_example_and_counterexample
    passed: bool
    positive_example_holds: bool
    counterexample_holds: bool
    exact_values: dict[str, str]
    model_interpretation: str


def _lv_discrete_step(
    s: Fraction,
    r: Fraction,
    *,
    k_cap: Fraction,
    r_s: Fraction,
    r_r: Fraction,
    alpha_sr: Fraction,
    alpha_rs: Fraction,
    delta_s: Fraction,
    u: Fraction,
) -> tuple[Fraction, Fraction]:
    """Single exact rational Lotka-Volterra sensitive/resistant competition step."""
    ds = s * (r_s * (Fraction(1) - (s + alpha_rs * r) / k_cap) - delta_s * u)
    dr = r * (r_r * (Fraction(1) - (alpha_sr * s + r) / k_cap))
    s_next = max(Fraction(0), s + ds)
    r_next = max(Fraction(0), r + dr)
    return s_next, r_next


def witness_w01_competitive_release() -> WitnessResult:
    """W01 worked witness: continuous MTD vs adaptive pause (and zero-competition limit)."""
    k_cap = Fraction(1)
    r_s = Fraction(1, 4)
    r_r = Fraction(1, 5)
    alpha_rs = Fraction(1, 2)
    delta_s = Fraction(1, 2)
    steps = 6

    def run(alpha_sr: Fraction, adaptive: bool) -> Fraction:
        s = Fraction(3, 5)
        r = Fraction(1, 20)
        for _ in range(steps):
            if adaptive:
                u = Fraction(1) if (s + r) >= Fraction(1, 2) else Fraction(0)
            else:
                u = Fraction(1)
            s, r = _lv_discrete_step(
                s,
                r,
                k_cap=k_cap,
                r_s=r_s,
                r_r=r_r,
                alpha_sr=alpha_sr,
                alpha_rs=alpha_rs,
                delta_s=delta_s,
                u=u,
            )
        return r

    r_mtd_comp = run(alpha_sr=Fraction(8, 5), adaptive=False)
    r_adapt_comp = run(alpha_sr=Fraction(8, 5), adaptive=True)
    positive_holds = r_adapt_comp < r_mtd_comp

    # Boundary counterexample: no inter-clonal competition (alpha_SR = 0).
    r_mtd_nocomp = run(alpha_sr=Fraction(0), adaptive=False)
    r_adapt_nocomp = run(alpha_sr=Fraction(0), adaptive=True)
    counterexample_holds = r_adapt_nocomp == r_mtd_nocomp

    return WitnessResult(
        witness_id="W01_competitive_release_counterexample",
        title=(
            "Worked rational example: competitive release under MTD vs adaptive pause "
            "(and alpha_SR=0 counterexample)"
        ),
        witness_kind="exact_worked_example_and_counterexample",
        passed=positive_holds and counterexample_holds,
        positive_example_holds=positive_holds,
        counterexample_holds=counterexample_holds,
        exact_values={
            "r_mtd_with_competition": (
                f"{float(r_mtd_comp):.6f} ({r_mtd_comp.numerator}/{r_mtd_comp.denominator})"
            ),
            "r_adaptive_with_competition": f"{float(r_adapt_comp):.6f}",
            "r_mtd_zero_competition": f"{float(r_mtd_nocomp):.6f}",
            "r_adaptive_zero_competition": f"{float(r_adapt_nocomp):.6f}",
        },
        model_interpretation=(
            "In this worked competitive Lotka-Volterra instance, continuous therapy "
            "increases resistant mass faster than adaptive pause; when competition is "
            "absent (alpha_SR=0), adaptive pause yields zero resistant-clone reduction."
        ),
    )


def witness_w02_single_target_escape_floor() -> WitnessResult:
    """W02 rational bound: bulky single-target escape floor vs microscopic burden upper bound."""
    mu = Fraction(1, 10**6)
    n_bulky = 10**9
    n_micro = 10**4

    # Exact rational lower bound on 1 - (1 - mu)^N >= (N*mu)/(1 + N*mu).
    bulky_escape_lb = Fraction(n_bulky * mu, Fraction(1) + n_bulky * mu)
    positive_holds = bulky_escape_lb >= Fraction(1000, 1001)

    # Exact rational union upper bound: 1 - (1 - mu)^N <= N * mu.
    micro_escape_ub = n_micro * mu
    counterexample_holds = micro_escape_ub <= Fraction(1, 100) and micro_escape_ub < bulky_escape_lb

    return WitnessResult(
        witness_id="W02_single_target_escape_floor",
        title="Exact rational Goldie-Coldman bound: bulky N0=10^9 vs microscopic N0=10^4",
        witness_kind="exact_rational_bound",
        passed=positive_holds and counterexample_holds,
        positive_example_holds=positive_holds,
        counterexample_holds=counterexample_holds,
        exact_values={
            "bulky_N0_mu": str(n_bulky * mu),
            "bulky_escape_lower_bound": str(bulky_escape_lb),
            "microscopic_N0_mu": str(n_micro * mu),
            "microscopic_escape_upper_bound": str(micro_escape_ub),
        },
        model_interpretation=(
            "Under the independent-cell Goldie-Coldman model (mu=10^-6), bulky burden "
            "(N0=10^9) gives exact escape lower bound >=1000/1001 (>99.9%), whereas "
            "microscopic burden (N0=10^4) gives exact upper bound <=1/100."
        ),
    )


def witness_w03_dual_target_orthogonality() -> WitnessResult:
    """W03 rational bound: orthogonal dual targets vs rho=0.10 correlated escape collapse."""
    mu = Fraction(1, 10**6)
    n_bulky = 10**9

    p_orth = mu * mu
    orth_escape_ub = n_bulky * p_orth
    positive_holds = orth_escape_ub == Fraction(1, 1000)

    rho = Fraction(1, 10)
    p_corr = rho * mu + (Fraction(1) - rho) * (mu * mu)
    expected_corr = n_bulky * p_corr
    corr_escape_lb = expected_corr / (Fraction(1) + expected_corr)
    counterexample_holds = corr_escape_lb > Fraction(100, 101)

    return WitnessResult(
        witness_id="W03_dual_target_orthogonality_and_correlated_collapse",
        title=(
            "Exact rational bound: orthogonal dual targets (rho=0) "
            "vs correlated collapse (rho=0.1)"
        ),
        witness_kind="exact_rational_bound",
        passed=positive_holds and counterexample_holds,
        positive_example_holds=positive_holds,
        counterexample_holds=counterexample_holds,
        exact_values={
            "orthogonal_escape_upper_bound": str(orth_escape_ub),
            "correlated_rho": str(rho),
            "correlated_expected_escapers": f"{float(expected_corr):.6f}",
            "correlated_escape_lower_bound": f"{float(corr_escape_lb):.6f}",
        },
        model_interpretation=(
            "Within the idealized dual-target model (N0=10^9, mu=10^-6), orthogonal targets "
            "(rho=0) bound escape <=1/1000, but 10% shared cross-resistance (rho=1/10) "
            "restores an escape lower bound >100/101 (>99%)."
        ),
    )


def witness_w04_neoadjuvant_priming_window() -> WitnessResult:
    """W04 worked witness: non-monotonic inverted-U effector priming balance at 3 burdens."""
    a = Fraction(1)
    k_p = Fraction(1, 10)
    b = Fraction(9, 10)
    k_e = Fraction(1)
    d_tme = Fraction(1, 5)

    def net_effector_rate(n_burden: Fraction) -> Fraction:
        priming = (a * n_burden) / (k_p + n_burden)
        exhaustion = (b * n_burden) / (k_e + n_burden)
        return priming - exhaustion - d_tme

    rate_adjuvant_zero = net_effector_rate(Fraction(0))
    rate_neoadjuvant = net_effector_rate(Fraction(1, 4))
    rate_bulky = net_effector_rate(Fraction(10))

    positive_holds = rate_neoadjuvant > Fraction(0)
    counterexample_holds = rate_adjuvant_zero < Fraction(0) and rate_bulky < Fraction(0)

    return WitnessResult(
        witness_id="W04_neoadjuvant_priming_vs_exhaustion_window",
        title="Worked rational example: inverted-U effector priming at N=0, 1/4, and 10",
        witness_kind="exact_worked_example_and_counterexample",
        passed=positive_holds and counterexample_holds,
        positive_example_holds=positive_holds,
        counterexample_holds=counterexample_holds,
        exact_values={
            "rate_adjuvant_N0": str(rate_adjuvant_zero),
            "rate_neoadjuvant_N_quarter": str(rate_neoadjuvant),
            "rate_bulky_N10": str(rate_bulky),
        },
        model_interpretation=(
            "In this Hill-balance worked instance, intermediate antigen burden (N=1/4) "
            "gives positive net effector rate (+117/350), whereas both zero antigen (N=0) "
            "and bulky burden (N=10) give negative net rates."
        ),
    )


def witness_w05_mrd_assay_illusion() -> WitnessResult:
    """W05 worked witness: residual cells concealed below 10^-4 and 10^-6 MRD LoDs."""
    compartment = Fraction(10**11)
    clin_relapse = Fraction(10**10)

    def hidden_cells_and_doublings(lod: Fraction) -> tuple[Fraction, int]:
        n_res = Fraction(1, 2) * lod * compartment
        k = 0
        mass = n_res
        while mass < clin_relapse:
            mass *= 2
            k += 1
        return n_res, k

    res_1e4, doub_1e4 = hidden_cells_and_doublings(Fraction(1, 10**4))
    res_1e6, doub_1e6 = hidden_cells_and_doublings(Fraction(1, 10**6))

    positive_holds = res_1e6 == Fraction(50_000) and doub_1e6 == 18 and doub_1e4 == 11
    counterexample_holds = res_1e6 < res_1e4 and doub_1e6 > doub_1e4

    return WitnessResult(
        witness_id="W05_mrd_assay_detection_illusion",
        title="Worked rational example: concealed residual burden below 10^-4 and 10^-6 MRD LoD",
        witness_kind="exact_worked_example_and_counterexample",
        passed=positive_holds and counterexample_holds,
        positive_example_holds=positive_holds,
        counterexample_holds=counterexample_holds,
        exact_values={
            "hidden_cells_at_1e-4": str(res_1e4),
            "doublings_to_1e10_at_1e-4": str(doub_1e4),
            "hidden_cells_at_1e-6": str(res_1e6),
            "doublings_to_1e10_at_1e-6": str(doub_1e6),
        },
        model_interpretation=(
            "In a 10^11-cell compartment, half-LoD residual disease at 10^-6 is still "
            "50,000 cells (18 doublings to 10^10), illustrating why short-FU MRD negativity "
            "cannot guarantee cure without longitudinal clinical durability."
        ),
    )


def witness_w06_cure_followup_identifiability() -> WitnessResult:
    """W06 worked counterexample: identical 12mo survival for pi=40% plateau vs pi=0% decay."""

    def s_cure(t: Fraction) -> Fraction:
        return Fraction(2, 5) + Fraction(3, 5) / (Fraction(1) + t / Fraction(12))

    def s_null(t: Fraction) -> Fraction:
        return Fraction(1) / (Fraction(1) + t / Fraction(28))

    gap_12 = abs(s_cure(Fraction(12)) - s_null(Fraction(12)))
    gap_18 = abs(s_cure(Fraction(18)) - s_null(Fraction(18)))
    gap_60 = abs(s_cure(Fraction(60)) - s_null(Fraction(60)))
    gap_120 = abs(s_cure(Fraction(120)) - s_null(Fraction(120)))

    positive_holds = gap_12 == Fraction(0) and gap_18 < Fraction(1, 30)
    counterexample_holds = gap_60 > Fraction(3, 20) and gap_120 > Fraction(1, 4)

    return WitnessResult(
        witness_id="W06_cure_fraction_followup_identifiability",
        title="Worked rational counterexample: 40% plateau vs 0% decay identical at 12 months",
        witness_kind="exact_worked_example_and_counterexample",
        passed=positive_holds and counterexample_holds,
        positive_example_holds=positive_holds,
        counterexample_holds=counterexample_holds,
        exact_values={
            "S_cure_12mo": str(s_cure(Fraction(12))),
            "S_null_12mo": str(s_null(Fraction(12))),
            "gap_12mo": str(gap_12),
            "gap_18mo": f"{float(gap_18):.6f} ({gap_18})",
            "gap_60mo": f"{float(gap_60):.6f} ({gap_60})",
            "gap_120mo": f"{float(gap_120):.6f} ({gap_120})",
        },
        model_interpretation=(
            "Demonstrates an explicit counterexample where a 40% cure plateau and a 0%-cure "
            "slow decay match identically at 12 months (7/10) and stay within 3.2% at 18 months, "
            "before diverging by >26% at 120 months."
        ),
    )


def all_witnesses() -> list[WitnessResult]:
    """Execute all registered exact rational oncology witnesses."""
    return [
        witness_w01_competitive_release(),
        witness_w02_single_target_escape_floor(),
        witness_w03_dual_target_orthogonality(),
        witness_w04_neoadjuvant_priming_window(),
        witness_w05_mrd_assay_illusion(),
        witness_w06_cure_followup_identifiability(),
    ]


def verify_all_witnesses() -> dict:
    results = all_witnesses()
    all_passed = all(w.passed for w in results)
    return {
        "n_witnesses": len(results),
        "n_passed": sum(1 for w in results if w.passed),
        "all_passed": all_passed,
        "witnesses": [asdict(w) for w in results],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify exact rational oncology witnesses")
    parser.add_argument("--verify", action="store_true", help="Exit non-zero if any witness fails")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args(argv)
    report = verify_all_witnesses()
    if args.json or not args.verify:
        print(json.dumps(report, indent=2))
    else:
        print(f"WITNESSES_OK {report['n_passed']}/{report['n_witnesses']}")
    if args.verify and not report["all_passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
