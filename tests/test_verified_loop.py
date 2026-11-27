"""Bidirectional tests for manifest, chained ledger, terminal receipt, and tamper detection."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from algorithms.verified_loop import (
    PINNED_MANIFEST_FILES,
    REPLAY_ATOL,
    RegistryIntegrityError,
    ReplayParityError,
    canonical_json,
    compute_entry_hash,
    compute_registry_fingerprint,
    run_all_verified_loops,
    run_cure_classifier_loop,
    run_evolutionary_control_loop,
    sha256_file,
    verify_ledger_replay,
    write_trusted_manifest,
)
from scripts.run_verified_loop import write_discovery_ledger, write_outputs_transactional


def _rechain_records(rows: list[dict]) -> str:
    prev = "GENESIS"
    for r in rows:
        r["prev_entry_sha256"] = prev
        r["entry_sha256"] = compute_entry_hash(r)
        prev = r["entry_sha256"]
    return "\n".join(canonical_json(r) for r in rows) + "\n"


def test_loop1_rejects_naive_trap_and_promotes_epistemic_champion() -> None:
    res = run_cure_classifier_loop()
    assert res["status"] == "HUMAN_REVIEW_WAIT"
    by_id = {r["candidate_id"]: r for r in res["ledger"]}

    assert by_id["naive_short_fu_optimist"]["verdict"] == "REJECTED_NEGATIVE_CONTROL"
    assert by_id["naive_short_fu_optimist"]["negative_controls_passed"] is False
    assert len(by_id["naive_short_fu_optimist"]["negative_control_failures"]) >= 2

    champ = res["champion"]
    assert champ is not None
    assert champ["verdict"] == "PROMOTED_TO_HUMAN_REVIEW"
    assert champ["negative_controls_passed"] is True
    assert champ["replay_max_abs_diff"] < REPLAY_ATOL


def test_loop2_monotone_ratchet_promotes_and_genuinely_autostops() -> None:
    res = run_evolutionary_control_loop()
    assert res["status"] == "HUMAN_REVIEW_WAIT"
    assert res["ratchet_auto_stopped"] is True
    assert res["skipped_candidates"] == ["dual_orthogonal_int88_v7"]
    evaluated_ids = [r["candidate_id"] for r in res["ledger"]]
    assert "dual_orthogonal_int88_v7" not in evaluated_ids

    promoted_ids = [
        r["candidate_id"] for r in res["ledger"] if r["verdict"] == "PROMOTED_TO_HUMAN_REVIEW"
    ]
    assert "mtd_continuous_v0" in promoted_ids
    assert "adaptive_50_90_v1" in promoted_ids
    for row in res["ledger"]:
        assert row["replay_max_abs_diff"] < REPLAY_ATOL
        assert row["negative_controls_passed"] is True


def test_transactional_refusal_preserves_manifest_and_ledger_untouched(tmp_path: Path) -> None:
    bundle = run_all_verified_loops()
    manifest_file = tmp_path / "trusted_manifest.json"
    ledger_file = tmp_path / "discovery_ledger.jsonl"
    report_file = tmp_path / "report.md"

    tx = write_outputs_transactional(
        bundle,
        manifest_path=manifest_file,
        ledger_path=ledger_file,
        report_path=report_file,
        rebuild=False,
    )
    assert tx["replay_verification"]["replay_ok"] is True
    assert tx["replay_verification"]["terminal_summary_verified"] is True

    # Write a sentinel byte change in manifest_file; non-rebuild must fail BEFORE touching it.
    sentinel = manifest_file.read_text(encoding="utf-8") + "\n"
    manifest_file.write_text(sentinel, encoding="utf-8")
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        write_outputs_transactional(
            bundle,
            manifest_path=manifest_file,
            ledger_path=ledger_file,
            report_path=report_file,
            rebuild=False,
        )
    assert manifest_file.read_text(encoding="utf-8") == sentinel

    # Direct write_trusted_manifest also refuses silent overwrite.
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        write_trusted_manifest(manifest_file, rebuild=False)


def test_replay_catches_truncation_forged_verdict_candidate_id_and_replay_diff(
    tmp_path: Path,
) -> None:
    bundle = run_all_verified_loops()
    manifest_file = tmp_path / "trusted_manifest.json"
    ledger_file = tmp_path / "discovery_ledger.jsonl"
    write_trusted_manifest(manifest_file, rebuild=False)
    n_rows = write_discovery_ledger(bundle, ledger_file, rebuild=False)
    assert n_rows == 12  # 4 Loop 1 + 7 Loop 2 + 1 terminal_summary

    receipt = verify_ledger_replay(ledger_file, manifest_path=manifest_file)
    assert receipt["replay_ok"] is True
    assert receipt["entries_verified"] == 11
    assert receipt["terminal_summary_verified"] is True
    assert receipt["loop2_ratchet_auto_stopped"] is True
    assert receipt["max_abs_diff"] < REPLAY_ATOL

    raw_rows = [json.loads(ln) for ln in ledger_file.read_text(encoding="utf-8").splitlines()]

    # 1. Truncating terminal_summary MUST fail.
    trunc_no_term = tmp_path / "trunc_no_term.jsonl"
    trunc_no_term.write_text(_rechain_records(raw_rows[:-1]), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="terminal_summary"):
        verify_ledger_replay(trunc_no_term, manifest_path=manifest_file)

    # 2. Truncating the final Loop 2 stall row even with a re-chained terminal_summary MUST fail.
    trunc_rows = [json.loads(canonical_json(r)) for r in raw_rows[:-2] + [raw_rows[-1]]]
    trunc_loop2 = tmp_path / "trunc_loop2.jsonl"
    trunc_loop2.write_text(_rechain_records(trunc_rows), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="auto-stop"):
        verify_ledger_replay(trunc_loop2, manifest_path=manifest_file)

    # 3. Forging replay_max_abs_diff=999.0 even with re-chained hashes MUST fail.
    forged_diff_rows = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_diff_rows[0]["replay_max_abs_diff"] = 999.0
    forged_diff = tmp_path / "forged_diff.jsonl"
    forged_diff.write_text(_rechain_records(forged_diff_rows), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="Replay drift"):
        verify_ledger_replay(forged_diff, manifest_path=manifest_file)

    # 4. Forging candidate_id even with re-chained hashes MUST fail.
    forged_cid_rows = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_cid_rows[0]["candidate_id"] = "spoofed_name"
    forged_cid = tmp_path / "forged_cid.jsonl"
    forged_cid.write_text(_rechain_records(forged_cid_rows), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="candidate_id"):
        verify_ledger_replay(forged_cid, manifest_path=manifest_file)

    # 5. Forging verdict even with re-chained hashes MUST fail verdict re-derivation.
    forged_v_rows = [json.loads(canonical_json(r)) for r in raw_rows]
    target_idx = next(
        i for i, r in enumerate(forged_v_rows[:-1]) if r["verdict"] == "REJECTED_NO_RATCHET_GAIN"
    )
    forged_v_rows[target_idx]["verdict"] = "PROMOTED_TO_HUMAN_REVIEW"
    forged_v_rows[target_idx]["failure_signature"] = None
    forged_v = tmp_path / "forged_verdict.jsonl"
    forged_v.write_text(_rechain_records(forged_v_rows), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="Re-derived verdict"):
        verify_ledger_replay(forged_v, manifest_path=manifest_file)

    # 6. Tampering manifest hash MUST fail closed.
    bad_manifest = tmp_path / "bad_manifest.json"
    m_obj = json.loads(manifest_file.read_text(encoding="utf-8"))
    m_obj["combined_sha256"] = "0" * 64
    bad_manifest.write_text(json.dumps(m_obj), encoding="utf-8")
    with pytest.raises(RegistryIntegrityError, match="trusted_manifest"):
        verify_ledger_replay(ledger_file, manifest_path=bad_manifest)


def test_replay_rejects_rechained_canonical_param_tactic_notes_and_terminal_status_forgery(
    tmp_path: Path,
) -> None:
    bundle = run_all_verified_loops()
    manifest_file = tmp_path / "trusted_manifest.json"
    ledger_file = tmp_path / "discovery_ledger.jsonl"
    write_trusted_manifest(manifest_file, rebuild=False)
    write_discovery_ledger(bundle, ledger_file, rebuild=False)
    raw_rows = [json.loads(ln) for ln in ledger_file.read_text(encoding="utf-8").splitlines()]

    # 1. Re-chained candidate_params mutation on Loop 1 (even if scores match) MUST fail.
    forged_l1_params = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_l1_params[0]["candidate_params"]["min_plateau_pi"] = 0.21
    p_file = tmp_path / "forged_l1_params.jsonl"
    p_file.write_text(_rechain_records(forged_l1_params), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="candidate_params"):
        verify_ledger_replay(p_file, manifest_path=manifest_file)

    # 2. Re-chained candidate_params mutation on Loop 2 MUST fail.
    l2_idx = next(
        i for i, r in enumerate(raw_rows[:-1]) if r["loop_name"] == "loop2_evolutionary_control"
    )
    forged_l2_params = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_l2_params[l2_idx]["candidate_params"]["intensity"] = 0.99
    p2_file = tmp_path / "forged_l2_params.jsonl"
    p2_file.write_text(_rechain_records(forged_l2_params), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="candidate_params"):
        verify_ledger_replay(p2_file, manifest_path=manifest_file)

    # 3. Re-chained tactic forgery MUST fail.
    forged_tactic = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_tactic[0]["tactic"] = "FORGED_TACTIC"
    t_file = tmp_path / "forged_tactic.jsonl"
    t_file.write_text(_rechain_records(forged_tactic), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="tactic"):
        verify_ledger_replay(t_file, manifest_path=manifest_file)

    # 4. Re-chained notes forgery MUST fail.
    forged_notes = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_notes[l2_idx]["notes"] = "FORGED_NOTES"
    n_file = tmp_path / "forged_notes.jsonl"
    n_file.write_text(_rechain_records(forged_notes), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="notes"):
        verify_ledger_replay(n_file, manifest_path=manifest_file)

    # 5. Re-chained terminal_summary status forgery MUST fail.
    forged_status = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_status[-1]["status"] = "FORGED_APPROVED"
    s_file = tmp_path / "forged_status.jsonl"
    s_file.write_text(_rechain_records(forged_status), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="terminal_summary fields"):
        verify_ledger_replay(s_file, manifest_path=manifest_file)

    # 6. Re-chained extra injected field on candidate or terminal row MUST fail.
    forged_extra = [json.loads(canonical_json(r)) for r in raw_rows]
    forged_extra[-1]["approved_by"] = "SPOOFED"
    e_file = tmp_path / "forged_extra.jsonl"
    e_file.write_text(_rechain_records(forged_extra), encoding="utf-8")
    with pytest.raises(ReplayParityError, match="unexpected or missing keys"):
        verify_ledger_replay(e_file, manifest_path=manifest_file)


@pytest.mark.parametrize("fail_on_call", [2, 3])
def test_staged_publish_rolls_back_fresh_and_existing_targets_on_replace_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fail_on_call: int,
) -> None:
    bundle = run_all_verified_loops()
    real_replace = os.replace

    # Case A: Fresh targets — failure on 2nd or 3rd replace leaves ZERO files behind.
    fresh_dir = tmp_path / f"fresh_fail_{fail_on_call}"
    m_fresh = fresh_dir / "trusted_manifest.json"
    l_fresh = fresh_dir / "discovery_ledger.jsonl"
    r_fresh = fresh_dir / "report.md"
    calls = {"n": 0}

    def failing_replace_fresh(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        if str(src).endswith(".tmp"):
            calls["n"] += 1
            if calls["n"] == fail_on_call:
                raise OSError(f"Simulated replace failure #{fail_on_call}")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", failing_replace_fresh)
    with pytest.raises(OSError, match="Simulated replace failure"):
        write_outputs_transactional(
            bundle,
            manifest_path=m_fresh,
            ledger_path=l_fresh,
            report_path=r_fresh,
            rebuild=False,
        )
    assert not m_fresh.exists()
    assert not l_fresh.exists()
    assert not r_fresh.exists()
    assert list(fresh_dir.glob("*.tmp")) == []
    assert list(fresh_dir.glob("*.bak")) == []

    # Case B: Pre-existing targets — rebuild failure on 2nd/3rd replace restores prior bytes.
    monkeypatch.setattr(os, "replace", real_replace)
    exist_dir = tmp_path / f"exist_fail_{fail_on_call}"
    exist_dir.mkdir(parents=True, exist_ok=True)
    m_exist = exist_dir / "trusted_manifest.json"
    l_exist = exist_dir / "discovery_ledger.jsonl"
    r_exist = exist_dir / "report.md"
    m_exist.write_text("PRIOR_MANIFEST_V1\n", encoding="utf-8")
    l_exist.write_text("PRIOR_LEDGER_V1\n", encoding="utf-8")
    r_exist.write_text("PRIOR_REPORT_V1\n", encoding="utf-8")

    calls_exist = {"n": 0}

    def failing_replace_exist(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        if str(src).endswith(".tmp"):
            calls_exist["n"] += 1
            if calls_exist["n"] == fail_on_call:
                raise OSError(f"Simulated rebuild failure #{fail_on_call}")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", failing_replace_exist)
    with pytest.raises(OSError, match="Simulated rebuild failure"):
        write_outputs_transactional(
            bundle,
            manifest_path=m_exist,
            ledger_path=l_exist,
            report_path=r_exist,
            rebuild=True,
        )
    assert m_exist.read_text(encoding="utf-8") == "PRIOR_MANIFEST_V1\n"
    assert l_exist.read_text(encoding="utf-8") == "PRIOR_LEDGER_V1\n"
    assert r_exist.read_text(encoding="utf-8") == "PRIOR_REPORT_V1\n"
    assert list(exist_dir.glob("*.tmp")) == []
    assert list(exist_dir.glob("*.bak")) == []


def test_sha256_file_is_invariant_to_crlf_vs_lf_checkout(tmp_path: Path) -> None:
    lf_file = tmp_path / "sample_lf.py"
    crlf_file = tmp_path / "sample_crlf.py"
    lf_file.write_bytes(b"line1\nline2\nline3\n")
    crlf_file.write_bytes(b"line1\r\nline2\r\nline3\r\n")
    assert sha256_file(lf_file) == sha256_file(crlf_file)


def test_ledger_is_byte_for_byte_deterministic_across_runs() -> None:
    b1 = run_all_verified_loops()
    b2 = run_all_verified_loops()
    assert canonical_json(b1["loop1_cure_classifier"]["ledger"]) == canonical_json(
        b2["loop1_cure_classifier"]["ledger"]
    )
    assert canonical_json(b1["loop2_evolutionary_control"]["ledger"]) == canonical_json(
        b2["loop2_evolutionary_control"]["ledger"]
    )
    assert canonical_json(b1["terminal_summary"]) == canonical_json(b2["terminal_summary"])
    assert len(compute_registry_fingerprint()) == len(PINNED_MANIFEST_FILES) == 8
