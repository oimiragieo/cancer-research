# Mathematical Oncology Problem Queue

> MATHEMATICAL_HYPOTHESIS_ONLY · HUMAN_REVIEW_WAIT · Not medical advice.

Deterministic scan: 233 records, 136 signals, 4 open problem cards.

Priority score = clinical leverage × mathematical tractability × evidence availability (each 1–5; availability capped at 5).

## MATH-W05-MRD-INVERSION — MRD detection-limit inversion versus mature survival

- Class: `MRD_DETECTION_INVERSION`
- Priority: `125`
- Signals: `17`
- Sources: aacr-2026-car-prism-ct103, car-prism-24mo-dedicated-update-still-absent-wake5, car-prism-aacr-ct103-18mo-subset, car-prism-cilta-hr-smm-2026, car-prism-mature-24mo-still-absent-wake12, car-prism-mature-24mo-still-absent-wake16, car-prism-mature-24mo-still-absent-wake19, car-prism-mature-24mo-still-absent-wake23, car-prism-mature-24mo-still-absent-wake27, car-prism-mature-24mo-still-absent-wake29, car-prism-natmed-mrd-through-mo24-assessments, cartitude1-5yr-jco-2025, eliana-long-term, mrd-assay-honesty, nejm-2023-blinatumomab-e1910, redirectt1-nejm-2025-emd-ph2, wake8-bank
- Cohorts: car-prism-hrsmm-mrd
- Skills: uncertainty-and-units, statistical-power, sympy

**Formal question.** What residual-cell and regrowth ranges remain compatible with an MRD-negative assay result before mature OS or PFS is observed?

**Falsification.** Reject the flag when assay sensitivity, denominator, timepoint, and mature multi-year OS or PFS are all available for the same cohort.

## MATH-W06-IDENTIFIABILITY — Survival-tail identifiability below the landmark floor

- Class: `IDENTIFIABILITY_LANDMARK_GAP`
- Priority: `100`
- Signals: `99`
- Sources: aacr-2026-car-prism-ct103, biontech-2026-crc-bnt122-terminated, car-prism-aacr-ct103-18mo-subset, car-prism-cilta-hr-smm-2026, car-prism-mature-24mo-still-absent-wake29, cartitude1-5yr-jco-2025, checkmate067-10yr-nejm-2024, ctgov-nct04384484-lotis5, ctgov-nct06208150-monumental6, eliana-3yr-jco-2023, euroski-final-jco-2024, haematol-2026-redirectt1-ph1b-3yr, jco-2025-satri-cel-ct041, keynote522-5yr-nejm-2024, lancet-2025-satri-cel-ct041, lotis5-ash2026-abstract920-scheduled-wake29, lotis5-peer-reviewed-manuscript-still-absent-wake4, lotis5-press-topline-jun2026, lotis5-zynlonta-2026, monumental6-ash2026-abstract0426-scheduled-wake29, monumental6-congress-km-still-absent-wake4, monumental6-km-still-absent-wake7, monumental6-tec-tal-2026, nejm-2023-blinatumomab-e1910, prodige24-5yr-jamaoncol-2022, satri-cel-asco2026-1l-sequential-ltfu-n5, satri-cel-esmo2026-1056p-adjuvant-annonc, tg4050-hnsc-randomized-ph1-adjuvant-2026, tg4050-natcomm-2026-adjuvant-hnscc, tnbc-neoantigen-randomized-os-absent-wake30, wake28-bank, zuma1-5yr-blood-2023
- Cohorts: bnt122-01-crc-terminated, car-prism-hrsmm-mrd, cartitude1-ciltacel-rrmm-pfs, e1910-blina-all-os, eliana-tisacel-all-efs, euroski-cml-tfr, keynote522-tnbc-pembro-efs, lotis5-dlbcl-loncar-pfs, prodige24-pdac-gem-dfs, prodige24-pdac-mffx-dfs, redirectt1-ph1b-taltect-pfs, satricel-ct041-st01-gastric-os, satricel-esmo2026-1056p-adjuvant-dfs, tg4050-hnscc-ph1-dfs, zuma1-axicel-lbcl-os
- Skills: scikit-survival, statistical-power, sympy

**Formal question.** Which cure-fraction and no-cure survival models remain observationally indistinguishable under the available KM landmarks and follow-up horizon?

**Falsification.** Reject the flag if at least four independent KM points over at least 36 months identify the tail and raw proportions are not treated as KM estimates.

## MATH-W04-TME-BARRIER — TME barrier and immune-exhaustion burden wall

- Class: `TME_BARRIER_IMMUNE_EXHAUSTION`
- Priority: `75`
- Signals: `13`
- Sources: car-t-solid-review-2024, cartitude4-earlier-line, ctgov-nct05911217-satri-pdac-adjuvant, ctgov-nct06857786-satri-adjuvant, einhorn-gct-curative, gbm-immune-privilege, giant-sno2026-neuroonc-immune-remodeling, nature-2025-tnbc-mrna-vaccine, nature-med-2025-gbm-neoadjuvant-triplet, nct05911217-satri-pdac-adjuvant-still-recruiting, nct06857786-satri-adjuvant-not-yet-recruiting, nejm-2018-cd19-cart-all-longterm, satri-cel-esmo2026-1056p-adjuvant-annonc, tg4050-hnsc-randomized-ph1-adjuvant-2026, tg4050-natcomm-2026-adjuvant-hnscc, tme-exclusion-review
- Cohorts: tg4050-hnscc-ph1-dfs
- Skills: arbor, depmap, uncertainty-and-units

**Formal question.** Can a burden-dependent priming-versus-exhaustion model explain divergent solid-tumor immune signals without extrapolating hematologic doses?

**Falsification.** Reject the flag if burden-stratified data show no TME or exhaustion interaction and the adjuvant-versus-bulky contrast disappears.

## MATH-W02-W03-ESCAPE — Burden-scaled escape under correlated target resistance

- Class: `BULKY_ESCAPE_CROSS_RESISTANCE`
- Priority: `20`
- Signals: `0`
- Sources: antigen-escape-cart
- Cohorts: (none)
- Skills: sympy, depmap, statistical-power

**Formal question.** How do initial burden, per-cell escape probability, and cross-resistance correlation bound failure for one or two targets?

**Falsification.** Reject the flag if measured clonal escape and target-dependence data exclude a burden or cross-resistance contribution within stated uncertainty.
