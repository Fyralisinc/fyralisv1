from types import SimpleNamespace
from typing import Any

import pytest

from fyralis.evaluation import EvaluationOnlyModelAdapter, RenderedPromptLimitExceeded
from fyralis.providers import ScriptedProvider
from fyralis.semantic_loop import (
    NoChange,
    SemanticFinalization,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from scripts.run_assimilation_only_pilot_200 import RENDERED_PROMPT_LIMIT, _validate_signal_prefix


def _signals(count: int) -> tuple[Any, ...]:
    return tuple(
        SimpleNamespace(ordinal=i, role=SimpleNamespace(value="routine"))
        for i in range(1, count + 1)
    )


@pytest.mark.parametrize("count,total", [(200, 201), (500, 1001)])
def test_requested_prefix_does_not_require_consuming_retained_tail(count: int, total: int) -> None:
    signals = _signals(total)
    signals[-1].role.value = "revision"
    _validate_signal_prefix(signals, count)


def test_short_input_is_rejected() -> None:
    with pytest.raises(ValueError, match="prefix"):
        _validate_signal_prefix(_signals(499), 500)


def test_gap_is_rejected() -> None:
    signals = _signals(500)
    signals[20].ordinal = 99
    with pytest.raises(ValueError, match="prefix"):
        _validate_signal_prefix(signals, 500)


def test_revision_in_requested_prefix_is_rejected() -> None:
    signals = _signals(1001)
    signals[499].role.value = "revision"
    with pytest.raises(ValueError, match="prefix"):
        _validate_signal_prefix(signals, 500)


@pytest.mark.parametrize("characters", [200_000, 200_001])
def test_runner_prompt_budget_boundary_without_live_calls(characters: int) -> None:
    assert RENDERED_PROMPT_LIMIT == 200_000
    response = SemanticTurnResponse(
        finalization=SemanticFinalization(no_change=NoChange(reason="control response"))
    )

    class RenderedProvider(ScriptedProvider):
        def render_prompt(self, request: SemanticTurnRequest) -> str:
            return "x" * characters

    provider = RenderedProvider((response,))
    adapter = EvaluationOnlyModelAdapter(
        provider,
        physical_call_limit=1,
        rendered_prompt_character_limit=RENDERED_PROMPT_LIMIT,
    )
    request = SemanticTurnRequest.model_construct()
    if characters == RENDERED_PROMPT_LIMIT:
        assert adapter.deliberate(request) == response
        assert len(provider.requests) == 1
        assert adapter.records[0].rendered_prompt_characters == characters
    else:
        with pytest.raises(RenderedPromptLimitExceeded) as caught:
            adapter.deliberate(request)
        assert caught.value.limit == RENDERED_PROMPT_LIMIT
        assert caught.value.rendered_characters == characters
        assert len(provider.requests) == 0
        assert adapter.records == ()
