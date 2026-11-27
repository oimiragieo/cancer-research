"""Deterministic alternative-lens manuscript synthesis and mechanical refereeing."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import yaml

from algorithms.oncology_witnesses import verify_all_witnesses
from algorithms.paper_math_miner import canonical_json
from algorithms.verified_loop import verify_ledger_replay, verify_trusted_manifest

ROOT = Path(__file__).resolve().parents[1]
GENESIS_HASH = "GENESIS"
ROUND_NAMES = (
    "v0_raw_unverified_outline",
    "v1_grounded_claims_and_witnesses",
    "v2_negative_controls_and_limitations",
    "v3_full_latex_and_bibtex_closure",
)
GATE_NAMES = (
    "claim_ledger_bijection",
    "citation_grounding",
    "premise_and_negative_control_honesty",
    "prohibited_overclaim_and_placeholder_block",
    "latex_and_bibtex_integrity",
)


class RefereeFailure(ValueError):
    """A manuscript or RSI ledger failed a deterministic hard gate."""


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _entry_hash(entry: dict[str, Any]) -> str:
    return _sha256(canonical_json({k: v for k, v in entry.items() if k != "entry_sha256"}))


def _load_state(root: Path) -> dict[str, Any]:
    verify_trusted_manifest(root / "results" / "trusted_manifest.json", root)
    replay = verify_ledger_replay(root / "results" / "discovery_ledger.jsonl", root)
    sources = yaml.safe_load((root / "corpus" / "sources.yaml").read_text(encoding="utf-8"))[
        "sources"
    ]
    cohorts = yaml.safe_load((root / "data" / "clinical_cohorts.yaml").read_text(encoding="utf-8"))[
        "cohorts"
    ]
    discovery_rows = [
        json.loads(line)
        for line in (root / "results" / "discovery_ledger.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    queue_path = root / "results" / "math_problem_queue.json"
    if not queue_path.exists():
        raise FileNotFoundError(queue_path)
    problems = json.loads(queue_path.read_text(encoding="utf-8"))["problem_cards"]
    witnesses = verify_all_witnesses()
    return {
        "replay": replay,
        "sources": {str(row["id"]): row for row in sources},
        "cohorts": {str(row["cohort_id"]): row for row in cohorts},
        "witnesses": {str(row["witness_id"]): row for row in witnesses["witnesses"]},
        "discovery": {str(row["entry_sha256"]): row for row in discovery_rows},
        "problems": {str(row["problem_id"]): row for row in problems},
    }


def _resolve_binding(binding: dict[str, Any], state: dict[str, Any]) -> tuple[bool, str]:
    artifact_type = binding.get("artifact_type")
    artifact_id = binding.get("artifact_id")
    field = binding.get("field")
    expected = binding.get("expected_value")
    registries = {
        "witness_id": state["witnesses"],
        "cohort_id": state["cohorts"],
        "source_id": state["sources"],
        "ledger_entry_sha256": state["discovery"],
        "problem_id": state["problems"],
    }
    registry = registries.get(str(artifact_type))
    if registry is None:
        return False, f"unknown artifact_type {artifact_type!r}"
    artifact = registry.get(str(artifact_id))
    if artifact is None:
        return False, f"missing {artifact_type} {artifact_id!r}"
    if field not in artifact:
        return False, f"missing field {field!r} on {artifact_id!r}"
    actual = artifact[field]
    if isinstance(actual, bool) != isinstance(expected, bool) or actual != expected:
        return False, f"value mismatch for {artifact_id!r}.{field}"
    return True, ""


def _parse_bibtex(text: str) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Parse BibTeX entries strictly, reporting unbalanced braces or malformed blocks."""
    entries: dict[str, dict[str, str]] = {}
    errors: list[str] = []
    pos = 0
    length = len(text)
    header_re = re.compile(r"@([A-Za-z]+)\s*\{\s*([^,\s{}]+)\s*,")

    while pos < length:
        while pos < length and text[pos].isspace():
            pos += 1
        if pos >= length:
            break
        match = header_re.match(text, pos)
        if match is None:
            errors.append(f"malformed BibTeX entry header near offset {pos}")
            break
        key = match.group(2).strip()
        if key in entries:
            errors.append(f"duplicate BibTeX key {key}")
        # Walk from the opening '{' after @type to its matching closing '}'.
        brace_open = text.find("{", match.start())
        depth = 0
        cursor = brace_open
        while cursor < length:
            ch = text[cursor]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    break
            cursor += 1
        if depth != 0 or cursor >= length:
            errors.append(f"unclosed BibTeX entry {key}")
            break
        body = text[match.end() : cursor]
        fields: dict[str, str] = {}
        for field_line in body.splitlines():
            stripped = field_line.strip()
            if not stripped:
                continue
            field_match = re.fullmatch(
                r"([A-Za-z_]+)\s*=\s*(?:\{(.*)\}|\"([^\"]*)\")\s*,?",
                stripped,
            )
            if field_match is None:
                errors.append(f"malformed BibTeX field in {key}: {stripped!r}")
                continue
            fname = field_match.group(1).lower()
            fval = (
                field_match.group(2) if field_match.group(2) is not None else field_match.group(3)
            )
            if fname in fields:
                errors.append(f"duplicate BibTeX field {fname!r} in {key}")
            fields[fname] = fval.strip()
        entries[key] = fields
        pos = cursor + 1
    return entries, errors


def _has_balanced_braces(text: str) -> bool:
    depth = 0
    escaped = False
    for ch in text:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


_OVERCLAIM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "novel/claimed cure",
        re.compile(
            r"\b(?:we|this\s+(?:repo|codebase|software|model|study|paper)|software|algorithm)"
            r"\s+(?:have\s+|has\s+)?(?:cured\s+cancer|"
            r"(?:discovered|invented|found|proven)\s+(?:a\s+)?(?:novel\s+)?(?:molecular\s+)?"
            r"(?:clinical\s+)?cure)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "proven/guaranteed cure claim",
        re.compile(
            r"\b(?:proven|definitive|guaranteed|established)\s+"
            r"(?:clinical\s+|molecular\s+)?cure\b",
            re.IGNORECASE,
        ),
    ),
    (
        "patient dosing recommendation",
        re.compile(
            r"\b(?:recommended|prescribed|optimal)\s+patient\s+dos(?:e|ing)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "clinical dosing protocol",
        re.compile(r"\bclinical\s+dosing\s+protocols?\b", re.IGNORECASE),
    ),
    (
        "medical advice",
        re.compile(r"\bmedical\s+advice\b", re.IGNORECASE),
    ),
)
_NEGATION_RE = re.compile(r"\b(?:not|never|no|cannot|neither|nor|without)\b", re.IGNORECASE)
_CLAUSE_SPLIT_RE = re.compile(
    r"[.;:!?—,]|--|\b(?:but|while|whereas|however|yet)\b",
    re.IGNORECASE,
)


def audit_manuscript_draft(
    manuscript_md: str,
    manuscript_tex: str,
    references_bib: str,
    claim_ledger: dict[str, Any],
    *,
    root: Path | None = None,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Apply five fail-closed mechanical referee gates."""
    base = root or ROOT
    live = state or _load_state(base)
    combined = manuscript_md + "\n" + manuscript_tex
    failures: list[str] = []
    gates: dict[str, dict[str, Any]] = {}

    gate_errors: list[str] = []
    md_tag_list = re.findall(r"\[(C\d+)\]", manuscript_md)
    tex_tag_list = re.findall(r"\[(C\d+)\]", manuscript_tex)
    md_tags = set(md_tag_list)
    tex_tags = set(tex_tag_list)
    claims = claim_ledger.get("claims", [])
    if not isinstance(claims, list):
        claims = []
        gate_errors.append("claim_ledger claims must be a list")
    claim_ids = [str(row.get("claim_id")) for row in claims if isinstance(row, dict)]
    if len(claim_ids) != len(set(claim_ids)):
        gate_errors.append("duplicate claim_ledger claim_id")
    if len(md_tag_list) != len(md_tags):
        gate_errors.append("duplicate claim tag in markdown breaks 1-to-1 bijection")
    if md_tags != set(claim_ids):
        gate_errors.append(
            f"markdown claim tag/ledger mismatch: markdown={sorted(md_tags)} ledger={claim_ids}"
        )
    if manuscript_tex.strip():
        if len(tex_tag_list) != len(tex_tags):
            gate_errors.append("duplicate claim tag in latex breaks 1-to-1 bijection")
        if tex_tags != set(claim_ids):
            gate_errors.append(
                f"latex claim tag/ledger mismatch: latex={sorted(tex_tags)} ledger={claim_ids}"
            )
    for claim in claims:
        if not isinstance(claim, dict):
            gate_errors.append("claim_ledger entry must be a dict")
            continue
        prose = claim.get("claim")
        if not isinstance(prose, str) or not prose.strip():
            gate_errors.append(f"{claim.get('claim_id')}: claim prose must be a non-empty string")
        ok, error = _resolve_binding(claim.get("binding", {}), live)
        if not ok:
            gate_errors.append(f"{claim.get('claim_id')}: {error}")
    gates[GATE_NAMES[0]] = {"passed": not gate_errors, "errors": gate_errors}

    gate_errors = []
    valid_sources = live["sources"]
    source_ids = set(re.findall(r"\[source:([A-Za-z0-9_.-]+)\]", combined))
    for source_id in sorted(source_ids):
        if source_id not in valid_sources:
            gate_errors.append(f"fabricated source_id {source_id}")
    valid_ncts = {str(row["nct_id"]): str(row["source_id"]) for row in live["cohorts"].values()}
    corpus_text = " ".join(
        f"{row.get('title', '')} {row.get('summary', '')}" for row in valid_sources.values()
    )
    for nct in sorted(set(re.findall(r"\bNCT\d{8}\b", combined))):
        if nct not in valid_ncts and nct not in corpus_text:
            gate_errors.append(f"fabricated NCT {nct}")
    bib_entries, bib_parse_errors = _parse_bibtex(references_bib)
    cited_keys = {
        key.strip()
        for group in re.findall(r"\\cite(?:[pt])?\{([^}]+)\}", manuscript_tex)
        for key in group.split(",")
    }
    for key in sorted(cited_keys):
        entry = bib_entries.get(key)
        if entry is None:
            gate_errors.append(f"missing BibTeX key {key}")
        elif entry.get("source_id") not in valid_sources:
            gate_errors.append(f"BibTeX key {key} lacks a live source_id")
    gates[GATE_NAMES[1]] = {"passed": not gate_errors, "errors": gate_errors}

    gate_errors = []
    required_tokens = [
        "MATHEMATICAL_HYPOTHESIS_ONLY",
        "HUMAN_REVIEW_WAIT",
        "not medical advice",
        "5/5 negative controls",
        "high_tme_solid",
        "< 4 KM landmark null fit rule",
        *[f"Premise W0{index}:" for index in range(1, 7)],
        *[f"S{index}" for index in range(1, 9)],
    ]
    md_norm = manuscript_md.lower()
    tex_norm = manuscript_tex.replace(r"\_", "_").replace("$", "").lower()
    for token in required_tokens:
        needle = token.lower()
        if needle not in md_norm:
            gate_errors.append(f"markdown missing required disclosure {token!r}")
        if manuscript_tex.strip() and needle not in tex_norm:
            gate_errors.append(f"latex missing required disclosure {token!r}")
    gates[GATE_NAMES[2]] = {"passed": not gate_errors, "errors": gate_errors}

    gate_errors = []
    for marker in ("TODO", "TBD", "FIXME", "lorem ipsum"):
        if re.search(rf"\b{re.escape(marker)}\b", combined, re.IGNORECASE):
            gate_errors.append(f"placeholder blocked: {marker}")
    for line in combined.splitlines():
        for label, pattern in _OVERCLAIM_PATTERNS:
            for match in pattern.finditer(line):
                clause_prefix = _CLAUSE_SPLIT_RE.split(line[: match.start()])[-1][-48:]
                if not _NEGATION_RE.search(clause_prefix):
                    gate_errors.append(f"prohibited overclaim ({label}): {match.group(0)!r}")
    gates[GATE_NAMES[3]] = {"passed": not gate_errors, "errors": gate_errors}

    gate_errors = []
    if not manuscript_tex.strip() or not references_bib.strip():
        gate_errors.append("LaTeX and BibTeX outputs must both be non-empty")
    else:
        doc_class = manuscript_tex.find(r"\documentclass")
        begin_doc = manuscript_tex.find(r"\begin{document}")
        end_doc = manuscript_tex.rfind(r"\end{document}")
        if (
            doc_class == -1
            or begin_doc == -1
            or end_doc == -1
            or not (doc_class < begin_doc < end_doc)
        ):
            gate_errors.append(
                "LaTeX document must contain ordered \\documentclass, \\begin{document}, "
                "and \\end{document}"
            )
        elif not manuscript_tex[begin_doc + len(r"\begin{document}") : end_doc].strip():
            gate_errors.append("LaTeX document body is empty")
        if not _has_balanced_braces(manuscript_tex):
            gate_errors.append("unbalanced LaTeX braces")
    environment_stack: list[str] = []
    for match in re.finditer(r"\\(begin|end)\{([^}]+)\}", manuscript_tex):
        operation, environment = match.groups()
        if operation == "begin":
            environment_stack.append(environment)
        elif not environment_stack or environment_stack.pop() != environment:
            gate_errors.append(f"unbalanced LaTeX environment near {match.group(0)}")
            break
    if environment_stack:
        gate_errors.append(f"unclosed LaTeX environments: {environment_stack}")
    gate_errors.extend(bib_parse_errors)
    for key in sorted(cited_keys):
        if key not in bib_entries:
            gate_errors.append(f"citation key missing from references.bib: {key}")
    for key, entry in sorted(bib_entries.items()):
        if not entry.get("title"):
            gate_errors.append(f"BibTeX {key} missing title")
        if not (entry.get("year") or entry.get("note")):
            gate_errors.append(f"BibTeX {key} missing year/note")
        source = valid_sources.get(entry.get("source_id", ""))
        if source is None:
            gate_errors.append(f"BibTeX {key} missing corpus provenance")
        else:
            if entry.get("title") != str(source.get("title")):
                gate_errors.append(f"BibTeX {key} title does not match corpus")
            if entry.get("year") != str(source.get("year")):
                gate_errors.append(f"BibTeX {key} year does not match corpus")
            if not (
                entry.get("url") == str(source.get("url"))
                or entry.get("doi") == str(source.get("url", "")).removeprefix("https://doi.org/")
            ):
                gate_errors.append(f"BibTeX {key} URL/DOI does not match corpus")
    gates[GATE_NAMES[4]] = {"passed": not gate_errors, "errors": gate_errors}

    for gate_name, result in gates.items():
        failures.extend(f"{gate_name}: {error}" for error in result["errors"])
    passed = sum(result["passed"] for result in gates.values())
    return {
        "referee_score": passed / len(GATE_NAMES),
        "hard_failure_count": len(failures),
        "failure_signature": failures,
        "gates": gates,
        "passed": not failures,
        "status": "HUMAN_REVIEW_WAIT" if not failures else "REVISION_REQUIRED",
    }


def _claim_ledger(state: dict[str, Any]) -> dict[str, Any]:
    witness_ids = sorted(state["witnesses"])
    terminal = next(
        row for row in state["discovery"].values() if row["record_type"] == "terminal_summary"
    )
    claims = [
        {
            "claim_id": f"C{index:02d}",
            "claim": f"Exact witness {witness_id} passed its stated premise and counterexample.",
            "binding": {
                "artifact_type": "witness_id",
                "artifact_id": witness_id,
                "field": "passed",
                "expected_value": True,
            },
        }
        for index, witness_id in enumerate(witness_ids, start=1)
    ]
    claims.extend(
        [
            {
                "claim_id": "C07",
                "claim": "CAR-PRISM follow-up is 15.3 months in the benchmark registry.",
                "binding": {
                    "artifact_type": "cohort_id",
                    "artifact_id": "car-prism-hrsmm-mrd",
                    "field": "median_followup_months",
                    "expected_value": 15.3,
                },
            },
            {
                "claim_id": "C08",
                "claim": "The verified discovery ledger terminates at human review.",
                "binding": {
                    "artifact_type": "ledger_entry_sha256",
                    "artifact_id": terminal["entry_sha256"],
                    "field": "status",
                    "expected_value": "HUMAN_REVIEW_WAIT",
                },
            },
            {
                "claim_id": "C09",
                "claim": "The W06 identifiability question remains an open math problem.",
                "binding": {
                    "artifact_type": "problem_id",
                    "artifact_id": "MATH-W06-IDENTIFIABILITY",
                    "field": "status",
                    "expected_value": "OPEN_MATH_PROBLEM",
                },
            },
            {
                "claim_id": "C10",
                "claim": "The corpus records the final CheckMate 067 analysis in 2024.",
                "binding": {
                    "artifact_type": "source_id",
                    "artifact_id": "checkmate067-10yr-nejm-2024",
                    "field": "year",
                    "expected_value": 2024,
                },
            },
        ]
    )
    return {
        "schema_version": 1,
        "epistemic_tag": "MATHEMATICAL_HYPOTHESIS_ONLY",
        "status": "HUMAN_REVIEW_WAIT",
        "claims": claims,
    }


def _markdown() -> str:
    return """# Coupled Mathematical Lenses for Oncology Evidence

> **Boundary:** MATHEMATICAL_HYPOTHESIS_ONLY. HUMAN_REVIEW_WAIT. This computational
> perspective is literature synthesis and descriptive modeling, not medical advice.

## Verified premises

- [C01] Premise W01: competition and resistance cost are required for the worked
  continuous-control versus adaptive-control separation.
- [C02] Premise W02: independent per-cell escape with stated burden and mutation rate
  yields the exact burden-scaling bound.
- [C03] Premise W03: target escape is orthogonal only at the stated zero-correlation
  premise; shared cross-resistance changes the bound.
- [C04] Premise W04: the Hill-balance example fixes its TME drag and burden points and
  does not identify a clinical schedule.
- [C05] Premise W05: assay limits bound detectable fractions, not eradication or cure.
- [C06] Premise W06: a plateau and a no-cure decay can match at short follow-up.

## Alternative-lens synthesis

[C07] CAR-PRISM is recorded with 15.3 months median follow-up and MRD sensitivity, so
MRD negativity is not mature OS/PFS evidence [source:car-prism-cilta-hr-smm-2026]
(NCT05767359). The < 4 KM landmark null fit rule prevents an underidentified tail from
becoming a cure-fraction estimate. [C09] The corresponding W06 problem therefore remains
open.

The burden lens couples W02 and W03: early burden reduction may lower the opportunity
for escape, while correlated dual-target resistance can erase an independence benefit.
The exposure-costed W01 lens treats adaptive control as a conditional model hypothesis,
not a patient schedule. The W04 lens records the `high_tme_solid` failure regime and
contrasts bulky disease with adjuvant or neoadjuvant signals without importing hematologic
doses into solid tumors.

## Negative controls, sentinels, and limitations

The verified benchmark reports 5/5 negative controls under its promoted classifier.
All clinical sentinels remain open: S1 IMCODE003, S2 MonumenTAL-6, S3 LOTIS-5, S4
CAR-PRISM mature follow-up, S5 GIANT, S6 satri-cel cure fraction, S7 metastatic hard-solid
cures, and S8 solid dual-antigen CAR-T Results. Software cannot close them.

[C08] The discovery chain terminates at HUMAN_REVIEW_WAIT. [C10] The 2024 final
CheckMate 067 analysis supplies a mature contrast [source:checkmate067-10yr-nejm-2024]
(NCT01844505), while the GBM control remains an explicitly non-curative comparator
[source:stupp-5yr-lancetoncol-2009] (NCT00006353). These summary-level models do not
replace patient-level survival analysis, causal inference, prospective validation, or
clinical review.
"""


def _latex() -> str:
    return r"""\documentclass{article}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{amsmath}
\title{Coupled Mathematical Lenses for Oncology Evidence}
\begin{document}
\maketitle
\paragraph{Boundary.} \texttt{MATHEMATICAL\_HYPOTHESIS\_ONLY}; \texttt{HUMAN\_REVIEW\_WAIT};
not medical advice.
\section{Premises}
[C01] Premise W01: competition and resistance cost condition adaptive-control claims.
[C02] Premise W02: burden and per-cell escape are fixed model premises.
[C03] Premise W03: orthogonality is tested against correlated cross-resistance.
[C04] Premise W04: a Hill-balance example tests TME burden walls.
[C05] Premise W05: MRD detection is not eradication.
[C06] Premise W06: short follow-up does not identify a cure tail.
\section{Evidence and limitations}
[C07] CAR-PRISM (NCT05767359) remains short-follow-up MRD evidence
\cite{CarPrism2026}. The $< 4$ KM landmark null fit rule remains binding. [C09] The W06
identifiability problem is open. The \texttt{high\_tme\_solid} regime fails, and the
benchmark reports 5/5 negative controls. Sentinels S1, S2, S3, S4, S5, S6, S7, and S8
remain open.
[C08] The verified chain stops at \texttt{HUMAN\_REVIEW\_WAIT}. [C10] Mature melanoma
evidence \cite{CheckMate0672024} is contrasted with non-curative GBM evidence
\cite{Stupp2009}. No clinical inference is automated.
\bibliographystyle{plain}
\bibliography{references}
\end{document}
"""


def _bibtex(state: dict[str, Any]) -> str:
    rows = (
        ("CarPrism2026", "car-prism-cilta-hr-smm-2026"),
        ("CheckMate0672024", "checkmate067-10yr-nejm-2024"),
        ("Stupp2009", "stupp-5yr-lancetoncol-2009"),
    )
    blocks = []
    for key, source_id in rows:
        source = state["sources"][source_id]
        blocks.append(
            "\n".join(
                [
                    f"@article{{{key},",
                    f"  title = {{{source['title']}}},",
                    f"  year = {{{source['year']}}},",
                    f"  url = {{{source['url']}}},",
                    f"  source_id = {{{source_id}}}",
                    "}",
                ]
            )
        )
    return "\n\n".join(blocks) + "\n"


def _artifact_sha(md: str, tex: str, bib: str, claims: dict[str, Any]) -> str:
    return _sha256(canonical_json({"md": md, "tex": tex, "bib": bib, "claims": claims}))


def run_rsi_refinement(root: Path | None = None) -> dict[str, Any]:
    """Run four deterministic drafts with a monotone mechanical-referee ratchet."""
    base = root or ROOT
    state = _load_state(base)
    claims = _claim_ledger(state)
    final_md = _markdown()
    final_tex = _latex()
    final_bib = _bibtex(state)
    all_tags = " ".join(f"[C{index:02d}]" for index in range(1, 11))
    candidates = (
        ("# Raw outline\n\n[C01] An unbound claim.\n", "", "", {"claims": []}),
        (f"# Grounded claim inventory\n\n{all_tags}\n", "", "", claims),
        (final_md, "", final_bib, claims),
        (final_md, final_tex, final_bib, claims),
    )
    ledger: list[dict[str, Any]] = []
    previous_hash = GENESIS_HASH
    previous_score = -1.0
    for index, (version, candidate) in enumerate(zip(ROUND_NAMES, candidates, strict=True)):
        md, tex, bib, candidate_claims = candidate
        audit = audit_manuscript_draft(
            md,
            tex,
            bib,
            candidate_claims,
            root=base,
            state=state,
        )
        if audit["referee_score"] <= previous_score:
            raise RefereeFailure("RSI referee score failed monotone ratchet")
        previous_score = audit["referee_score"]
        body = {
            "record_type": "rsi_round",
            "round_index": index,
            "version": version,
            "prev_entry_sha256": previous_hash,
            "artifact_sha256": _artifact_sha(md, tex, bib, candidate_claims),
            "referee_score": audit["referee_score"],
            "hard_failure_count": audit["hard_failure_count"],
            "failure_signature": audit["failure_signature"],
            "verdict": "PASS" if audit["passed"] else "REVISION_REQUIRED",
        }
        entry = {**body, "entry_sha256": _entry_hash(body)}
        ledger.append(entry)
        previous_hash = entry["entry_sha256"]

    final_audit = audit_manuscript_draft(
        final_md, final_tex, final_bib, claims, root=base, state=state
    )
    if not final_audit["passed"] or final_audit["referee_score"] != 1.0:
        raise RefereeFailure(
            f"Final manuscript did not converge: {final_audit['failure_signature']}"
        )
    terminal_body = {
        "record_type": "terminal_summary",
        "prev_entry_sha256": previous_hash,
        "rounds_completed": len(ledger),
        "final_referee_score": final_audit["referee_score"],
        "hard_failure_count": final_audit["hard_failure_count"],
        "final_artifact_sha256": _artifact_sha(final_md, final_tex, final_bib, claims),
        "status": "HUMAN_REVIEW_WAIT",
    }
    terminal = {**terminal_body, "entry_sha256": _entry_hash(terminal_body)}
    return {
        "manuscript_md": final_md,
        "manuscript_tex": final_tex,
        "references_bib": final_bib,
        "claim_ledger": claims,
        "ledger": [*ledger, terminal],
        "referee": final_audit,
        "status": "HUMAN_REVIEW_WAIT",
    }


def serialize_rsi_ledger(bundle: dict[str, Any]) -> str:
    return "\n".join(canonical_json(row) for row in bundle["ledger"]) + "\n"


def verify_rsi_ledger_text(text: str, fresh_bundle: dict[str, Any]) -> dict[str, Any]:
    rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    if len(rows) != len(ROUND_NAMES) + 1:
        raise RefereeFailure("RSI ledger row count mismatch")
    previous_hash = GENESIS_HASH
    previous_score = -1.0
    for index, row in enumerate(rows):
        if row.get("prev_entry_sha256") != previous_hash:
            raise RefereeFailure(f"RSI ledger row {index} hash chain mismatch")
        if row.get("entry_sha256") != _entry_hash(row):
            raise RefereeFailure(f"RSI ledger row {index} entry hash mismatch")
        if row.get("record_type") == "rsi_round":
            if row.get("round_index") != index or row.get("version") != ROUND_NAMES[index]:
                raise RefereeFailure(f"RSI ledger row {index} schedule mismatch")
            if float(row.get("referee_score", -1.0)) <= previous_score:
                raise RefereeFailure(f"RSI ledger row {index} violates monotone ratchet")
            previous_score = float(row["referee_score"])
        elif index != len(rows) - 1 or row.get("record_type") != "terminal_summary":
            raise RefereeFailure(f"RSI ledger row {index} record type mismatch")
        previous_hash = str(row["entry_sha256"])
    expected = serialize_rsi_ledger(fresh_bundle)
    if text != expected:
        raise RefereeFailure("RSI ledger differs from independent deterministic replay")
    terminal = rows[-1]
    if terminal.get("status") != "HUMAN_REVIEW_WAIT" or terminal.get("hard_failure_count") != 0:
        raise RefereeFailure("RSI terminal verdict is not a zero-failure human-review stop")
    return {
        "replay_ok": True,
        "entries_verified": len(rows),
        "chain_tail_sha256": previous_hash,
        "referee_score": terminal["final_referee_score"],
        "hard_failure_count": terminal["hard_failure_count"],
        "max_abs_diff": 0.0,
        "status": terminal["status"],
    }
