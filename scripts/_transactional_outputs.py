"""Small staged multi-file publisher with rollback on replace failure."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path


def publish_text_outputs(
    outputs: Mapping[Path, str],
    *,
    rebuild: bool,
    staging_root: Path,
    verify_staged: Callable[[Mapping[Path, Path]], None],
) -> None:
    """Stage and verify every output, then replace each destination with rollback."""
    destinations = tuple(outputs)
    existing = [str(path) for path in destinations if path.exists()]
    if existing and not rebuild:
        raise FileExistsError(
            "Refusing to overwrite existing output(s) without --rebuild: " + ", ".join(existing)
        )

    staging_root.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(tempfile.mkdtemp(prefix=".paper-stage-", dir=staging_root))
    staged: dict[Path, Path] = {}
    backups: dict[Path, Path | None] = {}
    replaced: list[Path] = []
    rollback_clean = True
    try:
        for index, (destination, text) in enumerate(outputs.items()):
            destination.parent.mkdir(parents=True, exist_ok=True)
            staged_path = stage_dir / f"{index:02d}-{destination.name}"
            staged_path.write_text(text, encoding="utf-8", newline="\n")
            staged[destination] = staged_path
        verify_staged(staged)

        for index, destination in enumerate(destinations):
            if destination.exists():
                backup = stage_dir / f"{index:02d}-{destination.name}.bak"
                backup.write_bytes(destination.read_bytes())
                backups[destination] = backup
            else:
                backups[destination] = None

        try:
            for destination in destinations:
                os.replace(staged[destination], destination)
                replaced.append(destination)
        except BaseException:
            for destination in reversed(replaced):
                backup = backups[destination]
                try:
                    if backup is None:
                        destination.unlink(missing_ok=True)
                    else:
                        try:
                            os.replace(backup, destination)
                        except OSError:
                            destination.write_bytes(backup.read_bytes())
                except OSError:
                    rollback_clean = False
            raise
    finally:
        if rollback_clean:
            shutil.rmtree(stage_dir, ignore_errors=True)
