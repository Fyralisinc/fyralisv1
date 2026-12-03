"""Exact issued resumption is distinct from lookup-only reuse authority."""

import pytest

from fyralis.foundation import ObjectId, RunId
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningFrontierEntry,
    LearningInvestigationContext,
    LearningSeedProposal,
    normalize_learning_discovery,
    validate_learning_discovery,
)


def scenario():
    inquiry = LearningInvestigationContext(
        investigation_id="inquiry-1",
        question="Does the changed dependency preserve the plan?",
        resolution_need="An outcome trace.",
        working_state="The replacement may differ.",
        next_needed="Check the replacement contract.",
        focus_object_ids=(ObjectId("project-1"),),
    )
    request = LearningDiscoveryRequest(
        learning_run_id=RunId("continuation"),
        resumable_investigations=(inquiry,),
        frontier_entries=(
            LearningFrontierEntry(
                learning_sequence=2,
                entry_id="entry-2",
                entry_version_id="entry-2-v1",
                object_id=ObjectId("project-1"),
                object_name="Project",
                dimension="replacement",
                statement="A replacement was proposed.",
            ),
        ),
    )
    output = LearningDiscoveryOutput(
        seeds=(
            LearningSeedProposal(
                ordinal=1,
                hypothesis=inquiry.question,
                why_useful="The replacement changes an assumption.",
                focus_object_ids=(ObjectId("project-1"),),
                source_entry_version_ids=("entry-2-v1",),
            ),
        )
    )
    return request, output


def test_exact_issued_question_uses_resumption_not_duplicate_opening():
    request, output = scenario()
    normalized = normalize_learning_discovery(request, output)
    validate_learning_discovery(request, normalized)
    assert normalized.seeds[0].resume_investigation_id == "inquiry-1"
    assert output.seeds[0].resume_investigation_id is None


@pytest.mark.parametrize("kind", ["unissued", "different", "ambiguous"])
def test_nearby_or_unissued_question_never_grants_resumption(kind):
    request, output = scenario()
    if kind == "unissued":
        request = request.model_copy(update={"resumable_investigations": ()})
    elif kind == "different":
        output = output.model_copy(
            update={
                "seeds": (
                    output.seeds[0].model_copy(
                        update={"hypothesis": "Did the replacement execute?"}
                    ),
                )
            }
        )
    else:
        inquiry = request.resumable_investigations[0]
        request = request.model_copy(
            update={
                "resumable_investigations": (
                    inquiry,
                    inquiry.model_copy(update={"investigation_id": "inquiry-2"}),
                )
            }
        )
    normalized = normalize_learning_discovery(request, output)
    assert normalized.seeds[0].resume_investigation_id is None


def test_issued_inquiry_can_advance_from_a_different_state_owner():
    request, output = scenario()
    request = request.model_copy(
        update={
            "frontier_entries": (
                request.frontier_entries[0].model_copy(
                    update={"object_id": ObjectId("dependency-issue")}
                ),
            )
        }
    )
    normalized = normalize_learning_discovery(request, output)
    validate_learning_discovery(request, normalized)
    assert normalized.seeds[0].resume_investigation_id == "inquiry-1"
    assert normalized.seeds[0].focus_object_ids == (ObjectId("project-1"),)
    assert normalized.seeds[0].source_entry_version_ids == ("entry-2-v1",)


def test_cross_owner_resumption_still_requires_issued_state():
    request, output = scenario()
    output = output.model_copy(
        update={
            "seeds": (
                output.seeds[0].model_copy(update={"source_entry_version_ids": ("unissued",)}),
            )
        }
    )
    with pytest.raises(ValueError, match="unissued frontier entry"):
        validate_learning_discovery(request, normalize_learning_discovery(request, output))


def test_long_working_explanation_survives_inquiry_opening(
    connection_factory, instant, evidence_ledger, object_registry, tenant
):
    from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

    explanation = (
        "A supported premise with an unresolved dependency and a specific alternative. " * 60
    )

    class Model(ScientificModel):
        def test_learning_hypothesis(self, request):
            result = super().test_learning_hypothesis(request)
            return result.model_copy(update={"reason": explanation})

    model = Model(investigate=True)
    loop, frontier, seed = _runtime(
        connection_factory, instant, evidence_ledger, object_registry, tenant, model
    )
    selected = learning_compat.run_frontier_once(loop, frontier)
    request = seed.model_copy(update={"seed_id": selected.seed_ids[0]})
    result = learning_compat.run_next_seed(loop, request)
    with connection_factory() as connection:
        row = connection.execute(
            "SELECT materiality FROM semantic_runs.investigations WHERE tenant_id=%s "
            "AND investigation_id=%s",
            (str(tenant), result.investigation_ids[0]),
        ).fetchone()
    assert row[0] == explanation
    assert learning_compat.run_next_seed(loop, request).replayed
    assert len(model.hypothesis_requests) == 1
