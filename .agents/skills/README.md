# Curated Scientific Agent Skills

This workspace vendors a focused 12-skill subset of
[`K-Dense-AI/scientific-agent-skills`](https://github.com/K-Dense-AI/scientific-agent-skills)
(unmodified copies) plus one repository-specific orchestration skill. The upstream
collection is distributed under the MIT License in `LICENSE-scientific-agent-skills.md`
(Copyright 2025 K-Dense Inc.), while individual vendored skills carry their own
frontmatter license terms noted explicitly below (notably `depmap` under
[CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) by Kuan-lin Huang and `sympy`
referencing the upstream [SymPy BSD-3-Clause license](https://github.com/sympy/sympy/blob/master/LICENSE)).
When these skills materially contribute to a manuscript, cite *Scientific Agent Skills: A
Library of Procedural Knowledge for Research Agents* (`arXiv:2609.00065`).

Only this high-leverage subset is loaded locally instead of all 163 upstream skills. That
keeps agent discovery and context budgets bounded while covering the repository's actual
paper-verification, mathematical-audit, and manuscript-review workflow.

| Skill | Local purpose | License / Attribution |
|---|---|---|
| `paper-lookup` | Find papers and resolve scholarly identifiers. | `MIT` (K-Dense Inc.) |
| `citation-management` | Normalize, validate, and export citations. | `MIT License` (K-Dense Inc.) |
| `hypothesis-generation` | Form explicit, falsifiable research hypotheses. | `MIT` (K-Dense Inc.) |
| `scientific-critical-thinking` | Audit evidence, assumptions, and alternatives. | `MIT license` (K-Dense Inc.) |
| `scientific-writing` | Structure provenance-aware scientific prose. | `MIT` (K-Dense Inc.) |
| `peer-review` | Apply systematic manuscript review criteria. | `MIT` (K-Dense Inc.) |
| `arbor` | Run Hypothesis Tree Refinement (HTR) for iterative exploration without overfitting. | `MIT license` (K-Dense Inc.) |
| `sympy` | Perform symbolic, exact, and equilibrium checks. | `https://github.com/sympy/sympy/blob/master/LICENSE` (BSD-3-Clause reference; skill by K-Dense Inc.) |
| `scikit-survival` | Frame survival-analysis and censoring questions. | `MIT` (K-Dense Inc.) |
| `uncertainty-and-units` | Check dimensions and uncertainty propagation. | `MIT` (K-Dense Inc.) |
| `statistical-power` | Evaluate identifiability and power assumptions. | `MIT license` (K-Dense Inc.) |
| `depmap` | Add bounded cell-line dependency context. | `CC-BY-4.0` ([creativecommons.org/licenses/by/4.0](https://creativecommons.org/licenses/by/4.0/), author: Kuan-lin Huang; unmodified) |
| `cancer-math-paper-rsi` | Orchestrate the local math miner and verified RSI loop. | Repository `MIT` |

The vendored skills are procedural references. Their examples may mention optional
third-party packages, but this repository's runtime remains Python 3.11+ standard library
plus PyYAML only.

