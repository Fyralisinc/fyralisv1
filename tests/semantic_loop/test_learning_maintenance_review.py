"""Maintenance may acknowledge an exact changed interval without rewriting the belief."""

import pytest

from fyralis.foundation import ObjectId
from fyralis.providers.learning_material import material_context
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningStateEntryVersion,
    LearningTrajectory,
)
from fyralis.semantic_loop.learning_assessment import (
    LearningAssessedCase,
    LearningMeaningAssessment,
    LearningObservation,
)
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningOwnerCandidate,
    batch_learning_hypothesis_requests,
    validate_learning_assessment_references,
)


def fixture():
    owner = ObjectId("company")
    entry = LearningStateEntryVersion(
        object_id=owner,
        state_version=2,
        state_effect_digest="1" * 64,
        entry_version_id="observed-v2",
        dimension="execution conditions",
        statement="The input version is pinned. Review ownership changed to Sara.",
    )
    request = LearningHypothesisRequest(
        seed_id="review",
        hypothesis="Reconsider input traceability.",
        why_useful="A supporting answer changed.",
        target_entry_version_id="belief-v1",
        maintenance_source_entry_version_ids=("observed-v2",),
        prior_assessed_clauses=(
            {"entry_version_id": "observed-v1", "quote": "The input version is pinned."},
        ),
        trajectories=(
            LearningTrajectory(
                trajectory_id="history",
                episode_id="legacy",
                access_scope_digest="0" * 64,
                entries=(entry,),
            ),
        ),
        owner_candidates=(
            LearningOwnerCandidate(
                object_id=owner, object_name="Company", object_kind="organization"
            ),
        ),
        active_synthesized_entries=(
            ActiveSynthesizedEntry(
                owner_object_id=owner,
                entry_version_id="belief-v1",
                dimension="input traceability",
                statement="Pinning inputs made the recorded comparison interpretable.",
            ),
        ),
    )
    assessment = LearningMeaningAssessment(
        claim_change="retained",
        comparison_unit="recorded input comparisons",
        cases=(
            LearningAssessedCase(
                scope="Changed ownership, unchanged input protocol.",
                observations=(
                    LearningObservation(entry_version_id="observed-v2", quote=entry.statement),
                ),
                grounding=True,
                falsification_test=True,
                counterexample=False,
            ),
        ),
        case_separation="One changed supporting answer, not new independent evidence.",
        contribution="already_represented",
        contribution_explanation="Ownership does not change the recorded protocol.",
        related_entry_version_ids=("belief-v1",),
        owner_object_id=owner,
        owner_reason="Existing exact owner.",
    )
    return request, LearningHypothesisOutput(
        decision="reviewed_without_change",
        assessment=assessment,
        reason="The complete revised answer changes reviewer assignment, not support or scope.",
    )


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
