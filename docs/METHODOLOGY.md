# Scientific Methodology & Local Cryptographic Audit Standard

> **Scope:** Open-source oncology literature synthesis, descriptive summary-landmark curve fitting, and within-model mathematical sensitivity analysis.
> **Not medical advice.** **Not clinical dosing protocols.** **Not wet-lab or synthesis recipes.**

## 1. Epistemic Laws for Clinical Evidence

Every entry in `corpus/sources.yaml` and `data/clinical_cohorts.yaml` follows strict clinical provenance rules:

1. **`COMPLETED != Results`:** Registry completion or enrollment closure (e.g., `IMCODE003` flipping to `ACTIVE_NOT_RECRUITING`) never substitutes for peer-reviewed Kaplan–Meier tables or posted ClinicalTrials.gov Results.
2. **`MRD / pCR / CR != Cured`:** Surrogate responses must record assay sensitivity, timepoint, and denominator (e.g., `CAR-PRISM` $10^{-6}$ NGS/NGF at month 2) and strictly emit `descriptive_cure_fit_pi = null`.
3. **`Press != Peer Review`:** Company press releases and scheduled congress abstracts (e.g., `MonumenTAL-6` ASH #0426, `LOTIS-5` ASH #920) remain banked at `medium` confidence with Sentinels open until full peer-reviewed tables are verifiable.
4. **Per-Landmark Provenance & Statistic Typing:** Every landmark in `data/clinical_cohorts.yaml` records `month`, `survival`, `statistic_type` (`km_estimate`, `km_median`, or `raw_proportion`), exact `source_url`, and `sample_basis` (numerator/denominator or risk-set context). Automated checks in `scripts/validate_cohorts.py` validate schema integrity, corpus `source_id` linkage, exact 8-digit NCT format, and monotonicity; primary-paper numeric fidelity relies on manual review against each linked DOI/URL.
5. **Strict Statistical Identifiability Floor:** Fitting a 3-parameter mixture cure curve $S(t) = \pi + (1-\pi)\exp(-(\lambda t)^k)$ requires **at least 4 independent Kaplan–Meier landmarks** (`km_estimate`/`km_median`, excluding `raw_proportion` points such as `CARTITUDE-1` `32/97`), a temporal span $\ge 24$ months, follow-up $\ge 36$ months, $n \ge 30$, and positive penalized BIC preference over a 2-parameter null Weibull model. Outputs are explicitly labeled **descriptive summary-landmark curve fits**, not patient-level cure-fraction inference.

## 2. Local Cryptographic Audit & Reproducibility Architecture

`algorithms/verified_loop.py` implements a self-contained open-source local audit chain in pure Python stdlib + `pyyaml` (transparently documented as an in-repo reproducibility mechanism—*not* a blinded external enclave):

1. **Exact Rational Worked Witnesses & Bounds (`algorithms/oncology_witnesses.py`):** Six exact `fractions.Fraction` checks (`W02`–`W03` exact rational Bernoulli/Union bounds over stated regimes; `W01`, `W04`–`W06` exact worked rational examples and boundary counterexamples) verify before any empirical run.
2. **Committed Trusted Manifest (`results/trusted_manifest.json`):** SHA-256 hashes all 8 core data, witness, math, verifier, and runner files (`corpus/sources.yaml`, `data/clinical_cohorts.yaml`, all five oncology `algorithms/*.py` modules, and `scripts/run_verified_loop.py`). Every ledger entry and the chained `terminal_summary` receipt bind to the combined manifest digest.
3. **Deterministic Hash-Chained Ledger (`results/discovery_ledger.jsonl`):** Records contain zero nondeterministic timing fields, chain via `prev_entry_sha256` $\to$ `entry_sha256`, and terminate in a chained `terminal_summary` receipt proving loop completion, `HUMAN_REVIEW_WAIT` stop status, and `loop2_ratchet_auto_stopped`. `write_outputs_transactional()` preflights all destinations, refuses overwrites unless `--rebuild-ledger` is explicitly passed, stages outputs, verifies replay before publication, and performs per-file `os.replace()` with best-effort `.bak` rollback if any replacement fails (avoiding mixed generations without claiming cross-file kernel atomicity).
4. **Full Independent Verdict Re-Derivation (`--verify-replay`):** `verify_ledger_replay()` checks the committed manifest, verifies the entire hash chain and terminal receipt (including exact key sets and `status == "HUMAN_REVIEW_WAIT"`), runs `6/6` exact witnesses, enforces exact canonical schedule order and full `candidate_params` / `tactic` / `notes` binding against `LOOP1_CANDIDATES` and `LOOP2_CANDIDATES`, re-executes every candidate via JSON-roundtripped `apply_only` replay (`< 1e-12`, checking stored `replay_max_abs_diff`), and independently re-derives `predictions_sha256`, scores, `negative_control_failures`, `verdict`, `failure_signature`, and Loop 2 auto-stop from scratch.
5. **In-Repo Partitioning & Explicit Cost Modeling:** `calibration`, `heldout`, and `negative_control` are developer-partitioned in-repo evaluation splits (enforcing explicit heldout non-regression and 100% negative-control specificity in Loop 1). Loop 2 models within-model Lotka–Volterra sensitivity with explicit `2x` dual-agent burden costs, per-world adversarial escape assertions, and verified monotone ratchet auto-stopping.
6. **Human Review Stop State (`HUMAN_REVIEW_WAIT`):** All promoted configurations stop at `HUMAN_REVIEW_WAIT` as testable mathematical hypotheses.

## 3. Paper Math Mining & Mechanical Manuscript Referee

`algorithms/paper_math_miner.py` deterministically scans all curated sources and benchmark
cohorts, or user-supplied Markdown, text, and LaTeX papers. Regex-based extraction records
typed equations, ODE/dynamical terms, survival statistics, MRD thresholds, and sample or
follow-up values with source/cohort/file provenance. Ranked problem cards use the documented
product of clinical leverage, mathematical tractability, and capped evidence availability.
They are open questions tagged `MATHEMATICAL_HYPOTHESIS_ONLY`, not clinical findings.

`algorithms/paper_rsi_synthesizer.py` runs four fixed refinement rounds. Its mechanical
referee fails closed on claim-ledger drift, fabricated citations, missing premises or
negative controls, placeholders or overclaims, and malformed LaTeX/BibTeX. The final
candidate must score `1.0` with zero hard failures. Each round and the terminal
`HUMAN_REVIEW_WAIT` receipt are hash-chained in `results/paper_rsi_ledger.jsonl`; `--verify`
rebuilds the complete bundle and requires exact artifact and chain parity. Both publishing
CLIs refuse implicit overwrite and stage, verify, replace, and roll back their output sets.

## 4. Reproducing Every Gate Locally

```powershell
pip install -r requirements-dev.txt
python scripts/validate_corpus.py
python scripts/validate_cohorts.py
python -m algorithms.oncology_witnesses --verify --json
python scripts/run_verified_loop.py --verify-replay --json
python scripts/mine_paper_math.py --verify --json
python scripts/run_paper_rsi.py --verify --json
pytest -v --cache-clear
```
