# Cancer Research — Open-Source Oncology Evidence Registry, Mathematical Modeling Workbench & Verified Paper RSI Engine

An open-source, reproducible **clinical oncology fact-checker**, **mathematical oncology simulator**, **paper math-mining workbench**, and **provenance-bound manuscript RSI engine** built in pure Python (`>= 3.11` stdlib + `pyyaml`).

> **Medical & Safety Boundary:** Literature synthesis, descriptive summary-landmark survival modeling, mathematical problem flagging, and computational perspective manuscripts **only**. **Not** medical advice. **Not** personalized dosing. **Not** DIY gene therapy, drug synthesis, or wet-lab protocols. Every model output, problem card, and manuscript draft is explicitly tagged `MATHEMATICAL_HYPOTHESIS_ONLY` and stops at `HUMAN_REVIEW_WAIT`.

---

## What This Codebase Is (In Plain English)

1. **A strict clinical trial statbook (`corpus/` & `data/`)** — Tracks `215` curated oncology sources and `18` structured clinical cohorts across hard solid tumors (`PDAC`, `GBM`, `mTNBC`, `CLDN18.2+ gastric`) and hematologic malignancies. Every landmark pins a real NCT ID, primary-source URL (DOI where available), sample basis, and statistic type (`km_estimate`, `km_median`, or `raw_proportion`), enforcing hard anti-hype rules (`COMPLETED != Results`, `MRD != cured`, `Press != peer review`).
2. **A pure-Python mathematical oncology workbench (`algorithms/`)** — Tests *why cancer relapses or resists therapy* using exact `fractions.Fraction` proofs/counterexamples (`W01`–`W06`), descriptive survival-plateau curve fitting (which refuses to guess `null` when a trial has `< 4` KM points or `< 36` months follow-up), within-model Lotka–Volterra evolutionary control (with explicit `2x` dual-agent burden costs), Goldie–Coldman escape scaling, perioperative vs. bulky tumor–immune exhaustion ODEs, and an 8-axis escape-coverage scorer.
3. **A local cryptographic audit chain (`results/` & `scripts/run_verified_loop.py`)** — Fingerprints 8 core code/data files with LF-normalized SHA-256 (`results/trusted_manifest.json`), logs every evaluation in a deterministic hash-chained ledger (`results/discovery_ledger.jsonl`, zero wall-clock timestamps), and lets anyone independently replay and re-derive every score, negative control, verdict, and auto-stop to `0.0` drift.
4. **A paper math-flagger & hard-problem miner (`scripts/mine_paper_math.py`)** — Scans the repository corpus/cohorts **or any external `.md` / `.txt` / `.tex` paper you drop in**, extracts typed mathematical and statistical signals (LaTeX equations, ODE/PK-PD terms, hazard ratios, MRD thresholds, sample/follow-up bounds), and outputs ranked, provenance-bound AI deep-dive problem cards (`results/math_problem_queue.json`, `docs/research/math_problem_queue.md`).
5. **A verified RSI manuscript-reframing loop (`scripts/run_paper_rsi.py`) + local scientific skills (`.agents/skills/`)** — Synthesizes an alternative-lens computational oncology manuscript (`.md`, `.tex`, `.bib`, `claim_ledger.json`) through a 4-round draft → mechanical referee → revision ratchet (`results/paper_rsi_ledger.jsonl`) that blocks ungrounded numbers, fabricated citations, overclaims, or malformed LaTeX/BibTeX, paired with 13 curated local Agent Skills (`paper-lookup`, `sympy`, `scikit-survival`, `arbor`, `scientific-writing`, `peer-review`, etc.) auto-discovered in Codex, Antigravity, Cursor, and Claude Code sessions.

---

## How It Works (End-to-End Pipeline)

```mermaid
flowchart TB
    A["1. Clinical Evidence\nClinicalTrials.gov v2 + Peer Papers\ncorpus/sources.yaml (215) + data/clinical_cohorts.yaml (18)"]
    B["2. Exact Proofs & Math Engines\noncology_witnesses.py (W01-W06)\ncure_fraction.py · evolutionary_control.py · oncology_escape_graph.py"]
    C["3. Local Cryptographic Audit Chain\nverified_loop.py -> trusted_manifest.json + discovery_ledger.jsonl\nmathematical_insights_report.md (0.0 replay drift)"]
    D["4. Paper Math Miner\npaper_math_miner.py (Repo OR External .md/.txt/.tex)\nmath_problem_queue.json + math_problem_queue.md"]
    E["5. Verified RSI Manuscript Loop\npaper_rsi_synthesizer.py (4-Round Mechanical Referee Ratchet)\nalternative_lens_perspective.md/.tex + references.bib + claim_ledger.json"]
    F["Local Scientific Agent Skills (.agents/skills/)\n12 Curated Upstream Skills + cancer-math-paper-rsi"]

    A --> B
    B --> C
    A --> D
    C --> E
    D --> E
    F -. "Guides Future AI Sessions" .-> A
    F -. "Symbolic / Survival / Power Deep Dives" .-> D
    F -. "Writing & Peer Review" .-> E
```

### Stage-by-Stage Execution Flow

1. **Evidence Ingestion & Validation (`validate_corpus.py`, `validate_cohorts.py`, `ralph_tick.py`):**
   - Clinical trial updates and banked "still absent" negatives are logged in `corpus/sources.yaml`, `docs/hillclimb.md`, `design/gaps/cure-climb-board.md`, and `docs/reference/SENTINEL_BOARD.md`.
   - `validate_cohorts.py` enforces exact 8-digit NCT IDs, DOI regexes, corpus cross-links, survival monotonicity, and explicit `statistic_type` separation (e.g., keeping `CARTITUDE-1` `32/97` as a `raw_proportion`, never mixed into a KM fit).
2. **Exact Witness Verification (`algorithms/oncology_witnesses.py`):**
   - Before any empirical or sensitivity run, six exact `fractions.Fraction` bounds and boundary counterexamples (`W01`–`W06`) must pass `6/6` with zero floating-point rounding error.
3. **Verified Discovery Loops (`algorithms/verified_loop.py` & `scripts/run_verified_loop.py`):**
   - **Loop 1 (Descriptive Curve-Fit & Maturity):** Evaluates candidate rules across `calibration`, `heldout`, and `negative_control` splits, enforcing a strict `>= 4` independent KM-landmark floor (`>= 24 mo` span, `>= 36 mo` FU, `n >= 30`) and `100%` negative-control specificity (`5/5`).
   - **Loop 2 (Within-Model Evolutionary Control):** Benchmarks continuous MTD, adaptive pausing, and dual-target policies on Lotka–Volterra worlds with an explicit `2.0x` dual-agent burden cost, adversarial correlated-escape checks, and a monotone ratchet that automatically stops after 2 consecutive stalls.
   - Outputs are staged, replay-verified (`< 1e-12`), and published with per-file `os.replace()` + `.bak` rollback.
4. **Paper Math Flagging & Problem Queue (`algorithms/paper_math_miner.py` & `scripts/mine_paper_math.py`):**
   - Extracts 5 signal classes (`latex_equation` with currency-span filtering, `ode_or_dynamical_term`, `survival_statistic`, `mrd_threshold`, `sample_and_followup`) and groups them into 6 open-problem families (`IDENTIFIABILITY_LANDMARK_GAP`, `MRD_DETECTION_INVERSION`, `BULKY_ESCAPE_CROSS_RESISTANCE`, `COMPETITIVE_RELEASE_DOSING`, `TME_BARRIER_IMMUNE_EXHAUSTION`, `EXPLICIT_EQUATION_FOR_SYMBOLIC_AUDIT`) ranked by `clinical_leverage * mathematical_tractability * evidence_availability`.
5. **Verified RSI Manuscript Synthesis (`algorithms/paper_rsi_synthesizer.py` & `scripts/run_paper_rsi.py`):**
   - Runs 4 deterministic refinement rounds (`v0_raw_unverified_outline` → `v1_grounded_claims_and_witnesses` → `v2_negative_controls_and_limitations` → `v3_full_latex_and_bibtex_closure`) scored by 5 fail-closed mechanical referee gates:
     1. Strict 1-to-1 `[C##]` claim-ledger bijection in both Markdown and LaTeX, resolved with type-safe value parity against live repo artifacts;
     2. Citation grounding (`source_id`, `NCT`, and BibTeX `title`/`year`/`URL` verified against `corpus/sources.yaml`);
     3. Required disclosures (`MATHEMATICAL_HYPOTHESIS_ONLY`, `HUMAN_REVIEW_WAIT`, `not medical advice`, `W01`–`W06` premises, `5/5` negative controls, `high_tme_solid`, `< 4` KM rule, `S1`–`S8` open sentinels);
     4. Placeholder and clause-scoped overclaim blocking;
     5. Strict LaTeX structure (`\documentclass`/`\begin{document}`/`\end{document}`, balanced environments/braces) and strict BibTeX brace/field parsing.

---

## Latest Verified Findings Snapshot (As-Of `2026-11-27`)

Full reproducible tables live in [`docs/research/mathematical_insights_report.md`](docs/research/mathematical_insights_report.md), [`docs/research/math_problem_queue.md`](docs/research/math_problem_queue.md), and [`docs/research/papers/alternative_lens_perspective.md`](docs/research/papers/alternative_lens_perspective.md):

- **Statistical identifiability (Loop 1):** Only `3` of `18` cohorts supply `>= 4` independent KM landmarks permitting a 3-parameter descriptive curve fit (`CheckMate 067` melanoma $\hat{\pi}=0.430$, `BIC +12.52`; `Stupp` GBM RT+TMZ `0.098` vs. RT alone `0.019`). All `15` other cohorts honestly emit `descriptive_cure_fit_pi = null`, and `5/5` negative controls pass with `0` false durable-signal calls.
- **Within-model control & resistance (Loop 2):** Under explicit `2.0x` dual-agent burden penalties, `dual_adaptive_30_70_v4` (`eval utility 0.8601`) outperforms continuous dual clearance (`0.8000`), single-target adaptive pausing (`0.5760`), and single-target MTD (`0.2814`), with the monotone ratchet auto-stopping after 2 stalls. In Goldie–Coldman scaling, even `10%` shared cross-resistance ($\rho=0.10$) at bulky burden ($N_0=10^9$) restores `>99%` escape probability.
- **Timing vs. TME barrier wall:** In the moderate-TME regime, perioperative `neoadjuvant_priming` controls tumor (`final_T = 0.018`) while `late_bulky_io` collapses (`1.000`). Under severe solid-tumor drag (`high_tme_solid`), **checkpoint timing alone fails across all 4 schedules (`0.977`–`1.000`)**, highlighting TME remodeling as a coupled modeling target.
- **Mined math queue & RSI manuscript:** Scanning `233` repository records extracts `136` signals and `4` open problem cards (led by `MATH-W05-MRD-INVERSION` priority `125` and `MATH-W06-IDENTIFIABILITY` priority `100`). The RSI paper loop monotonically converges (`0.4 -> 0.6 -> 0.8 -> 1.0`, `0` hard failures) to a verified `.md`/`.tex`/`.bib`/`claim_ledger.json` bundle stopping at `HUMAN_REVIEW_WAIT`.

---

## Live Clinical Sentinel Dashboard (Verified as of `2026-11-27`)

Software cannot close clinical sentinels—only peer-reviewed tables and ClinicalTrials.gov Results can. Full audit trail in [`docs/reference/SENTINEL_BOARD.md`](docs/reference/SENTINEL_BOARD.md) and [`design/gaps/cure-climb-board.md`](design/gaps/cure-climb-board.md).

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

## Core Modules & Repository Map

Tested in CI on `ubuntu-latest` and `windows-latest` across Python `3.11` and `3.12` (runtime dependency: `pyyaml` only):

| Component | Path | Purpose |
|---|---|---|
| **Evidence Corpus** | `corpus/sources.yaml` | `215` curated clinical/mechanistic entries + banked negative checks (`scripts/validate_corpus.py`) |
| **Clinical Benchmark Cohorts** | `data/clinical_cohorts.yaml` | `18` cohorts (`calibration` / `heldout` / `negative_control`) with per-landmark URLs/DOIs, `statistic_type`, and `sample_basis` (`scripts/validate_cohorts.py`) |
| **Exact Rational Witnesses** | `algorithms/oncology_witnesses.py` | `6/6` exact `fractions.Fraction` bounds & worked counterexamples (`W01`–`W06`) |
| **Descriptive Curve-Fit & Maturity** | `algorithms/cure_fraction.py` | Penalized nested BIC Boag/Weibull fit requiring `>= 4` independent KM landmarks (`>= 24 mo` span, `>= 36 mo` FU, `n >= 30`), returning `null` otherwise |
| **Evolutionary Control & Timing** | `algorithms/evolutionary_control.py` | Exact-horizon RK4 Lotka–Volterra competition (`2.0x` dual-agent cost), Goldie–Coldman scaling, and tumor–immune timing ODE |
| **Heuristic Escape-Axis Coverage** | `algorithms/oncology_escape_graph.py` | 8-axis bottleneck-penalized heuristic coverage scorer grounded in corpus provenance IDs |
| **Local Cryptographic Audit Chain** | `algorithms/verified_loop.py` + `scripts/run_verified_loop.py` | LF-normalized 8-file `results/trusted_manifest.json`, deterministic hash-chained `results/discovery_ledger.jsonl`, `< 1e-12` replay & full verdict re-derivation |
| **Paper Math Miner** | `algorithms/paper_math_miner.py` + `scripts/mine_paper_math.py` | Deterministic math/stat signal extraction & ranked `MATHEMATICAL_HYPOTHESIS_ONLY` problem cards for the repo or external `.md`/`.txt`/`.tex` papers |
| **Alternative-Lens Paper RSI** | `algorithms/paper_rsi_synthesizer.py` + `scripts/run_paper_rsi.py` | 4-round mechanical-referee manuscript synthesizer generating `.md`, `.tex`, `.bib`, `claim_ledger.json`, and chained `results/paper_rsi_ledger.jsonl` |
| **Curated Local Agent Skills** | `.agents/skills/README.md` | 12 vendored scientific skills (`paper-lookup`, `citation-management`, `hypothesis-generation`, `scientific-critical-thinking`, `scientific-writing`, `peer-review`, `arbor`, `sympy`, `scikit-survival`, `uncertainty-and-units`, `statistical-power`, `depmap`) + local `cancer-math-paper-rsi` workflow |
| **Published Research Outputs** | `docs/research/` + `results/` | `mathematical_insights_report.md`, `math_problem_queue.md`/`.json`, `papers/alternative_lens_perspective.*`, and hash-chained audit ledgers |

> *Legacy note:* Five inherited geroscience/longevity prototype modules from the original `live-forever` fork (`damage_control.py`, `saturating_removal.py`, `hallmarks_graph.py`, `portfolio_optimizer.py`, `trial_transparency.py`) remain intact for backward compatibility with existing tests; active oncology work uses the modules above.

---

## Quick Start & Everyday Workflows

### 1. Verify Everything Committed in the Repo

```powershell
git clone https://github.com/oimiragieo/cancer-research.git
cd cancer-research
pip install -r requirements-dev.txt

# Validate clinical corpus (215 sources), cohorts (18), and repo status
python scripts/validate_corpus.py
python scripts/validate_cohorts.py
python scripts/status.py

# Verify all 6 exact rational witnesses & boundary counterexamples
python -m algorithms.oncology_witnesses --verify --json

# Replay committed manifest, discovery ledger, math queue, and RSI manuscript
python scripts/run_verified_loop.py --verify-replay --json
python scripts/mine_paper_math.py --verify --json
python scripts/run_paper_rsi.py --verify --json

# Run linter & full test suite (121 tests)
ruff check algorithms scripts tests
pytest -q --cache-clear
```

### 2. Mine Math & Flag Hard Problems in Any External Paper

Drop any exported paper abstract, Markdown, plain text, or LaTeX file into a local path and run:

```powershell
python scripts/mine_paper_math.py --paper-file path/to/paper.tex --json
# Or scan a folder of .md / .txt / .tex papers:
python scripts/mine_paper_math.py --paper-dir path/to/papers/ --json
```

### 3. Regenerate Committed Reports & Ledgers (Explicit Guarded Rebuild)

All publishers refuse silent overwrites by default and use staged verification + `.bak` rollback on replacement errors:

```powershell
python scripts/run_verified_loop.py --write-outputs --rebuild-ledger --json
python scripts/mine_paper_math.py --write-outputs --rebuild --json
python scripts/run_paper_rsi.py --write-outputs --rebuild --json
```

### 4. Use the Local Scientific Agent Skills

Workspace agents supporting the open [Agent Skills](https://agentskills.io/) standard (Codex, Antigravity, Cursor, Claude Code) automatically discover `.agents/skills/*/SKILL.md`. Start with `.agents/skills/cancer-math-paper-rsi/SKILL.md` to chain literature retrieval (`paper-lookup`, `citation-management`), math deep-dives (`sympy`, `uncertainty-and-units`, `scikit-survival`, `statistical-power`, `depmap`, `arbor`), and manuscript auditing (`scientific-writing`, `scientific-critical-thinking`, `peer-review`).

---

## Methodology, Citation & Licensing

- **Methodology & audit standard:** [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md)
- **Operational & Ralph-loop rules:** [`AGENTS.md`](AGENTS.md) · [`scripts/ralph_tick.py`](scripts/ralph_tick.py)
- **Citation (`v0.2.0`):** [`CITATION.cff`](CITATION.cff)
- **Licenses:** Repository code and documentation are released under the **MIT License**. Vendored upstream skills in `.agents/skills/` preserve their upstream license attribution (MIT collection by K-Dense Inc. in [`.agents/skills/LICENSE-scientific-agent-skills.md`](.agents/skills/LICENSE-scientific-agent-skills.md), plus per-skill terms documented in [`.agents/skills/README.md`](.agents/skills/README.md), including `CC-BY-4.0` for `depmap` and the SymPy BSD-3-Clause reference for `sympy`).
