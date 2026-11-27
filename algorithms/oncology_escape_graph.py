"""Heuristic oncology escape-axis coverage & bottleneck-penalty analyzer (Backlog #10).

Maps 8 clinical oncology escape axes against modality classes grounded in
corpus/sources.yaml provenance IDs. Uses an explicit heuristic bottleneck-penalized
coverage formula (weighted axis coverage * 0.45^unblocked_dominant_axes) -- NOT a
network-flow / graph min-cut algorithm and NOT clinical protocol or dosing advice.
"""

from __future__ import annotations

import argparse
import itertools
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class EscapeAxis:
    id: str
    name: str
    category: str  # target | immune | microenvironment | clonal


ESCAPE_AXES: tuple[EscapeAxis, ...] = (
    EscapeAxis("antigen_loss_downregulation", "Surface antigen loss / modulation", "target"),
    EscapeAxis("antigen_heterogeneity", "Mosaic solid-tumor antigen heterogeneity", "target"),
    EscapeAxis("mhc_presentation_loss", "MHC-I / B2M antigen presentation loss", "immune"),
    EscapeAxis(
        "t_cell_exhaustion_checkpoints", "T-cell exhaustion & checkpoint blockade", "immune"
    ),
    EscapeAxis(
        "stromal_myeloid_tme_exclusion",
        "Desmoplastic stroma & myeloid TME exclusion",
        "microenvironment",
    ),
    EscapeAxis(
        "cns_bbb_steroid_sanctuary",
        "Blood-brain barrier & steroid myeloid sanctuary",
        "microenvironment",
    ),
    EscapeAxis("clonal_driver_resistance", "Oncogenic driver point mutation / bypass", "clonal"),
    EscapeAxis(
        "high_burden_stochastic_escape",
        "High-burden Goldie-Coldman pre-existing resistance",
        "clonal",
    ),
)


@dataclass(frozen=True)
class OncologyModality:
    id: str
    name: str
    primary_axes: tuple[str, ...]
    partial_axes: tuple[str, ...]
    provenance_ids: tuple[str, ...]


ONCOLOGY_MODALITIES: dict[str, OncologyModality] = {
    "r0_surgical_debulking": OncologyModality(
        id="r0_surgical_debulking",
        name="R0 surgical resection / burden collapse",
        primary_axes=("high_burden_stochastic_escape",),
        partial_axes=("antigen_heterogeneity",),
        provenance_ids=("prodige24-5yr-jamaoncol-2022", "tg4050-natcomm-2026-adjuvant-hnscc"),
    ),
    "multiagent_cytotoxic_chemo": OncologyModality(
        id="multiagent_cytotoxic_chemo",
        name="Multiagent curative-intent chemotherapy (e.g. mFOLFIRINOX / platinum)",
        primary_axes=("clonal_driver_resistance", "high_burden_stochastic_escape"),
        partial_axes=("antigen_heterogeneity", "stromal_myeloid_tme_exclusion"),
        provenance_ids=(
            "prodige24-5yr-jamaoncol-2022",
            "all-childhood-chemo-cure",
            "einhorn-gct-curative",
        ),
    ),
    "neoadjuvant_dual_cpi": OncologyModality(
        id="neoadjuvant_dual_cpi",
        name="Neoadjuvant / perioperative dual checkpoint blockade (PD-1 + CTLA-4/LAG-3)",
        primary_axes=("t_cell_exhaustion_checkpoints",),
        partial_axes=("cns_bbb_steroid_sanctuary", "stromal_myeloid_tme_exclusion"),
        provenance_ids=(
            "checkmate067-10yr-nejm-2024",
            "swog-s1801-melanoma-brain",
            "giant-sno2026-neuroonc-immune-remodeling",
            "keynote522-5yr-nejm-2024",
        ),
    ),
    "personalized_neoantigen_vaccine": OncologyModality(
        id="personalized_neoantigen_vaccine",
        name="Personalized polyepitopic neoantigen vaccine (mRNA / MVA)",
        primary_axes=("antigen_heterogeneity",),
        partial_axes=("t_cell_exhaustion_checkpoints", "clonal_driver_resistance"),
        provenance_ids=(
            "nature-2025-pdac-mrna-vaccine",
            "tg4050-natcomm-2026-adjuvant-hnscc",
            "nature-2025-tnbc-mrna-vaccine",
        ),
    ),
    "single_antigen_cart": OncologyModality(
        id="single_antigen_cart",
        name="Single-antigen CAR-T (CD19 / BCMA / CLDN18.2)",
        primary_axes=("mhc_presentation_loss", "clonal_driver_resistance"),
        partial_axes=("high_burden_stochastic_escape",),
        provenance_ids=(
            "zuma1-5yr-blood-2023",
            "cartitude1-5yr-jco-2025",
            "lancet-2025-satri-cel-ct041",
            "satri-cel-esmo2026-1056p-adjuvant-annonc",
        ),
    ),
    "dual_antigen_cart_or_tce": OncologyModality(
        id="dual_antigen_cart_or_tce",
        name="Dual-antigen CAR-T or dual-bispecific TCE",
        primary_axes=("antigen_loss_downregulation", "mhc_presentation_loss"),
        partial_axes=("antigen_heterogeneity", "clonal_driver_resistance"),
        provenance_ids=(
            "haematol-2026-redirectt1-ph1b-3yr",
            "zuma14-axi-ritux-2026",
            "monumental6-ash2026-abstract0426-scheduled-wake29",
            "ctgov-nct07066995-msln-cldn-pdac",
        ),
    ),
    "tme_stroma_myeloid_modulator": OncologyModality(
        id="tme_stroma_myeloid_modulator",
        name="TME / stromal / myeloid-reprogramming arm (research class)",
        primary_axes=("stromal_myeloid_tme_exclusion",),
        partial_axes=("t_cell_exhaustion_checkpoints", "cns_bbb_steroid_sanctuary"),
        provenance_ids=(
            "pancreatic-stroma-barrier",
            "tme-exclusion-review",
            "gbm-immune-privilege",
        ),
    ),
    "cns_penetrant_local_delivery": OncologyModality(
        id="cns_penetrant_local_delivery",
        name="CNS-penetrant / locoregional BBB-bypass + steroid-sparing window (research class)",
        primary_axes=("cns_bbb_steroid_sanctuary",),
        partial_axes=("stromal_myeloid_tme_exclusion",),
        provenance_ids=("gbm-immune-privilege", "natmed-2025-gbm-neoadj-triplet-ici"),
    ),
    "targeted_tki_deep_remission": OncologyModality(
        id="targeted_tki_deep_remission",
        name="Driver-targeted TKI inducing deep molecular remission (e.g., BCR-ABL1)",
        primary_axes=("clonal_driver_resistance",),
        partial_axes=("high_burden_stochastic_escape",),
        provenance_ids=("euroski-final-jco-2024", "egfr-osi-adaura"),
    ),
}


@dataclass(frozen=True)
class TumorEscapeProfile:
    tumor_id: str
    name: str
    dominant_axes: tuple[str, ...]
    secondary_axes: tuple[str, ...]


TUMOR_PROFILES: dict[str, TumorEscapeProfile] = {
    "pdac_resected": TumorEscapeProfile(
        tumor_id="pdac_resected",
        name="Resected Pancreatic Ductal Adenocarcinoma (PDAC)",
        dominant_axes=(
            "stromal_myeloid_tme_exclusion",
            "antigen_heterogeneity",
            "t_cell_exhaustion_checkpoints",
            "clonal_driver_resistance",
        ),
        secondary_axes=("mhc_presentation_loss", "high_burden_stochastic_escape"),
    ),
    "pdac_metastatic": TumorEscapeProfile(
        tumor_id="pdac_metastatic",
        name="Metastatic Pancreatic Ductal Adenocarcinoma (PDAC)",
        dominant_axes=(
            "high_burden_stochastic_escape",
            "stromal_myeloid_tme_exclusion",
            "antigen_heterogeneity",
            "antigen_loss_downregulation",
            "mhc_presentation_loss",
        ),
        secondary_axes=("t_cell_exhaustion_checkpoints", "clonal_driver_resistance"),
    ),
    "gbm_nd": TumorEscapeProfile(
        tumor_id="gbm_nd",
        name="Newly Diagnosed IDH-wt Glioblastoma (GBM)",
        dominant_axes=(
            "cns_bbb_steroid_sanctuary",
            "stromal_myeloid_tme_exclusion",
            "t_cell_exhaustion_checkpoints",
            "antigen_heterogeneity",
        ),
        secondary_axes=("mhc_presentation_loss", "clonal_driver_resistance"),
    ),
    "mtnbc": TumorEscapeProfile(
        tumor_id="mtnbc",
        name="Metastatic Triple-Negative Breast Cancer (mTNBC)",
        dominant_axes=(
            "high_burden_stochastic_escape",
            "antigen_heterogeneity",
            "t_cell_exhaustion_checkpoints",
            "clonal_driver_resistance",
        ),
        secondary_axes=("mhc_presentation_loss", "stromal_myeloid_tme_exclusion"),
    ),
    "gastric_cldn182_3l": TumorEscapeProfile(
        tumor_id="gastric_cldn182_3l",
        name="Late-Line CLDN18.2+ Gastric/GEJ Adenocarcinoma",
        dominant_axes=(
            "high_burden_stochastic_escape",
            "antigen_heterogeneity",
            "antigen_loss_downregulation",
            "stromal_myeloid_tme_exclusion",
        ),
        secondary_axes=("t_cell_exhaustion_checkpoints",),
    ),
    "rrmm_myeloma": TumorEscapeProfile(
        tumor_id="rrmm_myeloma",
        name="Relapsed/Refractory Multiple Myeloma (RRMM)",
        dominant_axes=(
            "antigen_loss_downregulation",
            "high_burden_stochastic_escape",
            "t_cell_exhaustion_checkpoints",
        ),
        secondary_axes=("clonal_driver_resistance", "mhc_presentation_loss"),
    ),
    "melanoma_advanced": TumorEscapeProfile(
        tumor_id="melanoma_advanced",
        name="Advanced Cutaneous Melanoma",
        dominant_axes=("t_cell_exhaustion_checkpoints", "mhc_presentation_loss"),
        secondary_axes=("high_burden_stochastic_escape", "clonal_driver_resistance"),
    ),
}


@dataclass(frozen=True)
class StackEvaluation:
    tumor_id: str
    modalities: list[str]
    label: str
    dominant_blocked: list[str]
    dominant_partial: list[str]
    unblocked_dominant_axes: list[str]
    secondary_covered: list[str]
    bottleneck_coverage_score: float  # Heuristic 0..100 score penalized by unblocked dominant axes
    orthogonality_score: float  # 0..1; 1.0 = zero redundant primary-axis overlap
    provenance_ids: list[str]


def evaluate_stack(tumor_id: str, modality_ids: list[str]) -> StackEvaluation:
    """Evaluate a conceptual modality stack using heuristic bottleneck-penalized coverage."""
    if tumor_id not in TUMOR_PROFILES:
        raise ValueError(f"Unknown tumor_id: {tumor_id!r}")
    profile = TUMOR_PROFILES[tumor_id]

    primary_hits: dict[str, int] = {}
    partial_hits: dict[str, int] = {}
    prov: set[str] = set()

    unique_mods: list[str] = []
    for mid in modality_ids:
        if mid not in ONCOLOGY_MODALITIES:
            raise ValueError(f"Unknown modality_id: {mid!r}")
        if mid in unique_mods:
            continue
        unique_mods.append(mid)
        mod = ONCOLOGY_MODALITIES[mid]
        prov.update(mod.provenance_ids)
        for ax in mod.primary_axes:
            primary_hits[ax] = primary_hits.get(ax, 0) + 1
        for ax in mod.partial_axes:
            partial_hits[ax] = partial_hits.get(ax, 0) + 1

    dom_blocked = [ax for ax in profile.dominant_axes if primary_hits.get(ax, 0) > 0]
    dom_partial = [
        ax
        for ax in profile.dominant_axes
        if primary_hits.get(ax, 0) == 0 and partial_hits.get(ax, 0) > 0
    ]
    unblocked_dom = [
        ax
        for ax in profile.dominant_axes
        if primary_hits.get(ax, 0) == 0 and partial_hits.get(ax, 0) == 0
    ]
    sec_covered = [
        ax
        for ax in profile.secondary_axes
        if primary_hits.get(ax, 0) > 0 or partial_hits.get(ax, 0) > 0
    ]

    n_dom = len(profile.dominant_axes)
    dom_frac = (len(dom_blocked) + 0.45 * len(dom_partial)) / n_dom
    sec_frac = len(sec_covered) / max(1, len(profile.secondary_axes))
    raw_score = 100.0 * (0.85 * dom_frac + 0.15 * sec_frac)

    # Heuristic multiplicative penalty for each completely unblocked dominant escape axis.
    bottleneck_multiplier = 0.45 ** len(unblocked_dom)
    coverage_score = round(raw_score * bottleneck_multiplier, 2)

    total_primary_edges = sum(primary_hits.values())
    distinct_primary_axes = len(primary_hits)
    orthogonality = (
        1.0 if total_primary_edges == 0 else round(distinct_primary_axes / total_primary_edges, 4)
    )

    return StackEvaluation(
        tumor_id=tumor_id,
        modalities=unique_mods,
        label="HEURISTIC_CONCEPTUAL_HYPOTHESIS_NOT_CLINICAL_PROTOCOL",
        dominant_blocked=dom_blocked,
        dominant_partial=dom_partial,
        unblocked_dominant_axes=unblocked_dom,
        secondary_covered=sec_covered,
        bottleneck_coverage_score=coverage_score,
        orthogonality_score=orthogonality,
        provenance_ids=sorted(prov),
    )


def search_minimal_stacks(
    tumor_id: str,
    max_size: int = 3,
    top_k: int = 5,
) -> list[StackEvaluation]:
    """Exhaustive deterministic search over conceptual modality stacks up to max_size."""
    if isinstance(max_size, bool) or not isinstance(max_size, int) or max_size < 1:
        raise ValueError("max_size must be int >= 1")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
        raise ValueError("top_k must be int >= 1")

    all_mods = sorted(ONCOLOGY_MODALITIES.keys())
    evals: list[StackEvaluation] = []
    for k in range(1, min(max_size, len(all_mods)) + 1):
        for combo in itertools.combinations(all_mods, k):
            evals.append(evaluate_stack(tumor_id, list(combo)))

    evals.sort(
        key=lambda e: (
            len(e.unblocked_dominant_axes),
            -e.bottleneck_coverage_score,
            -e.orthogonality_score,
            len(e.modalities),
            tuple(e.modalities),
        )
    )
    return evals[:top_k]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Heuristic oncology escape-axis bottleneck coverage analyzer"
    )
    parser.add_argument("--tumor", choices=sorted(TUMOR_PROFILES) + ["all"], default="all")
    parser.add_argument("--max-size", type=int, default=3)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    targets = sorted(TUMOR_PROFILES) if args.tumor == "all" else [args.tumor]
    report = {
        tid: [
            asdict(e) for e in search_minimal_stacks(tid, max_size=args.max_size, top_k=args.top_k)
        ]
        for tid in targets
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for tid, stacks in report.items():
            if not stacks:
                continue
            best = stacks[0]
            print(
                f"{tid:20s} | top_stack={best['modalities']} | "
                f"heuristic_score={best['bottleneck_coverage_score']:5.1f} | "
                f"unblocked_dominant={best['unblocked_dominant_axes']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
