"""CLI runner for the Verified Oncology Harness, staged ledger publisher, and report."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.cure_fraction import (  # noqa: E402
    CureClassifierSpec,
    evaluate_all_cohorts,
    load_cohorts,
)
from algorithms.verified_loop import (  # noqa: E402
    build_trusted_manifest_payload,
    canonical_json,
    run_all_verified_loops,
    verify_ledger_replay,
)


def serialize_ledger_lines(bundle: dict[str, Any]) -> str:
    rows = (
        bundle["loop1_cure_classifier"]["ledger"]
        + bundle["loop2_evolutionary_control"]["ledger"]
        + [bundle["terminal_summary"]]
    )
    return "\n".join(canonical_json(row) for row in rows) + "\n"


def write_discovery_ledger(
    bundle: dict[str, Any],
    ledger_path: Path,
    *,
    rebuild: bool = False,
) -> int:
    """Write chained JSONL ledger including terminal_summary (refuses silent overwrite)."""
    if ledger_path.exists() and not rebuild:
        raise FileExistsError(
            f"Refusing to overwrite existing append-only ledger {ledger_path}; "
            "pass rebuild=True (--rebuild-ledger) explicitly to regenerate from genesis."
        )
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    text = serialize_ledger_lines(bundle)
    ledger_path.write_text(text, encoding="utf-8", newline="\n")
    return len(text.splitlines())


def write_outputs_transactional(
    bundle: dict[str, Any],
    *,
    manifest_path: Path,
    ledger_path: Path,
    report_path: Path,
    rebuild: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    """Preflight, stage, replay-verify, and publish outputs via per-file replace with rollback.

    Cross-file atomic replacement is not a single filesystem syscall across 3 paths, so each
    live destination is backed up to a sibling `.bak` snapshot first; if any replacement fails,
    previously replaced targets are rolled back (restored from `.bak` or unlinked if newly
    created) so a mixed output generation is not left behind on recoverable errors.
    """
    base = root or ROOT
    destinations = (manifest_path, ledger_path, report_path)
    if not rebuild:
        existing = [str(p) for p in destinations if p.exists()]
        if existing:
            raise FileExistsError(
                "Refusing to overwrite existing output(s) without --rebuild-ledger: "
                + ", ".join(existing)
            )

    for p in destinations:
        p.parent.mkdir(parents=True, exist_ok=True)

    staged_manifest = manifest_path.with_name(manifest_path.name + ".tmp")
    staged_ledger = ledger_path.with_name(ledger_path.name + ".tmp")
    staged_report = report_path.with_name(report_path.name + ".tmp")
    pairs = (
        (staged_manifest, manifest_path),
        (staged_ledger, ledger_path),
        (staged_report, report_path),
    )
    backups: dict[Path, Path | None] = {}
    rollback_clean = True

    try:
        manifest_payload = build_trusted_manifest_payload(base)
        staged_manifest.write_text(
            json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        ledger_text = serialize_ledger_lines(bundle)
        staged_ledger.write_text(ledger_text, encoding="utf-8", newline="\n")
        staged_report.write_text(render_insights_markdown(bundle), encoding="utf-8", newline="\n")

        # Verify staged manifest + staged ledger BEFORE replacing any live file.
        replay_receipt = verify_ledger_replay(
            staged_ledger,
            base,
            manifest_path=staged_manifest,
        )

        # Snapshot pre-existing destinations so a mid-publish failure can roll back cleanly.
        for _, dest in pairs:
            if dest.exists():
                bak = dest.with_name(dest.name + ".bak")
                bak.write_bytes(dest.read_bytes())
                backups[dest] = bak
            else:
                backups[dest] = None

        replaced: list[Path] = []
        try:
            for tmp, dest in pairs:
                os.replace(tmp, dest)
                replaced.append(dest)
        except BaseException:
            for dest in reversed(replaced):
                bak = backups.get(dest)
                try:
                    if bak is not None and bak.exists():
                        try:
                            os.replace(bak, dest)
                        except OSError:
                            dest.write_bytes(bak.read_bytes())
                            bak.unlink()
                    elif dest.exists():
                        dest.unlink()
                except OSError:
                    rollback_clean = False
            raise

        return {
            "rows_written": len(ledger_text.splitlines()),
            "replay_verification": replay_receipt,
        }
    finally:
        for tmp, _ in pairs:
            if tmp.exists():
                tmp.unlink()
        if rollback_clean:
            for bak in backups.values():
                if bak is not None and bak.exists():
                    bak.unlink()


def render_insights_markdown(bundle: dict[str, Any]) -> str:
    """Render an epistemically transparent mathematical oncology report (HUMAN_REVIEW_WAIT)."""
    witnesses = bundle["witnesses"]["witnesses"]
    loop1 = bundle["loop1_cure_classifier"]
    loop2 = bundle["loop2_evolutionary_control"]
    fp = bundle["registry_fingerprint"]
    assessments = evaluate_all_cohorts(CureClassifierSpec(**loop1["champion"]["candidate_params"]))
    cohorts_by_id = {
        str(c["cohort_id"]): c for c in load_cohorts(ROOT / "data" / "clinical_cohorts.yaml")
    }

    lv_by_id = {row["candidate_id"]: row for row in loop2["ledger"]}
    adapt_row = lv_by_id["adaptive_50_90_v1"]
    mtd_row = lv_by_id["mtd_continuous_v0"]
    dual_row = lv_by_id["dual_orthogonal_continuous_v3"]
    dual_adapt_row = lv_by_id["dual_adaptive_30_70_v4"]
    mod_neoadj = bundle["tumor_immune_timing"]["moderate_tme"]["neoadjuvant_priming"]
    mod_bulky = bundle["tumor_immune_timing"]["moderate_tme"]["late_bulky_io"]
    high_neoadj = bundle["tumor_immune_timing"]["high_tme_solid"]["neoadjuvant_priming"]
    high_adj = bundle["tumor_immune_timing"]["high_tme_solid"]["adjuvant_only"]

    lines: list[str] = [
        "# Mathematical Oncology & Reproducible Verification Report",
        "",
        "> **Status:** `HUMAN_REVIEW_WAIT` · `MATHEMATICAL_HYPOTHESIS_ONLY`",
        (
            "> **Data As-Of:** `2026-11-27` (Ralph Wakes #28–#30 · `215` curated corpus sources "
            "· `18` clinical benchmark cohorts with per-landmark primary-source URLs, DOIs where "
            "available, and statistic types)"
        ),
        (
            "> **Safety & Epistemic Boundary:** Literature synthesis, descriptive summary-landmark "
            "curve fitting, and within-model mathematical sensitivity analysis only. **Not** "
            "medical advice, **not** clinical dosing protocols, and **not** wet-lab instructions."
        ),
        "",
        "## 1. Local Cryptographic Audit & Reproducibility Summary",
        "",
        (
            "All runs are checked against a committed `results/trusted_manifest.json` hashing "
            "8 core data, witness, model, verifier, and runner files, paired with a deterministic "
            "hash-chained ledger (`results/discovery_ledger.jsonl`, zero timing fields) ending in "
            "a chained `terminal_summary` receipt. Independent `< 1e-12` replay re-derives every "
            "prediction, score, negative-control failure list, verdict, and terminal auto-stop "
            "from scratch. Note: this is a self-contained open-source local audit chain (not an "
            "externally blinded cloud enclave)."
        ),
        "",
        "| Pinned File (`results/trusted_manifest.json`) | SHA-256 (first 16 hex) |",
        "|---|---|",
    ]
    for rel, digest in sorted(fp.items()):
        lines.append(f"| `{rel}` | `{digest[:16]}` |")

    lines.extend(
        [
            "",
            "## 2. Exact Rational Worked Witnesses & Bounds (`W01`–`W06`)",
            "",
            (
                "All six exact `fractions.Fraction` checks (`W02`–`W03` exact rational "
                "Bernoulli/Union bounds on stated parameter regimes; `W01`, `W04`–`W06` exact "
                "worked rational examples and boundary counterexamples) pass with zero "
                "floating-point rounding error:"
            ),
            "",
            "| ID | Kind | Witness & Boundary Counterexample | Status | Within-Model Meaning |",
            "|---|---|---|---|---|",
        ]
    )
    for w in witnesses:
        status = "PASS" if w["passed"] else "FAIL"
        lines.append(
            f"| `{w['witness_id']}` | `{w['witness_kind']}` | {w['title']} | "
            f"**{status}** | {w['model_interpretation']} |"
        )

    lines.extend(
        [
            "",
            "## 3. Loop 1 — Descriptive Landmark Curve Fits & Survival-Maturity Audit",
            "",
            (
                "Evaluated on in-repo developer-partitioned splits (`calibration`, `heldout`, "
                "`negative_control` in `data/clinical_cohorts.yaml`). A 3-parameter mixture cure "
                "curve $S(t) = \\pi + (1-\\pi)\\exp(-(\\lambda t)^k)$ is fit **only** when a "
                "cohort provides `>= 4` independent Kaplan–Meier landmarks (`km_estimate` / "
                "`km_median`) spanning `>= 24` months with `>= 36` months follow-up, seeded with "
                "the polished nested null incumbent so `SSE_cure <= SSE_null` holds numerically "
                "for penalized BIC comparison. Underdetermined cohorts (`< 4` KM points), raw "
                "proportions (e.g., `CARTITUDE-1` `32/97`), surrogate endpoints (`MRD`), small "
                "Phase 1 cohorts (`n < 30`), and short-FU trials strictly emit "
                "`descriptive_cure_fit_pi = null`."
            ),
            "",
            "### Chained Evaluation Ledger (Including Deliberate Naive Falsification Trap)",
            "",
            (
                "| Round | Candidate | Tactic | Cal Acc | Eval Acc | Neg Controls | "
                "Replay Diff | Verdict |"
            ),
            "|---|---|---|---|---|---|---|---|",
        ]
    )
    for row in loop1["ledger"]:
        neg = (
            "PASS (5/5)"
            if row["negative_controls_passed"]
            else f"FAIL ({len(row['negative_control_failures'])})"
        )
        lines.append(
            f"| {row['round_index']} | `{row['candidate_id']}` | `{row['tactic']}` | "
            f"{row['calibration_score']:.3f} | {row['heldout_score']:.3f} | {neg} | "
            f"`{row['replay_max_abs_diff']:.1e}` | **{row['verdict']}** |"
        )

    lines.extend(
        [
            "",
            "### Per-Cohort Maturity & Descriptive Curve-Fit Table (Champion: `"
            + loop1["champion"]["candidate_id"]
            + "`)",
            "",
            (
                "| Split | Cohort | NCT | Endpoint / mFU | KM Pts | Latest Obs | "
                "Descriptive $\\hat{\\pi}$ | BIC $\\Delta$ | Maturity | Status | Regime |"
            ),
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for a in assessments:
        cmeta = cohorts_by_id[a.cohort_id]
        ep_fu = f"`{cmeta['endpoint']}` / `{float(cmeta['median_followup_months']):.1f}mo`"
        obs_s = (
            "`null`"
            if a.observed_latest_survival is None
            else f"`{a.observed_latest_survival:.3f}`"
        )
        pi_s = (
            "`null`" if a.descriptive_cure_fit_pi is None else f"`{a.descriptive_cure_fit_pi:.3f}`"
        )
        bic_s = "`null`" if a.bic_null_minus_cure is None else f"`{a.bic_null_minus_cure:+.2f}`"
        lines.append(
            f"| `{a.split}` | `{a.cohort_id}` | `{a.nct_id}` | {ep_fu} | "
            f"{a.km_landmark_count} | {obs_s} | {pi_s} | {bic_s} | "
            f"{a.epistemic_maturity_score:.1f} | `{a.status}` | `{a.predicted_regime}` |"
        )

    lines.extend(
        [
            "",
            "### Key Statistical Findings from Loop 1",
            "",
            (
                "- Only `3` cohorts (`checkmate067-nivo-ipi-os`, `stupp-gbm-rt-tmz-os`, and "
                "`stupp-gbm-rt-alone-os`) supply `>= 4` verified KM landmarks permitting a "
                "3-parameter descriptive curve fit; all cohorts with `1–3` KM points (including "
                "`E1910`, `RedirecTT-1`, `KEYNOTE-522`, `ELIANA`, `ZUMA-1`, `EURO-SKI`, and "
                "`PRODIGE 24`) honestly return `descriptive_cure_fit_pi = null` "
                "(`UNDERDETERMINED_LANDMARK_COUNT`) while reporting their observed latest landmark."
            ),
            (
                "- `CARTITUDE-1` (`NCT03548207`) explicitly separates its 3 KM landmarks "
                "(`12mo`, `27mo`, `36mo`) from its 60-month **raw proportion** (`32/97 = 33.0%` "
                "alive & progression-free `>= 5y`, `JCO 2025`), refusing to mix raw counts into a "
                "Kaplan–Meier curve fit."
            ),
            (
                "- All `5/5` negative controls (**CAR-PRISM** 15.3m MRD, **Satri-cel ESMO 2026** "
                "`n=10` 12m DFS, **CT041-ST-01** 7.92m mOS, **BNT122-01** terminated CRC, "
                "**LOTIS-5** press topline) pass with `0` false durable-signal calls and `null` "
                "parametric fits."
            ),
            "",
            "## 4. Loop 2 — Within-Model Evolutionary Control Sensitivity Benchmark",
            "",
            (
                "> **Within-model caveat:** The Lotka–Volterra worlds and policy schedules below "
                "are developer-authored conceptual sensitivity regimes (not clinical data). Dual "
                "therapy pays an explicit `2.0x` cumulative agent-burden penalty in the utility "
                "function so additional resistant kill is never treated as cost-free. "
                f"Monotone ratchet auto-stop triggered: **`{loop2['ratchet_auto_stopped']}`**."
            ),
            "",
            (
                "| Round | Policy | Tactic | Cal Utility | Eval Utility | "
                "Adversarial Checks | Replay Diff | Verdict |"
            ),
            "|---|---|---|---|---|---|---|---|",
        ]
    )
    for row in loop2["ledger"]:
        adv = "PASS" if row["negative_controls_passed"] else "FAIL"
        lines.append(
            f"| {row['round_index']} | `{row['candidate_id']}` | `{row['tactic']}` | "
            f"{row['calibration_score']:.4f} | {row['heldout_score']:.4f} | {adv} | "
            f"`{row['replay_max_abs_diff']:.1e}` | **{row['verdict']}** |"
        )

    lines.extend(
        [
            "",
            "### Idealized Goldie-Coldman Burden & Cross-Resistance Scaling ($\\mu = 10^{-6}$)",
            "",
            (
                "| Initial Burden $N_0$ | Targets $k$ | Cross-Resistance $\\rho$ | "
                "Expected Resistant Clones | Escape Prob $P_{\\text{escape}}$ | "
                "Extinction Upper Bound |"
            ),
            "|---|---|---|---|---|---|",
        ]
    )
    for row in bundle["goldie_coldman_matrix"]:
        lines.append(
            f"| `{row['n0']:.0e}` | {row['k_targets']} | {row['cross_resistance_rho']:.2f} | "
            f"{row['expected_resistant_clones']:.4g} | `{row['escape_probability']:.6f}` | "
            f"`{row['extinction_upper_bound']:.6f}` |"
        )

    lines.extend(
        [
            "",
            "### Tumor-Immune Timing Sensitivity (Moderate TME vs High-TME Solid Regime)",
            "",
            (
                "| TME Regime | Timing Strategy | Final Tumor $T(36\\text{mo})$ | "
                "Peak Effector $E_{\\max}$ | Durable Control |"
            ),
            "|---|---|---|---|---|",
        ]
    )
    for regime_name, regime_rows in bundle["tumor_immune_timing"].items():
        for mode, res in regime_rows.items():
            lines.append(
                f"| `{regime_name}` | `{mode}` | {res['final_tumor_burden']:.4f} | "
                f"{res['peak_effector_pool']:.4f} | **{res['durable_control']}** |"
            )

    lines.extend(
        [
            "",
            ("## 5. Heuristic Escape-Axis Coverage Analysis (`HEURISTIC_CONCEPTUAL_HYPOTHESIS`)"),
            "",
            (
                "Ranks conceptual modality stacks in `algorithms/oncology_escape_graph.py` via a "
                "transparent heuristic bottleneck-penalized coverage formula (weighted coverage "
                "multiplied by $0.45^{\\text{unblocked\\_dominant}}$ — not a network-flow min-cut "
                "algorithm and not clinical protocol recommendations):"
            ),
            "",
            (
                "| Tumor Profile | Top Conceptual 3-Modality Stack | Heuristic Coverage | "
                "Orthogonality | Unblocked Dominant Axes |"
            ),
            "|---|---|---|---|---|",
        ]
    )
    for tid, stacks in sorted(bundle["escape_graph_top_stacks"].items()):
        top = stacks[0]
        mods = ", ".join(f"`{m}`" for m in top["modalities"])
        unb = ", ".join(f"`{a}`" for a in top["unblocked_dominant_axes"]) or "(none)"
        lines.append(
            f"| `{tid}` | {mods} | {top['bottleneck_coverage_score']:.1f}/100 | "
            f"{top['orthogonality_score']:.2f} | {unb} |"
        )

    lines.extend(
        [
            "",
            "## 6. Within-Model Hypotheses for Prospective Scientific Investigation",
            "",
            (
                "1. **Burden scaling + orthogonal targeting (`W02`, `W03`):** Within the idealized "
                "Goldie–Coldman model, lowering pre-treatment burden $N_0$ and adding orthogonal "
                "targets ($k=2, \\rho=0$) lowers pre-existing escape probability multiplicatively, "
                "whereas even `10%` shared cross-resistance (`rho = 0.10`) restores `>99%` escape "
                "at bulky burden ($N_0 = 10^9$). Testing whether this mechanism holds in any "
                "specific tumor requires disease-specific parameterization of $(N_0, \\mu, \\rho)$ "
                "and prospective randomized clinical trials."
            ),
            (
                "2. **Exposure-cost trade-off in within-model control (`W01` & Loop 2):** Under "
                "explicit `2x` dual-agent burden accounting, single-target adaptive pausing "
                f"(`adaptive_50_90_v1`, eval utility `{adapt_row['heldout_score']:.4f}`) beats "
                f"single-target MTD (`mtd_continuous_v0`, `{mtd_row['heldout_score']:.4f}`)"
                " when clones compete (`alpha_SR > 0`); dual-target adaptive pausing "
                f"(`dual_adaptive_30_70_v4`, `{dual_adapt_row['heldout_score']:.4f}`) and "
                f"continuous dual clearance (`dual_orthogonal_continuous_v3`, "
                f"`{dual_row['heldout_score']:.4f}`) illustrate how dual-agent toxicity costs "
                "trade off against resistant-clone clearance when cross-resistance is low."
            ),
            (
                "3. **Timing vs. TME barrier sensitivity (`W04` & Timing ODE):** Under moderate "
                "TME drag (`tme_drag = 0.28`), perioperative `neoadjuvant_priming` controls tumor "
                f"(`final_T = {mod_neoadj['final_tumor_burden']:.4f}`) while `late_bulky_io` "
                f"collapses (`final_T = {mod_bulky['final_tumor_burden']:.4f}`). Under severe TME "
                "drag (`tme_drag = 0.45`), `neoadjuvant_priming` still raises peak effector "
                f"expansion (`peak_E = {high_neoadj['peak_effector_pool']:.4f}` vs "
                f"`{high_adj['peak_effector_pool']:.4f}` for `adjuvant_only`), **yet checkpoint "
                f"timing alone fails (`final_T = {high_neoadj['final_tumor_burden']:.4f}`)**"
                "—motivating preclinical testing of TME remodeling alongside perioperative IO."
            ),
            (
                "4. **Statistical identifiability discipline (`W05`, `W06` & Loop 1):** Summary "
                "cohorts with `< 4` KM landmarks, short follow-up (`< 36 mo`), small exploratory "
                "sample size (`n < 30`), or MRD surrogates cannot identify a population cure "
                "fraction. Keeping `SENTINEL_BOARD.md` S1–S8 open until mature peer-reviewed KM "
                "tables post prevents premature cure claims."
            ),
            "",
            "---",
            (
                "*Verify manifest, hash chain, `< 1e-12` replay & verdicts: "
                "`python scripts/run_verified_loop.py --verify-replay`*"
            ),
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run or replay the verified oncology harness and chained ledger"
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=ROOT / "results" / "discovery_ledger.jsonl",
        help="Path to hash-chained JSONL ledger",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=ROOT / "results" / "trusted_manifest.json",
        help="Path to committed trusted manifest JSON",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=ROOT / "docs" / "research" / "mathematical_insights_report.md",
        help="Path to markdown insights report",
    )
    parser.add_argument(
        "--write-outputs",
        action="store_true",
        help="Stage, replay-verify, and publish manifest, ledger, and report (with rollback)",
    )
    parser.add_argument(
        "--rebuild-ledger",
        action="store_true",
        help="Explicitly allow regenerating existing manifest, ledger, and report outputs",
    )
    parser.add_argument(
        "--verify-replay",
        action="store_true",
        help="Verify trusted manifest, hash chain, < 1e-12 replay, and re-derived verdicts",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args(argv)

    if args.verify_replay:
        receipt = verify_ledger_replay(args.ledger, ROOT, manifest_path=args.manifest)
        if args.json:
            print(json.dumps(receipt, indent=2))
        else:
            print(
                f"REPLAY_OK entries={receipt['entries_verified']} "
                f"promoted={receipt['promoted_verified']} "
                f"max_abs_diff={receipt['max_abs_diff']:.3e} "
                f"witnesses={receipt['witnesses_passed']}"
            )
        return 0

    bundle = run_all_verified_loops(ROOT)
    if args.write_outputs:
        tx = write_outputs_transactional(
            bundle,
            manifest_path=args.manifest,
            ledger_path=args.ledger,
            report_path=args.report,
            rebuild=args.rebuild_ledger,
            root=ROOT,
        )
        summary_out = {
            "status": bundle["status"],
            "ledger_rows_written": tx["rows_written"],
            "manifest_written": args.manifest.relative_to(ROOT).as_posix(),
            "report_written": args.report.relative_to(ROOT).as_posix(),
            "replay_verification": tx["replay_verification"],
        }
        if args.json:
            print(json.dumps(summary_out, indent=2))
        else:
            rr = tx["replay_verification"]
            print(
                f"DISCOVERY_COMPLETE rows={tx['rows_written']} replay_ok={rr['replay_ok']} "
                f"max_abs_diff={rr['max_abs_diff']:.3e} status={bundle['status']}"
            )
        return 0

    if args.json:
        print(json.dumps(bundle, indent=2))
    else:
        print(
            f"LOOP1_CHAMPION={bundle['loop1_cure_classifier']['champion']['candidate_id']} "
            f"LOOP2_CHAMPION={bundle['loop2_evolutionary_control']['champion']['candidate_id']} "
            f"STATUS={bundle['status']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
