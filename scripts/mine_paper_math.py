"""CLI for deterministic paper mathematical-signal mining."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from algorithms.paper_math_miner import (  # noqa: E402
    canonical_json,
    collect_paper_files,
    render_problem_queue_markdown,
    scan_paper_files,
    scan_repository,
    sha256_text,
)

from scripts._transactional_outputs import publish_text_outputs  # noqa: E402


def _json_text(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def write_outputs(payload: dict[str, Any], *, root: Path = ROOT, rebuild: bool) -> None:
    result_path = root / "results" / "math_problem_queue.json"
    markdown_path = root / "docs" / "research" / "math_problem_queue.md"
    outputs = {
        result_path: _json_text(payload),
        markdown_path: render_problem_queue_markdown(payload),
    }

    def verify_staged(staged: dict[Path, Path]) -> None:
        saved = json.loads(staged[result_path].read_text(encoding="utf-8"))
        if canonical_json(saved) != canonical_json(scan_repository(root)):
            raise RuntimeError("Staged math problem queue failed deterministic replay")
        if staged[markdown_path].read_text(encoding="utf-8") != render_problem_queue_markdown(
            saved
        ):
            raise RuntimeError("Staged math problem Markdown does not match staged JSON")

    publish_text_outputs(
        outputs,
        rebuild=rebuild,
        staging_root=root,
        verify_staged=verify_staged,
    )


def verify_outputs(root: Path = ROOT) -> dict[str, Any]:
    path = root / "results" / "math_problem_queue.json"
    md_path = root / "docs" / "research" / "math_problem_queue.md"
    if not path.exists():
        raise FileNotFoundError(path)
    if not md_path.exists():
        raise FileNotFoundError(md_path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    fresh = scan_repository(root)
    saved_canonical = canonical_json(saved)
    fresh_canonical = canonical_json(fresh)
    if saved_canonical != fresh_canonical:
        raise RuntimeError(
            "Committed math_problem_queue.json differs from a fresh deterministic run"
        )
    expected_md = render_problem_queue_markdown(fresh)
    if md_path.read_text(encoding="utf-8") != expected_md:
        raise RuntimeError("Committed math_problem_queue.md differs from a fresh deterministic run")
    saved_sha = sha256_text(saved_canonical)
    return {
        "verified": True,
        "sha256": saved_sha,
        "markdown_sha256": sha256_text(expected_md),
        "exact_sha256_parity": saved_sha == sha256_text(fresh_canonical),
        "max_diff": 0.0,
        "problem_count": fresh["problem_count"],
        "signal_count": fresh["signal_count"],
        "status": fresh["status"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper-file", action="append", type=Path, default=[])
    parser.add_argument("--paper-dir", action="append", type=Path, default=[])
    parser.add_argument("--write-outputs", action="store_true")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        external = bool(args.paper_file or args.paper_dir)
        if external and (args.write_outputs or args.verify):
            parser.error("--write-outputs/--verify operate on the repository scan only")
        if args.rebuild and not args.write_outputs:
            parser.error("--rebuild requires --write-outputs")
        if args.verify and args.write_outputs:
            parser.error("--verify and --write-outputs are mutually exclusive")

        if external:
            paths = collect_paper_files(args.paper_file, args.paper_dir)
            payload = scan_paper_files(paths)
            result: dict[str, Any] = payload
        elif args.verify:
            result = verify_outputs(ROOT)
        else:
            payload = scan_repository(ROOT)
            if args.write_outputs:
                write_outputs(payload, root=ROOT, rebuild=args.rebuild)
            result = payload
        if args.json:
            print(json.dumps(result, indent=2, sort_keys=True))
        else:
            print(
                "MATH_MINER_OK "
                f"problems={result.get('problem_count')} signals={result.get('signal_count')} "
                f"status={result.get('status')}"
            )
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"MATH_MINER_FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
