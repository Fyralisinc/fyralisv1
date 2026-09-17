"""Capability stays a scoped, Learning-owned State assessment."""

import pytest

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.semantic_loop.learning import (
    assess_shadow_learning_candidate,
    make_shadow_learning_state_mutation,
)
from fyralis.semantic_loop.object_states import (
    CapabilityAssessment,
    make_object_local_state_entry_mutation,
)
from tests.semantic_loop.test_learning_meaning_admission import admission


def test_capability_requires_learning_authority():
    with pytest.raises(ValueError, match="require synthesized State"):
        make_object_local_state_entry_mutation(
            operation_ordinal=1,
            operation="add",
            entry_id="ability",
            entry_version=1,
            entry_version_id="ability-v1",
            dimension="What ability does Alice report?",
            statement="Alice reports that she can deliver integrations.",
            capability=CapabilityAssessment(strength="strong", confidence="low"),
            basis_evidence_ids=(EvidenceId("report"),),
            grounded_object_ids=(ObjectId("alice"),),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )


def test_rating_changes_are_part_of_admitted_meaning_and_version_digest():
    context, ordinary, _ = admission()
    assert "capability" not in ordinary.model_dump(mode="json")
    digests = []
    for confidence in ("low", "high"):
        proposal = ordinary.model_copy(
            update={"capability": CapabilityAssessment(strength="weak", confidence=confidence)}
        )
        receipt = assess_shadow_learning_candidate(context, proposal)
        assert receipt.disposition == "candidate"
        mutation = make_shadow_learning_state_mutation(
            context=context,
            proposal=proposal,
            receipt=receipt,
            owner_object_id=proposal.owner_object_id,
            operation_ordinal=1,
            operation="add",
            dimension=proposal.dimension,
            entry_id="ability",
            entry_version=1,
            entry_version_id="ability-v1",
            statement=proposal.statement,
            basis_evidence_ids=(EvidenceId("evidence"),),
            grounded_object_ids=(proposal.owner_object_id,),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )
        assert mutation.capability == proposal.capability
        digests.append((receipt.proposal_digest, mutation.mutation_digest))
    assert digests[0][0] != digests[1][0]
    assert digests[0][1] != digests[1][1]


def test_rating_does_not_bypass_meaning_assessment():
    context, proposal, _ = admission()
    proposal = proposal.model_copy(
        update={"capability": CapabilityAssessment(strength="strong", confidence="low")}
    )
    context = context.model_copy(update={"assessment": None})
    receipt = assess_shadow_learning_candidate(context, proposal)
    assert receipt.disposition == "rejected"
    assert "capability_requires_meaning_assessment" in receipt.rejection_reasons


def test_capability_revision_cannot_silently_drop_rating():
    context, proposal, _ = admission(close=True)
    target = context.active_synthesized_entries[0].model_copy(
        update={"capability": CapabilityAssessment(strength="moderate", confidence="medium")}
    )
    context = context.model_copy(update={"active_synthesized_entries": (target,)})
    # Retirement may omit the rating; an active revision may not.
    assert assess_shadow_learning_candidate(context, proposal).disposition == "candidate"
    context = context.model_copy(
        update={
            "active_synthesized_entries": (target,),
            "assessment_operation": "revise",
            "assessment": context.assessment.model_copy(update={"claim_change": "narrowed"}),
        }
    )
    result = assess_shadow_learning_candidate(context, proposal)
    assert "capability_revision_requires_assessment" in result.rejection_reasons


def test_native_learning_material_and_wire_preserve_capability():
    from fyralis.providers.learning_handles import LearningHandles
    from fyralis.providers.learning_material import material_context, read_material
    from fyralis.providers.learning_wire import learning_hypothesis_schema
    from tests.support.providers_learning_material import request_with_entries

    request = request_with_entries()
    rating = CapabilityAssessment(strength="strong", confidence="low")
    request = request.model_copy(
        update={
            "active_synthesized_entries": (
                request.active_synthesized_entries[0].model_copy(update={"capability": rating}),
            )
        }
    )
    target = material_context(request).target
    assert target.capability == rating
    assert read_material(request, (target.entry_version_id,)).entries[0].capability == rating
    handles = LearningHandles()
    payload = target.model_dump(mode="json")
    assert handles.decode(handles.issue(payload)) == payload
    proposal_schema = learning_hypothesis_schema()["properties"]["proposal"]["anyOf"][0]
    rating_schema = proposal_schema["properties"]["capability"]["anyOf"][0]
    assert rating_schema["required"] == ["strength", "confidence"]
    assert rating_schema["additionalProperties"] is False


@pytest.mark.parametrize(
    "payload",
    [
        {"strength": "unknown", "confidence": "high"},
        {"strength": "strong"},
        {"strength": "strong", "confidence": "high", "available": True},
    ],
)
def test_capability_shape_does_not_invent_unknown_ratings_or_availability(payload):
    with pytest.raises(ValueError):
        CapabilityAssessment.model_validate(payload)
