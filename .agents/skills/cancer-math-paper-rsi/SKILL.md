---
name: cancer-math-paper-rsi
description: >-
  Mine mathematical bottlenecks from oncology papers and run the repository's
  provenance-bound alternative-lens manuscript RSI loop, stopping at human review.
---

# Cancer math-paper RSI

Use this skill only for literature synthesis, descriptive modeling, mathematical
problem flagging, and computational oncology perspective manuscripts. It does not
provide medical advice, patient dosing, wet-lab instructions, or evidence of a newly
discovered clinical cure. Every generated conclusion remains
`MATHEMATICAL_HYPOTHESIS_ONLY` and stops at `HUMAN_REVIEW_WAIT`.

## Workflow

1. Pull and verify oncology papers with `paper-lookup`; normalize identifiers and
   references with `citation-management`. Preserve source IDs, NCT IDs, URLs, DOIs,
   assay details, denominators, and follow-up. Never infer unpublished Results.
2. Run `python scripts/mine_paper_math.py --paper-file <paper.md> --json` for an
   individual paper, or `python scripts/mine_paper_math.py --verify --json` for the
   committed corpus/cohort queue. Treat problem cards as hypotheses, not findings.
3. Formalize hard problems with the smallest relevant skill set:
   - `sympy` for exact algebra, equilibria, and rational counterexamples;
   - `uncertainty-and-units` for dimensional and propagation checks;
   - `scikit-survival` and `statistical-power` for survival identifiability and power;
   - `depmap` for clearly labeled cell-line dependency context;
   - `arbor` (Hypothesis Tree Refinement, HTR) for branching iterative hypothesis exploration without dev/test overfitting.
4. Run `python scripts/run_paper_rsi.py --verify --json`. For regeneration, use the
   explicit guarded forms `--write-outputs --rebuild --json` for the math queue first,
   then the manuscript. The four-round loop must monotonically repair the mechanical
   referee's exact failure signatures.
5. Use `scientific-writing` to improve structure, `scientific-critical-thinking` to
   test premises and alternative explanations, and `peer-review` to perform human
   scientific review after the mechanical gates pass. Do not bypass the final
   `HUMAN_REVIEW_WAIT` state.

## Required closure

- Verify every claim tag resolves to a live witness, cohort, source, ledger entry, or
  math problem with value parity.
- Keep all eight clinical sentinels open until their stated external close conditions.
- Report MRD assay sensitivity, timepoint, denominator, and follow-up; MRD is not cure.
- Preserve negative controls, limitations, citation provenance, and BibTeX/LaTeX checks.
- Run the repository lint, validation, replay, and test gates before publishing changes.

