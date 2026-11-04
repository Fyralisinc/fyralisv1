"""Qualification orchestration is checked without provider calls before live invocation."""

from fyralis.app import compose_runtime
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.qualify_goal_lifecycle import CAPABILITIES, run_lifecycle
from tests.goals.test_goal_runtime import GoalProvider


def test_lifecycle_screen_setup_and_replays(connection_factory):
    class Scripted(GoalProvider):
        def deliberate(self, request):
            self.operation = ("add", "revise", "close", "reopen")[len(self.requests)]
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
    assert len(provider.requests) == 4  # Replays make no extra model calls.
    assert "step-4-state-history.json" in receipts
