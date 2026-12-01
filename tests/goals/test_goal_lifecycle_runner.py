"""Qualification orchestration is checked without provider calls before live invocation."""

from fyralis.app import compose_runtime
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.qualify_goal_lifecycle import CAPABILITIES, run_lifecycle
from tests.goals.test_goal_runtime import GoalProvider


def test_lifecycle_screen_setup_and_replays(connection_factory):
    class Scripted(GoalProvider):
        def deliberate(self, request):
            # Reopening first looks up the closed Goal; multiple turns retain one event.
            event = int(str(request.context.snapshot.scope_id).rsplit("-", 1)[1])
            self.operation = ("add", "revise", "close", "reopen")[event - 1]
            return super().deliberate(request)

    provider = Scripted()
    app = compose_runtime(
        connection_factory,
        provider,
        normal_write_capabilities=CAPABILITIES,
        semantic_config=SemanticExecutionConfig(max_protocol_corrections=0, max_semantic_repairs=0),
    )
    receipts = {}
    results = run_lifecycle(app, receipts.__setitem__, ask=False)
    assert [row["operation"] for row in results] == ["add", "revise", "close", "reopen"]
    assert len(provider.requests) == 5  # One closed-Goal lookup, no replay model calls.
    assert [str(r.context.snapshot.scope_id) for r in provider.requests] == [
        "goal-lifecycle-1",
        "goal-lifecycle-2",
        "goal-lifecycle-3",
        "goal-lifecycle-4",
        "goal-lifecycle-4",
    ]
    assert "step-4-state-history.json" in receipts
