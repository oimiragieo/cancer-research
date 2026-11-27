"""Reproducible Oncology Verification & Sensitivity Harness (pure Python stdlib + PyYAML).

Implements a self-contained local cryptographic audit chain for open-source research:
- Exact rational worked witnesses & bounds verified first (`fractions.Fraction`, W01-W06)
- Trusted manifest (`results/trusted_manifest.json`) hashing 8 core code + data files
- Deterministic hash-chained ledger (`prev_entry_sha256` -> `entry_sha256`, zero timing
  fields) terminating in a chained `terminal_summary` receipt capturing loop completion
  and `loop2_ratchet_auto_stopped`
- Independent `apply_only` replay (`< 1e-12`) verifying manifest, hash chain, exact
  canonical schedule order, canonical `candidate_params`/`tactic`/`notes`, stored
  `replay_max_abs_diff`, scores, negative-control failure lists, verdicts, failure
  signatures, and chained terminal `HUMAN_REVIEW_WAIT` / auto-stop receipt
- Explicit `HUMAN_REVIEW_WAIT` stop state (not a blinded external enclave or medical advice)
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

from algorithms.cure_fraction import (
    CureClassifierSpec,
    assess_cohort,
    load_cohorts,
)
from algorithms.evolutionary_control import (
    BENCHMARK_WORLDS,
    ControlPolicySpec,
    LotkaVolterraWorld,
    TumorImmuneParams,
    goldie_coldman_escape_prob,
    simulate_lotka_volterra,
    simulate_tumor_immune_timing,
)
from algorithms.oncology_escape_graph import TUMOR_PROFILES, search_minimal_stacks
from algorithms.oncology_witnesses import verify_all_witnesses

ROOT = Path(__file__).resolve().parents[1]
REPLAY_ATOL = 1e-12
MIN_RATCHET_GAIN_PCT = 5.0
GENESIS_HASH = "GENESIS"
AUTOSTOP_STALL_LIMIT = 2

PINNED_MANIFEST_FILES: tuple[str, ...] = (
    "corpus/sources.yaml",
    "data/clinical_cohorts.yaml",
    "algorithms/oncology_witnesses.py",
    "algorithms/cure_fraction.py",
    "algorithms/evolutionary_control.py",
    "algorithms/oncology_escape_graph.py",
    "algorithms/verified_loop.py",
    "scripts/run_verified_loop.py",
)

LOOP1_CANDIDATES: tuple[tuple[str, CureClassifierSpec, str], ...] = (
    (
        "explore_naive_trap",
        CureClassifierSpec(
            spec_id="naive_short_fu_optimist",
            min_followup_months=6.0,
            min_sample_size=5,
            min_plateau_pi=0.20,
            min_last_landmark_survival=0.25,
            max_late_annual_decay=0.15,
            rapid_escape_median_months=4.0,
        ),
        "Deliberate falsification control: ignores >=36mo FU and n>=30 bounds.",
    ),
    (
        "repair_fu_floor",
        CureClassifierSpec(
            spec_id="fu36_only_underpowered_n",
            min_followup_months=36.0,
            min_sample_size=10,
            min_plateau_pi=0.25,
            min_last_landmark_survival=0.30,
            max_late_annual_decay=0.085,
            rapid_escape_median_months=12.0,
        ),
        "Enforces >=36mo FU floor (W06) but still allows Phase 1 small-n cohorts (n<30).",
    ),
    (
        "exploit_epistemic_v1",
        CureClassifierSpec(
            spec_id="epistemic_default_v1",
            min_followup_months=36.0,
            min_sample_size=30,
            min_plateau_pi=0.25,
            min_last_landmark_survival=0.30,
            max_late_annual_decay=0.085,
            rapid_escape_median_months=12.0,
        ),
        (
            "Full epistemic gates: >=36mo FU (W06), n>=30, >=4 KM points for BIC fit, "
            "surrogate block."
        ),
    ),
    (
        "recombine_strict_plateau",
        CureClassifierSpec(
            spec_id="strict_high_plateau_v2",
            min_followup_months=48.0,
            min_sample_size=50,
            min_plateau_pi=0.40,
            min_last_landmark_survival=0.40,
            max_late_annual_decay=0.05,
            rapid_escape_median_months=12.0,
        ),
        "Ultra-conservative sensitivity probe: >=48mo FU, n>=50, >=40% survival floor.",
    ),
)

LOOP2_CANDIDATES: tuple[tuple[str, ControlPolicySpec, str], ...] = (
    (
        "baseline_mtd",
        ControlPolicySpec(policy_id="mtd_continuous_v0", mode="mtd_continuous", intensity=1.0),
        "Baseline single-target continuous MTD within toy Lotka-Volterra model.",
    ),
    (
        "explore_adaptive",
        ControlPolicySpec(
            policy_id="adaptive_50_90_v1",
            mode="adaptive_threshold",
            pause_fraction=0.50,
            resume_fraction=0.90,
            intensity=1.0,
        ),
        "Single-target adaptive pause/resume preserving competitive suppression.",
    ),
    (
        "exploit_adaptive_tight",
        ControlPolicySpec(
            policy_id="adaptive_60_85_v2",
            mode="adaptive_threshold",
            pause_fraction=0.60,
            resume_fraction=0.85,
            intensity=1.0,
        ),
        "Tighter adaptive threshold band keeping sensitive competitors abundant.",
    ),
    (
        "recombine_dual_continuous",
        ControlPolicySpec(
            policy_id="dual_orthogonal_continuous_v3",
            mode="dual_target",
            intensity=1.0,
        ),
        "Dual-target continuous clearance (pays 2x agent-burden penalty in utility).",
    ),
    (
        "recombine_dual_adaptive",
        ControlPolicySpec(
            policy_id="dual_adaptive_30_70_v4",
            mode="dual_adaptive",
            pause_fraction=0.30,
            resume_fraction=0.70,
            intensity=1.0,
        ),
        "Dual-target with adaptive pause balancing 2x agent-burden vs resistant suppression.",
    ),
    (
        "exploit_dual_intensity_95",
        ControlPolicySpec(
            policy_id="dual_orthogonal_int95_v5",
            mode="dual_target",
            intensity=0.95,
        ),
        "Diminishing-return probe #1 (<5% gain over incumbent).",
    ),
    (
        "exploit_dual_intensity_92",
        ControlPolicySpec(
            policy_id="dual_orthogonal_int92_v6",
            mode="dual_target",
            intensity=0.92,
        ),
        ("Diminishing-return probe #2 (<5% gain; triggers auto-stop after 2 consecutive stalls)."),
    ),
    (
        "post_autostop_probe",
        ControlPolicySpec(
            policy_id="dual_orthogonal_int88_v7",
            mode="dual_target",
            intensity=0.88,
        ),
        "Skipped automatically when monotone ratchet auto-stops after 2 stalls.",
    ),
)

LOOP1_CANDIDATE_IDS: tuple[str, ...] = tuple(spec.spec_id for _, spec, _ in LOOP1_CANDIDATES)
LOOP2_CANDIDATE_IDS: tuple[str, ...] = tuple(spec.policy_id for _, spec, _ in LOOP2_CANDIDATES)


class RegistryIntegrityError(RuntimeError):
    """Raised when a pinned code or clinical registry file drifts from the trusted manifest."""


class ReplayParityError(RuntimeError):
    """Raised when independent replay, hash chain, or verdict re-derivation fails."""


def canonical_json(obj: Any) -> str:
    """LF-normalized sorted JSON serialization for deterministic SHA-256 hashing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    """Compute LF-normalized SHA-256 so manifest hashes match across Linux and Windows checkouts."""
    normalized = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(normalized).hexdigest()


def compute_registry_fingerprint(root: Path | None = None) -> dict[str, str]:
    """Hash-pin all core clinical data, witness, math, verifier, and runner files."""
    base = root or ROOT
    return {rel: sha256_file(base / rel) for rel in PINNED_MANIFEST_FILES}


def compute_combined_manifest_hash(fingerprint: dict[str, str]) -> str:
    return sha256_text(canonical_json(fingerprint))


def build_trusted_manifest_payload(root: Path | None = None) -> dict[str, Any]:
    fp = compute_registry_fingerprint(root)
    return {
        "schema_version": 1,
        "combined_sha256": compute_combined_manifest_hash(fp),
        "files": fp,
    }


def write_trusted_manifest(
    manifest_path: Path,
    root: Path | None = None,
    *,
    rebuild: bool = False,
) -> dict[str, Any]:
    if manifest_path.exists() and not rebuild:
        raise FileExistsError(
            f"Refusing to overwrite existing trusted manifest {manifest_path}; "
            "pass rebuild=True explicitly."
        )
    payload = build_trusted_manifest_payload(root)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return payload


def verify_trusted_manifest(manifest_path: Path, root: Path | None = None) -> dict[str, Any]:
    if not manifest_path.exists():
        raise RegistryIntegrityError(f"Trusted manifest missing: {manifest_path}")
    saved = json.loads(manifest_path.read_text(encoding="utf-8"))
    live_fp = compute_registry_fingerprint(root)
    live_combined = compute_combined_manifest_hash(live_fp)
    if saved.get("files") != live_fp or saved.get("combined_sha256") != live_combined:
        raise RegistryIntegrityError(
            "Live code/registry hashes do not match committed trusted_manifest.json"
        )
    return {"files": live_fp, "combined_sha256": live_combined}


def _max_abs_diff_nested(a: Any, b: Any) -> float:
    """Compute max absolute numeric diff across nested containers; fail on mismatch."""
    if type(a) is not type(b):
        if (
            isinstance(a, (int, float))
            and isinstance(b, (int, float))
            and not isinstance(a, bool)
            and not isinstance(b, bool)
        ):
            fa, fb = float(a), float(b)
            if not (math.isfinite(fa) and math.isfinite(fb)):
                raise ReplayParityError("Non-finite value encountered during replay")
            return abs(fa - fb)
        raise ReplayParityError(
            f"Type mismatch during replay: {type(a).__name__} != {type(b).__name__}"
        )
    if isinstance(a, dict):
        if set(a.keys()) != set(b.keys()):
            raise ReplayParityError(f"Key mismatch during replay: {set(a.keys()) ^ set(b.keys())}")
        return max((_max_abs_diff_nested(a[k], b[k]) for k in a), default=0.0)
    if isinstance(a, list):
        if len(a) != len(b):
            raise ReplayParityError(f"List length mismatch during replay: {len(a)} != {len(b)}")
        return max((_max_abs_diff_nested(x, y) for x, y in zip(a, b, strict=True)), default=0.0)
    if isinstance(a, float):
        if not (math.isfinite(a) and math.isfinite(b)):
            raise ReplayParityError("Non-finite float encountered during replay")
        return abs(a - b)
    if a != b:
        raise ReplayParityError(f"Discrete value mismatch during replay: {a!r} != {b!r}")
    return 0.0


def compute_entry_hash(entry_without_hash: dict[str, Any]) -> str:
    """Deterministic SHA-256 seal over any canonical ledger record (excluding entry_sha256)."""
    clean = {k: v for k, v in entry_without_hash.items() if k != "entry_sha256"}
    return sha256_text(canonical_json(clean))


@dataclass(frozen=True)
class LedgerEntry:
    """Deterministic chained candidate audit record (zero timing fields)."""

    record_type: str
    loop_name: str
    round_index: int
    tactic: str
    candidate_id: str
    candidate_params: dict[str, Any]
    code_and_registry_sha256: str
    prev_entry_sha256: str
    predictions_sha256: str
    witnesses_passed: int
    witnesses_total: int
    calibration_score: float
    heldout_score: float
    negative_controls_passed: bool
    negative_control_failures: list[str]
    replay_max_abs_diff: float
    verdict: str
    failure_signature: str | None
    notes: str
    entry_sha256: str


@dataclass(frozen=True)
class TerminalSummaryEntry:
    """Chained terminal audit receipt proving full schedule completion and auto-stop state."""

    record_type: str
    code_and_registry_sha256: str
    prev_entry_sha256: str
    witnesses_passed: int
    witnesses_total: int
    loop1_entries_count: int
    loop2_entries_count: int
    loop2_ratchet_auto_stopped: bool
    loop2_skipped_candidates: list[str]
    loop1_champion_id: str | None
    loop2_champion_id: str | None
    status: str
    entry_sha256: str


_CANDIDATE_RECORD_KEYS: frozenset[str] = frozenset(f.name for f in fields(LedgerEntry))
_TERMINAL_RECORD_KEYS: frozenset[str] = frozenset(f.name for f in fields(TerminalSummaryEntry))


def _build_chained_entry(**kwargs: Any) -> LedgerEntry:
    body = {"record_type": "candidate", **kwargs}
    return LedgerEntry(**body, entry_sha256=compute_entry_hash(body))


def _build_terminal_summary(**kwargs: Any) -> TerminalSummaryEntry:
    body = {"record_type": "terminal_summary", **kwargs}
    return TerminalSummaryEntry(**body, entry_sha256=compute_entry_hash(body))


# =============================================================================
# LOOP 1: Clinical Survival-Maturity & Descriptive Curve-Fit Benchmark
# =============================================================================


def apply_cure_classifier(
    spec_dict: dict[str, Any],
    cohorts: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Pure apply_only forward pass for CureClassifierSpec (JSON-roundtripped)."""
    spec = CureClassifierSpec(**json.loads(canonical_json(spec_dict)))
    out: dict[str, dict[str, Any]] = {}
    for cohort in cohorts:
        res = assess_cohort(cohort, spec=spec)
        out[res.cohort_id] = {
            "predicted_regime": res.predicted_regime,
            "status": res.status,
            "km_landmark_count": res.km_landmark_count,
            "observed_latest_survival": res.observed_latest_survival,
            "descriptive_cure_fit_pi": res.descriptive_cure_fit_pi,
            "bic_null_minus_cure": res.bic_null_minus_cure,
            "epistemic_maturity_score": res.epistemic_maturity_score,
        }
    return out


def _score_cure_predictions(
    preds: dict[str, dict[str, Any]],
    cohorts: list[dict[str, Any]],
) -> tuple[float, float, bool, list[str]]:
    cal_hits = 0
    cal_total = 0
    held_hits = 0
    held_total = 0
    neg_failures: list[str] = []

    for c in cohorts:
        cid = str(c["cohort_id"])
        split = str(c["split"])
        expected = str(c["expected_regime"])
        pred = preds[cid]["predicted_regime"]
        fit_pi = preds[cid]["descriptive_cure_fit_pi"]

        if split == "calibration":
            cal_total += 1
            if pred == expected:
                cal_hits += 1
        elif split == "heldout":
            held_total += 1
            if pred == expected:
                held_hits += 1
        elif split == "negative_control":
            if pred == "durable_survival_signal" or pred != expected or fit_pi is not None:
                neg_failures.append(f"{cid}:pred={pred},pi={fit_pi},expected={expected}")

    cal_acc = cal_hits / max(1, cal_total)
    held_acc = held_hits / max(1, held_total)
    return round(cal_acc, 6), round(held_acc, 6), len(neg_failures) == 0, sorted(neg_failures)


def _derive_loop1_verdict(
    *,
    replay_diff: float,
    neg_ok: bool,
    neg_fails: list[str],
    cal_acc: float,
    held_acc: float,
    best_cal: float,
    best_held: float,
    best_composite: float,
    has_champion: bool,
) -> tuple[str, str | None, float, float, float]:
    """Deterministic Loop 1 verdict rule enforcing explicit heldout non-regression."""
    composite = 0.5 * cal_acc + 0.5 * held_acc
    if replay_diff >= REPLAY_ATOL:
        return (
            "REJECTED_REPLAY_DRIFT",
            f"replay_drift:{replay_diff:.3e}",
            best_cal,
            best_held,
            best_composite,
        )
    if not neg_ok:
        return (
            "REJECTED_NEGATIVE_CONTROL",
            "neg_ctrl:" + "|".join(neg_fails),
            best_cal,
            best_held,
            best_composite,
        )

    gain_pct = (
        100.0 if best_composite <= 0.0 else ((composite - best_composite) / best_composite) * 100.0
    )
    held_non_regressing = held_acc >= best_held - 1e-9
    cal_non_regressing = cal_acc >= best_cal - 1e-9
    if (not has_champion) or (
        held_non_regressing and cal_non_regressing and gain_pct >= MIN_RATCHET_GAIN_PCT
    ):
        return "PROMOTED_TO_HUMAN_REVIEW", None, cal_acc, held_acc, composite
    sig = (
        f"no_gain:cal={cal_acc:.4f},held={held_acc:.4f},"
        f"best_cal={best_cal:.4f},best_held={best_held:.4f}"
    )
    return "REJECTED_NO_RATCHET_GAIN", sig, best_cal, best_held, best_composite


def run_cure_classifier_loop(
    root: Path | None = None,
    prev_chain_hash: str = GENESIS_HASH,
) -> dict[str, Any]:
    """Run Loop 1 on in-repo developer-partitioned clinical cohorts."""
    base = root or ROOT
    fp_start = compute_registry_fingerprint(base)
    manifest_hash = compute_combined_manifest_hash(fp_start)
    witness_report = verify_all_witnesses()
    if not witness_report["all_passed"]:
        raise RuntimeError("Exact rational oncology witnesses failed; refusing to run Loop 1.")

    cohorts = load_cohorts(base / "data" / "clinical_cohorts.yaml")

    ledger: list[LedgerEntry] = []
    champion: LedgerEntry | None = None
    champion_preds: dict[str, dict[str, Any]] | None = None
    best_cal = -1.0
    best_held = -1.0
    best_comp = -1.0
    chain_head = prev_chain_hash

    for idx, (tactic, spec, note) in enumerate(LOOP1_CANDIDATES):
        spec_dict = asdict(spec)
        preds = apply_cure_classifier(spec_dict, cohorts)
        pred_hash = sha256_text(canonical_json(preds))

        replayed = apply_cure_classifier(json.loads(canonical_json(spec_dict)), cohorts)
        replay_diff = _max_abs_diff_nested(preds, replayed)

        cal_acc, held_acc, neg_ok, neg_fails = _score_cure_predictions(preds, cohorts)
        verdict, failure_sig, best_cal, best_held, best_comp = _derive_loop1_verdict(
            replay_diff=replay_diff,
            neg_ok=neg_ok,
            neg_fails=neg_fails,
            cal_acc=cal_acc,
            held_acc=held_acc,
            best_cal=best_cal,
            best_held=best_held,
            best_composite=best_comp,
            has_champion=champion is not None,
        )

        entry = _build_chained_entry(
            loop_name="loop1_cure_classifier",
            round_index=idx,
            tactic=tactic,
            candidate_id=spec.spec_id,
            candidate_params=spec_dict,
            code_and_registry_sha256=manifest_hash,
            prev_entry_sha256=chain_head,
            predictions_sha256=pred_hash,
            witnesses_passed=witness_report["n_passed"],
            witnesses_total=witness_report["n_witnesses"],
            calibration_score=cal_acc,
            heldout_score=held_acc,
            negative_controls_passed=neg_ok,
            negative_control_failures=neg_fails,
            replay_max_abs_diff=replay_diff,
            verdict=verdict,
            failure_signature=failure_sig,
            notes=note,
        )
        chain_head = entry.entry_sha256
        ledger.append(entry)
        if verdict == "PROMOTED_TO_HUMAN_REVIEW":
            champion = entry
            champion_preds = preds

    if compute_registry_fingerprint(base) != fp_start:
        raise RegistryIntegrityError("Pinned files modified during Loop 1 evaluation!")

    return {
        "loop_name": "loop1_cure_classifier",
        "registry_fingerprint": fp_start,
        "combined_manifest_sha256": manifest_hash,
        "status": "HUMAN_REVIEW_WAIT",
        "chain_tail_sha256": chain_head,
        "champion": None if champion is None else asdict(champion),
        "champion_predictions": champion_preds,
        "ledger": [asdict(e) for e in ledger],
    }


# =============================================================================
# LOOP 2: Within-Model Evolutionary Control Sensitivity & Ratchet Benchmark
# =============================================================================


def apply_control_policy(
    spec_dict: dict[str, Any],
    worlds: tuple[LotkaVolterraWorld, ...] = BENCHMARK_WORLDS,
) -> dict[str, dict[str, Any]]:
    """Pure apply_only forward pass for ControlPolicySpec across developer benchmark worlds."""
    spec = ControlPolicySpec(**json.loads(canonical_json(spec_dict)))
    return {w.world_id: simulate_lotka_volterra(w, spec) for w in worlds}


def _policy_utility(sim_row: dict[str, Any], months: float = 60.0) -> float:
    """Within-model sensitivity score including explicit dual-agent burden penalty."""
    ttp_norm = float(sim_row["time_to_progression_months"]) / months
    burden_term = 1.0 - min(1.0, float(sim_row["final_burden"]))
    res_term = 1.0 - min(1.0, float(sim_row["final_resistant"]))
    agent_burden_frac = min(1.0, float(sim_row["cumulative_agent_burden_months"]) / (2.0 * months))
    sparing_term = 1.0 - agent_burden_frac
    return 0.40 * ttp_norm + 0.20 * burden_term + 0.20 * res_term + 0.20 * sparing_term


def _score_control_predictions(
    preds: dict[str, dict[str, Any]],
    worlds: tuple[LotkaVolterraWorld, ...] = BENCHMARK_WORLDS,
) -> tuple[float, float, bool, list[str]]:
    cal_scores = [
        _policy_utility(preds[w.world_id], float(w.months))
        for w in worlds
        if w.split == "calibration"
    ]
    held_scores = [
        _policy_utility(preds[w.world_id], float(w.months)) for w in worlds if w.split == "heldout"
    ]

    neg_failures: list[str] = []
    for w in worlds:
        if w.split == "adversarial":
            row = preds[w.world_id]
            fb = float(row["final_burden"])
            fr = float(row["final_resistant"])
            if not (math.isfinite(fb) and math.isfinite(fr)):
                neg_failures.append(f"{w.world_id}:non_finite_state")
                continue
            if w.world_id == "adv_correlated_escape":
                if bool(row["eradicated"]) or fr <= 0.05:
                    neg_failures.append(f"{w.world_id}:failed_correlated_escape_check(r={fr:.4f})")
            elif w.world_id == "adv_zero_competition":
                if bool(row["eradicated"]) or fr <= 0.05:
                    neg_failures.append(f"{w.world_id}:failed_zero_comp_escape_check(r={fr:.4f})")

    cal_mean = sum(cal_scores) / max(1, len(cal_scores))
    held_mean = sum(held_scores) / max(1, len(held_scores))
    return round(cal_mean, 6), round(held_mean, 6), len(neg_failures) == 0, sorted(neg_failures)


def _derive_loop2_verdict(
    *,
    replay_diff: float,
    neg_ok: bool,
    neg_fails: list[str],
    cal_score: float,
    held_score: float,
    best_cal: float,
    best_held: float,
    has_champion: bool,
    consecutive_no_gain: int,
) -> tuple[str, str | None, float, float, int]:
    """Deterministic Loop 2 monotone ratchet rule."""
    if replay_diff >= REPLAY_ATOL:
        return (
            "REJECTED_REPLAY_DRIFT",
            f"replay_drift:{replay_diff:.3e}",
            best_cal,
            best_held,
            consecutive_no_gain + 1,
        )
    if not neg_ok:
        return (
            "REJECTED_NEGATIVE_CONTROL",
            "adv_fail:" + "|".join(neg_fails),
            best_cal,
            best_held,
            consecutive_no_gain + 1,
        )
    cal_gain_pct = 100.0 if best_cal <= 0.0 else ((cal_score - best_cal) / best_cal) * 100.0
    held_non_regressing = held_score >= best_held - 1e-9
    if (not has_champion) or (cal_gain_pct >= MIN_RATCHET_GAIN_PCT and held_non_regressing):
        return "PROMOTED_TO_HUMAN_REVIEW", None, cal_score, held_score, 0
    sig = f"cal_gain={cal_gain_pct:.2f}%,held={held_score:.4f}_vs_{best_held:.4f}"
    return "REJECTED_NO_RATCHET_GAIN", sig, best_cal, best_held, consecutive_no_gain + 1


def run_evolutionary_control_loop(
    root: Path | None = None,
    prev_chain_hash: str = GENESIS_HASH,
) -> dict[str, Any]:
    """Run Loop 2 within-model policy sensitivity benchmark with true ratchet auto-stop."""
    base = root or ROOT
    fp_start = compute_registry_fingerprint(base)
    manifest_hash = compute_combined_manifest_hash(fp_start)
    witness_report = verify_all_witnesses()
    if not witness_report["all_passed"]:
        raise RuntimeError("Exact rational oncology witnesses failed; refusing to run Loop 2.")

    ledger: list[LedgerEntry] = []
    skipped_candidates: list[str] = []
    champion: LedgerEntry | None = None
    champion_preds: dict[str, dict[str, Any]] | None = None
    best_cal = -1.0
    best_held = -1.0
    consecutive_no_gain = 0
    auto_stopped = False
    chain_head = prev_chain_hash

    for idx, (tactic, spec, note) in enumerate(LOOP2_CANDIDATES):
        if consecutive_no_gain >= AUTOSTOP_STALL_LIMIT:
            auto_stopped = True
            skipped_candidates.append(spec.policy_id)
            continue

        spec_dict = asdict(spec)
        preds = apply_control_policy(spec_dict)
        pred_hash = sha256_text(canonical_json(preds))

        replayed = apply_control_policy(json.loads(canonical_json(spec_dict)))
        replay_diff = _max_abs_diff_nested(preds, replayed)

        cal_score, held_score, neg_ok, neg_fails = _score_control_predictions(preds)
        verdict, failure_sig, best_cal, best_held, consecutive_no_gain = _derive_loop2_verdict(
            replay_diff=replay_diff,
            neg_ok=neg_ok,
            neg_fails=neg_fails,
            cal_score=cal_score,
            held_score=held_score,
            best_cal=best_cal,
            best_held=best_held,
            has_champion=champion is not None,
            consecutive_no_gain=consecutive_no_gain,
        )

        entry = _build_chained_entry(
            loop_name="loop2_evolutionary_control",
            round_index=idx,
            tactic=tactic,
            candidate_id=spec.policy_id,
            candidate_params=spec_dict,
            code_and_registry_sha256=manifest_hash,
            prev_entry_sha256=chain_head,
            predictions_sha256=pred_hash,
            witnesses_passed=witness_report["n_passed"],
            witnesses_total=witness_report["n_witnesses"],
            calibration_score=cal_score,
            heldout_score=held_score,
            negative_controls_passed=neg_ok,
            negative_control_failures=neg_fails,
            replay_max_abs_diff=replay_diff,
            verdict=verdict,
            failure_signature=failure_sig,
            notes=note,
        )
        chain_head = entry.entry_sha256
        ledger.append(entry)
        if verdict == "PROMOTED_TO_HUMAN_REVIEW":
            champion = entry
            champion_preds = preds

    if compute_registry_fingerprint(base) != fp_start:
        raise RegistryIntegrityError("Pinned files modified during Loop 2 evaluation!")

    return {
        "loop_name": "loop2_evolutionary_control",
        "registry_fingerprint": fp_start,
        "combined_manifest_sha256": manifest_hash,
        "status": "HUMAN_REVIEW_WAIT",
        "ratchet_auto_stopped": auto_stopped,
        "skipped_candidates": skipped_candidates,
        "chain_tail_sha256": chain_head,
        "champion": None if champion is None else asdict(champion),
        "champion_predictions": champion_preds,
        "ledger": [asdict(e) for e in ledger],
    }


def run_all_verified_loops(root: Path | None = None) -> dict[str, Any]:
    """Run witnesses, chained Loop 1 -> Loop 2 -> terminal receipt, and sensitivity analyses."""
    base = root or ROOT
    witnesses = verify_all_witnesses()
    loop1 = run_cure_classifier_loop(base, prev_chain_hash=GENESIS_HASH)
    loop2 = run_evolutionary_control_loop(base, prev_chain_hash=loop1["chain_tail_sha256"])

    fp = compute_registry_fingerprint(base)
    manifest_hash = compute_combined_manifest_hash(fp)
    terminal = _build_terminal_summary(
        code_and_registry_sha256=manifest_hash,
        prev_entry_sha256=loop2["chain_tail_sha256"],
        witnesses_passed=witnesses["n_passed"],
        witnesses_total=witnesses["n_witnesses"],
        loop1_entries_count=len(loop1["ledger"]),
        loop2_entries_count=len(loop2["ledger"]),
        loop2_ratchet_auto_stopped=bool(loop2["ratchet_auto_stopped"]),
        loop2_skipped_candidates=list(loop2["skipped_candidates"]),
        loop1_champion_id=(
            None if loop1["champion"] is None else str(loop1["champion"]["candidate_id"])
        ),
        loop2_champion_id=(
            None if loop2["champion"] is None else str(loop2["champion"]["candidate_id"])
        ),
        status="HUMAN_REVIEW_WAIT",
    )

    gc_matrix = [
        goldie_coldman_escape_prob(n0=n0, mu=1e-6, k_targets=k, cross_resistance_rho=rho)
        for n0 in (1e4, 1e6, 1e9, 1e11)
        for (k, rho) in ((1, 0.0), (2, 0.0), (2, 0.10))
    ]
    timing_default = {
        mode: simulate_tumor_immune_timing(TumorImmuneParams(), mode)
        for mode in ("neoadjuvant_priming", "adjuvant_only", "late_bulky_io", "surgery_only")
    }
    timing_high_tme = {
        mode: simulate_tumor_immune_timing(TumorImmuneParams(tme_drag=0.45), mode)
        for mode in ("neoadjuvant_priming", "adjuvant_only", "late_bulky_io", "surgery_only")
    }
    escape_top_stacks = {
        tid: [asdict(s) for s in search_minimal_stacks(tid, max_size=3, top_k=3)]
        for tid in sorted(TUMOR_PROFILES)
    }

    return {
        "disclaimer": (
            "MATHEMATICAL_HYPOTHESIS_ONLY -- Within-model sensitivity and literature synthesis, "
            "NOT medical advice."
        ),
        "status": "HUMAN_REVIEW_WAIT",
        "registry_fingerprint": fp,
        "combined_manifest_sha256": manifest_hash,
        "witnesses": witnesses,
        "loop1_cure_classifier": loop1,
        "loop2_evolutionary_control": loop2,
        "terminal_summary": asdict(terminal),
        "goldie_coldman_matrix": gc_matrix,
        "tumor_immune_timing": {
            "moderate_tme": timing_default,
            "high_tme_solid": timing_high_tme,
        },
        "escape_graph_top_stacks": escape_top_stacks,
    }


def verify_ledger_replay(
    ledger_path: Path,
    root: Path | None = None,
    manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Verify manifest, hash chain, complete schedules, < 1e-12 replay, verdicts & auto-stop."""
    base = root or ROOT
    mpath = manifest_path or (base / "results" / "trusted_manifest.json")
    manifest_info = verify_trusted_manifest(mpath, base)
    expected_manifest_hash = manifest_info["combined_sha256"]

    if not ledger_path.exists():
        raise FileNotFoundError(f"Discovery ledger not found: {ledger_path}")

    witnesses = verify_all_witnesses()
    if not witnesses["all_passed"]:
        raise ReplayParityError("Exact rational witnesses failed during replay check")

    cohorts = load_cohorts(base / "data" / "clinical_cohorts.yaml")
    records = [
        json.loads(line)
        for line in ledger_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(records) < 2:
        raise ReplayParityError("Discovery ledger must contain candidate rows + terminal_summary")

    candidate_rows = records[:-1]
    terminal_row = records[-1]
    if terminal_row.get("record_type") != "terminal_summary":
        raise ReplayParityError("Ledger missing chained terminal_summary receipt (truncated?)")
    if set(terminal_row.keys()) != _TERMINAL_RECORD_KEYS:
        raise ReplayParityError("terminal_summary record has unexpected or missing keys")

    l1_state = {
        "round": 0,
        "cal": -1.0,
        "held": -1.0,
        "comp": -1.0,
        "champ_id": None,
        "seen_ids": [],
    }
    l2_state = {
        "round": 0,
        "cal": -1.0,
        "held": -1.0,
        "champ_id": None,
        "stalls": 0,
        "seen_ids": [],
    }

    expected_prev = GENESIS_HASH
    max_diff_seen = 0.0
    promoted_count = 0
    in_loop2 = False

    for row_idx, entry in enumerate(candidate_rows):
        if not isinstance(entry, dict) or set(entry.keys()) != _CANDIDATE_RECORD_KEYS:
            raise ReplayParityError(f"Row {row_idx}: unexpected or missing candidate record keys")
        if entry.get("record_type") != "candidate":
            raise ReplayParityError(f"Row {row_idx}: expected record_type='candidate'")
        if entry.get("prev_entry_sha256") != expected_prev:
            raise ReplayParityError(
                f"Row {row_idx}: hash chain broken (prev_entry_sha256 mismatch)"
            )
        recomputed_entry_hash = compute_entry_hash(entry)
        if entry.get("entry_sha256") != recomputed_entry_hash:
            raise ReplayParityError(f"Row {row_idx}: entry_sha256 mismatch (record tampered)")
        if entry.get("code_and_registry_sha256") != expected_manifest_hash:
            raise ReplayParityError(f"Row {row_idx}: code_and_registry_sha256 != trusted_manifest")
        if (
            type(entry.get("witnesses_passed")) is not int
            or type(entry.get("witnesses_total")) is not int
            or entry.get("witnesses_passed") != witnesses["n_passed"]
            or entry.get("witnesses_total") != witnesses["n_witnesses"]
        ):
            raise ReplayParityError(f"Row {row_idx}: witness count mismatch")

        loop_name = entry["loop_name"]
        cid = entry["candidate_id"]
        params = entry["candidate_params"]
        if not isinstance(params, dict):
            raise ReplayParityError(f"Row {row_idx}: candidate_params must be a dict")

        if loop_name == "loop1_cure_classifier":
            if in_loop2:
                raise ReplayParityError(f"Row {row_idx}: Loop 1 entry found after Loop 2 started")
            r_idx = l1_state["round"]
            if (
                type(entry["round_index"]) is not int
                or entry["round_index"] != r_idx
                or r_idx >= len(LOOP1_CANDIDATES)
            ):
                raise ReplayParityError(f"Row {row_idx}: Loop 1 round_index out of schedule")
            expected_tactic, expected_spec, expected_note = LOOP1_CANDIDATES[r_idx]
            if cid != expected_spec.spec_id or cid != params.get("spec_id"):
                raise ReplayParityError(
                    f"Row {row_idx}: candidate_id {cid!r} does not match schedule/spec_id"
                )
            if canonical_json(params) != canonical_json(asdict(expected_spec)):
                raise ReplayParityError(
                    f"Row {row_idx}: candidate_params mismatch canonical Loop 1 spec for {cid!r}"
                )
            if entry.get("tactic") != expected_tactic:
                raise ReplayParityError(
                    f"Row {row_idx}: tactic {entry.get('tactic')!r} != {expected_tactic!r}"
                )
            if entry.get("notes") != expected_note:
                raise ReplayParityError(
                    f"Row {row_idx}: notes do not match canonical Loop 1 spec for {cid!r}"
                )
            preds = apply_cure_classifier(params, cohorts)
            replayed = apply_cure_classifier(json.loads(canonical_json(params)), cohorts)
            diff = _max_abs_diff_nested(preds, replayed)
            cal, held, neg_ok, neg_fails = _score_cure_predictions(preds, cohorts)
            verdict, fail_sig, l1_state["cal"], l1_state["held"], l1_state["comp"] = (
                _derive_loop1_verdict(
                    replay_diff=diff,
                    neg_ok=neg_ok,
                    neg_fails=neg_fails,
                    cal_acc=cal,
                    held_acc=held,
                    best_cal=l1_state["cal"],
                    best_held=l1_state["held"],
                    best_composite=l1_state["comp"],
                    has_champion=l1_state["champ_id"] is not None,
                )
            )
            if verdict == "PROMOTED_TO_HUMAN_REVIEW":
                l1_state["champ_id"] = cid
            l1_state["seen_ids"].append(cid)
            l1_state["round"] += 1
        elif loop_name == "loop2_evolutionary_control":
            in_loop2 = True
            if l2_state["stalls"] >= AUTOSTOP_STALL_LIMIT:
                raise ReplayParityError(
                    f"Row {row_idx}: Loop 2 continued after {AUTOSTOP_STALL_LIMIT} stalls"
                )
            r_idx = l2_state["round"]
            if (
                type(entry["round_index"]) is not int
                or entry["round_index"] != r_idx
                or r_idx >= len(LOOP2_CANDIDATES)
            ):
                raise ReplayParityError(f"Row {row_idx}: Loop 2 round_index out of schedule")
            expected_tactic, expected_spec, expected_note = LOOP2_CANDIDATES[r_idx]
            if cid != expected_spec.policy_id or cid != params.get("policy_id"):
                raise ReplayParityError(
                    f"Row {row_idx}: candidate_id {cid!r} does not match schedule/policy_id"
                )
            if canonical_json(params) != canonical_json(asdict(expected_spec)):
                raise ReplayParityError(
                    f"Row {row_idx}: candidate_params mismatch canonical Loop 2 spec for {cid!r}"
                )
            if entry.get("tactic") != expected_tactic:
                raise ReplayParityError(
                    f"Row {row_idx}: tactic {entry.get('tactic')!r} != {expected_tactic!r}"
                )
            if entry.get("notes") != expected_note:
                raise ReplayParityError(
                    f"Row {row_idx}: notes do not match canonical Loop 2 spec for {cid!r}"
                )
            preds = apply_control_policy(params)
            replayed = apply_control_policy(json.loads(canonical_json(params)))
            diff = _max_abs_diff_nested(preds, replayed)
            cal, held, neg_ok, neg_fails = _score_control_predictions(preds)
            verdict, fail_sig, l2_state["cal"], l2_state["held"], l2_state["stalls"] = (
                _derive_loop2_verdict(
                    replay_diff=diff,
                    neg_ok=neg_ok,
                    neg_fails=neg_fails,
                    cal_score=cal,
                    held_score=held,
                    best_cal=l2_state["cal"],
                    best_held=l2_state["held"],
                    has_champion=l2_state["champ_id"] is not None,
                    consecutive_no_gain=l2_state["stalls"],
                )
            )
            if verdict == "PROMOTED_TO_HUMAN_REVIEW":
                l2_state["champ_id"] = cid
            l2_state["seen_ids"].append(cid)
            l2_state["round"] += 1
        else:
            raise ReplayParityError(f"Unknown loop_name in ledger: {loop_name!r}")

        pred_hash = sha256_text(canonical_json(preds))
        if pred_hash != entry["predictions_sha256"]:
            raise ReplayParityError(f"predictions_sha256 mismatch for {loop_name}/{cid}")

        stored_diff = entry.get("replay_max_abs_diff")
        stored_cal = entry.get("calibration_score")
        stored_held = entry.get("heldout_score")
        for label, val in (
            ("replay_max_abs_diff", stored_diff),
            ("calibration_score", stored_cal),
            ("heldout_score", stored_held),
        ):
            if (
                isinstance(val, bool)
                or not isinstance(val, (int, float))
                or not math.isfinite(float(val))
            ):
                raise ReplayParityError(f"Invalid stored {label} for {loop_name}/{cid}")
        if diff >= REPLAY_ATOL or float(stored_diff) >= REPLAY_ATOL:
            raise ReplayParityError(f"Replay drift >= {REPLAY_ATOL} for {loop_name}/{cid}")
        if abs(float(stored_diff) - diff) >= REPLAY_ATOL:
            raise ReplayParityError(
                f"Stored replay_max_abs_diff ({stored_diff}) != recomputed ({diff}) for {cid}"
            )
        if abs(cal - float(stored_cal)) >= REPLAY_ATOL:
            raise ReplayParityError(f"Calibration score drift for {loop_name}/{cid}")
        if abs(held - float(stored_held)) >= REPLAY_ATOL:
            raise ReplayParityError(f"Heldout score drift for {loop_name}/{cid}")
        if entry["negative_controls_passed"] is not bool(neg_ok):
            raise ReplayParityError(f"Negative control boolean mismatch for {loop_name}/{cid}")
        if neg_fails != entry["negative_control_failures"]:
            raise ReplayParityError(f"Negative control failure list mismatch for {loop_name}/{cid}")
        if verdict != entry["verdict"]:
            raise ReplayParityError(
                f"Re-derived verdict {verdict!r} != ledger verdict {entry['verdict']!r} for {cid}"
            )
        if fail_sig != entry["failure_signature"]:
            raise ReplayParityError(f"Re-derived failure_signature mismatch for {loop_name}/{cid}")

        if verdict == "PROMOTED_TO_HUMAN_REVIEW":
            promoted_count += 1
        max_diff_seen = max(max_diff_seen, diff)
        expected_prev = recomputed_entry_hash

    # Verify complete Loop 1 schedule and Loop 2 terminal auto-stop condition.
    if tuple(l1_state["seen_ids"]) != LOOP1_CANDIDATE_IDS:
        raise ReplayParityError("Incomplete Loop 1 schedule in ledger")

    expected_skipped = list(LOOP2_CANDIDATE_IDS[l2_state["round"] :])
    expected_autostop = l2_state["stalls"] >= AUTOSTOP_STALL_LIMIT and len(expected_skipped) >= 1
    if not expected_autostop:
        raise ReplayParityError(
            "Incomplete Loop 2 schedule: ledger did not reach terminal auto-stop after 2 stalls"
        )

    # Verify chained terminal_summary receipt fields and hash.
    if terminal_row.get("prev_entry_sha256") != expected_prev:
        raise ReplayParityError("terminal_summary prev_entry_sha256 mismatch")
    recomputed_term_hash = compute_entry_hash(terminal_row)
    if terminal_row.get("entry_sha256") != recomputed_term_hash:
        raise ReplayParityError("terminal_summary entry_sha256 mismatch")
    if terminal_row.get("code_and_registry_sha256") != expected_manifest_hash:
        raise ReplayParityError("terminal_summary manifest hash mismatch")
    if (
        type(terminal_row.get("loop1_entries_count")) is not int
        or type(terminal_row.get("loop2_entries_count")) is not int
        or type(terminal_row.get("witnesses_passed")) is not int
        or type(terminal_row.get("witnesses_total")) is not int
        or terminal_row.get("loop1_entries_count") != len(l1_state["seen_ids"])
        or terminal_row.get("loop2_entries_count") != len(l2_state["seen_ids"])
        or terminal_row.get("loop2_ratchet_auto_stopped") is not True
        or terminal_row.get("loop2_skipped_candidates") != expected_skipped
        or terminal_row.get("loop1_champion_id") != l1_state["champ_id"]
        or terminal_row.get("loop2_champion_id") != l2_state["champ_id"]
        or terminal_row.get("witnesses_passed") != witnesses["n_passed"]
        or terminal_row.get("witnesses_total") != witnesses["n_witnesses"]
        or terminal_row.get("status") != "HUMAN_REVIEW_WAIT"
    ):
        raise ReplayParityError("terminal_summary fields do not match re-derived run state")

    return {
        "replay_ok": True,
        "entries_verified": len(candidate_rows),
        "terminal_summary_verified": True,
        "loop2_ratchet_auto_stopped": True,
        "promoted_verified": promoted_count,
        "max_abs_diff": max_diff_seen,
        "witnesses_passed": f"{witnesses['n_passed']}/{witnesses['n_witnesses']}",
        "chain_tail_sha256": recomputed_term_hash,
        "combined_manifest_sha256": expected_manifest_hash,
    }
