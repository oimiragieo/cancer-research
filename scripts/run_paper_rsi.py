"""Build, publish, or verify the deterministic alternative-lens RSI manuscript."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.paper_math_miner import canonical_json  # noqa: E402
from algorithms.paper_rsi_synthesizer import (  # noqa: E402
    audit_manuscript_draft,
    run_rsi_refinement,
    serialize_rsi_ledger,
    verify_rsi_ledger_text,
)

from scripts._transactional_outputs import publish_text_outputs  # noqa: E402


def _paths(root: Path) -> dict[str, Path]:
    paper = root / "docs" / "research" / "papers"
    return {
        "manuscript_md": paper / "alternative_lens_perspective.md",
        "manuscript_tex": paper / "alternative_lens_perspective.tex",
        "references_bib": paper / "references.bib",
        "claim_ledger": paper / "claim_ledger.json",
        "ledger": root / "results" / "paper_rsi_ledger.jsonl",
    }


def _outputs(bundle: dict[str, Any], root: Path) -> dict[Path, str]:
    paths = _paths(root)
    return {
        paths["manuscript_md"]: bundle["manuscript_md"],
        paths["manuscript_tex"]: bundle["manuscript_tex"],
        paths["references_bib"]: bundle["references_bib"],
        paths["claim_ledger"]: json.dumps(bundle["claim_ledger"], indent=2, sort_keys=True) + "\n",
        paths["ledger"]: serialize_rsi_ledger(bundle),
    }


def write_outputs(bundle: dict[str, Any], *, root: Path = ROOT, rebuild: bool) -> None:
    paths = _paths(root)
    outputs = _outputs(bundle, root)

    def verify_staged(staged: dict[Path, Path]) -> None:
        claims = json.loads(staged[paths["claim_ledger"]].read_text(encoding="utf-8"))
        audit = audit_manuscript_draft(
            staged[paths["manuscript_md"]].read_text(encoding="utf-8"),
            staged[paths["manuscript_tex"]].read_text(encoding="utf-8"),
            staged[paths["references_bib"]].read_text(encoding="utf-8"),
            claims,
            root=root,
        )
        if not audit["passed"]:
            raise RuntimeError(
                f"Staged RSI manuscript failed referee: {audit['failure_signature']}"
            )
        verify_rsi_ledger_text(staged[paths["ledger"]].read_text(encoding="utf-8"), bundle)

    publish_text_outputs(
        outputs,
        rebuild=rebuild,
        staging_root=root,
        verify_staged=verify_staged,
    )


def verify_outputs(root: Path = ROOT) -> dict[str, Any]:
    fresh = run_rsi_refinement(root)
    paths = _paths(root)
    expected = _outputs(fresh, root)
    for path, text in expected.items():
        if not path.exists():
            raise FileNotFoundError(path)
        if path.read_text(encoding="utf-8") != text:
            raise RuntimeError(f"Published RSI artifact differs from deterministic replay: {path}")
    receipt = verify_rsi_ledger_text(paths["ledger"].read_text(encoding="utf-8"), fresh)
    receipt["artifact_sha256"] = {
        path.name: hashlib.sha256(text.encode("utf-8")).hexdigest()
        for path, text in expected.items()
    }
    receipt["exact_artifact_parity"] = True
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-outputs", action="store_true")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.rebuild and not args.write_outputs:
            parser.error("--rebuild requires --write-outputs")
        if args.verify and args.write_outputs:
            parser.error("--verify and --write-outputs are mutually exclusive")
        if args.verify:
            result = verify_outputs(ROOT)
        else:
            bundle = run_rsi_refinement(ROOT)
            if args.write_outputs:
                write_outputs(bundle, root=ROOT, rebuild=args.rebuild)
            result = {
                "referee_score": bundle["referee"]["referee_score"],
                "hard_failure_count": bundle["referee"]["hard_failure_count"],
                "rounds": len(bundle["ledger"]) - 1,
                "status": bundle["status"],
                "ledger_sha256": hashlib.sha256(
                    serialize_rsi_ledger(bundle).encode("utf-8")
                ).hexdigest(),
                "claim_ledger_sha256": hashlib.sha256(
                    canonical_json(bundle["claim_ledger"]).encode("utf-8")
                ).hexdigest(),
            }
        if args.json:
            print(json.dumps(result, indent=2, sort_keys=True))
        else:
            print(
                "PAPER_RSI_OK "
                f"score={result['referee_score']} failures={result['hard_failure_count']} "
                f"status={result['status']}"
            )
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"PAPER_RSI_FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
