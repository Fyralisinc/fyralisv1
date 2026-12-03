"""A normal terminal transfers unfinished issued research to native custody."""

from dataclasses import replace

import pytest

from fyralis.providers import CodexCliConfig
from fyralis.providers.codex_transport import CodexCliProtocolError
from tests.providers.test_learning_phase_deadlines import _native, _question


@pytest.mark.parametrize("resumed", [False, True])
def test_normal_early_terminal_checkpoints_only_issued_pending_question(resumed):
    clock, checkpoints = [0.0], []

    def checkpoint(payload):
        checkpoints.append(payload)
        return {
            "status": "budget_paused",
            "checkpoint": {"reason": "question_yield", "paused_seed_ids": ["seed"]},
        }

    question = replace(_question(), checkpoint_budget=checkpoint)

    async def actor(sdk):
        if not resumed:
            selected = await sdk.call_tool("select_learning_questions", {"result": {"seeds": []}})
            assert selected.structured_content["seed_ids"] == ["Q1"]
        prepared = await sdk.call_tool("prepare_learning_question", {"seed_id": "Q1"})
        assert not prepared.is_error
        clock[0] = 120.0  # Valid early terminal, not the216s work or240s hard deadline.

    _native(
        clock,
        question,
        actor,
        config=CodexCliConfig(timeout_seconds=240),
        resume_seed_ids=("seed",) if resumed else None,
    )
    assert len(checkpoints) == 1
    assert checkpoints[0]["tool"] == "contact_ended"
    assert checkpoints[0]["arguments"]["pending_tool"] == {
        "tool": "final_status",
        "arguments": {},
    }
    assert question.outcome() is None  # A physical terminal is never a semantic result.


def test_normal_terminal_after_failed_native_callback_remains_unacknowledged():
    clock, checkpoints = [0.0], []

    def failed_read(*args, **kwargs):
        raise RuntimeError("native read callback interrupted")

    question = replace(
        _question(),
        search=failed_read,
        checkpoint_budget=lambda payload: checkpoints.append(payload),
    )

    async def actor(sdk):
        prepared = await sdk.call_tool("prepare_learning_question", {"seed_id": "Q1"})
        assert not prepared.is_error
        failed = await sdk.call_tool(
            "search_state_history", {"seed_id": "Q1", "questions": ["Read the readiness record."]}
        )
        assert failed.is_error
        clock[0] = 120

    with pytest.raises(CodexCliProtocolError, match="unacknowledged questions"):
        _native(
            clock,
            question,
            actor,
            config=CodexCliConfig(timeout_seconds=240),
            resume_seed_ids=("seed",),
        )
    assert not checkpoints and question.outcome() is None
