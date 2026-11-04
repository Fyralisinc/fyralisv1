"""Compatibility batching preserves every issued current single-seed dependency."""

import json

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PrincipalId
from fyralis.retrieval import (
    EvidenceHydration,
    InformationNeedCoverage,
    InformationNeedResult,
    SearchAnchorSet,
    SearchRequest,
    SearchResultBundle,
    SourceReadPage,
)
from fyralis.semantic_loop.capabilities import CapabilityReference, CapabilityView
from fyralis.semantic_loop.capability_inquiries import CapabilityNeed, CapabilityQuestionRecipient
from fyralis.semantic_loop.inquiry_lookup import InquiryLookupDelivery
from fyralis.semantic_loop.learning_goals import LearningGoalContext, LearningGoalLead
from fyralis.semantic_loop.scientific_learning import (
    LearningHistoryReadReceipt,
    LearningHypothesisBatchRequest,
    LearningHypothesisBatchSearchRound,
    LearningHypothesisBatchSeed,
    LearningHypothesisRequest,
    LearningInvestigationContext,
    LearningSearchRound,
    batch_learning_hypothesis_requests,
    render_learning_hypothesis_batch_prompt,
)
from fyralis.semantic_loop.types import InquiryReadReceipt
from tests.capabilities.test_core import OWNER, apply, create
from tests.providers.test_learning_effect_wire import _context
from tests.support.providers_codex_cli import _request


def test_every_current_field_survives_typed_projection_serialization_and_reconstruction():
    # These set equalities turn new single/search fields into an explicit batch review gate.
    assert set(LearningHypothesisRequest.model_fields) - {
        "trajectories",
        "search_rounds",
        "repair",
    } == (set(LearningHypothesisBatchSeed.model_fields) - {"trajectory_ids", "search_rounds"})
    assert set(LearningSearchRound.model_fields) - {"trajectories"} == (
        set(LearningHypothesisBatchSearchRound.model_fields) - {"trajectory_ids"}
    )
    request = _context(target=True)
    original = _request().context
    principal = PrincipalContext(
        tenant_id=original.tenant_id, principal_id=PrincipalId("reader"), policy_version=1
    )
    capability = apply((create(),), publication_id="batch-fields")[0]
    reference = CapabilityReference(
        capability_id=capability.capability_id, version=capability.version
    )
    source_search = SearchResultBundle(
        request=SearchRequest(
            questions=("Read the exact original.",),
            snapshot=original.snapshot,
            anchors=SearchAnchorSet(mode=original.mode),
        ),
        results=original,
        information_needs=(
            InformationNeedResult(
                need_id="need-1",
                ordinal=1,
                question="Read the exact original.",
                coverage=InformationNeedCoverage(programs_attempted=1),
            ),
        ),
        plan_digest="3" * 64,
        result_count=0,
        searched_sources=(),
        cutoff=original.snapshot,
        coverage_limitations=original.retrieval_coverage,
        why_retrieved=(),
        budget_consumed=original.budget_report,
    )
    values = {
        "question_recipients": (
            CapabilityQuestionRecipient(
                object_id=ObjectId("engineer"),
                object_name="Engineer",
                state_entry_version_ids=("entry-0",),
            ),
        ),
        "capability_inquiry_reads": (
            InquiryReadReceipt(
                investigation_id="inquiry",
                digest="4" * 64,
                evidence_ids=(EvidenceId("source"),),
                object_ids=(OWNER,),
            ),
        ),
        "capability_need": CapabilityNeed(
            capability=reference,
            requested_outcome="A bounded deployment",
            materiality="Compatibility changes the next commitment.",
        ),
        "capability_review_required": True,
        "capability_writes": (reference,),
        "capability_context": (CapabilityView(record=capability),),
        "inquiry_lookup_deliveries": (
            InquiryLookupDelivery(
                question="Who can assess compatibility?",
                resolution_need="A source-backed owner.",
                investigation_ids=("inquiry",),
            ),
        ),
        "complete_reads_enabled": True,
        "history_read_receipts": (
            LearningHistoryReadReceipt(
                object_id=ObjectId("project"),
                after_sequence=0,
                next_after_sequence=2,
                entry_version_ids=("entry-0",),
            ),
        ),
        "source_read_pages": (
            SourceReadPage(
                source_locator="synthetic://original",
                snapshot=original.snapshot,
                offset=0,
                total_records=1,
                next_offset=None,
                evidence_ids=(EvidenceId("source"),),
                context=EvidenceHydration(
                    evidence=original.visible_evidence,
                    objects=original.resolved_objects,
                    sources=original.source_context,
                ),
            ),
        ),
        "budget_checkpoint": {"status": "budget_paused", "read_depth": 2},
        "working_explanation": "The recorded contrast is supported; its cause remains unknown.",
        "explanation_search_count": 1,
        "goal_context": LearningGoalContext(
            principal=principal,
            goals=(
                LearningGoalLead(
                    goal_id="goal",
                    goal_version_id="goal-v1",
                    owner_object_id=OWNER,
                    desired_state="Reach the bounded release",
                    gap="Capacity remains unknown.",
                ),
            ),
            authorization_inputs=({"private_receipt": "host-only"},),
            complete=True,
        ),
        "remaining_new_investigations": 0,
        "open_inquiry_candidates": ({"investigation_id": "inquiry", "question": "Capacity?"},),
        "source_search_enabled": True,
        "prior_assessed_clauses": ({"quote": "First release waited two days."},),
        "investigation": LearningInvestigationContext(
            investigation_id="inquiry",
            question="Capacity?",
            resolution_need="A dated schedule.",
            focus_object_ids=(ObjectId("project"),),
            working_state="Unresolved.",
        ),
        "search_round_limit": 3,
        "search_rounds": (
            LearningSearchRound(
                ordinal=1,
                questions=("Read the exact original.",),
                rationale="Test the explanation.",
                breadth="focused",
                trajectories=request.trajectories,
                result_digest="5" * 64,
                source_search=source_search,
            ),
        ),
    }
    request = LearningHypothesisRequest.model_validate_json(
        request.model_copy(update=values).model_dump_json()
    )
    batch = batch_learning_hypothesis_requests((request,))
    loaded = LearningHypothesisBatchRequest.model_validate_json(batch.model_dump_json())
    assert loaded.individual_requests() == (request,)
    for name in LearningHypothesisRequest.model_fields:
        assert getattr(loaded.individual_requests()[0], name) == getattr(request, name), name
    prompt = render_learning_hypothesis_batch_prompt(loaded)
    visible = json.loads(prompt.split("FROZEN HYPOTHESIS BATCH\n", 1)[1])
    seed = visible["seeds"][0]
    assert "capability_need" in seed and seed["capability_review_required"]
    assert seed["working_explanation"] == request.working_explanation
    assert seed["stage"] == {
        "exploratory": False,
        "has_investigation": True,
        "has_maintenance_target": True,
    }
    assert "capability_inquiry_reads" not in seed and "inquiry_lookup_deliveries" not in seed
    assert "principal" not in seed["goal_context"]
    assert "authorization_inputs" not in seed["goal_context"] and "host-only" not in prompt
