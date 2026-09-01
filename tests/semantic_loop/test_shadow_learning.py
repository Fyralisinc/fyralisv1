import hashlib
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.semantic_loop.learning import (
    ActiveSynthesizedEntry,
    LearningCounterexampleReview,
    LearningStateEntryVersion,
    LearningTrajectory,
    ShadowLearningContext,
    ShadowLearningProposal,
    assess_shadow_learning_candidate,
    counterexample_review_digest,
    learning_trajectory_from_state_records,
    make_shadow_learning_state_mutation,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateEntryRecord,
    ObjectLocalStateRecord,
    object_local_state_active_entry_set_digest,
)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _trajectory(
    trajectory_id: str,
    episode_id: str,
    entry_version_id: str,
) -> LearningTrajectory:
    return LearningTrajectory(
        trajectory_id=trajectory_id,
        episode_id=episode_id,
        access_scope_digest=_digest("scope"),
        entries=(
            LearningStateEntryVersion(
                object_id=ObjectId("handoff-workflow"),
                state_version=int(trajectory_id.removeprefix("trajectory-")),
                state_effect_digest=_digest(trajectory_id),
                entry_version_id=entry_version_id,
                dimension="legal-to-platform handoff delay",
                statement=f"{episode_id} experienced a legal-to-platform handoff delay.",
            ),
        ),
    )


def _context(
    *,
    reviewed: tuple[str, ...] = ("trajectory-c",),
    counterexamples: tuple[str, ...] = ("trajectory-c",),
    active: tuple[ActiveSynthesizedEntry, ...] = (),
) -> ShadowLearningContext:
    return ShadowLearningContext(
        access_scope_digest=_digest("scope"),
        trajectories=(
            _trajectory("trajectory-1", "launch-a", "entry-a-v1"),
            _trajectory("trajectory-2", "launch-b", "entry-b-v1"),
            LearningTrajectory(
                trajectory_id="trajectory-c",
                episode_id="launch-c",
                access_scope_digest=_digest("scope"),
                entries=(
                    LearningStateEntryVersion(
                        object_id=ObjectId("handoff-workflow"),
                        state_version=3,
                        state_effect_digest=_digest("trajectory-c"),
                        entry_version_id="entry-c-v1",
                        dimension="legal-to-platform handoff delay",
                        statement="The expedited launch completed without a handoff delay.",
                    ),
                ),
            ),
        ),
        eligible_owner_ids_nearest_first=(
            ObjectId("handoff-workflow"),
            ObjectId("company"),
        ),
        counterexample_review=LearningCounterexampleReview(
            reviewed_trajectory_ids=reviewed,
            counterexample_trajectory_ids=counterexamples,
            alternative_explanations_considered=("The expedited path may avoid the queue.",),
        ),
        active_synthesized_entries=active,
    )


def _proposal(
    context: ShadowLearningContext,
    **updates: object,
) -> ShadowLearningProposal:
    values: dict[str, object] = {
        "candidate_id": "candidate-handoff-delay",
        "dimension": "legal-to-platform handoff delay",
        "statement": (
            "Regulated launches using the standard legal-to-platform handoff repeatedly incur "
            "a three-to-four-day delay; the expedited path is a counterexample."
        ),
        "owner_object_id": ObjectId("handoff-workflow"),
        "basis_trajectory_ids": ("trajectory-1", "trajectory-2"),
        "basis_entry_version_ids": ("entry-a-v1", "entry-b-v1"),
        "counterexample_review_digest": counterexample_review_digest(context.counterexample_review),
        "addressed_counterexample_trajectory_ids": ("trajectory-c",),
    }
    values.update(updates)
    return ShadowLearningProposal.model_validate(values)


def test_shadow_candidate_passes_structural_gates_without_writing() -> None:
    context = _context()
    proposal = _proposal(context)

    first = assess_shadow_learning_candidate(context, proposal)
    replay = assess_shadow_learning_candidate(context, proposal)

    assert first == replay
    assert first.disposition == "candidate"
    assert first.rejection_reasons == ()
    assert first.natural_owner_id == ObjectId("handoff-workflow")
    assert first.independent_episode_count == 2
    assert first.would_write is False


def test_only_the_exact_admitted_candidate_can_build_a_synthesized_mutation() -> None:
    context = _context()
    proposal = _proposal(context)
    receipt = assess_shadow_learning_candidate(context, proposal)

    mutation = make_shadow_learning_state_mutation(
        context=context,
        proposal=proposal,
        receipt=receipt,
        owner_object_id=receipt.natural_owner_id,
        operation_ordinal=1,
        operation="add",
        dimension=proposal.dimension,
        entry_id="learned-handoff",
        entry_version=1,
        entry_version_id="learned-handoff-v1",
        statement=proposal.statement,
        basis_evidence_ids=(EvidenceId("evidence-a"), EvidenceId("evidence-b")),
        grounded_object_ids=(receipt.natural_owner_id,),
        predecessor_version_id=None,
        close_disposition=None,
        close_reason=None,
    )

    assert mutation.formation_mode == "synthesized"
    assert mutation.basis_state_entry_version_ids == receipt.basis_entry_version_ids
    assert mutation.learning_receipt_digest == receipt.receipt_digest

    with pytest.raises(ValueError, match="natural owner"):
        make_shadow_learning_state_mutation(
            context=context,
            proposal=proposal,
            receipt=receipt,
            owner_object_id=ObjectId("company"),
            operation_ordinal=1,
            operation="add",
            dimension=proposal.dimension,
            entry_id="wrong-owner",
            entry_version=1,
            entry_version_id="wrong-owner-v1",
            statement=proposal.statement,
            basis_evidence_ids=(EvidenceId("evidence-a"), EvidenceId("evidence-b")),
            grounded_object_ids=(ObjectId("company"),),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )

    rejected_proposal = _proposal(context, owner_object_id=ObjectId("company"))
    rejected_receipt = assess_shadow_learning_candidate(context, rejected_proposal)
    with pytest.raises(ValueError, match="rejected shadow Learning"):
        make_shadow_learning_state_mutation(
            context=context,
            proposal=rejected_proposal,
            receipt=rejected_receipt,
            owner_object_id=ObjectId("company"),
            operation_ordinal=1,
            operation="add",
            dimension=rejected_proposal.dimension,
            entry_id="rejected",
            entry_version=1,
            entry_version_id="rejected-v1",
            statement=rejected_proposal.statement,
            basis_evidence_ids=(EvidenceId("evidence-a"), EvidenceId("evidence-b")),
            grounded_object_ids=(ObjectId("company"),),
            predecessor_version_id=None,
            close_disposition=None,
            close_reason=None,
        )


@pytest.mark.parametrize(
    ("update", "expected_reason"),
    (
        (
            {"owner_object_id": ObjectId("company")},
            "wrong_natural_owner",
        ),
        (
            {"counterexample_review_digest": _digest("wrong-review")},
            "counterexample_review_mismatch",
        ),
        (
            {"addressed_counterexample_trajectory_ids": ()},
            "counterexample_not_addressed",
        ),
        (
            {"basis_entry_version_ids": ("entry-a-v1", "invented-v1")},
            "basis_entry_mismatch",
        ),
    ),
)
def test_shadow_candidate_rejects_untrusted_claims(
    update: dict[str, object],
    expected_reason: str,
) -> None:
    context = _context()

    receipt = assess_shadow_learning_candidate(context, _proposal(context, **update))

    assert receipt.disposition == "rejected"
    assert expected_reason in receipt.rejection_reasons
    assert receipt.would_write is False


def test_repeated_source_wording_in_one_episode_is_not_independent() -> None:
    context = _context()
    repeated = context.trajectories[1].model_copy(update={"episode_id": "launch-a"})
    context = context.model_copy(
        update={"trajectories": (context.trajectories[0], repeated, context.trajectories[2])}
    )

    receipt = assess_shadow_learning_candidate(context, _proposal(context))

    assert receipt.independent_episode_count == 1
    assert "insufficient_independent_episodes" in receipt.rejection_reasons


def test_counterexample_search_must_leave_the_supporting_basis() -> None:
    context = _context(reviewed=("trajectory-1",), counterexamples=())
    proposal = _proposal(context, addressed_counterexample_trajectory_ids=())

    receipt = assess_shadow_learning_candidate(context, proposal)

    assert "missing_independent_counterexample_search" in receipt.rejection_reasons


def test_duplicate_is_rejected_only_on_the_natural_owner() -> None:
    statement = (
        "Regulated launches using the standard legal-to-platform handoff repeatedly incur "
        "a three-to-four-day delay; the expedited path is a counterexample."
    )
    duplicate = ActiveSynthesizedEntry(
        owner_object_id=ObjectId("handoff-workflow"),
        entry_version_id="learned-entry-v1",
        dimension="LEGAL-TO-PLATFORM HANDOFF DELAY",
        statement=statement.upper(),
    )
    context = _context(active=(duplicate,))
    receipt = assess_shadow_learning_candidate(context, _proposal(context))

    assert "duplicate_active_synthesized_meaning" in receipt.rejection_reasons

    revision = assess_shadow_learning_candidate(
        context,
        _proposal(context, target_entry_version_id=duplicate.entry_version_id),
    )
    assert revision.disposition == "candidate"

    unrelated = duplicate.model_copy(update={"owner_object_id": ObjectId("unrelated-project")})
    unrelated_context = _context(active=(unrelated,))
    unrelated_receipt = assess_shadow_learning_candidate(
        unrelated_context,
        _proposal(unrelated_context),
    )
    assert unrelated_receipt.disposition == "candidate"


def test_shadow_context_rejects_unfrozen_counterexample_references() -> None:
    with pytest.raises(ValidationError, match="unknown trajectory"):
        _context(reviewed=("trajectory-missing",), counterexamples=())


def test_shadow_context_rejects_a_broader_basis_scope() -> None:
    context = _context()
    broader = context.trajectories[1].model_copy(
        update={"access_scope_digest": _digest("broader-scope")}
    )
    with pytest.raises(ValidationError, match="frozen access scope"):
        ShadowLearningContext(
            access_scope_digest=context.access_scope_digest,
            trajectories=(context.trajectories[0], broader, context.trajectories[2]),
            eligible_owner_ids_nearest_first=context.eligible_owner_ids_nearest_first,
            counterexample_review=context.counterexample_review,
        )


def test_learning_trajectory_projects_exact_entry_versions_from_state_history() -> None:
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token="entry-a"),
        entry_id="entry-a",
        entry_version=1,
        entry_version_id="entry-a-v1",
        dimension="legal-to-platform handoff delay",
        statement="Launch A waited four days at the handoff.",
        basis_evidence_ids=("evidence-a",),
        grounded_object_ids=(ObjectId("handoff-workflow"),),
        predecessor_version_id=None,
        entry_version_digest=_digest("entry-a-v1"),
        created_at=datetime(2026, 8, 23, tzinfo=UTC),
    )
    record = ObjectLocalStateRecord(
        object_id=ObjectId("handoff-workflow"),
        object_version=1,
        state_version=3,
        state_contract_version=2,
        summary=entry.statement,
        supporting_evidence_ids=("evidence-a",),
        active_entry_version_ids=(entry.entry_version_id,),
        active_entry_set_digest=object_local_state_active_entry_set_digest(
            (entry.entry_version_id,)
        ),
        active_entries=(entry,),
        formation_context=None,
        formation_context_digest=None,
        effect_digest=_digest("state-3"),
        created_at=datetime(2026, 8, 23, tzinfo=UTC),
    )

    trajectory = learning_trajectory_from_state_records(
        trajectory_id="trajectory-a",
        episode_id="launch-a",
        access_scope_digest=_digest("scope"),
        records=(record,),
    )

    assert trajectory.entries == (
        LearningStateEntryVersion(
            object_id=ObjectId("handoff-workflow"),
            state_version=3,
            state_effect_digest=record.effect_digest,
            entry_version_id="entry-a-v1",
            dimension="legal-to-platform handoff delay",
            statement="Launch A waited four days at the handoff.",
        ),
    )
