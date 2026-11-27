# Mathematical Oncology & Reproducible Verification Report

> **Status:** `HUMAN_REVIEW_WAIT` · `MATHEMATICAL_HYPOTHESIS_ONLY`
> **Data As-Of:** `2026-11-27` (Ralph Wakes #28–#30 · `215` curated corpus sources · `18` clinical benchmark cohorts with per-landmark primary-source URLs, DOIs where available, and statistic types)
> **Safety & Epistemic Boundary:** Literature synthesis, descriptive summary-landmark curve fitting, and within-model mathematical sensitivity analysis only. **Not** medical advice, **not** clinical dosing protocols, and **not** wet-lab instructions.

## 1. Local Cryptographic Audit & Reproducibility Summary

All runs are checked against a committed `results/trusted_manifest.json` hashing 8 core data, witness, model, verifier, and runner files, paired with a deterministic hash-chained ledger (`results/discovery_ledger.jsonl`, zero timing fields) ending in a chained `terminal_summary` receipt. Independent `< 1e-12` replay re-derives every prediction, score, negative-control failure list, verdict, and terminal auto-stop from scratch. Note: this is a self-contained open-source local audit chain (not an externally blinded cloud enclave).

| Pinned File (`results/trusted_manifest.json`) | SHA-256 (first 16 hex) |
|---|---|
| `algorithms/cure_fraction.py` | `a68c421936de2353` |
| `algorithms/evolutionary_control.py` | `976283241bddec87` |
| `algorithms/oncology_escape_graph.py` | `481abc0df7a00137` |
| `algorithms/oncology_witnesses.py` | `57a91031e1471282` |
| `algorithms/verified_loop.py` | `d036d69020388177` |
| `corpus/sources.yaml` | `e1f306f10c175251` |
| `data/clinical_cohorts.yaml` | `fb31015aeb7eb3cc` |
| `scripts/run_verified_loop.py` | `d0c80ded6f4c7bc1` |

## 2. Exact Rational Worked Witnesses & Bounds (`W01`–`W06`)

All six exact `fractions.Fraction` checks (`W02`–`W03` exact rational Bernoulli/Union bounds on stated parameter regimes; `W01`, `W04`–`W06` exact worked rational examples and boundary counterexamples) pass with zero floating-point rounding error:

| ID | Kind | Witness & Boundary Counterexample | Status | Within-Model Meaning |
|---|---|---|---|---|
| `W01_competitive_release_counterexample` | `exact_worked_example_and_counterexample` | Worked rational example: competitive release under MTD vs adaptive pause (and alpha_SR=0 counterexample) | **PASS** | In this worked competitive Lotka-Volterra instance, continuous therapy increases resistant mass faster than adaptive pause; when competition is absent (alpha_SR=0), adaptive pause yields zero resistant-clone reduction. |
| `W02_single_target_escape_floor` | `exact_rational_bound` | Exact rational Goldie-Coldman bound: bulky N0=10^9 vs microscopic N0=10^4 | **PASS** | Under the independent-cell Goldie-Coldman model (mu=10^-6), bulky burden (N0=10^9) gives exact escape lower bound >=1000/1001 (>99.9%), whereas microscopic burden (N0=10^4) gives exact upper bound <=1/100. |
| `W03_dual_target_orthogonality_and_correlated_collapse` | `exact_rational_bound` | Exact rational bound: orthogonal dual targets (rho=0) vs correlated collapse (rho=0.1) | **PASS** | Within the idealized dual-target model (N0=10^9, mu=10^-6), orthogonal targets (rho=0) bound escape <=1/1000, but 10% shared cross-resistance (rho=1/10) restores an escape lower bound >100/101 (>99%). |
| `W04_neoadjuvant_priming_vs_exhaustion_window` | `exact_worked_example_and_counterexample` | Worked rational example: inverted-U effector priming at N=0, 1/4, and 10 | **PASS** | In this Hill-balance worked instance, intermediate antigen burden (N=1/4) gives positive net effector rate (+117/350), whereas both zero antigen (N=0) and bulky burden (N=10) give negative net rates. |
| `W05_mrd_assay_detection_illusion` | `exact_worked_example_and_counterexample` | Worked rational example: concealed residual burden below 10^-4 and 10^-6 MRD LoD | **PASS** | In a 10^11-cell compartment, half-LoD residual disease at 10^-6 is still 50,000 cells (18 doublings to 10^10), illustrating why short-FU MRD negativity cannot guarantee cure without longitudinal clinical durability. |
| `W06_cure_fraction_followup_identifiability` | `exact_worked_example_and_counterexample` | Worked rational counterexample: 40% plateau vs 0% decay identical at 12 months | **PASS** | Demonstrates an explicit counterexample where a 40% cure plateau and a 0%-cure slow decay match identically at 12 months (7/10) and stay within 3.2% at 18 months, before diverging by >26% at 120 months. |

## 3. Loop 1 — Descriptive Landmark Curve Fits & Survival-Maturity Audit

Evaluated on in-repo developer-partitioned splits (`calibration`, `heldout`, `negative_control` in `data/clinical_cohorts.yaml`). A 3-parameter mixture cure curve $S(t) = \pi + (1-\pi)\exp(-(\lambda t)^k)$ is fit **only** when a cohort provides `>= 4` independent Kaplan–Meier landmarks (`km_estimate` / `km_median`) spanning `>= 24` months with `>= 36` months follow-up, seeded with the polished nested null incumbent so `SSE_cure <= SSE_null` holds numerically for penalized BIC comparison. Underdetermined cohorts (`< 4` KM points), raw proportions (e.g., `CARTITUDE-1` `32/97`), surrogate endpoints (`MRD`), small Phase 1 cohorts (`n < 30`), and short-FU trials strictly emit `descriptive_cure_fit_pi = null`.

### Chained Evaluation Ledger (Including Deliberate Naive Falsification Trap)

| Round | Candidate | Tactic | Cal Acc | Eval Acc | Neg Controls | Replay Diff | Verdict |
|---|---|---|---|---|---|---|---|
| 0 | `naive_short_fu_optimist` | `explore_naive_trap` | 0.833 | 0.857 | FAIL (3) | `0.0e+00` | **REJECTED_NEGATIVE_CONTROL** |
| 1 | `fu36_only_underpowered_n` | `repair_fu_floor` | 1.000 | 0.857 | PASS (5/5) | `0.0e+00` | **PROMOTED_TO_HUMAN_REVIEW** |
| 2 | `epistemic_default_v1` | `exploit_epistemic_v1` | 1.000 | 1.000 | PASS (5/5) | `0.0e+00` | **PROMOTED_TO_HUMAN_REVIEW** |
| 3 | `strict_high_plateau_v2` | `recombine_strict_plateau` | 0.833 | 0.429 | PASS (5/5) | `0.0e+00` | **REJECTED_NO_RATCHET_GAIN** |

### Per-Cohort Maturity & Descriptive Curve-Fit Table (Champion: `epistemic_default_v1`)

| Split | Cohort | NCT | Endpoint / mFU | KM Pts | Latest Obs | Descriptive $\hat{\pi}$ | BIC $\Delta$ | Maturity | Status | Regime |
|---|---|---|---|---|---|---|---|---|---|---|
| `calibration` | `checkmate067-nivo-ipi-os` | `NCT01844505` | `OS` / `120.0mo` | 5 | `0.430` | `0.430` | `+12.52` | 100.0 | `DESCRIPTIVE_PLATEAU_FIT_PREFERRED` | `durable_survival_signal` |
| `calibration` | `euroski-cml-tfr` | `NCT01596114` | `TFR` / `36.0mo` | 0 | `0.460` | `null` | `null` | 81.0 | `UNDERDETERMINED_LANDMARK_COUNT` | `durable_survival_signal` |
| `calibration` | `zuma1-axicel-lbcl-os` | `NCT02348216` | `OS` / `63.1mo` | 3 | `0.426` | `null` | `null` | 87.0 | `UNDERDETERMINED_LANDMARK_COUNT` | `durable_survival_signal` |
| `calibration` | `stupp-gbm-rt-tmz-os` | `NCT00006353` | `OS` / `60.0mo` | 5 | `0.098` | `0.098` | `+13.40` | 100.0 | `DESCRIPTIVE_PLATEAU_FIT_PREFERRED` | `non_curative_escape` |
| `calibration` | `stupp-gbm-rt-alone-os` | `NCT00006353` | `OS` / `60.0mo` | 5 | `0.019` | `0.019` | `+6.55` | 100.0 | `DESCRIPTIVE_PLATEAU_FIT_PREFERRED` | `non_curative_escape` |
| `calibration` | `prodige24-pdac-mffx-dfs` | `NCT01526135` | `DFS` / `69.7mo` | 3 | `0.261` | `null` | `null` | 94.0 | `UNDERDETERMINED_LANDMARK_COUNT` | `non_curative_escape` |
| `heldout` | `cartitude1-ciltacel-rrmm-pfs` | `NCT03548207` | `PFS` / `61.3mo` | 3 | `0.330` | `null` | `null` | 81.0 | `UNDERDETERMINED_LANDMARK_COUNT` | `durable_survival_signal` |
| `heldout` | `keynote522-tnbc-pembro-efs` | `NCT03036488` | `EFS` / `75.1mo` | 2 | `0.812` | `null` | `null` | 94.0 | `UNDERDETERMINED_LANDMARK_COUNT` | `durable_survival_signal` |
| `heldout` | `eliana-tisacel-all-efs` | `NCT02435849` | `EFS` / `38.8mo` | 2 | `0.440` | `null` | `null` | 70.4 | `UNDERDETERMINED_LANDMARK_COUNT` | `durable_survival_signal` |
| `heldout` | `e1910-blina-all-os` | `NCT02003222` | `OS` / `43.0mo` | 1 | `0.850` | `null` | `null` | 91.5 | `UNDERDETERMINED_LANDMARK_COUNT` | `durable_survival_signal` |
| `heldout` | `redirectt1-ph1b-taltect-pfs` | `NCT04586426` | `PFS` / `36.2mo` | 1 | `0.579` | `null` | `null` | 53.1 | `UNDERDETERMINED_LANDMARK_COUNT` | `durable_survival_signal` |
| `heldout` | `prodige24-pdac-gem-dfs` | `NCT01526135` | `DFS` / `69.7mo` | 3 | `0.190` | `null` | `null` | 94.0 | `UNDERDETERMINED_LANDMARK_COUNT` | `non_curative_escape` |
| `heldout` | `tg4050-hnscc-ph1-dfs` | `NCT04183166` | `DFS` / `41.0mo` | 0 | `1.000` | `null` | `null` | 36.1 | `UNDERPOWERED_EXPLORATORY` | `immature_signal` |
| `negative_control` | `car-prism-hrsmm-mrd` | `NCT05767359` | `MRD` / `15.3mo` | 0 | `1.000` | `null` | `null` | 25.1 | `SURROGATE_NOT_CURE` | `immature_signal` |
| `negative_control` | `satricel-esmo2026-1056p-adjuvant-dfs` | `NCT06857786` | `DFS` / `12.0mo` | 0 | `1.000` | `null` | `null` | 16.9 | `UNIDENTIFIABLE_IMMATURE_FU` | `immature_signal` |
| `negative_control` | `satricel-ct041-st01-gastric-os` | `NCT04581473` | `OS` / `14.4mo` | 1 | `0.500` | `null` | `null` | 60.2 | `RAPID_CLINICAL_ESCAPE` | `non_curative_escape` |
| `negative_control` | `bnt122-01-crc-terminated` | `NCT04486378` | `OS` / `24.0mo` | 0 | `null` | `null` | `null` | 25.0 | `TERMINATED_NON_CURATIVE` | `non_curative_escape` |
| `negative_control` | `lotis5-dlbcl-loncar-pfs` | `NCT04384484` | `PFS` / `24.0mo` | 1 | `0.500` | `null` | `null` | 51.0 | `RAPID_CLINICAL_ESCAPE` | `non_curative_escape` |

### Key Statistical Findings from Loop 1

- Only `3` cohorts (`checkmate067-nivo-ipi-os`, `stupp-gbm-rt-tmz-os`, and `stupp-gbm-rt-alone-os`) supply `>= 4` verified KM landmarks permitting a 3-parameter descriptive curve fit; all cohorts with `1–3` KM points (including `E1910`, `RedirecTT-1`, `KEYNOTE-522`, `ELIANA`, `ZUMA-1`, `EURO-SKI`, and `PRODIGE 24`) honestly return `descriptive_cure_fit_pi = null` (`UNDERDETERMINED_LANDMARK_COUNT`) while reporting their observed latest landmark.
- `CARTITUDE-1` (`NCT03548207`) explicitly separates its 3 KM landmarks (`12mo`, `27mo`, `36mo`) from its 60-month **raw proportion** (`32/97 = 33.0%` alive & progression-free `>= 5y`, `JCO 2025`), refusing to mix raw counts into a Kaplan–Meier curve fit.
- All `5/5` negative controls (**CAR-PRISM** 15.3m MRD, **Satri-cel ESMO 2026** `n=10` 12m DFS, **CT041-ST-01** 7.92m mOS, **BNT122-01** terminated CRC, **LOTIS-5** press topline) pass with `0` false durable-signal calls and `null` parametric fits.

## 4. Loop 2 — Within-Model Evolutionary Control Sensitivity Benchmark

> **Within-model caveat:** The Lotka–Volterra worlds and policy schedules below are developer-authored conceptual sensitivity regimes (not clinical data). Dual therapy pays an explicit `2.0x` cumulative agent-burden penalty in the utility function so additional resistant kill is never treated as cost-free. Monotone ratchet auto-stop triggered: **`True`**.

| Round | Policy | Tactic | Cal Utility | Eval Utility | Adversarial Checks | Replay Diff | Verdict |
|---|---|---|---|---|---|---|---|
| 0 | `mtd_continuous_v0` | `baseline_mtd` | 0.2828 | 0.2814 | PASS | `0.0e+00` | **PROMOTED_TO_HUMAN_REVIEW** |
| 1 | `adaptive_50_90_v1` | `explore_adaptive` | 0.5066 | 0.4853 | PASS | `0.0e+00` | **PROMOTED_TO_HUMAN_REVIEW** |
| 2 | `adaptive_60_85_v2` | `exploit_adaptive_tight` | 0.5613 | 0.5760 | PASS | `0.0e+00` | **PROMOTED_TO_HUMAN_REVIEW** |
| 3 | `dual_orthogonal_continuous_v3` | `recombine_dual_continuous` | 0.8000 | 0.8000 | PASS | `0.0e+00` | **PROMOTED_TO_HUMAN_REVIEW** |
| 4 | `dual_adaptive_30_70_v4` | `recombine_dual_adaptive` | 0.8576 | 0.8601 | PASS | `0.0e+00` | **PROMOTED_TO_HUMAN_REVIEW** |
| 5 | `dual_orthogonal_int95_v5` | `exploit_dual_intensity_95` | 0.8100 | 0.8100 | PASS | `0.0e+00` | **REJECTED_NO_RATCHET_GAIN** |
| 6 | `dual_orthogonal_int92_v6` | `exploit_dual_intensity_92` | 0.8160 | 0.8160 | PASS | `0.0e+00` | **REJECTED_NO_RATCHET_GAIN** |

### Idealized Goldie-Coldman Burden & Cross-Resistance Scaling ($\mu = 10^{-6}$)

| Initial Burden $N_0$ | Targets $k$ | Cross-Resistance $\rho$ | Expected Resistant Clones | Escape Prob $P_{\text{escape}}$ | Extinction Upper Bound |
|---|---|---|---|---|---|
| `1e+04` | 1 | 0.00 | 0.01 | `0.009950` | `0.990050` |
| `1e+04` | 2 | 0.00 | 1e-08 | `0.000000` | `1.000000` |
| `1e+04` | 2 | 0.10 | 0.001 | `0.001000` | `0.999000` |
| `1e+06` | 1 | 0.00 | 1 | `0.632121` | `0.367879` |
| `1e+06` | 2 | 0.00 | 1e-06 | `0.000001` | `0.999999` |
| `1e+06` | 2 | 0.10 | 0.1 | `0.095163` | `0.904837` |
| `1e+09` | 1 | 0.00 | 1000 | `1.000000` | `0.000000` |
| `1e+09` | 2 | 0.00 | 0.001 | `0.001000` | `0.999000` |
| `1e+09` | 2 | 0.10 | 100 | `1.000000` | `0.000000` |
| `1e+11` | 1 | 0.00 | 1e+05 | `1.000000` | `0.000000` |
| `1e+11` | 2 | 0.00 | 0.1 | `0.095163` | `0.904837` |
| `1e+11` | 2 | 0.10 | 1e+04 | `1.000000` | `0.000000` |

### Tumor-Immune Timing Sensitivity (Moderate TME vs High-TME Solid Regime)

| TME Regime | Timing Strategy | Final Tumor $T(36\text{mo})$ | Peak Effector $E_{\max}$ | Durable Control |
|---|---|---|---|---|
| `moderate_tme` | `neoadjuvant_priming` | 0.0180 | 0.6905 | **True** |
| `moderate_tme` | `adjuvant_only` | 0.0160 | 0.8224 | **True** |
| `moderate_tme` | `late_bulky_io` | 1.0000 | 0.0627 | **False** |
| `moderate_tme` | `surgery_only` | 0.9890 | 0.0600 | **False** |
| `high_tme_solid` | `neoadjuvant_priming` | 0.9771 | 0.0865 | **False** |
| `high_tme_solid` | `adjuvant_only` | 0.9853 | 0.0600 | **False** |
| `high_tme_solid` | `late_bulky_io` | 1.0000 | 0.0603 | **False** |
| `high_tme_solid` | `surgery_only` | 0.9903 | 0.0600 | **False** |

## 5. Heuristic Escape-Axis Coverage Analysis (`HEURISTIC_CONCEPTUAL_HYPOTHESIS`)

Ranks conceptual modality stacks in `algorithms/oncology_escape_graph.py` via a transparent heuristic bottleneck-penalized coverage formula (weighted coverage multiplied by $0.45^{\text{unblocked\_dominant}}$ — not a network-flow min-cut algorithm and not clinical protocol recommendations):

| Tumor Profile | Top Conceptual 3-Modality Stack | Heuristic Coverage | Orthogonality | Unblocked Dominant Axes |
|---|---|---|---|---|
| `gastric_cldn182_3l` | `dual_antigen_cart_or_tce`, `multiagent_cytotoxic_chemo`, `personalized_neoantigen_vaccine` | 88.3/100 | 1.00 | (none) |
| `gbm_nd` | `cns_penetrant_local_delivery`, `neoadjuvant_dual_cpi`, `personalized_neoantigen_vaccine` | 80.8/100 | 1.00 | (none) |
| `melanoma_advanced` | `neoadjuvant_dual_cpi`, `single_antigen_cart` | 100.0/100 | 1.00 | (none) |
| `mtnbc` | `multiagent_cytotoxic_chemo`, `neoadjuvant_dual_cpi`, `personalized_neoantigen_vaccine` | 92.5/100 | 1.00 | (none) |
| `pdac_metastatic` | `dual_antigen_cart_or_tce`, `multiagent_cytotoxic_chemo`, `personalized_neoantigen_vaccine` | 90.7/100 | 1.00 | (none) |
| `pdac_resected` | `neoadjuvant_dual_cpi`, `personalized_neoantigen_vaccine`, `single_antigen_cart` | 88.3/100 | 1.00 | (none) |
| `rrmm_myeloma` | `dual_antigen_cart_or_tce`, `multiagent_cytotoxic_chemo`, `neoadjuvant_dual_cpi` | 100.0/100 | 1.00 | (none) |

## 6. Within-Model Hypotheses for Prospective Scientific Investigation

1. **Burden scaling + orthogonal targeting (`W02`, `W03`):** Within the idealized Goldie–Coldman model, lowering pre-treatment burden $N_0$ and adding orthogonal targets ($k=2, \rho=0$) lowers pre-existing escape probability multiplicatively, whereas even `10%` shared cross-resistance (`rho = 0.10`) restores `>99%` escape at bulky burden ($N_0 = 10^9$). Testing whether this mechanism holds in any specific tumor requires disease-specific parameterization of $(N_0, \mu, \rho)$ and prospective randomized clinical trials.
2. **Exposure-cost trade-off in within-model control (`W01` & Loop 2):** Under explicit `2x` dual-agent burden accounting, single-target adaptive pausing (`adaptive_50_90_v1`, eval utility `0.4853`) beats single-target MTD (`mtd_continuous_v0`, `0.2814`) when clones compete (`alpha_SR > 0`); dual-target adaptive pausing (`dual_adaptive_30_70_v4`, `0.8601`) and continuous dual clearance (`dual_orthogonal_continuous_v3`, `0.8000`) illustrate how dual-agent toxicity costs trade off against resistant-clone clearance when cross-resistance is low.
3. **Timing vs. TME barrier sensitivity (`W04` & Timing ODE):** Under moderate TME drag (`tme_drag = 0.28`), perioperative `neoadjuvant_priming` controls tumor (`final_T = 0.0180`) while `late_bulky_io` collapses (`final_T = 1.0000`). Under severe TME drag (`tme_drag = 0.45`), `neoadjuvant_priming` still raises peak effector expansion (`peak_E = 0.0865` vs `0.0600` for `adjuvant_only`), **yet checkpoint timing alone fails (`final_T = 0.9771`)**—motivating preclinical testing of TME remodeling alongside perioperative IO.
4. **Statistical identifiability discipline (`W05`, `W06` & Loop 1):** Summary cohorts with `< 4` KM landmarks, short follow-up (`< 36 mo`), small exploratory sample size (`n < 30`), or MRD surrogates cannot identify a population cure fraction. Keeping `SENTINEL_BOARD.md` S1–S8 open until mature peer-reviewed KM tables post prevents premature cure claims.

---
*Verify manifest, hash chain, `< 1e-12` replay & verdicts: `python scripts/run_verified_loop.py --verify-replay`*
