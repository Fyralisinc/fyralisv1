"""A fresh reply cannot cross a concurrently committed native inquiry closure."""

import pytest

from tests.goals.test_goal_clarifications import clarifications as clarifications


def test_reply_close_race_rolls_back_and_saved_reply_replays(
    clarifications, connection_factory, monkeypatch
):
    from fyralis.answering import PostgresGoalGapStore
    from fyralis.app.goal_clarifications import GoalClarificationConflict
    from fyralis.foundation import RunId
    from fyralis.semantic_loop import InvestigationDecisionEffect, PostgresInvestigationStore
    from fyralis.semantic_loop.types import InvestigationDisposition, InvestigationDurability

    app, _, p, _, assessment, service, request = clarifications(inquiry=True)
    first = service.submit(p, request)
    original = app.evidence.get(p.tenant_id, assessment.released.receipt.evidence_ids[0], p)
    get_view = PostgresGoalGapStore.get_view
    injected = []

    def close_after_snapshot(self, *args):
        view = get_view(self, *args)
        if not injected:
            injected.append(True)
            PostgresInvestigationStore(connection_factory).apply_effects(
                p.tenant_id,
                RunId(assessment.question_run_id),
                (),
                (
                    InvestigationDecisionEffect(
                        effect_ordinal=95,
                        investigation_id=request.question_id,
                        disposition=InvestigationDisposition.RESOLVED,
                        reason="Concurrent resolution.",
                        evidence_ids=(original.evidence_id,),
                        matched_evidence_sequence=original.evidence_sequence,
                        durability=InvestigationDurability.LOCAL_ONLY,
                    ),
                ),
                max_open=32,
                inactivity_window=100,
                principal=p,
                snapshot=assessment.released.answer.snapshot,
            )
        return view

    with monkeypatch.context() as race:
        race.setattr(PostgresGoalGapStore, "get_view", close_after_snapshot)
        with pytest.raises(GoalClarificationConflict, match=r"Question changed|no longer open"):
            service.submit(p, request.model_copy(update={"command_id": "racing-new-reply"}))
    assert service.submit(p, request).evidence_id == first.evidence_id
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM evidence.items WHERE attributes @> %s::jsonb",
            ('[["response_kind","factual_clarification_not_goal_revision"]]',),
        ).fetchone() == (1,)
