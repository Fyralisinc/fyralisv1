"""Saved Goal currentness and full historical authorization remain separate."""

import pytest

from fyralis.answering import QuestionCoverageChanged
from fyralis.answering.goal_next_types import GoalNextNotReady, GoalNextResolveRequest
from tests.goals.test_goal_next_core import next_core as next_core
from tests.retrieval.conftest import bind_objects, commit_evidence


def test_new_intake_retains_authorized_assessment_as_historical(next_core, connection_factory):
    app, model, viewer, goal, gaps, next_service = next_core
    owner = app.objects.get(viewer.tenant_id, goal.owner_object_id, viewer)
    extra = commit_evidence(
        app.evidence,
        viewer.tenant_id,
        source="uncited-context",
        item="support",
        content=f"{owner.canonical_name}: Atlas readiness has reported context, not an approval.",
    )
    bind_objects(app.objects, extra, (owner,), viewer)
    first = gaps.refresh(viewer, goal.goal_id, "before-new-intake")
    before = gaps.get(viewer, goal.goal_id).current_gap
    assert before.freshness == "current" and not before.supporting_questions
    saved = gaps._store.get_assessment(viewer, first.assessment_id)
    calls = len(model.requests)
    commit_evidence(
        app.evidence,
        viewer.tenant_id,
        source="synthetic-product-report",
        item="new-information",
        content="A new human report awaits processing; it does not revoke prior sources.",
    )
    with pytest.raises(QuestionCoverageChanged):
        app.answering.reauthorize(viewer, saved.released)
    # The same complete historical authorization used by Goal history still passes.
    app.answering.reauthorize(viewer, saved.released, require_current_coverage=False)
    after = gaps.get(viewer, goal.goal_id).current_gap
    assert len(model.requests) == calls
    assert after.freshness == "stale"
    assert after.assessment_id == before.assessment_id and after.text == before.text
    assert after.answer == before.answer and after.conditions == before.conditions
    assert gaps.history(viewer, goal.goal_id).assessments[0].assessment_id == first.assessment_id
    command = GoalNextResolveRequest(
        command_id="after-intake",
        expected_goal_version_id=goal.version_id,
        expected_gap_assessment_id=first.assessment_id,
    )
    with pytest.raises(GoalNextNotReady, match="needs_gap_refresh"):
        next_service.prepare(viewer, goal.goal_id, command)
    assert len(model.requests) == calls

    # Withdrawal of an uncited input still hides the entire assessment, not just a citation.
    cited = {c.evidence_id for s in saved.released.answer.segments for c in s.citations}
    uncited = extra.evidence_id
    assert uncited in saved.released.receipt.evidence_ids and uncited not in cited
    with connection_factory() as conn:
        (access,) = conn.execute(
            "SELECT access_compartments FROM evidence.items WHERE evidence_id=%s", (uncited,)
        ).fetchone()
        conn.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['hidden'] WHERE evidence_id=%s",
            (uncited,),
        )
    denied = gaps.get(viewer, goal.goal_id).current_gap
    assert denied.freshness == "unavailable" and denied.answer is None and denied.text is None
    assert not gaps.history(viewer, goal.goal_id).assessments
    with connection_factory() as conn:
        conn.execute(
            "UPDATE evidence.items SET access_compartments=%s WHERE evidence_id=%s",
            (access, uncited),
        )
    assert gaps.get(viewer, goal.goal_id).current_gap == after
    assert len(model.requests) == calls

    # The original user interaction completes through explicit native reassessment.
    refreshed = gaps.refresh(viewer, goal.goal_id, "after-new-intake")
    assert refreshed.status == "completed" and refreshed.assessment_id != first.assessment_id
    current = gaps.get(viewer, goal.goal_id).current_gap
    assert current.freshness == "current" and current.assessment_id == refreshed.assessment_id
    prepared = next_service.prepare(
        viewer,
        goal.goal_id,
        command.model_copy(update={"expected_gap_assessment_id": refreshed.assessment_id}),
    )
    assert prepared.gap.assessment_id == refreshed.assessment_id
