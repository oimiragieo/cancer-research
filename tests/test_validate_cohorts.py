"""Bidirectional tests for data/clinical_cohorts.yaml and scripts/validate_cohorts.py."""

from __future__ import annotations

import copy

import pytest
from scripts.validate_cohorts import (
    CohortValidationError,
    load_and_validate,
    validate_cohorts,
)


def _lm(month: float, survival: float, stype: str = "km_estimate") -> dict:
    return {
        "month": month,
        "survival": survival,
        "statistic_type": stype,
        "source_url": "https://doi.org/10.1056/NEJMoa2407417",
        "sample_basis": "KM estimate (N=300)",
    }


def _sample_cohorts() -> list[dict]:
    base = {
        "cohort_id": "cal-1",
        "source_id": "src-1",
        "nct_id": "NCT01844505",
        "indication": "melanoma",
        "tumor_class": "solid",
        "modality": "dual_cpi",
        "design": "phase3_rct",
        "endpoint": "OS",
        "split": "calibration",
        "expected_regime": "durable_survival_signal",
        "n_patients": 300,
        "median_followup_months": 60.0,
        "peer_reviewed": True,
        "ctgov_results_posted": True,
        "terminated_for_harm_or_futility": False,
        "assay_sensitivity": None,
        "landmarks": [_lm(12.0, 0.75), _lm(60.0, 0.50)],
        "provenance_note": "Verified landmark.",
    }
    heldout = {**base, "cohort_id": "held-1", "split": "heldout"}
    neg = {
        **base,
        "cohort_id": "neg-1",
        "split": "negative_control",
        "endpoint": "MRD",
        "expected_regime": "immature_signal",
        "median_followup_months": 15.0,
        "assay_sensitivity": "1e-6 NGS",
        "landmarks": [_lm(2.0, 1.0, stype="raw_proportion")],
    }
    return [base, heldout, neg]


def test_live_clinical_cohorts_validate() -> None:
    counts = load_and_validate()
    assert counts["total"] >= 15
    assert counts["calibration"] >= 4
    assert counts["heldout"] >= 4
    assert counts["negative_control"] >= 4


def test_missing_source_id_fails() -> None:
    cohorts = _sample_cohorts()
    with pytest.raises(CohortValidationError, match="not found in corpus"):
        validate_cohorts(cohorts, {"other-src"})


def test_invalid_nct_length_and_empty_strings_fail() -> None:
    bad_nct = _sample_cohorts()
    bad_nct[0]["nct_id"] = "NCT01844505999"
    with pytest.raises(CohortValidationError, match="NCT \\+ 8 digits"):
        validate_cohorts(bad_nct, {"src-1"})

    bad_ind = _sample_cohorts()
    bad_ind[0]["indication"] = "   "
    with pytest.raises(CohortValidationError, match="non-empty string"):
        validate_cohorts(bad_ind, {"src-1"})


def test_landmark_provenance_fields_required() -> None:
    bad_stype = _sample_cohorts()
    bad_stype[0]["landmarks"][0]["statistic_type"] = "guessed"
    with pytest.raises(CohortValidationError, match="statistic_type"):
        validate_cohorts(bad_stype, {"src-1"})

    bad_url = _sample_cohorts()
    bad_url[0]["landmarks"][0]["source_url"] = "ftp://example.com"
    with pytest.raises(CohortValidationError, match="source_url"):
        validate_cohorts(bad_url, {"src-1"})

    bad_doi = _sample_cohorts()
    bad_doi[0]["landmarks"][0]["doi"] = "not-a-doi"
    with pytest.raises(CohortValidationError, match="invalid doi"):
        validate_cohorts(bad_doi, {"src-1"})

    good_doi = _sample_cohorts()
    good_doi[0]["landmarks"][0]["doi"] = "10.1056/NEJMoa2407417"
    assert validate_cohorts(good_doi, {"src-1"})["total"] == 3


def test_non_monotone_landmarks_fail() -> None:
    cohorts = _sample_cohorts()
    cohorts[0]["landmarks"] = [_lm(12.0, 0.50), _lm(24.0, 0.65)]
    with pytest.raises(CohortValidationError, match="monotone"):
        validate_cohorts(cohorts, {"src-1"})


def test_mrd_without_assay_sensitivity_fails() -> None:
    cohorts = _sample_cohorts()
    cohorts[2]["assay_sensitivity"] = None
    with pytest.raises(CohortValidationError, match="assay_sensitivity"):
        validate_cohorts(cohorts, {"src-1"})


def test_short_followup_cannot_claim_durable_survival_signal() -> None:
    cohorts = _sample_cohorts()
    cohorts[0]["median_followup_months"] = 18.0
    with pytest.raises(CohortValidationError, match="median_followup_months < 36"):
        validate_cohorts(cohorts, {"src-1"})


def test_bool_n_patients_and_nan_followup_rejected() -> None:
    cohorts = _sample_cohorts()
    bad_bool = copy.deepcopy(cohorts)
    bad_bool[0]["n_patients"] = True
    with pytest.raises(CohortValidationError, match="positive int"):
        validate_cohorts(bad_bool, {"src-1"})

    bad_nan = copy.deepcopy(cohorts)
    bad_nan[0]["median_followup_months"] = float("nan")
    with pytest.raises(CohortValidationError, match="finite"):
        validate_cohorts(bad_nan, {"src-1"})
