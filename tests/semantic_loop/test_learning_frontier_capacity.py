"""Frontier intake no longer shrinks to fit execution capacity."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fyralis.semantic_loop.errors import SemanticRunConflict
from fyralis.semantic_loop.scientific_learning import PostgresScientificLearningLoop


def test_intake_keeps_requested_range_and_does_not_hide_queue_errors():
    request = SimpleNamespace(
        max_meaningful_transitions=64, min_meaningful_transitions=1, capability_need=None
    )
    model = Mock()
    model._claim_frontier_chunk.return_value = ({"through_learning_sequence": 64}, False)
    assert (
        PostgresScientificLearningLoop._claim_frontier(model, request)[0][
            "through_learning_sequence"
        ]
        == 64
    )
    model._claim_frontier_chunk.assert_called_once_with(request, 64)


def test_frontier_failure_is_not_hidden_by_reducing_coverage():
    request = SimpleNamespace(
        max_meaningful_transitions=64, min_meaningful_transitions=1, capability_need=None
    )
    model = Mock()
    model._claim_frontier_chunk.side_effect = SemanticRunConflict("different failure")
    with pytest.raises(SemanticRunConflict, match="different failure"):
        PostgresScientificLearningLoop._claim_frontier(model, request)
    assert model._claim_frontier_chunk.call_count == 1
