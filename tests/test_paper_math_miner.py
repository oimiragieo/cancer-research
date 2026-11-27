from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from algorithms.paper_math_miner import (
    PROBLEM_CLASSES,
    _provenance,
    collect_paper_files,
    extract_math_signals,
    scan_paper_files,
    scan_repository,
)
from scripts._transactional_outputs import publish_text_outputs
from scripts.mine_paper_math import main as mine_main
from scripts.mine_paper_math import verify_outputs

ROOT = Path(__file__).resolve().parents[1]


def test_repository_scan_is_deterministic_and_complete() -> None:
    first = scan_repository(ROOT)
    second = scan_repository(ROOT)
    assert first == second
    assert first["record_count"] == 215 + 18
    assert first["status"] == "HUMAN_REVIEW_WAIT"
    assert first["epistemic_tag"] == "MATHEMATICAL_HYPOTHESIS_ONLY"
    assert set(PROBLEM_CLASSES) == {
        "IDENTIFIABILITY_LANDMARK_GAP",
        "MRD_DETECTION_INVERSION",
        "BULKY_ESCAPE_CROSS_RESISTANCE",
        "COMPETITIVE_RELEASE_DOSING",
        "TME_BARRIER_IMMUNE_EXHAUSTION",
        "EXPLICIT_EQUATION_FOR_SYMBOLIC_AUDIT",
    }


def test_external_tex_extracts_all_requested_signal_families(tmp_path: Path) -> None:
    paper = tmp_path / "paper.tex"
    paper.write_text(
        r"""NCT12345678 reports n=42 with follow-up 24 months.
        $$\frac{dN}{dt}=rN(1-N/K)$$
        The HR=0.72 (95% CI 0.50-0.90), p=0.01, mOS=18.2, and 12/42 events.
        MRD sensitivity was $10^{-6}$. AUC, EC50, clearance, and Lotka-Volterra
        terms define continuous MTD resistance and adaptive competitive release.
        """,
        encoding="utf-8",
        newline="\n",
    )
    payload = scan_paper_files([paper])
    signal_types = {row["signal_type"] for row in payload["signals"]}
    assert signal_types == {
        "latex_equation",
        "ode_or_dynamical_term",
        "survival_statistic",
        "mrd_threshold",
        "sample_and_followup",
    }
    assert all(row["file_path"] == paper.resolve().as_posix() for row in payload["signals"])
    classes = {row["problem_class"] for row in payload["problem_cards"]}
    assert "EXPLICIT_EQUATION_FOR_SYMBOLIC_AUDIT" in classes
    assert "COMPETITIVE_RELEASE_DOSING" in classes


def test_plain_prose_and_currency_do_not_create_equation_signal() -> None:
    prose = (
        "This paragraph describes budgets of $10-$20, $10+$20, $10m-$20m, and "
        "$10 million to $20 million without notation."
    )
    signals = extract_math_signals(prose, _provenance(file_path="plain.md"))
    assert not [row for row in signals if row["signal_type"] == "latex_equation"]


def test_empty_and_unsupported_paper_dirs_and_conflicting_cli_flags_fail(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    with pytest.raises(ValueError, match="No supported paper files"):
        collect_paper_files([], [empty_dir])

    unsupported_dir = tmp_path / "unsupported"
    unsupported_dir.mkdir()
    (unsupported_dir / "notes.pdf").write_bytes(b"%PDF-1.4\n")
    with pytest.raises(ValueError, match="No supported paper files"):
        collect_paper_files([], [unsupported_dir])

    with pytest.raises(SystemExit) as excinfo:
        mine_main(["--verify", "--write-outputs"])
    assert excinfo.value.code == 2


def test_publish_text_outputs_refuses_overwrite_and_rolls_back_on_replace_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("OLD_A\n", encoding="utf-8")
    b.write_text("OLD_B\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        publish_text_outputs(
            {a: "NEW_A\n", b: "NEW_B\n"},
            rebuild=False,
            staging_root=tmp_path,
            verify_staged=lambda _s: None,
        )

    real_replace = os.replace
    calls = {"n": 0}

    def fail_second(src: str | os.PathLike[str], dst: str | os.PathLike[str]) -> None:
        if not str(src).endswith(".bak"):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("Simulated 2nd replace failure")
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", fail_second)
    with pytest.raises(OSError, match="Simulated 2nd replace failure"):
        publish_text_outputs(
            {a: "NEW_A\n", b: "NEW_B\n"},
            rebuild=True,
            staging_root=tmp_path,
            verify_staged=lambda _s: None,
        )
    assert a.read_text(encoding="utf-8") == "OLD_A\n"
    assert b.read_text(encoding="utf-8") == "OLD_B\n"
    assert list(tmp_path.glob(".paper-stage-*")) == []


def test_problem_card_schema_provenance_and_priority_order() -> None:
    payload = scan_repository(ROOT)
    cards = payload["problem_cards"]
    assert cards == sorted(cards, key=lambda row: (-row["priority_score"], row["problem_id"]))
    for card in cards:
        assert card["status"] == "OPEN_MATH_PROBLEM"
        assert card["epistemic_tag"] == "MATHEMATICAL_HYPOTHESIS_ONLY"
        assert card["priority_score"] == (
            card["priority_components"]["clinical_leverage"]
            * card["priority_components"]["mathematical_tractability"]
            * card["priority_components"]["evidence_availability"]
        )
        assert set(card["provenance"]) == {
            "source_ids",
            "cohort_ids",
            "nct_ids",
            "urls",
            "dois",
        }
        assert len(card["extracted_signals"]) <= 12


def test_committed_math_queue_has_exact_verify_parity() -> None:
    receipt = verify_outputs(ROOT)
    assert receipt["verified"] is True
    assert receipt["exact_sha256_parity"] is True
    assert receipt["max_diff"] == 0.0
    saved = json.loads((ROOT / "results" / "math_problem_queue.json").read_text())
    assert saved == scan_repository(ROOT)
