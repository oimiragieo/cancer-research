"""
Ralph loop tick helper: report status, list next research gaps, suggest Exa queries.
Cancer / oncology cure hill-climb (Hybrid D architecture).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from status import exit_criteria  # noqa: E402

NEXT_QUERIES = [
    "MonumenTAL-6 NCT06208150 ASH 2026 Oral Abstract 0426 full KM medians safety tables Dec 2026",
    "LOTIS-5 NCT04384484 ASH 2026 Oral Abstract 920 full tables OR Blood Lancet paper Dec 2026",
    "CAR-PRISM NCT05767359 mature 24-month MRD plateau update beyond median 15.3mo FU 2026 2027",
    "IMCODE003 NCT05968326 interim DFS OR first readout after ACTIVE_NOT_RECRUITING 2026 2027",
    "GIANT NCT06816927 Stage 1 safety lead-in go no-go decision relatlimab GBM 2026 2027",
    "Satri-cel NCT06857786 CT041-CG4010 expanded cohort 24mo DFS OR randomized gastric 2026 2027",
    "NCT07066995 mesothelin Claudin18.2 dual CAR-T PDAC first patient OR DLT 2026 2027",
    "TG4050 NCT04183166 Phase 2 adjuvant HNSCC immunological readout OR interim DFS 2026 2027",
    "BNT122-01 NCT04486378 CRC autogene cevumeran full DSMB OS tables when published 2026 2027",
    "RedirecTT-1 NCT04586426 NEJM extended FU OR peer OS plateau beyond mFU 12.6mo 2026 2027",
    "GCAR1 NCT07104682 GPNMB CAR-T ASPS expanded cohort OR durability beyond n=1 3mo SD 2026 2027",
    "TNBC personalized neoantigen vaccine randomized OS NCT Results 2026 2027",
    "Zolbetuximab CLDN18.2 mAb vs satri-cel sequencing randomized gastric trial 2026 2027",
]


def main() -> None:
    c = exit_criteria()
    gaps = json.loads((ROOT / "docs" / "gap_register.json").read_text(encoding="utf-8"))
    print("=== CANCER-RESEARCH RALPH TICK ===")
    print(json.dumps(c, indent=2))
    print("\nOpen gaps:")
    for g in gaps.get("open", []) or ["(none)"]:
        if isinstance(g, dict):
            print(f"  - [{g['priority']}] {g['id']}: {g['title']}")
        else:
            print(f"  - {g}")
    print("\nDeferred with evidence:")
    for g in gaps.get("deferred_with_evidence", []):
        print(f"  - {g['id']} -> {g.get('dossier')}")
    print("\nSuggested Exa queries:")
    for q in NEXT_QUERIES:
        print(f"  - {q}")
    print("\nGOAL_MET" if c["goal_met"] else "GOAL_OPEN — continue research")


if __name__ == "__main__":
    main()
