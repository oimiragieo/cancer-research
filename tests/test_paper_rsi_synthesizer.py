from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest
from algorithms.paper_rsi_synthesizer import (
    RefereeFailure,
    _entry_hash,
    _load_state,
    audit_manuscript_draft,
    run_rsi_refinement,
    serialize_rsi_ledger,
    verify_rsi_ledger_text,
)
from scripts.run_paper_rsi import verify_outputs

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def converged() -> tuple[dict, dict]:
    return run_rsi_refinement(ROOT), _load_state(ROOT)


def _audit(bundle: dict, state: dict, *, md: str | None = None, tex: str | None = None) -> dict:
    return audit_manuscript_draft(
        bundle["manuscript_md"] if md is None else md,
        bundle["manuscript_tex"] if tex is None else tex,
        bundle["references_bib"],
        bundle["claim_ledger"],
        root=ROOT,
        state=state,
    )


def test_rsi_rounds_ratchet_and_converge(converged: tuple[dict, dict]) -> None:
    bundle, _ = converged
    rounds = bundle["ledger"][:-1]
    assert [row["referee_score"] for row in rounds] == sorted(
        row["referee_score"] for row in rounds
    )
    assert all(row["hard_failure_count"] > 0 for row in rounds[:-1])
    assert rounds[-1]["referee_score"] == 1.0
    assert rounds[-1]["hard_failure_count"] == 0
    assert bundle["referee"]["passed"] is True
    assert bundle["status"] == "HUMAN_REVIEW_WAIT"


def test_ungrounded_claim_tag_fails_gate_one(converged: tuple[dict, dict]) -> None:
    bundle, state = converged
    audit = _audit(bundle, state, md=bundle["manuscript_md"] + "\n[C99] unsupported\n")
    assert not audit["gates"]["claim_ledger_bijection"]["passed"]
    assert any("C99" in error for error in audit["failure_signature"])


def test_fabricated_bibtex_citation_fails_grounding(converged: tuple[dict, dict]) -> None:
    bundle, state = converged
    audit = _audit(bundle, state, tex=bundle["manuscript_tex"] + "\n\\cite{Fabricated}\n")
    assert not audit["gates"]["citation_grounding"]["passed"]
    assert any("Fabricated" in error for error in audit["failure_signature"])


def test_missing_human_review_disclaimer_in_latex_alone_fails_gate_three(
    converged: tuple[dict, dict],
) -> None:
    bundle, state = converged
    tex = bundle["manuscript_tex"].replace(r"HUMAN\_REVIEW\_WAIT", "review boundary")
    audit = _audit(bundle, state, tex=tex)
    assert not audit["gates"]["premise_and_negative_control_honesty"]["passed"]
    assert any("latex missing required disclosure" in error for error in audit["failure_signature"])


def test_missing_claim_in_latex_alone_and_bool_int_mismatch_fail_gate_one(
    converged: tuple[dict, dict],
) -> None:
    bundle, state = converged
    tex_missing = bundle["manuscript_tex"].replace("[C10]", "")
    audit_tex = _audit(bundle, state, tex=tex_missing)
    assert not audit_tex["gates"]["claim_ledger_bijection"]["passed"]
    assert any(
        "latex claim tag/ledger mismatch" in error for error in audit_tex["failure_signature"]
    )

    mutated_ledger = deepcopy(bundle["claim_ledger"])
    mutated_ledger["claims"][0]["binding"]["expected_value"] = 1
    audit_bool = audit_manuscript_draft(
        bundle["manuscript_md"],
        bundle["manuscript_tex"],
        bundle["references_bib"],
        mutated_ledger,
        root=ROOT,
        state=state,
    )
    assert not audit_bool["gates"]["claim_ledger_bijection"]["passed"]


def test_missing_human_review_disclaimer_fails_gate_three(
    converged: tuple[dict, dict],
) -> None:
    bundle, state = converged
    md = bundle["manuscript_md"].replace("HUMAN_REVIEW_WAIT", "review boundary")
    tex = bundle["manuscript_tex"].replace(r"HUMAN\_REVIEW\_WAIT", "review boundary")
    audit = _audit(bundle, state, md=md, tex=tex)
    assert not audit["gates"]["premise_and_negative_control_honesty"]["passed"]
    assert any("HUMAN_REVIEW_WAIT" in error for error in audit["failure_signature"])


def test_placeholder_fails_gate_four(converged: tuple[dict, dict]) -> None:
    bundle, state = converged
    audit = _audit(bundle, state, md=bundle["manuscript_md"] + "\nTODO\n")
    assert not audit["gates"]["prohibited_overclaim_and_placeholder_block"]["passed"]
    assert any("placeholder blocked" in error for error in audit["failure_signature"])


def test_unbalanced_equation_environment_fails_gate_five(
    converged: tuple[dict, dict],
) -> None:
    bundle, state = converged
    audit = _audit(bundle, state, tex=bundle["manuscript_tex"] + "\n\\begin{equation}\n")
    assert not audit["gates"]["latex_and_bibtex_integrity"]["passed"]
    assert any("LaTeX environment" in error for error in audit["failure_signature"])


def test_strict_latex_bibtex_overclaim_and_duplicate_tag_gates(
    converged: tuple[dict, dict],
) -> None:
    bundle, state = converged

    # 1. Duplicate claim tag in Markdown breaks strict 1-to-1 bijection.
    dup_audit = _audit(bundle, state, md=bundle["manuscript_md"] + "\n[C01] duplicate\n")
    assert not dup_audit["gates"]["claim_ledger_bijection"]["passed"]
    assert any("1-to-1 bijection" in error for error in dup_audit["failure_signature"])

    # 2. Morphologic overclaim variant and cross-clause negation bypasses fail Gate 4.
    for hostile_line in (
        "We have cured cancer.",
        "No prior studies qualify. This is medical advice.",
        "We never claimed efficacy. This is a proven clinical cure.",
        "No, this is medical advice.",
    ):
        cure_audit = _audit(bundle, state, md=bundle["manuscript_md"] + f"\n{hostile_line}\n")
        assert not cure_audit["gates"]["prohibited_overclaim_and_placeholder_block"]["passed"], (
            f"Expected overclaim block for: {hostile_line}"
        )
        assert any("prohibited overclaim" in error for error in cure_audit["failure_signature"])

    # 3. Non-document TeX fails Gate 5.
    non_doc_audit = _audit(bundle, state, tex="Plain text without documentclass or environments.")
    assert not non_doc_audit["gates"]["latex_and_bibtex_integrity"]["passed"]
    assert any("documentclass" in error for error in non_doc_audit["failure_signature"])

    # 4. Malformed BibTeX missing closing brace fails Gate 5.
    broken_bib = bundle["references_bib"].rstrip()[:-1]
    bib_audit = audit_manuscript_draft(
        bundle["manuscript_md"],
        bundle["manuscript_tex"],
        broken_bib,
        bundle["claim_ledger"],
        root=ROOT,
        state=state,
    )
    assert not bib_audit["gates"]["latex_and_bibtex_integrity"]["passed"]
    assert any("unclosed BibTeX" in error for error in bib_audit["failure_signature"])

    # 5. BibTeX title/year mismatch against corpus fails Gate 5.
    wrong_year_bib = bundle["references_bib"].replace("year = {2024}", "year = {1999}")
    year_audit = audit_manuscript_draft(
        bundle["manuscript_md"],
        bundle["manuscript_tex"],
        wrong_year_bib,
        bundle["claim_ledger"],
        root=ROOT,
        state=state,
    )
    assert not year_audit["gates"]["latex_and_bibtex_integrity"]["passed"]
    assert any("year does not match corpus" in error for error in year_audit["failure_signature"])


def test_forged_hash_chain_and_tampered_verdict_fail(converged: tuple[dict, dict]) -> None:
    bundle, _ = converged
    rows = [json.loads(line) for line in serialize_rsi_ledger(bundle).splitlines()]
    rows[1]["verdict"] = "PASS"
    forged = "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n"
    with pytest.raises(RefereeFailure, match="entry hash mismatch"):
        verify_rsi_ledger_text(forged, bundle)

    rows = deepcopy(bundle["ledger"])
    rows[1]["verdict"] = "PASS"
    rows[1]["entry_sha256"] = _entry_hash(rows[1])
    rows[2]["prev_entry_sha256"] = rows[1]["entry_sha256"]
    rows[2]["entry_sha256"] = _entry_hash(rows[2])
    resealed = "\n".join(json.dumps(row, sort_keys=True, separators=(",", ":")) for row in rows)
    with pytest.raises(RefereeFailure):
        verify_rsi_ledger_text(resealed + "\n", bundle)


def test_published_rsi_outputs_replay_cleanly() -> None:
    receipt = verify_outputs(ROOT)
    assert receipt["replay_ok"] is True
    assert receipt["referee_score"] == 1.0
    assert receipt["hard_failure_count"] == 0
    assert receipt["max_abs_diff"] == 0.0
    assert receipt["exact_artifact_parity"] is True
