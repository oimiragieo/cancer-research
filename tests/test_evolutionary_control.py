"""Bidirectional tests for algorithms/evolutionary_control.py."""

from __future__ import annotations

import math

import pytest
from algorithms.evolutionary_control import (
    BASELINE_POLICIES,
    BENCHMARK_WORLDS,
    ControlPolicySpec,
    LotkaVolterraWorld,
    TumorImmuneParams,
    goldie_coldman_escape_prob,
    simulate_lotka_volterra,
    simulate_tumor_immune_timing,
)


def test_adaptive_extends_ttp_under_strong_competition() -> None:
    world = next(w for w in BENCHMARK_WORLDS if w.world_id == "cal_strong_comp")
    mtd = simulate_lotka_volterra(world, BASELINE_POLICIES["mtd_continuous"])
    adapt = simulate_lotka_volterra(world, BASELINE_POLICIES["adaptive_threshold"])
    assert float(adapt["time_to_progression_months"]) > float(mtd["time_to_progression_months"])
    assert float(adapt["final_resistant"]) < float(mtd["final_resistant"])
    assert float(mtd["simulated_months"]) == float(world.months)


def test_dual_pays_explicit_agent_burden_and_correlated_escape_blocks_eradication() -> None:
    orth_world = next(w for w in BENCHMARK_WORLDS if w.world_id == "held_classic_adaptive")
    corr_world = next(w for w in BENCHMARK_WORLDS if w.world_id == "adv_correlated_escape")

    mtd_orth = simulate_lotka_volterra(orth_world, BASELINE_POLICIES["mtd_continuous"])
    dual_orth = simulate_lotka_volterra(orth_world, BASELINE_POLICIES["dual_target"])
    dual_corr = simulate_lotka_volterra(corr_world, BASELINE_POLICIES["dual_target"])

    assert float(dual_orth["cumulative_agent_burden_months"]) > float(
        mtd_orth["cumulative_agent_burden_months"]
    )
    assert bool(dual_orth["eradicated"]) is True
    assert bool(dual_corr["eradicated"]) is False
    assert float(dual_corr["final_resistant"]) > float(dual_orth["final_resistant"])


def test_initial_progression_not_suppressed() -> None:
    already_progressed = LotkaVolterraWorld(
        world_id="init_prog",
        split="calibration",
        months=12,
        s0=0.35,
        r0=0.60,
    )
    res = simulate_lotka_volterra(already_progressed, BASELINE_POLICIES["untreated"])
    assert bool(res["progressed"]) is True
    assert float(res["time_to_progression_months"]) == 0.0


def test_goldie_coldman_burden_and_orthogonality_scaling() -> None:
    bulky_single = goldie_coldman_escape_prob(n0=1e9, mu=1e-6, k_targets=1, cross_resistance_rho=0)
    micro_single = goldie_coldman_escape_prob(n0=1e4, mu=1e-6, k_targets=1, cross_resistance_rho=0)
    bulky_dual_orth = goldie_coldman_escape_prob(
        n0=1e9, mu=1e-6, k_targets=2, cross_resistance_rho=0.0
    )
    bulky_dual_corr = goldie_coldman_escape_prob(
        n0=1e9, mu=1e-6, k_targets=2, cross_resistance_rho=0.10
    )

    assert bulky_single["escape_probability"] > 0.999
    assert micro_single["escape_probability"] < 0.011
    assert bulky_dual_orth["escape_probability"] < 0.002
    assert bulky_dual_corr["escape_probability"] > 0.999


def test_neoadjuvant_priming_outperforms_late_bulky_and_surgery_only() -> None:
    params = TumorImmuneParams()
    neoadj = simulate_tumor_immune_timing(params, "neoadjuvant_priming")
    bulky = simulate_tumor_immune_timing(params, "late_bulky_io")
    surg = simulate_tumor_immune_timing(params, "surgery_only")

    assert float(neoadj["simulated_months"]) == float(params.months)
    assert float(neoadj["final_tumor_burden"]) < float(bulky["final_tumor_burden"])
    assert float(neoadj["final_tumor_burden"]) < float(surg["final_tumor_burden"])
    assert float(neoadj["peak_effector_pool"]) > float(surg["peak_effector_pool"])


def test_precast_validation_rejects_nan_bool_and_zero_denominators() -> None:
    with pytest.raises(ValueError, match="world_id"):
        LotkaVolterraWorld(world_id="  ", split="calibration")
    with pytest.raises(ValueError, match="split"):
        LotkaVolterraWorld(world_id="w1", split="invalid_split")
    with pytest.raises(ValueError, match="policy_id"):
        ControlPolicySpec(policy_id="", mode="untreated")
    with pytest.raises(ValueError):
        LotkaVolterraWorld(world_id="bad", split="calibration", months=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        LotkaVolterraWorld(world_id="bad", split="calibration", alpha_sr=math.nan)
    with pytest.raises(ValueError):
        TumorImmuneParams(r_t=math.nan)
    with pytest.raises(ValueError):
        TumorImmuneParams(k_t=0.0)
    with pytest.raises(ValueError):
        TumorImmuneParams(k_prime=0.0)
    with pytest.raises(ValueError):
        TumorImmuneParams(k_exhaust=-1.0)
    with pytest.raises(ValueError):
        TumorImmuneParams(prime_rate=math.inf)
    with pytest.raises(ValueError):
        ControlPolicySpec(
            policy_id="bad",
            mode="adaptive_threshold",
            pause_fraction=0.8,
            resume_fraction=0.6,
        )
    with pytest.raises(ValueError):
        goldie_coldman_escape_prob(n0=1e9, mu=1e-6, k_targets=2, cross_resistance_rho=1.5)
