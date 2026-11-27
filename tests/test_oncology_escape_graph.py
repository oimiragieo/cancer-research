"""Bidirectional tests for algorithms/oncology_escape_graph.py."""

from __future__ import annotations

import pytest
from algorithms.oncology_escape_graph import (
    ESCAPE_AXES,
    ONCOLOGY_MODALITIES,
    TUMOR_PROFILES,
    evaluate_stack,
    search_minimal_stacks,
)
from scripts.validate_cohorts import load_source_ids


def test_all_modality_provenance_ids_exist_in_corpus() -> None:
    valid_ids = load_source_ids()
    for mid, mod in ONCOLOGY_MODALITIES.items():
        assert mod.provenance_ids, f"modality {mid} lacks provenance"
        for sid in mod.provenance_ids:
            assert sid in valid_ids, f"modality {mid} cites missing source_id '{sid}'"


def test_all_profile_and_modality_axes_are_registered() -> None:
    axis_ids = {a.id for a in ESCAPE_AXES}
    for tid, prof in TUMOR_PROFILES.items():
        for ax in prof.dominant_axes + prof.secondary_axes:
            assert ax in axis_ids, f"tumor {tid} references unknown axis {ax}"
    for mid, mod in ONCOLOGY_MODALITIES.items():
        for ax in mod.primary_axes + mod.partial_axes:
            assert ax in axis_ids, f"modality {mid} references unknown axis {ax}"


def test_single_modality_leaves_dominant_escape_axes_open_in_pdac_and_gbm() -> None:
    pdac_single = evaluate_stack("pdac_metastatic", ["single_antigen_cart"])
    assert "stromal_myeloid_tme_exclusion" in pdac_single.unblocked_dominant_axes
    assert pdac_single.bottleneck_coverage_score < 20.0

    gbm_single = evaluate_stack("gbm_nd", ["personalized_neoantigen_vaccine"])
    assert "cns_bbb_steroid_sanctuary" in gbm_single.unblocked_dominant_axes
    assert gbm_single.bottleneck_coverage_score < 20.0


def test_multimodal_stack_closes_more_escape_axes_than_single_modality() -> None:
    pdac_best = search_minimal_stacks("pdac_resected", max_size=3, top_k=1)[0]
    pdac_chemo = evaluate_stack("pdac_resected", ["multiagent_cytotoxic_chemo"])
    assert pdac_best.bottleneck_coverage_score > pdac_chemo.bottleneck_coverage_score
    assert len(pdac_best.unblocked_dominant_axes) <= len(pdac_chemo.unblocked_dominant_axes)
    assert pdac_best.label == "HEURISTIC_CONCEPTUAL_HYPOTHESIS_NOT_CLINICAL_PROTOCOL"


def test_invalid_inputs_and_top_k_rejected() -> None:
    with pytest.raises(ValueError, match="Unknown tumor_id"):
        evaluate_stack("not_a_tumor", ["neoadjuvant_dual_cpi"])
    with pytest.raises(ValueError, match="Unknown modality_id"):
        evaluate_stack("gbm_nd", ["magic_pill"])
    with pytest.raises(ValueError, match="top_k"):
        search_minimal_stacks("gbm_nd", max_size=2, top_k=0)
    with pytest.raises(ValueError, match="top_k"):
        search_minimal_stacks("gbm_nd", max_size=2, top_k=-3)
    with pytest.raises(ValueError, match="top_k"):
        search_minimal_stacks("gbm_nd", max_size=2, top_k=True)  # type: ignore[arg-type]
