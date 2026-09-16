"""Maintenance may acknowledge an exact changed interval without rewriting the belief."""

import pytest

from fyralis.providers.learning_material import material_context
from fyralis.semantic_loop.learning_assessment import (
    LearningObservation,
)
from fyralis.semantic_loop.scientific_learning import (
    batch_learning_hypothesis_requests,
    validate_learning_assessment_references,
)
from tests.support.semantic_loop_learning_maintenance_review import fixture


def test_exact_nonwriting_review_survives_batch_and_material_transport():
    request, output = fixture()
    validate_learning_assessment_references(request, output)
    assert batch_learning_hypothesis_requests((request,)).individual_requests() == (request,)
    material = material_context(request)
    assert material.maintenance_source_entry_version_ids == ("observed-v2",)
    assert material.prior_assessed_clauses == request.prior_assessed_clauses
    assert material.index[1].observation_preview or material.index[0].observation_preview


@pytest.mark.parametrize("change", ["no_target", "missing_change", "contrary", "forged_quote"])
def test_nonwriting_review_cannot_skip_changed_support_or_accept_known_counterexample(change):
    request, output = fixture()
    if change == "no_target":
        request = request.model_copy(update={"target_entry_version_id": None})
    elif change == "missing_change":
        request = request.model_copy(
            update={"maintenance_source_entry_version_ids": ("unread-v3",)}
        )
    else:
        case = output.assessment.cases[0]
        if change == "contrary":
            case = case.model_copy(update={"counterexample": True})
        else:
            case = case.model_copy(
                update={
                    "observations": (
                        LearningObservation(entry_version_id="observed-v2", quote="Never stated"),
                    )
                }
            )
        output = output.model_copy(
            update={"assessment": output.assessment.model_copy(update={"cases": (case,)})}
        )
    with pytest.raises(ValueError):
        validate_learning_assessment_references(request, output)
