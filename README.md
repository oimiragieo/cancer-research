# Cancer Research — Open-Source Oncology Evidence Registry & Mathematical Modeling Workbench

An open-source, reproducible **clinical oncology evidence tracker** and **mathematical oncology verification workbench** focused on durable survival signals, statistical identifiability discipline, and resistance-escape dynamics across hard solid tumors (`PDAC`, `GBM`, `mTNBC`, `CLDN18.2+ gastric`) and hematologic malignancies.

> **Medical & Safety Boundary:** Literature synthesis, descriptive summary-landmark survival modeling, and within-model mathematical sensitivity analysis only. **Not** medical advice. **Not** personalized dosing. **Not** DIY gene therapy, drug synthesis, or wet-lab protocols. All model outputs are explicitly tagged `MATHEMATICAL_HYPOTHESIS_ONLY` / `HUMAN_REVIEW_WAIT`.

---

## Architecture (Hybrid D v2)

```mermaid
flowchart LR
    A["ClinicalTrials.gov v2 + Peer Literature"] --> B["corpus/sources.yaml (215 Sources)"]
    B --> C["data/clinical_cohorts.yaml (18 Cohorts w/ Per-Landmark Source URLs)"]
    C --> D["algorithms/cure_fraction.py (BIC Mixture Curve Fit & Maturity)"]
    E["algorithms/oncology_witnesses.py (6 Exact Fraction Witnesses W01-W06)"] --> F["algorithms/verified_loop.py (Trusted Manifest + Hash-Chained <1e-12 Replay)"]
    G["algorithms/evolutionary_control.py (LV Sensitivity + Goldie-Coldman + Timing ODE)"] --> F
    H["algorithms/oncology_escape_graph.py (Heuristic Escape-Axis Coverage)"] --> F
    D --> F
    F --> I["results/discovery_ledger.jsonl + results/trusted_manifest.json"]
    F --> J["docs/research/mathematical_insights_report.md (HUMAN_REVIEW_WAIT)"]
```

### Core Oncology Modules (Pure Python Stdlib + PyYAML — Tested on Ubuntu & Windows, Python 3.11 & 3.12)

| Component | Path | Purpose |
|---|---|---|
| **Evidence Corpus** | `corpus/sources.yaml` | `215` curated clinical/mechanistic entries + banked negative checks (`scripts/validate_corpus.py`) |
| **Clinical Benchmark Cohorts** | `data/clinical_cohorts.yaml` | `18` cohorts (in-repo `calibration` / `heldout` / `negative_control` splits) with per-landmark primary-source URL (DOI where available), `statistic_type` (`km_estimate` / `km_median` / `raw_proportion`), and `sample_basis` (`scripts/validate_cohorts.py`) |
| **Exact Rational Witnesses** | `algorithms/oncology_witnesses.py` | `6/6` exact `fractions.Fraction` bounds & worked counterexamples (`W01`–`W06`) |
| **Within-Model Evolutionary Control** | `algorithms/evolutionary_control.py` | Exact-horizon RK4 Lotka–Volterra competition (with explicit `2x` dual-agent burden), Goldie–Coldman scaling, and neoadjuvant vs. bulky tumor–immune exhaustion sensitivity ODE |
| **Descriptive Curve-Fit & Maturity** | `algorithms/cure_fraction.py` | Penalized-BIC Boag/Weibull descriptive curve fit requiring `>= 4` independent KM landmarks (`>= 24 mo` span, `>= 36 mo` FU, `n >= 30`), returning `null` on underdetermined/surrogate/raw-proportion cohorts |
| **Heuristic Escape-Axis Coverage** | `algorithms/oncology_escape_graph.py` | 8-axis oncology escape bottleneck-penalized heuristic coverage scorer grounded in corpus provenance IDs |
| **Local Cryptographic Audit Chain** | `algorithms/verified_loop.py` + `scripts/run_verified_loop.py` | Committed 8-file `results/trusted_manifest.json`, replay-verified staged publishing with rollback, deterministic hash-chained `results/discovery_ledger.jsonl` + chained `terminal_summary` receipt (zero timing fields), `< 1e-12` replay + full canonical schedule/param/verdict/auto-stop re-derivation |
| **Paper Math Miner** | `algorithms/paper_math_miner.py` + `scripts/mine_paper_math.py` | Deterministic corpus/cohort or local-paper signal extraction and ranked, provenance-bound `MATHEMATICAL_HYPOTHESIS_ONLY` problem cards |
| **Alternative-Lens Paper RSI** | `algorithms/paper_rsi_synthesizer.py` + `scripts/run_paper_rsi.py` | Four-round draft/referee/revision ratchet with claim-ledger bijection, citation and LaTeX/BibTeX gates, deterministic chained replay, and `HUMAN_REVIEW_WAIT` |
| **Curated Local Skills** | `.agents/skills/README.md` | 12 vendored scientific skills plus the local `cancer-math-paper-rsi` workflow, with upstream license attribution |
| **Published Research Report** | `docs/research/mathematical_insights_report.md` | Full reproducible mathematical & sentinel synthesis report |

> *Legacy note:* Five inherited geroscience/longevity prototype modules from the original `live-forever` fork (`damage_control.py`, `saturating_removal.py`, `hallmarks_graph.py`, `portfolio_optimizer.py`, `trial_transparency.py`) remain intact for backward compatibility with existing tests; new oncology work uses the modules above.

---

## Live Clinical Sentinel Dashboard (Verified as of `2026-11-27`)

Software cannot close clinical sentinels—only peer-reviewed tables and ClinicalTrials.gov Results can. Full audit trail in `docs/reference/SENTINEL_BOARD.md` and `design/gaps/cure-climb-board.md`.

| Sentinel | Trial / Target | Status (`2026-11-27`) |
|---|---|---|
| **S1** | `IMCODE003` (`NCT05968326`, resected PDAC mRNA vaccine) | **OPEN** — flipped `ACTIVE_NOT_RECRUITING` (`n=260`); DFS Results absent (`primaryCompletion: 2031-01`) |
| **S2** | `MonumenTAL-6` (`NCT06208150`, Tec+Tal Ph3 RRMM) | **OPEN** — ASH 2026 Oral `#0426` scheduled Dec 12, 2026 (`n=838`, `hasResults: false`); full KM/safety tables awaited |
| **S3** | `LOTIS-5` (`NCT04384484`, Lonca-R Ph3 DLBCL) | **OPEN** — ASH 2026 Oral `#920` scheduled Dec 14, 2026 (`n=440`, `hasResults: false`); peer manuscript absent |
| **S4** | `CAR-PRISM` (`NCT05767359`, cilta-cel HR-SMM) | **OPEN** — *Nat Med* 15.3mo mFU (`20/20` MRD-neg $10^{-6}$); mature `>=24mo` full-cohort update absent (`MRD != cured`) |
| **S5** | `GIANT` (`NCT06816927`, perioperative nivo+relatlimab ndGBM) | **OPEN** — `RECRUITING` (`n=92`); SNO 2026 *Neuro-Oncology* abstract banked; Stage 1 go/no-go & OS/PFS absent |
| **S6** | `Satri-cel` (`NCT06857786` / `NCT04581473`, CLDN18.2 CAR-T gastric) | **OPEN** — ESMO 2026 `1056P` (`n=10` adjuvant: `0/10` relapse, 12mo DFS 100%) banked; small-n short-FU & 3L mOS 7.92mo ≠ cure |
| **S7** | Metastatic PDAC / GBM / mTNBC durable cures | **OPEN** — `TG4050` *Nat Commun* 2026 (`0/16` HNSCC adjuvant) & `KEYNOTE-522` early TNBC (5y OS 86.6%) banked; metastatic solid cures absent |
| **S8** | `NCT07066995` (MSLN+CLDN18.2 dual CAR-T PDAC) | **OPEN** — `RECRUITING` (`n=60`, `hasResults: false`); first-patient DLT/efficacy absent |

---

## Quick Start & Deterministic Verification

Verified in CI on Ubuntu and Windows across Python `3.11` and `3.12` (runtime dependency: `pyyaml` only):

```powershell
git clone https://github.com/oimiragieo/cancer-research.git
cd cancer-research
pip install -r requirements-dev.txt

# 1. Validate clinical corpus (215 sources) & benchmark cohorts (18 cohorts)
python scripts/validate_corpus.py
python scripts/validate_cohorts.py
python scripts/status.py

# 2. Verify all 6 exact rational witnesses & boundary counterexamples
python -m algorithms.oncology_witnesses --verify --json

# 3. Run individual oncology modeling engines
python -m algorithms.cure_fraction
python -m algorithms.evolutionary_control
python -m algorithms.oncology_escape_graph

# 4. Verify committed trusted manifest, hash chain, < 1e-12 replay & re-derived verdicts
python scripts/run_verified_loop.py --verify-replay --json

# 5. Verify the paper math queue and alternative-lens RSI manuscript
python scripts/mine_paper_math.py --verify --json
python scripts/run_paper_rsi.py --verify --json

# 6. Run linter & full unit test suite
ruff check algorithms scripts tests
pytest -q --cache-clear
```

## Contributing, Methodology & Citation

- Methodology & audit architecture: `docs/METHODOLOGY.md`
- Latest verified findings report: `docs/research/mathematical_insights_report.md`
- Agent & Ralph-loop operational laws: `AGENTS.md` · `scripts/ralph_tick.py`
- Citation metadata (`v0.2.0`): `CITATION.cff` · License: `MIT`
