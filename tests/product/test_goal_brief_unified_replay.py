from contextlib import closing

import pytest

from fyralis.answering import GoalNextResolveRequest
from fyralis.app.goal_briefs import GoalBriefRefreshRequest, refresh_goal_brief
from fyralis.app.goal_gaps import GoalGapStatus
from fyralis.app.goal_reasoning import GoalReasoningSession, goal_update_steps
from fyralis.semantic_loop.goals import goal_digest
from tests.goals.test_goal_next_maintenance import maintained as maintained


@pytest.mark.parametrize("legacy", [False, True])
def test_brief_reuses_one_next_and_preserves_historical_command_recovery(
    maintained, monkeypatch, legacy
):
    app, model, reader, goal = maintained
    get = app.goal_gaps.get

    def without_discarded_connections(*args, **kwargs):
        assert kwargs.get("include_connections") is False
        return get(*args, **kwargs)

    command = GoalBriefRefreshRequest(
        command_id="one-brief", expected_goal_version_id=goal.version_id
    )
    key = "brief:" + goal_digest([command.command_id])[:32]
    legacy_next = None
    if legacy:
        gap = app.goal_gaps.refresh(
            reader, goal.goal_id, key, expected_goal_version_id=goal.version_id
        )
        legacy_next = app.goal_next.resolve(
            reader,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id=key + ":next",
                expected_goal_version_id=goal.version_id,
                expected_gap_assessment_id=gap.assessment_id,
            ),
        )
    else:

        def unified(principal, refresh_id):
            with closing(
                GoalReasoningSession(
                    app.answering,
                    app.semantic_loop,
                    goal_update_steps(app.goal_gaps, app.goal_next, principal, (refresh_id,)),
                )
            ) as session:
                while session.turn is not None:
                    session.accept(model.deliberate(session.turn.request))
                return GoalGapStatus.model_validate(session.result[0]["gap"])

        monkeypatch.setattr(app.goal_gaps, "_reasoner", unified)
    monkeypatch.setattr(app.goal_gaps, "get", without_discarded_connections)
    result = refresh_goal_brief(app.goal_gaps, app.goal_next, reader, goal.goal_id, command)
    assert result.next_status == "completed"
    assert len(model.requests) == 4  # One Gap plus one Next, with their fixture Search steps.
    if legacy:
        assert result.next_run_id == legacy_next.run_id
    else:
        assert result.next_run_id == app.goal_next.run_id(
            reader, "automatic:" + str(result.refresh.assessment_id)
        )
    again = refresh_goal_brief(app.goal_gaps, app.goal_next, reader, goal.goal_id, command)
    assert again == result and len(model.requests) == 4
