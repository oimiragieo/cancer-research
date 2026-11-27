"""Deterministic mathematical-signal mining for oncology evidence and paper text.

The miner is descriptive only. Problem cards are tagged
``MATHEMATICAL_HYPOTHESIS_ONLY`` and never prescribe treatment or dosing.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
SUPPORTED_PAPER_SUFFIXES = frozenset({".md", ".txt", ".tex"})
MAX_EXTRACTED_SIGNALS_PER_CARD = 12

PROBLEM_CLASSES: dict[str, dict[str, Any]] = {
    "IDENTIFIABILITY_LANDMARK_GAP": {
        "problem_id": "MATH-W06-IDENTIFIABILITY",
        "title": "Survival-tail identifiability below the landmark floor",
        "clinical_leverage": 5,
        "mathematical_tractability": 4,
        "recommended_skills": ["scikit-survival", "statistical-power", "sympy"],
        "formal_math_question": (
            "Which cure-fraction and no-cure survival models remain observationally "
            "indistinguishable under the available KM landmarks and follow-up horizon?"
        ),
        "falsification_criterion": (
            "Reject the flag if at least four independent KM points over at least 36 months "
            "identify the tail and raw proportions are not treated as KM estimates."
        ),
    },
    "MRD_DETECTION_INVERSION": {
        "problem_id": "MATH-W05-MRD-INVERSION",
        "title": "MRD detection-limit inversion versus mature survival",
        "clinical_leverage": 5,
        "mathematical_tractability": 5,
        "recommended_skills": ["uncertainty-and-units", "statistical-power", "sympy"],
        "formal_math_question": (
            "What residual-cell and regrowth ranges remain compatible with an MRD-negative "
            "assay result before mature OS or PFS is observed?"
        ),
        "falsification_criterion": (
            "Reject the flag when assay sensitivity, denominator, timepoint, and mature "
            "multi-year OS or PFS are all available for the same cohort."
        ),
    },
    "BULKY_ESCAPE_CROSS_RESISTANCE": {
        "problem_id": "MATH-W02-W03-ESCAPE",
        "title": "Burden-scaled escape under correlated target resistance",
        "clinical_leverage": 5,
        "mathematical_tractability": 4,
        "recommended_skills": ["sympy", "depmap", "statistical-power"],
        "formal_math_question": (
            "How do initial burden, per-cell escape probability, and cross-resistance "
            "correlation bound failure for one or two targets?"
        ),
        "falsification_criterion": (
            "Reject the flag if measured clonal escape and target-dependence data exclude a "
            "burden or cross-resistance contribution within stated uncertainty."
        ),
    },
    "COMPETITIVE_RELEASE_DOSING": {
        "problem_id": "MATH-W01-COMPETITIVE-RELEASE",
        "title": "Competitive release under continuous versus adaptive control",
        "clinical_leverage": 4,
        "mathematical_tractability": 5,
        "recommended_skills": ["sympy", "uncertainty-and-units", "statistical-power"],
        "formal_math_question": (
            "Under which competition and resistance-cost premises can adaptive scheduling "
            "reduce resistant mass relative to continuous maximum-tolerated control?"
        ),
        "falsification_criterion": (
            "Reject the mechanism when fitted competition is absent or prospective schedules "
            "show no resistant-burden separation under a prespecified model."
        ),
    },
    "TME_BARRIER_IMMUNE_EXHAUSTION": {
        "problem_id": "MATH-W04-TME-BARRIER",
        "title": "TME barrier and immune-exhaustion burden wall",
        "clinical_leverage": 5,
        "mathematical_tractability": 3,
        "recommended_skills": ["arbor", "depmap", "uncertainty-and-units"],
        "formal_math_question": (
            "Can a burden-dependent priming-versus-exhaustion model explain divergent "
            "solid-tumor immune signals without extrapolating hematologic doses?"
        ),
        "falsification_criterion": (
            "Reject the flag if burden-stratified data show no TME or exhaustion interaction "
            "and the adjuvant-versus-bulky contrast disappears."
        ),
    },
    "EXPLICIT_EQUATION_FOR_SYMBOLIC_AUDIT": {
        "problem_id": "MATH-EXPLICIT-SYMBOLIC-AUDIT",
        "title": "Explicit equation requiring symbolic and dimensional audit",
        "clinical_leverage": 3,
        "mathematical_tractability": 5,
        "recommended_skills": ["sympy", "uncertainty-and-units"],
        "formal_math_question": (
            "Are the stated equations dimensionally consistent, symbolically reducible, and "
            "compatible with exact Fraction witnesses at their claimed boundaries?"
        ),
        "falsification_criterion": (
            "Close the flag only after symbols, units, domains, equilibria, and boundary "
            "counterexamples pass an exact reproducible audit."
        ),
    },
}

_SIGNAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "latex_equation",
        re.compile(
            r"\\begin\{(?:equation\*?|align\*?)\}.*?"
            r"\\end\{(?:equation\*?|align\*?)\}",
            re.DOTALL,
        ),
    ),
    ("latex_equation", re.compile(r"\$\$(.+?)\$\$", re.DOTALL)),
    (
        "latex_equation",
        re.compile(r"(?<!\\)(?<!\$)\$(?!\$|\s)(.+?)(?<!\s)(?<!\\)\$(?!\$|\d)", re.DOTALL),
    ),
    (
        "ode_or_dynamical_term",
        re.compile(
            r"\b(?:d[NET]/dt|Hill|Gompertz|logistic|Lotka[- ]Volterra|Goldie[- ]Coldman|"
            r"PK[- ]?PD|AUC|EC50|TMDD|t1/2|clearance)\b|"
            r"\\frac\s*\{d[^{}]+\}\s*\{dt\}",
            re.IGNORECASE,
        ),
    ),
    (
        "survival_statistic",
        re.compile(
            r"\b(?:HR\s*[=:]?\s*\d+(?:\.\d+)?|95\s*%\s*CI|"
            r"p\s*[<=>]\s*0?\.\d+|m(?:OS|PFS|DFS)\s*[=:]?\s*\d+(?:\.\d+)?|"
            r"\d+(?:\.\d+)?[- ]year\s+(?:OS|PFS|DFS|EFS)|\d+\s*/\s*\d+)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "mrd_threshold",
        re.compile(
            r"\bMRD\b.{0,80}?(?:10\s*\^\s*\{?-?[456]\}?|10[-−][456]|"
            r"sensitiv(?:ity|e)|assay)|(?:10\s*\^\s*\{?-?[456]\}?|10[-−][456]).{0,80}?\bMRD\b",
            re.IGNORECASE,
        ),
    ),
    (
        "sample_and_followup",
        re.compile(
            r"\b(?:n\s*=\s*\d+|(?:median\s+)?follow[- ]?up(?:\s+of|\s*[=:])?\s*"
            r"\d+(?:\.\d+)?\s*(?:months?|mos?|years?|yrs?))\b",
            re.IGNORECASE,
        ),
    ),
)


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _snippet(text: str, start: int, end: int, width: int = 220) -> str:
    left = max(0, start - width // 3)
    right = min(len(text), end + 2 * width // 3)
    return re.sub(r"\s+", " ", text[left:right]).strip()[:width]


def _doi_from_url(url: str | None) -> str | None:
    if not url:
        return None
    match = re.search(r"doi\.org/(10\.\d{4,9}/[^?#\s]+)", url, re.IGNORECASE)
    return match.group(1) if match else None


def _provenance(**values: str | None) -> dict[str, str | None]:
    return {
        "source_id": values.get("source_id"),
        "cohort_id": values.get("cohort_id"),
        "file_path": values.get("file_path"),
        "nct_id": values.get("nct_id"),
        "url": values.get("url"),
        "doi": values.get("doi") or _doi_from_url(values.get("url")),
    }


def _is_plausible_inline_latex(inner: str) -> bool:
    """Reject currency ranges/prose spans accidentally bounded by dollar signs."""
    stripped = inner.strip()
    if not stripped or len(stripped) > 240:
        return False
    # Reject trailing/leading binary operators typical of split currency spans ('$10-$20').
    if stripped[-1] in "+-*/" or stripped[0] in "+*/":
        return False
    # Reject bare numbers or compact currency amounts ('$10m', '$20.5k', '$10-20').
    if re.fullmatch(
        r"\d+(?:\.\d+)?[kKmMbB]?(?:\s*[-–+]\s*\d+(?:\.\d+)?[kKmMbB]?)?",
        stripped,
    ):
        return False
    if re.search(r"[=^_\\<>]|\\frac|\\sum|\\int|[A-Za-z]\([^)]*\)", stripped):
        return True
    # Allow compact algebraic expressions combining variable letters and operators (e.g. 'a+b').
    if (
        re.fullmatch(r"[A-Za-z0-9+\-*/().]+", stripped)
        and re.search(r"[A-Za-z]", stripped)
        and re.search(r"[+\-*/()]", stripped)
        and not re.fullmatch(r"\d+(?:\.\d+)?[kKmMbB][+\-*/]\d*(?:\.\d+)?[kKmMbB]?", stripped)
    ):
        return True
    return False


def extract_math_signals(text: str, provenance: dict[str, str | None]) -> list[dict[str, Any]]:
    """Extract deterministic, typed signals with exact record/file provenance."""
    found: dict[tuple[str, str], dict[str, Any]] = {}
    for signal_type, pattern in _SIGNAL_PATTERNS:
        for match in pattern.finditer(text):
            if (
                signal_type == "latex_equation"
                and match.group(0).startswith("$")
                and not match.group(0).startswith("$$")
                and not _is_plausible_inline_latex(match.group(1))
            ):
                continue
            snippet = _snippet(text, match.start(), match.end())
            key = (signal_type, snippet)
            found[key] = {
                "signal_type": signal_type,
                **provenance,
                "snippet": snippet,
            }
    return [found[key] for key in sorted(found)]


def _source_text(source: dict[str, Any]) -> str:
    return " | ".join(
        [
            str(source.get("title", "")),
            str(source.get("summary", "")),
            " ".join(str(topic) for topic in source.get("topics", [])),
        ]
    )


def _cohort_text(cohort: dict[str, Any]) -> str:
    landmark_text = " ".join(
        f"{row.get('month')} months {row.get('survival')} {row.get('statistic_type')}"
        for row in cohort.get("landmarks", [])
    )
    return " | ".join(
        [
            str(cohort.get("indication", "")),
            str(cohort.get("modality", "")),
            str(cohort.get("endpoint", "")),
            str(cohort.get("provenance_note", "")),
            str(cohort.get("assay_sensitivity", "")),
            f"n={cohort.get('n_patients')}",
            f"follow-up {cohort.get('median_followup_months')} months",
            landmark_text,
        ]
    )


def _record_classes(record: dict[str, Any]) -> set[str]:
    text = str(record["text"])
    lower = text.lower()
    classes: set[str] = set()
    cohort = record.get("cohort")
    signals = record["signals"]

    if cohort is not None:
        km_count = sum(
            row.get("statistic_type") in {"km_estimate", "km_median"}
            for row in cohort.get("landmarks", [])
        )
        raw_mixed = any(
            row.get("statistic_type") == "raw_proportion" for row in cohort.get("landmarks", [])
        )
        if km_count < 4 or float(cohort.get("median_followup_months", 0.0)) < 36 or raw_mixed:
            classes.add("IDENTIFIABILITY_LANDMARK_GAP")
        if cohort.get("endpoint") == "MRD" and (
            float(cohort.get("median_followup_months", 0.0)) < 36
            or not re.search(r"\b(?:OS|PFS)\b", text)
        ):
            classes.add("MRD_DETECTION_INVERSION")
        solid_immune = cohort.get("tumor_class") == "solid" and re.search(
            r"car[- ]?t|immune|checkpoint|vaccine|nivo|pembro", lower
        )
        if solid_immune and re.search(r"bulky|adjuvant|neoadjuvant|tme|escape|failure", lower):
            classes.add("TME_BARRIER_IMMUNE_EXHAUSTION")
    else:
        survival_count = sum(s["signal_type"] == "survival_statistic" for s in signals)
        followups = [
            float(value)
            for value in re.findall(
                r"follow[- ]?up.{0,12}?(\d+(?:\.\d+)?)\s*(?:months?|mos?)", lower
            )
        ]
        if survival_count and (survival_count < 4 or (followups and max(followups) < 36)):
            classes.add("IDENTIFIABILITY_LANDMARK_GAP")
        if "mrd" in lower and not re.search(r"(?:36|4[0-9]|[5-9][0-9])\s*(?:months?|mos?)", lower):
            classes.add("MRD_DETECTION_INVERSION")

    if re.search(r"bulky|high[- ]burden|single[- ]target|dual[- ]target", lower) and re.search(
        r"escape|cross[- ]resistan|resistan|progress", lower
    ):
        classes.add("BULKY_ESCAPE_CROSS_RESISTANCE")
    if re.search(r"continuous|mtd|maximum[- ]tolerated", lower) and re.search(
        r"resistan|progress|adaptive|competitive[- ]release", lower
    ):
        classes.add("COMPETITIVE_RELEASE_DOSING")
    if re.search(r"solid|car[- ]?t|immun", lower) and re.search(
        r"bulky|adjuvant|neoadjuvant|tme|exhaust|failure", lower
    ):
        classes.add("TME_BARRIER_IMMUNE_EXHAUSTION")
    if any(
        signal["signal_type"] in {"latex_equation", "ode_or_dynamical_term"} for signal in signals
    ):
        classes.add("EXPLICIT_EQUATION_FOR_SYMBOLIC_AUDIT")
    return classes


def _make_cards(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_class: dict[str, list[dict[str, Any]]] = {name: [] for name in PROBLEM_CLASSES}
    for record in records:
        for problem_class in _record_classes(record):
            by_class[problem_class].append(record)

    cards: list[dict[str, Any]] = []
    for problem_class, matching in by_class.items():
        if not matching:
            continue
        spec = PROBLEM_CLASSES[problem_class]
        signals = [signal for record in matching for signal in record["signals"]]
        signals.sort(
            key=lambda row: (
                row["signal_type"],
                row.get("source_id") or "",
                row.get("cohort_id") or "",
                row.get("file_path") or "",
                row["snippet"],
            )
        )
        source_ids = sorted(
            {str(record["source_id"]) for record in matching if record.get("source_id")}
        )
        cohort_ids = sorted(
            {str(record["cohort_id"]) for record in matching if record.get("cohort_id")}
        )
        nct_ids = sorted({str(record["nct_id"]) for record in matching if record.get("nct_id")})
        urls = sorted({str(record["url"]) for record in matching if record.get("url")})
        dois = sorted({str(record["doi"]) for record in matching if record.get("doi")})
        evidence_units = (
            len(source_ids)
            + len(cohort_ids)
            + len({str(record["file_path"]) for record in matching if record.get("file_path")})
        )
        evidence_availability = min(5, max(1, evidence_units))
        score = (
            int(spec["clinical_leverage"])
            * int(spec["mathematical_tractability"])
            * evidence_availability
        )
        cards.append(
            {
                "problem_id": spec["problem_id"],
                "problem_class": problem_class,
                "title": spec["title"],
                "priority_score": score,
                "priority_components": {
                    "clinical_leverage": spec["clinical_leverage"],
                    "mathematical_tractability": spec["mathematical_tractability"],
                    "evidence_availability": evidence_availability,
                },
                "provenance": {
                    "source_ids": source_ids,
                    "cohort_ids": cohort_ids,
                    "nct_ids": nct_ids,
                    "urls": urls,
                    "dois": dois,
                },
                "signal_count": len(signals),
                "extracted_signals": signals[:MAX_EXTRACTED_SIGNALS_PER_CARD],
                "formal_math_question": spec["formal_math_question"],
                "recommended_skills": spec["recommended_skills"],
                "falsification_criterion": spec["falsification_criterion"],
                "status": "OPEN_MATH_PROBLEM",
                "epistemic_tag": "MATHEMATICAL_HYPOTHESIS_ONLY",
            }
        )
    return sorted(cards, key=lambda row: (-row["priority_score"], row["problem_id"]))


def _payload(records: list[dict[str, Any]], scan_kind: str) -> dict[str, Any]:
    signals = [signal for record in records for signal in record["signals"]]
    signals.sort(
        key=lambda row: (
            row["signal_type"],
            row.get("source_id") or "",
            row.get("cohort_id") or "",
            row.get("file_path") or "",
            row["snippet"],
        )
    )
    cards = _make_cards(records)
    return {
        "schema_version": 1,
        "scan_kind": scan_kind,
        "priority_formula": (
            "clinical_leverage * mathematical_tractability * evidence_availability; "
            "components are integers 1..5 and evidence availability is capped at 5"
        ),
        "record_count": len(records),
        "signal_count": len(signals),
        "problem_count": len(cards),
        "signals": signals,
        "problem_cards": cards,
        "status": "HUMAN_REVIEW_WAIT",
        "epistemic_tag": "MATHEMATICAL_HYPOTHESIS_ONLY",
    }


def scan_repository(root: Path | None = None) -> dict[str, Any]:
    base = root or ROOT
    sources_data = yaml.safe_load((base / "corpus" / "sources.yaml").read_text(encoding="utf-8"))
    cohorts_data = yaml.safe_load(
        (base / "data" / "clinical_cohorts.yaml").read_text(encoding="utf-8")
    )
    sources = sources_data["sources"]
    source_by_id = {str(row["id"]): row for row in sources}
    records: list[dict[str, Any]] = []
    for source in sources:
        text = _source_text(source)
        nct = next(iter(re.findall(r"NCT\d{8}", text)), None)
        provenance = _provenance(source_id=str(source["id"]), nct_id=nct, url=str(source["url"]))
        records.append(
            {**provenance, "text": text, "signals": extract_math_signals(text, provenance)}
        )
    for cohort in cohorts_data["cohorts"]:
        source = source_by_id[str(cohort["source_id"])]
        text = _cohort_text(cohort)
        doi = next(
            (str(row["doi"]) for row in cohort.get("landmarks", []) if row.get("doi")),
            None,
        )
        provenance = _provenance(
            source_id=str(cohort["source_id"]),
            cohort_id=str(cohort["cohort_id"]),
            nct_id=str(cohort["nct_id"]),
            url=str(source["url"]),
            doi=doi,
        )
        records.append(
            {
                **provenance,
                "text": text,
                "cohort": cohort,
                "signals": extract_math_signals(text, provenance),
            }
        )
    return _payload(records, "repository")


def collect_paper_files(files: Iterable[Path], directories: Iterable[Path]) -> list[Path]:
    paths = {path.resolve() for path in files}
    for directory in directories:
        if not directory.is_dir():
            raise NotADirectoryError(directory)
        dir_matches = [
            path.resolve()
            for path in directory.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_PAPER_SUFFIXES
        ]
        if not dir_matches:
            allowed = ", ".join(sorted(SUPPORTED_PAPER_SUFFIXES))
            raise ValueError(
                f"No supported paper files ({allowed}) found in directory: {directory}"
            )
        paths.update(dir_matches)
    unsupported = sorted(
        path for path in paths if path.suffix.lower() not in SUPPORTED_PAPER_SUFFIXES
    )
    if unsupported:
        raise ValueError(f"Unsupported paper file type: {unsupported[0]}")
    missing = sorted(path for path in paths if not path.is_file())
    if missing:
        raise FileNotFoundError(missing[0])
    if not paths:
        raise ValueError("No supported paper files provided to scan")
    return sorted(paths, key=lambda path: path.as_posix())


def scan_paper_files(paths: Iterable[Path]) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for path in sorted((item.resolve() for item in paths), key=lambda item: item.as_posix()):
        text = path.read_text(encoding="utf-8")
        nct = next(iter(re.findall(r"NCT\d{8}", text)), None)
        doi = next(iter(re.findall(r"10\.\d{4,9}/[^\s}\]]+", text)), None)
        provenance = _provenance(file_path=path.as_posix(), nct_id=nct, doi=doi)
        records.append(
            {**provenance, "text": text, "signals": extract_math_signals(text, provenance)}
        )
    return _payload(records, "paper_files")


def render_problem_queue_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Mathematical Oncology Problem Queue",
        "",
        "> MATHEMATICAL_HYPOTHESIS_ONLY · HUMAN_REVIEW_WAIT · Not medical advice.",
        "",
        f"Deterministic scan: {payload['record_count']} records, "
        f"{payload['signal_count']} signals, {payload['problem_count']} open problem cards.",
        "",
        "Priority score = clinical leverage × mathematical tractability × evidence availability "
        "(each 1–5; availability capped at 5).",
        "",
    ]
    for card in payload["problem_cards"]:
        lines.extend(
            [
                f"## {card['problem_id']} — {card['title']}",
                "",
                f"- Class: `{card['problem_class']}`",
                f"- Priority: `{card['priority_score']}`",
                f"- Signals: `{card['signal_count']}`",
                f"- Sources: {', '.join(card['provenance']['source_ids']) or '(none)'}",
                f"- Cohorts: {', '.join(card['provenance']['cohort_ids']) or '(none)'}",
                f"- Skills: {', '.join(card['recommended_skills'])}",
                "",
                f"**Formal question.** {card['formal_math_question']}",
                "",
                f"**Falsification.** {card['falsification_criterion']}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"
