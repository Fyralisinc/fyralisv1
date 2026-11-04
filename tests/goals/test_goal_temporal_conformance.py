"""Currentness changes preserve authorized historical Goal knowledge and fresh fences."""

import pytest

from fyralis.answering import GoalNextConflict, QuestionCoverageChanged
from fyralis.foundation import RunId
from fyralis.semantic_loop import (
    GoalDisposition,
    GoalRejection,
    RunCapability,
    RunMode,
    SemanticRunRequest,
)
from tests.goals.test_goal_next_core import accept_request
from tests.goals.test_goal_next_core import next_core as next_core
from tests.goals.test_unified_goal_reasoning import postgres_database_url as postgres_database_url
from tests.retrieval.conftest import commit_evidence
from tests.support.semantic_loop_object_states import _start_run


def late_goal_rejection(app, reader, goal, source):
    context = _start_run(
        app.retrieval,
        app.journal,
        reader.tenant_id,
        reader,
        app.evidence.get(reader.tenant_id, source, reader),
        "late-goal-rejection",
    )
    request = SemanticRunRequest(
        tenant_id=reader.tenant_id,
        semantic_run_id=RunId("late-goal-rejection"),
        principal=reader,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        context=context,
    )
    with app.journal.claim(request) as lease:
        app.journal.record_goal_disposition(
            request,
            lease,
            GoalDisposition(
                scope_object_ids=goal.grounded_object_ids,
                trigger_evidence_ids=(source,),
                visibility_evidence_ids=(source,),
                rejection=GoalRejection(
                    error_code="goal_proposal_invalid", proposal_digest="a" * 64
                ),
            ),
        )


def test_late_processing_warning_marks_history_stale_and_can_be_reassessed(next_core):
    app, _, reader, goal, gaps, _ = next_core
    first = gaps.refresh(reader, goal.goal_id, "before-processing-warning")
    saved = gaps._store.get_assessment(reader, first.assessment_id)
    before = gaps.get(reader, goal.goal_id).current_gap
    assert not saved.released.receipt.goal_processing_warnings
    late_goal_rejection(app, reader, goal, saved.released.receipt.evidence_ids[0])
    assert app.goals.processing_warnings(
        reader.tenant_id, reader, saved.released.answer.snapshot, goal
    )
    with pytest.raises(QuestionCoverageChanged):
        app.answering.reauthorize(reader, saved.released)
    app.answering.reauthorize(reader, saved.released, require_current_coverage=False)
    historical = gaps.get(reader, goal.goal_id).current_gap
    assert historical.freshness == "stale" and historical.answer == before.answer
    assert gaps.history(reader, goal.goal_id).assessments[0].assessment_id == first.assessment_id
    refreshed = gaps.refresh(reader, goal.goal_id, "after-processing-warning")
    current = gaps.get(reader, goal.goal_id).current_gap
    assert current.freshness == "current" and current.assessment_id == refreshed.assessment_id
    assert current.answer.goal_processing_warnings


def test_reassessment_retains_authorized_prior_originals_after_new_intake(next_core):
    app, _, reader, goal, gaps, _ = next_core
    first = gaps.refresh(reader, goal.goal_id, "before-intake-originals")
    saved = gaps._store.get_assessment(reader, first.assessment_id)
    originals = {
        citation.evidence_id
        for segment in saved.released.answer.segments
        for citation in segment.citations
    }
    assert originals - set(goal.supporting_evidence_ids)
    commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="unrelated-human-report",
        item="received",
        content=(
            "A separate machine report awaits processing and does not revoke earlier originals."
        ),
    )
    refreshed = gaps.refresh(reader, goal.goal_id, "after-intake-originals")
    frozen = gaps._store.get_refresh(reader, refreshed.refresh_id).frozen_request
    assert originals <= set(frozen.question_request.context_evidence_ids)
    current = gaps.get(reader, goal.goal_id).current_gap
    assert current.freshness == "current" and current.assessment_id == refreshed.assessment_id


@pytest.mark.parametrize("relevant", [False, True])
def test_new_intake_retains_old_next_but_blocks_acceptance_and_allows_reassessment(
    next_core, relevant
):
    from tests.goals.test_goal_next_core import resolve_next
    from tests.retrieval.conftest import bind_objects

    app, model, reader, goal, gaps, next_service = next_core
    before, command = resolve_next(next_core)
    source = commit_evidence(
        app.evidence,
        reader.tenant_id,
        source="new-currentness-report",
        item=str(relevant),
        content=(
            "Rook reports new Atlas certificate details awaiting processing."
            if relevant
            else "A separate machine has an unrelated maintenance report."
        ),
    )
    if relevant:
        owner = app.objects.get(reader.tenant_id, goal.owner_object_id, reader)
        bind_objects(app.objects, source, (owner,), reader)
    calls = len(model.requests)
    historical = next_service.read(reader, goal.goal_id, before.run_id)
    assert historical.freshness == "historical" and historical.answer == before.answer
    assert gaps.get(reader, goal.goal_id).current_gap.freshness == "stale"
    with pytest.raises(GoalNextConflict, match="historical"):
        next_service.accept(reader, goal.goal_id, before.run_id, accept_request(before, command))
    assert len(model.requests) == calls
    refreshed = gaps.refresh(reader, goal.goal_id, "refresh-after-intake-" + str(relevant))
    new_command = command.model_copy(
        update={
            "command_id": "next-after-intake-" + str(relevant),
            "expected_gap_assessment_id": refreshed.assessment_id,
        }
    )
    updated = next_service.resolve(reader, goal.goal_id, new_command)
    assert updated.status == "completed" and updated.freshness == "current"
    assert updated.gap_assessment_id == refreshed.assessment_id
    assert next_service.read(reader, goal.goal_id, before.run_id).freshness == "historical"
