"""Deterministic clinical cohort registry validator (schema, citation links & monotonicity).

Note: Automated validation enforces structural integrity, corpus source_id existence,
exact NCT format, per-landmark statistic_type / source_url / sample_basis presence,
and numeric finiteness/monotonicity. It does not parse external PDFs to re-extract
published numbers; numeric fidelity relies on manual audit of each cited DOI/URL.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]

NCT_RE = re.compile(r"^NCT\d{8}$")
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")

REQUIRED_COHORT_FIELDS = (
    "cohort_id",
    "source_id",
    "nct_id",
    "indication",
    "tumor_class",
    "modality",
    "design",
    "endpoint",
    "split",
    "expected_regime",
    "n_patients",
    "median_followup_months",
    "peer_reviewed",
    "ctgov_results_posted",
    "terminated_for_harm_or_futility",
    "landmarks",
    "provenance_note",
)

NONEMPTY_STRING_FIELDS = (
    "cohort_id",
    "source_id",
    "nct_id",
    "indication",
    "modality",
    "design",
    "provenance_note",
)

VALID_TUMOR_CLASSES = frozenset({"solid", "hema"})
VALID_ENDPOINTS = frozenset({"OS", "PFS", "EFS", "DFS", "TFR", "MRD", "pCR", "CR", "ORR"})
SURROGATE_ENDPOINTS = frozenset({"MRD", "pCR", "CR", "ORR"})
VALID_SPLITS = frozenset({"calibration", "heldout", "negative_control"})
VALID_REGIMES = frozenset({"durable_survival_signal", "immature_signal", "non_curative_escape"})
VALID_STATISTIC_TYPES = frozenset({"km_estimate", "km_median", "raw_proportion"})


class CohortValidationError(ValueError):
    """Clinical cohort registry failed a deterministic integrity gate."""


def _require_real_number(value: Any, field: str, cid: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CohortValidationError(f"cohort {cid}: '{field}' must be a finite real number")
    out = float(value)
    if not math.isfinite(out):
        raise CohortValidationError(f"cohort {cid}: '{field}' must be finite")
    return out


def _require_nonempty_str(value: Any, field: str, ctx: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CohortValidationError(f"{ctx}: '{field}' must be a non-empty string")
    return value.strip()


def validate_cohorts(
    cohorts: list[Any],
    valid_source_ids: set[str],
) -> dict[str, int]:
    """Validate cohort schema, corpus provenance links, splits, and survival monotonicity."""
    if not isinstance(cohorts, list) or not cohorts:
        raise CohortValidationError("cohorts list is empty")

    seen_ids: set[str] = set()
    split_counts = {s: 0 for s in VALID_SPLITS}

    for idx, row in enumerate(cohorts):
        if not isinstance(row, dict):
            raise CohortValidationError(f"entry {idx}: must be a mapping")
        for key in REQUIRED_COHORT_FIELDS:
            if key not in row:
                raise CohortValidationError(f"entry {idx}: missing required field '{key}'")

        cid = _require_nonempty_str(row["cohort_id"], "cohort_id", f"entry {idx}")
        if cid in seen_ids:
            raise CohortValidationError(f"duplicate cohort_id: {cid}")
        seen_ids.add(cid)

        for sfield in NONEMPTY_STRING_FIELDS:
            _require_nonempty_str(row[sfield], sfield, f"cohort {cid}")

        sid = row["source_id"].strip()
        if sid not in valid_source_ids:
            raise CohortValidationError(
                f"cohort {cid}: source_id '{sid}' not found in corpus/sources.yaml"
            )

        nct = row["nct_id"].strip()
        if not NCT_RE.match(nct):
            raise CohortValidationError(
                f"cohort {cid}: invalid nct_id '{nct}' (need NCT + 8 digits)"
            )

        if row["tumor_class"] not in VALID_TUMOR_CLASSES:
            raise CohortValidationError(f"cohort {cid}: invalid tumor_class '{row['tumor_class']}'")

        endpoint = _require_nonempty_str(row["endpoint"], "endpoint", f"cohort {cid}")
        if endpoint not in VALID_ENDPOINTS:
            raise CohortValidationError(f"cohort {cid}: invalid endpoint '{endpoint}'")

        split = _require_nonempty_str(row["split"], "split", f"cohort {cid}")
        if split not in VALID_SPLITS:
            raise CohortValidationError(f"cohort {cid}: invalid split '{split}'")
        split_counts[split] += 1

        regime = _require_nonempty_str(row["expected_regime"], "expected_regime", f"cohort {cid}")
        if regime not in VALID_REGIMES:
            raise CohortValidationError(f"cohort {cid}: invalid expected_regime '{regime}'")

        n_pts = row["n_patients"]
        if isinstance(n_pts, bool) or not isinstance(n_pts, int) or n_pts <= 0:
            raise CohortValidationError(f"cohort {cid}: n_patients must be positive int")

        fu = _require_real_number(row["median_followup_months"], "median_followup_months", cid)
        if fu <= 0.0:
            raise CohortValidationError(f"cohort {cid}: median_followup_months must be > 0")

        for bfield in ("peer_reviewed", "ctgov_results_posted", "terminated_for_harm_or_futility"):
            if not isinstance(row[bfield], bool):
                raise CohortValidationError(f"cohort {cid}: '{bfield}' must be bool")

        if endpoint == "MRD":
            _require_nonempty_str(
                row.get("assay_sensitivity"), "assay_sensitivity", f"cohort {cid}"
            )

        if split == "negative_control" and regime == "durable_survival_signal":
            raise CohortValidationError(
                f"cohort {cid}: negative_control cannot expect durable_survival_signal"
            )

        if regime == "durable_survival_signal":
            if endpoint in SURROGATE_ENDPOINTS:
                raise CohortValidationError(
                    f"cohort {cid}: surrogate '{endpoint}' cannot be durable_survival_signal"
                )
            if fu < 36.0:
                raise CohortValidationError(
                    f"cohort {cid}: median_followup_months < 36 cannot be durable_survival_signal"
                )
            if row["terminated_for_harm_or_futility"]:
                raise CohortValidationError(
                    f"cohort {cid}: terminated trial cannot be durable_survival_signal"
                )

        landmarks = row["landmarks"]
        if not isinstance(landmarks, list):
            raise CohortValidationError(f"cohort {cid}: landmarks must be a list")
        if not landmarks and not row["terminated_for_harm_or_futility"]:
            raise CohortValidationError(
                f"cohort {cid}: non-terminated cohort must have >=1 verified landmark"
            )

        prev_month = 0.0
        prev_surv = 1.0
        for lm_idx, lm in enumerate(landmarks):
            lm_ctx = f"cohort {cid} landmarks[{lm_idx}]"
            if not isinstance(lm, dict):
                raise CohortValidationError(f"{lm_ctx}: must be a mapping")
            for req_lm in ("month", "survival", "statistic_type", "source_url", "sample_basis"):
                if req_lm not in lm:
                    raise CohortValidationError(f"{lm_ctx}: missing required field '{req_lm}'")
            month = _require_real_number(lm["month"], f"landmarks[{lm_idx}].month", cid)
            surv = _require_real_number(lm["survival"], f"landmarks[{lm_idx}].survival", cid)
            stype = _require_nonempty_str(lm["statistic_type"], "statistic_type", lm_ctx)
            if stype not in VALID_STATISTIC_TYPES:
                raise CohortValidationError(f"{lm_ctx}: invalid statistic_type '{stype}'")
            surl = _require_nonempty_str(lm["source_url"], "source_url", lm_ctx)
            if not (surl.startswith("http://") or surl.startswith("https://")):
                raise CohortValidationError(f"{lm_ctx}: source_url must start with http(s)://")
            if lm.get("doi") is not None:
                doi_val = _require_nonempty_str(lm["doi"], "doi", lm_ctx)
                if not DOI_RE.match(doi_val):
                    raise CohortValidationError(f"{lm_ctx}: invalid doi '{doi_val}'")
            _require_nonempty_str(lm["sample_basis"], "sample_basis", lm_ctx)

            if month <= prev_month:
                raise CohortValidationError(
                    f"cohort {cid}: landmark months must be strictly increasing (>0)"
                )
            if surv < 0.0 or surv > 1.0:
                raise CohortValidationError(
                    f"cohort {cid}: landmark survival {surv} outside [0, 1]"
                )
            if surv > prev_surv + 1e-12:
                raise CohortValidationError(
                    f"cohort {cid}: landmark survival must be monotone non-increasing"
                )
            prev_month = month
            prev_surv = surv

    for split_name, count in split_counts.items():
        if count == 0:
            raise CohortValidationError(f"split '{split_name}' must contain at least 1 cohort")

    return {"total": len(cohorts), **split_counts}


def load_source_ids(corpus_path: Path | None = None) -> set[str]:
    path = corpus_path or (ROOT / "corpus" / "sources.yaml")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {str(row["id"]).strip() for row in data.get("sources", [])}


def load_and_validate(
    cohorts_path: Path | None = None,
    corpus_path: Path | None = None,
) -> dict[str, int]:
    path = cohorts_path or (ROOT / "data" / "clinical_cohorts.yaml")
    if not path.exists():
        raise CohortValidationError(f"cohort registry not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "cohorts" not in data:
        raise CohortValidationError("clinical_cohorts.yaml must have top-level 'cohorts' key")
    source_ids = load_source_ids(corpus_path)
    return validate_cohorts(data["cohorts"], source_ids)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate data/clinical_cohorts.yaml")
    parser.add_argument("--cohorts", type=Path, default=None)
    parser.add_argument("--corpus", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        counts = load_and_validate(args.cohorts, args.corpus)
    except CohortValidationError as exc:
        print(f"COHORTS_INVALID: {exc}", file=sys.stderr)
        return 1
    print(
        "COHORTS_OK "
        f"total={counts['total']} "
        f"calibration={counts['calibration']} "
        f"heldout={counts['heldout']} "
        f"negative_control={counts['negative_control']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
