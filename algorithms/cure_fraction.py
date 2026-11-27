"""Descriptive Mixture-Cure Curve Fit & Epistemic Survival-Maturity Scorer.

Fits competing 2-parameter Non-Curative Weibull (pi=0) vs 3-parameter Mixture Cure
S(t) = pi + (1-pi)*exp(-(lam*t)^k) models ONLY when a cohort supplies strictly more
independent Kaplan-Meier landmarks than fitted parameters (>= 4 KM landmarks over
>= 24 months span with >= 36 months follow-up).

All parametric outputs are labeled descriptive summary-landmark fits, NOT formal
patient-level cure-fraction inference. Underdetermined (<4 KM points), raw-proportion,
surrogate (MRD/pCR/CR/ORR), underpowered (n < 30), short-FU (< 36 mo), or terminated
cohorts strictly return descriptive_cure_fit_pi = None.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
SURROGATE_ENDPOINTS = frozenset({"MRD", "pCR", "CR", "ORR"})
KM_STATISTIC_TYPES = frozenset({"km_estimate", "km_median"})


def _require_float(
    value: Any,
    name: str,
    *,
    min_val: float | None = None,
    max_val: float | None = None,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite real number, got {type(value).__name__}")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{name} must be finite, got {out}")
    if min_val is not None and out < min_val:
        raise ValueError(f"{name} must be >= {min_val}, got {out}")
    if max_val is not None and out > max_val:
        raise ValueError(f"{name} must be <= {max_val}, got {out}")
    return out


def _require_pos_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive int, got {value!r}")
    return value


@dataclass(frozen=True)
class CureClassifierSpec:
    """Validated serializable parameters for survival-signal regime classification."""

    spec_id: str = "epistemic_default_v1"
    min_followup_months: float = 36.0
    min_sample_size: int = 30
    min_km_landmarks_for_fit: int = 4
    min_landmark_span_months: float = 24.0
    min_plateau_pi: float = 0.25
    min_last_landmark_survival: float = 0.30
    max_late_annual_decay: float = 0.085
    rapid_escape_median_months: float = 12.0

    def __post_init__(self) -> None:
        if not isinstance(self.spec_id, str) or not self.spec_id.strip():
            raise ValueError("spec_id must be a non-empty string")
        _require_float(self.min_followup_months, "min_followup_months", min_val=0.1, max_val=600.0)
        _require_pos_int(self.min_sample_size, "min_sample_size")
        min_km = _require_pos_int(self.min_km_landmarks_for_fit, "min_km_landmarks_for_fit")
        if min_km < 4:
            raise ValueError("min_km_landmarks_for_fit must be >= 4 (> 3 fitted cure params)")
        _require_float(
            self.min_landmark_span_months,
            "min_landmark_span_months",
            min_val=1.0,
            max_val=600.0,
        )
        _require_float(self.min_plateau_pi, "min_plateau_pi", min_val=0.0, max_val=1.0)
        _require_float(
            self.min_last_landmark_survival,
            "min_last_landmark_survival",
            min_val=0.0,
            max_val=1.0,
        )
        _require_float(
            self.max_late_annual_decay,
            "max_late_annual_decay",
            min_val=0.0,
            max_val=1.0,
        )
        _require_float(
            self.rapid_escape_median_months,
            "rapid_escape_median_months",
            min_val=0.0,
            max_val=120.0,
        )


@dataclass(frozen=True)
class CohortCureAssessment:
    cohort_id: str
    source_id: str
    nct_id: str
    indication: str
    split: str
    expected_regime: str
    predicted_regime: str
    status: str
    km_landmark_count: int
    observed_latest_survival: float | None
    descriptive_cure_fit_pi: float | None
    null_weibull_rmse: float | None
    cure_model_rmse: float | None
    bic_null_minus_cure: float | None
    late_annual_decay_rate: float | None
    epistemic_maturity_score: float
    fitted_params: dict[str, float] | None


def _weibull_surv(t: float, lam: float, k: float) -> float:
    x = max(0.0, lam * t)
    if x == 0.0:
        return 1.0
    z = x**k
    return 0.0 if z > 700.0 else math.exp(-z)


def _mixture_cure_surv(t: float, pi: float, lam: float, k: float) -> float:
    return pi + (1.0 - pi) * _weibull_surv(t, lam, k)


def _sse_points(
    landmarks: list[tuple[float, float]],
    pi: float,
    lam: float,
    k: float,
) -> float:
    err = 0.0
    for month, obs in landmarks:
        pred = _mixture_cure_surv(month, pi, lam, k)
        diff = pred - obs
        err += diff * diff
    return err


def _bic_from_sse(sse: float, n_points: int, n_params: int) -> float:
    """Gaussian summary-landmark BIC = n*ln(SSE/n + eps) + p*ln(n)."""
    mse = max(1e-12, sse / float(n_points))
    return float(n_points) * math.log(mse) + float(n_params) * math.log(float(n_points))


def _fit_null_weibull(landmarks: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Deterministic grid + coordinate polish fit for nested 2-param S(t) = exp(-(lam*t)^k).

    Uses the exact same (lam, k) domain (k in [0.85, 3.5]) as _fit_mixture_cure so the
    null model (pi = 0) is strictly nested inside the 3-parameter mixture cure model
    (guaranteeing SSE_cure <= SSE_null for valid BIC comparison).
    """
    best_sse = float("inf")
    best_lam = 0.02
    best_k = 1.0

    lam_grid = [0.004 * (1.30**i) for i in range(24)]
    k_grid = [0.85, 1.0, 1.25, 1.6, 2.0, 2.5]
    for lam in lam_grid:
        for k in k_grid:
            sse = _sse_points(landmarks, 0.0, lam, k)
            if sse < best_sse:
                best_sse, best_lam, best_k = sse, lam, k

    step_lam = max(0.002, best_lam * 0.25)
    step_k = 0.15
    for _ in range(30):
        improved = False
        for d_lam in (-step_lam, 0.0, step_lam):
            cand_lam = max(1e-5, best_lam + d_lam)
            for d_k in (-step_k, 0.0, step_k):
                cand_k = min(3.5, max(0.85, best_k + d_k))
                sse = _sse_points(landmarks, 0.0, cand_lam, cand_k)
                if sse + 1e-18 < best_sse:
                    best_sse, best_lam, best_k = sse, cand_lam, cand_k
                    improved = True
        if not improved:
            step_lam *= 0.5
            step_k *= 0.5
    return best_lam, best_k, best_sse


def _polish_mixture_from(
    landmarks: list[tuple[float, float]],
    init_pi: float,
    init_lam: float,
    init_k: float,
    max_pi: float,
) -> tuple[float, float, float, float]:
    best_pi = min(max_pi, max(0.0, init_pi))
    best_lam = max(1e-5, init_lam)
    best_k = min(3.5, max(0.85, init_k))
    best_sse = _sse_points(landmarks, best_pi, best_lam, best_k)

    step_pi = max(0.01, max_pi * 0.1)
    step_lam = max(0.002, best_lam * 0.25)
    step_k = 0.15
    for _ in range(30):
        improved = False
        for d_pi in (-step_pi, 0.0, step_pi):
            cand_pi = min(max_pi, max(0.0, best_pi + d_pi))
            for d_lam in (-step_lam, 0.0, step_lam):
                cand_lam = max(1e-5, best_lam + d_lam)
                for d_k in (-step_k, 0.0, step_k):
                    cand_k = min(3.5, max(0.85, best_k + d_k))
                    sse = _sse_points(landmarks, cand_pi, cand_lam, cand_k)
                    if sse + 1e-18 < best_sse:
                        best_sse, best_pi, best_lam, best_k = sse, cand_pi, cand_lam, cand_k
                        improved = True
        if not improved:
            step_pi *= 0.5
            step_lam *= 0.5
            step_k *= 0.5
    return best_pi, best_lam, best_k, best_sse


def _fit_mixture_cure(
    landmarks: list[tuple[float, float]],
    null_seed: tuple[float, float, float] | None = None,
) -> tuple[float, float, float, float]:
    """Deterministic grid + coordinate polish fit for 3-param mixture cure curve.

    When null_seed=(lam_null, k_null, null_sse) is provided, the incumbent is seeded
    directly with the polished null point (pi=0, lam_null, k_null) AND polished from both
    the null seed and the coarse grid winner, guaranteeing SSE_cure <= SSE_null numerically.
    """
    last_surv = landmarks[-1][1]
    max_pi = min(0.95, last_surv)

    best_sse = float("inf")
    best_pi = 0.0
    best_lam = 0.03
    best_k = 1.0

    pi_steps = [round(max_pi * i / 16.0, 6) for i in range(17)]
    lam_grid = [0.004 * (1.30**i) for i in range(24)]
    k_grid = [0.85, 1.0, 1.25, 1.6, 2.0, 2.5]

    for pi in pi_steps:
        for lam in lam_grid:
            for k in k_grid:
                sse = _sse_points(landmarks, pi, lam, k)
                if sse < best_sse:
                    best_sse, best_pi, best_lam, best_k = sse, pi, lam, k

    cand_grid = _polish_mixture_from(landmarks, best_pi, best_lam, best_k, max_pi)
    candidates = [cand_grid]

    if null_seed is not None:
        null_lam, null_k, null_sse = null_seed
        # Exact null point (pi=0) is always in the feasible candidate set.
        candidates.append((0.0, null_lam, null_k, null_sse))
        candidates.append(_polish_mixture_from(landmarks, 0.0, null_lam, null_k, max_pi))

    return min(candidates, key=lambda c: c[3])


def compute_epistemic_maturity_score(cohort: dict[str, Any]) -> float:
    """Transparent 0-100 clinical evidence maturity score (not efficacy)."""
    fu = _require_float(cohort["median_followup_months"], "median_followup_months", min_val=0.0)
    n_pts = _require_pos_int(cohort["n_patients"], "n_patients")

    score = min(30.0, 30.0 * (fu / 60.0))

    design = str(cohort["design"])
    if design == "phase3_rct":
        score += 25.0
    elif design in {"phase2_rct", "phase2_multicenter"}:
        score += 18.0
    elif design == "phase2_single_arm":
        score += 12.0
    elif design in {"phase1_randomized", "phase1b_single_arm"}:
        score += 6.0

    endpoint = str(cohort["endpoint"])
    if endpoint in {"OS", "TFR"}:
        score += 20.0
    elif endpoint in {"DFS", "EFS", "PFS"}:
        score += 14.0
    else:
        score += 4.0

    if bool(cohort["peer_reviewed"]):
        score += 15.0
    if bool(cohort["ctgov_results_posted"]):
        score += 10.0

    if n_pts < 30:
        score *= 0.65
    if bool(cohort["terminated_for_harm_or_futility"]):
        score *= 0.50

    out = round(min(100.0, max(0.0, score)), 2)
    if not math.isfinite(out):
        raise ValueError("epistemic_maturity_score became non-finite")
    return out


def _compute_late_annual_decay(landmarks: list[tuple[float, float]]) -> float | None:
    if len(landmarks) < 2:
        return None
    (t1, s1), (t2, s2) = landmarks[-2], landmarks[-1]
    dt_years = (t2 - t1) / 12.0
    if dt_years <= 1e-9:
        return None
    decay = max(0.0, (s1 - s2) / dt_years)
    if not math.isfinite(decay):
        raise ValueError("late_annual_decay became non-finite")
    return decay


def assess_cohort(
    cohort: dict[str, Any],
    spec: CureClassifierSpec | None = None,
) -> CohortCureAssessment:
    """Evaluate a cohort's survival maturity and (if >=4 KM points) descriptive curve fit."""
    cfg = spec or CureClassifierSpec()
    cid = str(cohort["cohort_id"])
    sid = str(cohort["source_id"])
    nct = str(cohort["nct_id"])
    indication = str(cohort["indication"])
    split = str(cohort["split"])
    expected = str(cohort["expected_regime"])
    endpoint = str(cohort["endpoint"])
    fu = _require_float(cohort["median_followup_months"], "median_followup_months", min_val=0.0)
    n_pts = _require_pos_int(cohort["n_patients"], "n_patients")
    terminated = bool(cohort["terminated_for_harm_or_futility"])
    maturity = compute_epistemic_maturity_score(cohort)

    all_landmarks: list[tuple[float, float]] = []
    km_landmarks: list[tuple[float, float]] = []
    for lm in cohort.get("landmarks", []):
        m = _require_float(lm["month"], f"{cid}.month", min_val=1e-9)
        s = _require_float(lm["survival"], f"{cid}.survival", min_val=0.0, max_val=1.0)
        all_landmarks.append((m, s))
        stype = str(lm.get("statistic_type", "km_estimate"))
        if stype in KM_STATISTIC_TYPES:
            km_landmarks.append((m, s))

    all_landmarks.sort(key=lambda x: x[0])
    km_landmarks.sort(key=lambda x: x[0])

    observed_latest = None if not all_landmarks else round(all_landmarks[-1][1], 4)
    late_decay_all = _compute_late_annual_decay(all_landmarks)
    km_count = len(km_landmarks)

    def _make_unfitted(predicted: str, status: str) -> CohortCureAssessment:
        return CohortCureAssessment(
            cohort_id=cid,
            source_id=sid,
            nct_id=nct,
            indication=indication,
            split=split,
            expected_regime=expected,
            predicted_regime=predicted,
            status=status,
            km_landmark_count=km_count,
            observed_latest_survival=observed_latest,
            descriptive_cure_fit_pi=None,
            null_weibull_rmse=None,
            cure_model_rmse=None,
            bic_null_minus_cure=None,
            late_annual_decay_rate=None if late_decay_all is None else round(late_decay_all, 6),
            epistemic_maturity_score=maturity,
            fitted_params=None,
        )

    if terminated:
        return _make_unfitted("non_curative_escape", "TERMINATED_NON_CURATIVE")

    if endpoint in SURROGATE_ENDPOINTS:
        return _make_unfitted("immature_signal", "SURROGATE_NOT_CURE")

    if all_landmarks and any(
        month <= cfg.rapid_escape_median_months and surv <= 0.505 for month, surv in all_landmarks
    ):
        return _make_unfitted("non_curative_escape", "RAPID_CLINICAL_ESCAPE")

    if fu < cfg.min_followup_months:
        return _make_unfitted("immature_signal", "UNIDENTIFIABLE_IMMATURE_FU")

    if n_pts < cfg.min_sample_size:
        return _make_unfitted("immature_signal", "UNDERPOWERED_EXPLORATORY")

    # Check whether cohort has strictly more independent KM landmarks than 3 fitted parameters
    # plus adequate temporal span (>= min_landmark_span_months) and late tail (>= min_fu).
    km_span = 0.0 if km_count < 2 else (km_landmarks[-1][0] - km_landmarks[0][0])
    km_max_month = 0.0 if km_count == 0 else km_landmarks[-1][0]
    identifiable_km_grid = (
        km_count >= cfg.min_km_landmarks_for_fit
        and km_span >= cfg.min_landmark_span_months
        and km_max_month >= cfg.min_followup_months
    )

    if not identifiable_km_grid:
        # Honest underdetermined guard: NEVER fabricate a cure-fraction pi from 1-3 points
        # or from raw proportions. Classify observed survival maturity signal only.
        last_surv = all_landmarks[-1][1]
        is_durable_signal = last_surv >= cfg.min_last_landmark_survival and (
            late_decay_all is None or late_decay_all <= cfg.max_late_annual_decay
        )
        predicted = "durable_survival_signal" if is_durable_signal else "non_curative_escape"
        return _make_unfitted(predicted, "UNDERDETERMINED_LANDMARK_COUNT")

    # Strictly overdetermined KM grid (>= 4 KM landmarks): fit nested 2-param null vs
    # 3-param mixture seeded with null incumbent so SSE_cure <= SSE_null holds numerically.
    null_lam, null_k, null_sse = _fit_null_weibull(km_landmarks)
    est_pi, lam_c, k_c, cure_sse = _fit_mixture_cure(
        km_landmarks, null_seed=(null_lam, null_k, null_sse)
    )
    if cure_sse > null_sse + 1e-12:
        raise RuntimeError(
            f"Nested optimization invariant violated for {cid}: "
            f"cure_sse={cure_sse:.12g} > null_sse={null_sse:.12g}"
        )
    n_lm = len(km_landmarks)
    null_rmse = math.sqrt(null_sse / float(n_lm))
    cure_rmse = math.sqrt(cure_sse / float(n_lm))
    bic_null = _bic_from_sse(null_sse, n_lm, n_params=2)
    bic_cure = _bic_from_sse(cure_sse, n_lm, n_params=3)
    bic_delta = bic_null - bic_cure
    km_decay = _compute_late_annual_decay(km_landmarks)
    last_km_surv = km_landmarks[-1][1]

    for val in (est_pi, lam_c, k_c, null_rmse, cure_rmse, bic_delta):
        if not math.isfinite(val):
            raise ValueError(f"Non-finite fit metric produced for cohort {cid}")

    bic_prefers_cure = bic_delta > 0.0
    status = (
        "DESCRIPTIVE_PLATEAU_FIT_PREFERRED"
        if bic_prefers_cure
        else "DESCRIPTIVE_NULL_FIT_PREFERRED"
    )
    is_durable_signal = (
        bic_prefers_cure
        and est_pi >= cfg.min_plateau_pi
        and last_km_surv >= cfg.min_last_landmark_survival
        and (km_decay is None or km_decay <= cfg.max_late_annual_decay)
    )
    predicted = "durable_survival_signal" if is_durable_signal else "non_curative_escape"

    return CohortCureAssessment(
        cohort_id=cid,
        source_id=sid,
        nct_id=nct,
        indication=indication,
        split=split,
        expected_regime=expected,
        predicted_regime=predicted,
        status=status,
        km_landmark_count=km_count,
        observed_latest_survival=observed_latest,
        descriptive_cure_fit_pi=round(est_pi, 4),
        null_weibull_rmse=round(null_rmse, 6),
        cure_model_rmse=round(cure_rmse, 6),
        bic_null_minus_cure=round(bic_delta, 4),
        late_annual_decay_rate=None if km_decay is None else round(km_decay, 6),
        epistemic_maturity_score=maturity,
        fitted_params={"pi": round(est_pi, 6), "lambda": round(lam_c, 6), "k": round(k_c, 6)},
    )


def load_cohorts(path: Path | None = None) -> list[dict[str, Any]]:
    cohorts_path = path or (ROOT / "data" / "clinical_cohorts.yaml")
    data = yaml.safe_load(cohorts_path.read_text(encoding="utf-8"))
    return list(data["cohorts"])


def evaluate_all_cohorts(
    spec: CureClassifierSpec | None = None,
    cohorts_path: Path | None = None,
) -> list[CohortCureAssessment]:
    return [assess_cohort(c, spec=spec) for c in load_cohorts(cohorts_path)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run descriptive mixture-cure curve fit & epistemic maturity analysis"
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)
    assessments = evaluate_all_cohorts()
    if args.json:
        print(json.dumps([asdict(a) for a in assessments], indent=2))
    else:
        print("=== Descriptive Curve Fit & Epistemic Survival-Maturity Analysis ===")
        for a in assessments:
            pi_str = (
                "null" if a.descriptive_cure_fit_pi is None else f"{a.descriptive_cure_fit_pi:.3f}"
            )
            match = "OK" if a.predicted_regime == a.expected_regime else "MISMATCH"
            print(
                f"  [{a.split:16s}] {a.cohort_id:36s} | km={a.km_landmark_count} | "
                f"pi_fit={pi_str:>6s} | mat={a.epistemic_maturity_score:5.1f} | "
                f"{a.predicted_regime:23s} ({a.status}) [{match}]"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
