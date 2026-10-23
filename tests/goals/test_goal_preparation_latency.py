from fyralis.answering import GoalNextResolveRequest
from tests.goals.test_goal_next_core import next_core as next_core


def test_next_preparation_and_source_context_do_not_discard_bootstraps(next_core, monkeypatch):
    app, model, reader, goal, gaps, service = next_core
    gap = gaps.refresh(reader, goal.goal_id, "before-next-performance")

    def forbidden(*args, **kwargs):
        raise AssertionError("Prepared original support must not pay for discarded broad discovery")

    monkeypatch.setattr(app.retrieval, "bootstrap", forbidden)
    result = service.resolve(
        reader,
        goal.goal_id,
        GoalNextResolveRequest(
            command_id="one-context",
            expected_goal_version_id=goal.version_id,
            expected_gap_assessment_id=gap.assessment_id,
        ),
    )
    assert result.status == "completed"
    assert result.answer.goal_next is not None
    count = len(model.requests)
    assert service.read(reader, goal.goal_id, result.run_id).answer == result.answer
    assert len(model.requests) == count
