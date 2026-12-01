"""Standalone Goal uses one deadline across native preparation and actual SDK tools.

These are provider-free transport/typed-session proofs; canonical publication and
timeout recovery have separate native database gates.
"""

import asyncio
import subprocess
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from fyralis.app.goal_reasoning import GoalReasoningSession
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import CodexCliTimeout
from fyralis.semantic_loop import SemanticToolName
from tests.providers.test_goal_source_prerequisites import NativeSession, _case
from tests.support.native_mcp import client


def _standalone(clock, session, actor, *, setup_seconds=0, preflight_seconds=0):
    from fyralis.providers import codex_cli

    timeouts = []

    def forbidden(*args, **kwargs):
        raise AssertionError("No paid model or company transport")

    def runner(command, prompt, workspace, timeout, environment, abort):
        timeouts.append(timeout)
        assert "reference_correction with correct_goal_reasoning" in prompt

        async def drive():
            async with client(command, environment) as sdk:
                await actor(sdk)

        asyncio.run(drive())
        abort()
        Path(command[command.index("--output-last-message") + 1]).write_text(
            '{"status":"completed"}'
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex", timeout_seconds=200),
        runner=forbidden,
        tool_runner=runner,
    )
    original_config = codex_cli._mcp_command_config

    def prepare_config(*args, **kwargs):
        clock[0] += setup_seconds
        return original_config(*args, **kwargs)

    def preflight(_stage):
        clock[0] += preflight_seconds

    with (
        patch.object(codex_cli, "monotonic", side_effect=lambda: clock[0]),
        patch.object(codex_cli, "_mcp_command_config", side_effect=prepare_config),
        patch.object(provider, "preflight_stage", side_effect=preflight),
    ):
        provider.run_goal_reasoning_with_tools(session)
    return timeouts


async def _read_complete(sdk, source):
    page = (await sdk.call_tool("read_goal_source", {"source": source})).structured_content
    while page["continuation"] is not None:
        page = (
            await sdk.call_tool(
                "read_goal_source",
                {
                    "source": page["handle"],
                    "continuation": page["continuation"],
                },
            )
        ).structured_content
    assert page["complete"]


def test_actual_session_clock_precedes_native_preparation_and_start_is_idempotent():
    clock = [100.0]
    question = SimpleNamespace(principal=object())
    prepared = object()
    native_turn = object()
    calls = []

    def steps():
        clock[0] += 2
        yield question

    def answer_steps(request):
        calls.append(request)
        clock[0] += 5
        yield prepared

    loop = SimpleNamespace(
        conversation=Mock(return_value=nullcontext(SimpleNamespace(turn=native_turn)))
    )
    with patch("fyralis.app.goal_reasoning.monotonic", side_effect=lambda: clock[0]):
        session = GoalReasoningSession(SimpleNamespace(answer_steps=answer_steps), loop, steps())
        try:
            assert session.started_at == 100
            assert clock[0] == 107
            assert session.turn is native_turn and calls == [question]
            loop.conversation.assert_called_once_with(prepared)
            clock[0] = 120
            session.start()
            assert session.started_at == 100 and calls == [question]
        finally:
            session.close()


@pytest.mark.parametrize(
    "started_at,elapsed", [(100.0, 14), (None, 7)], ids=["prepared", "deferred"]
)
def test_sdk_goal_deadline_includes_prior_preparation_setup_and_preflight(started_at, elapsed):
    clock = [107.0]
    turn, output = _case()
    session = NativeSession(turn)
    session.started_at = started_at

    async def actor(sdk):
        initial = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert initial["session_time_budget"] == {
            "limit_seconds": 400,
            "elapsed_seconds": elapsed,
            "remaining_seconds": 400 - elapsed,
        }
        clock[0] += 5
        for reference in ("e1", "e_human", "e_condition"):
            await _read_complete(sdk, reference)
        view = (await sdk.call_tool("read_goal_reasoning", {})).structured_content
        assert view["session_time_budget"] == {
            "limit_seconds": 400,
            "elapsed_seconds": elapsed + 5,
            "remaining_seconds": 400 - elapsed - 5,
        }
        final = (
            await sdk.call_tool("submit_goal_reasoning", {"result": output})
        ).structured_content
        assert final["status"] == "completed"

    timeouts = _standalone(clock, session, actor, setup_seconds=3, preflight_seconds=4)
    assert timeouts == [400 - elapsed]
    assert session.completed and len(session.accepted) == 1


def test_sdk_goal_reserve_blocks_new_research_then_required_read_correction_completes():
    clock = [0.0]
    turn, output = _case()
    turn = turn.model_copy(
        update={
            "allowed_tools": (*turn.allowed_tools, SemanticToolName.SEARCH_MEMORY),
        }
    )
    session = NativeSession(turn)
    session.started_at = 0.0
    search = Mock(side_effect=AssertionError("No discretionary Search in finalization reserve"))
    session.turn.execute_search = search

    async def actor(sdk):
        await sdk.call_tool("read_goal_reasoning", {})
        clock[0] = 270
        held = (
            await sdk.call_tool(
                "search_goal_reasoning",
                {
                    "questions": ["Start another broad investigation"],
                },
            )
        ).structured_content
        assert held["status"] == "goal_time_reserved_for_finalization"
        assert held["context_delta"] == held["record_catalog_delta"] == {}
        assert held["session_time_budget"] == {
            "limit_seconds": 400,
            "elapsed_seconds": 270,
            "remaining_seconds": 130,
        }
        routed = (
            await sdk.call_tool(
                "submit_goal_reasoning",
                {
                    "result": {
                        "calls": [
                            {"tool": "search_memory", "questions": ["Another broad investigation"]}
                        ],
                    }
                },
            )
        ).structured_content
        assert routed["status"] == "goal_time_reserved_for_finalization"
        search.assert_not_called()
        mistaken = (
            await sdk.call_tool("submit_goal_reasoning", {"result": output})
        ).structured_content
        assert mistaken["status"] == "rejected"
        assert {row["handle"] for row in mistaken["original_sources"]} == {
            "e1",
            "e_human",
            "e_condition",
        }
        for reference in ("e1", "e_human", "e_condition"):
            await _read_complete(sdk, reference)
        corrected = (
            await sdk.call_tool("submit_goal_reasoning", {"result": output})
        ).structured_content
        assert corrected["status"] == "completed"

    assert _standalone(clock, session, actor) == [400]
    assert session.completed and len(session.accepted) == 1
    assert session.accepted[0].calls[0].goal_gap.conditions[0].status == "unknown"
    search.assert_not_called()


@pytest.mark.parametrize("prior_elapsed,setup_seconds", [(400, 0), (5, 400)])
def test_goal_setup_exhaustion_never_starts_the_transport(prior_elapsed, setup_seconds):
    clock = [100.0 + prior_elapsed]
    session = NativeSession(_case()[0])
    session.started_at = 100.0
    contacts = []

    async def forbidden_actor(_sdk):
        contacts.append(True)
        raise AssertionError("Exhausted preparation must not contact a provider")

    with pytest.raises(CodexCliTimeout, match="Goal setup exhausted the session deadline"):
        _standalone(clock, session, forbidden_actor, setup_seconds=setup_seconds)
    assert contacts == [] and session.accepted == [] and not session.completed
