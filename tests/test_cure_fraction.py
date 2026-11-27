"""Bidirectional tests for algorithms/cure_fraction.py."""

from __future__ import annotations

import math

import pytest
from algorithms.cure_fraction import (
    CureClassifierSpec,
    _fit_mixture_cure,
    _fit_null_weibull,
    _mixture_cure_surv,
    assess_cohort,
    evaluate_all_cohorts,
)


def test_nested_mixture_sse_never_exceeds_null_sse_on_monotone_grids() -> None:
    """Regression test: seeded nested optimization guarantees SSE_cure <= SSE_null."""
    monotone_curves = [
        [(6.0, 0.90), (12.0, 0.72), (24.0, 0.45), (36.0, 0.25), (48.0, 0.12), (60.0, 0.04)],
        [(6.0, 0.80), (12.0, 0.65), (24.0, 0.55), (36.0, 0.50), (48.0, 0.48), (60.0, 0.47)],
        [(3.0, 0.60), (6.0, 0.30), (12.0, 0.10), (24.0, 0.03), (36.0, 0.01), (60.0, 0.005)],
        [(12.0, 0.95), (24.0, 0.85), (36.0, 0.65), (48.0, 0.40), (60.0, 0.20), (72.0, 0.08)],
    ]
    for pts in monotone_curves:
        n_lam, n_k, n_sse = _fit_null_weibull(pts)
        _, _, _, c_sse = _fit_mixture_cure(pts, null_seed=(n_lam, n_k, n_sse))
        assert c_sse <= n_sse + 1e-12


def test_mixture_cure_recovers_synthetic_plateau() -> None:
    true_pi, true_lam, true_k = 0.45, 0.06, 1.2
    landmarks = [
        (t, _mixture_cure_surv(t, true_pi, true_lam, true_k))
        for t in (6.0, 12.0, 24.0, 36.0, 60.0, 96.0)
    ]
    est_pi, _, _, sse = _fit_mixture_cure(landmarks)
    assert abs(est_pi - true_pi) < 0.02
    assert sse < 1e-4


def test_spec_rejects_nan_bool_and_underdetermined_km_threshold() -> None:
    with pytest.raises(ValueError):
        CureClassifierSpec(min_followup_months=math.nan)
    with pytest.raises(ValueError):
        CureClassifierSpec(min_sample_size=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        CureClassifierSpec(min_km_landmarks_for_fit=3)


def test_live_cohorts_achieve_100pct_negative_control_specificity() -> None:
    assessments = evaluate_all_cohorts(CureClassifierSpec())
    neg = [a for a in assessments if a.split == "negative_control"]
    assert len(neg) >= 5
    for a in neg:
        assert a.predicted_regime != "durable_survival_signal", f"False call on {a.cohort_id}"
        assert a.descriptive_cure_fit_pi is None


def test_underdetermined_single_and_two_point_cohorts_return_null_pi() -> None:
    assessments = {a.cohort_id: a for a in evaluate_all_cohorts(CureClassifierSpec())}

    # 1-point, 2-point, 3-point, and raw-proportion cohorts MUST NOT emit parametric pi.
    for cid in (
        "e1910-blina-all-os",
        "redirectt1-ph1b-taltect-pfs",
        "keynote522-tnbc-pembro-efs",
        "eliana-tisacel-all-efs",
        "euroski-cml-tfr",
        "cartitude1-ciltacel-rrmm-pfs",
    ):
        a = assessments[cid]
        assert a.status == "UNDERDETERMINED_LANDMARK_COUNT"
        assert a.descriptive_cure_fit_pi is None
        assert a.observed_latest_survival is not None

    # Surrogate, short-FU, small-n, and terminated cohorts strictly refuse cure fit.
    assert assessments["car-prism-hrsmm-mrd"].status == "SURROGATE_NOT_CURE"
    assert (
        assessments["satricel-esmo2026-1056p-adjuvant-dfs"].status == "UNIDENTIFIABLE_IMMATURE_FU"
    )
    assert assessments["tg4050-hnscc-ph1-dfs"].status == "UNDERPOWERED_EXPLORATORY"
    assert assessments["bnt122-01-crc-terminated"].status == "TERMINATED_NON_CURATIVE"


def test_overdetermined_km_cohorts_fit_and_compare_bic() -> None:
    assessments = {a.cohort_id: a for a in evaluate_all_cohorts(CureClassifierSpec())}

    cm067 = assessments["checkmate067-nivo-ipi-os"]
    assert cm067.km_landmark_count == 5
    assert cm067.descriptive_cure_fit_pi is not None
    assert cm067.bic_null_minus_cure is not None
    assert cm067.bic_null_minus_cure > 0.0
    assert cm067.predicted_regime == "durable_survival_signal"

    stupp = assessments["stupp-gbm-rt-tmz-os"]
    assert stupp.km_landmark_count == 5
    assert stupp.descriptive_cure_fit_pi is not None
    assert stupp.descriptive_cure_fit_pi < 0.15
    assert stupp.predicted_regime == "non_curative_escape"


def test_assess_cohort_respects_custom_spec_thresholds() -> None:
    cohort = {
        "cohort_id": "synthetic-1",
        "source_id": "checkmate067-10yr-nejm-2024",
        "nct_id": "NCT00000001",
        "indication": "test",
        "tumor_class": "solid",
        "modality": "dual_cpi",
        "design": "phase3_rct",
        "endpoint": "OS",
        "split": "calibration",
        "expected_regime": "durable_survival_signal",
        "n_patients": 100,
        "median_followup_months": 30.0,
        "peer_reviewed": True,
        "ctgov_results_posted": True,
        "terminated_for_harm_or_futility": False,
        "landmarks": [
            {"month": 12.0, "survival": 0.70, "statistic_type": "km_estimate"},
            {"month": 30.0, "survival": 0.55, "statistic_type": "km_estimate"},
        ],
    }
    strict = assess_cohort(cohort, CureClassifierSpec(min_followup_months=36.0))
    assert strict.status == "UNIDENTIFIABLE_IMMATURE_FU"
    assert strict.descriptive_cure_fit_pi is None
