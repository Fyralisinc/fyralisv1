"""Acknowledged discovery belongs to the native loop, including exact duplicate ACKs."""

from unittest.mock import patch

import pytest

from tests.semantic_loop.test_native_learning_pass import pass_runtime as pass_runtime
from tests.support.semantic_loop_native_learning_pass import PassModel


def test_native_selection_replays_exact_choice_then_completes_and_cold_replays(pass_runtime):
    loop, frontier, request, original = pass_runtime()

    class NativeSelectionModel(PassModel):
        def run_learning_pass_with_tools(self, discovery, select, prepare, **options):
            self.sessions += 1
            output = self.discover_learning(discovery)
            ids = select(output)
            assert select(output) == ids
            altered = output.model_copy(update={"seeds": ()})
            with pytest.raises(ValueError, match="already acknowledged"):
                select(altered)
            for index, seed_id in enumerate(ids):
                question = prepare(seed_id)
                self.write = index == 0
                result = self.test_learning_hypothesis(question.current())
                question.explain(result.reason)
                question.submit(result)

    model = NativeSelectionModel()
    loop._model = model
    with patch.object(
        loop, "_record_frontier_response", wraps=loop._record_frontier_response
    ) as save:
        result = loop.run_pass_with_tools(frontier, request)
        assert save.call_count == 1
    assert len(result.outcomes) == 2 and model.sessions == 1 and original.sessions == 0
    with patch.object(
        model, "run_learning_pass_with_tools", side_effect=AssertionError("provider")
    ):
        replay = loop.run_pass_with_tools(frontier, request)
    assert replay.replayed and replay.outcomes == result.outcomes
