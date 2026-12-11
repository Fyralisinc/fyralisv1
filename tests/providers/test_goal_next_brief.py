"""Check exact lookup of a schema omitted from the initial brief through the installed MCP."""

import asyncio
import json
from itertools import pairwise

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop.goal_next import GoalNextOperations, GoalNextTool
from tests.providers.test_goal_context_pagination import SavedPort, connection
from tests.providers.test_goal_next_answer import request
from tests.support.native_mcp import client


def test_execution_next_reads_an_exact_schema_via_mcp():
    operation = GoalNextTool(
        tool_id="simulator.measure",
        version=2,
        effect="read",
        description="Read the independent cohort measurement.",
        input_schema={"type": "object", "properties": {"cohort": {"type": "string"}}},
        output_schema={
            "type": "object",
            "properties": {
                "report": {"type": "object", "properties": {"conversion": {"type": "number"}}}
            },
        },
    )
    turn = request()
    offer = turn.goal_next_context.model_copy(
        update={
            "operations": GoalNextOperations(
                tools=(operation,), resource_ids=(), oneoff_available=False, handoffs=("factual",)
            ),
        }
    )
    turn = turn.model_copy(
        update={
            "goal_next_context": offer,
            "prompt_version": "pilot:goal-next-v21",
            "max_input_characters": 100_000,
        }
    )
    port = SavedPort([turn])
    provider = CodexCliProvider(CodexCliConfig(executable="/providers-disabled/codex"))
    callbacks = provider._goal_reasoning_tools(port)
    brief = json.loads(callbacks["_execution_brief"]().split("CURRENT EXECUTION NEXT\n", 1)[1])
    (first_card,) = brief["current_goal_next"]["operations"]["tools"]
    assert first_card["output_fields"] == ["report"]
    assert "output_schema" not in first_card

    async def exact(command, environment):
        async with client(command, environment) as sdk:
            for arguments in ({}, {"view": "restore"}):
                status = await sdk.call_tool("read_goal_reasoning", arguments)
                assert not status.is_error
                assert set(status.structured_content) == {"status", "instruction"}
            reply = await sdk.call_tool(
                "read_goal_reasoning",
                {"operation": operation.tool_id, "version": operation.version},
            )
            assert not reply.is_error
            assert reply.structured_content["operation"] == operation.model_dump(mode="json")
            full = await sdk.call_tool("read_goal_reasoning", {"view": "full"})
            assert not full.is_error
            assert full.structured_content["status"] == "pending"
            restored = full.structured_content["context_delta"]["goal_next_context"]["replace"]
            assert restored["operations"]["tools"][0]["tool_id"] == operation.tool_id

    with CodexSearchMcpServer(None, goal_reasoning_tools=callbacks) as server:
        asyncio.run(exact(*connection(server)))


def test_missing_execution_fact_releases_a_blocker_without_a_tool_session():
    from pathlib import Path
    from subprocess import CompletedProcess

    from tests.support.answer_basis import authored_answer

    turn = request()
    offer = turn.goal_next_context.model_copy(
        update={
            "operations": GoalNextOperations(
                tools=(), resource_ids=(), oneoff_available=False, handoffs=()
            ),
        }
    )
    turn = turn.model_copy(update={"goal_next_context": offer, "max_input_characters": 100_000})

    class Port(SavedPort):
        accepted = None

        def accept(self, response):
            self.accepted, self.completed, self.turn = response.calls[0], True, None

    port = Port([turn])
    contacts = []

    def structured(command, prompt, workspace, timeout):
        contacts.append("decision")
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        result = authored_answer(
            {
                "calls": [
                    {
                        "tool": "answer",
                        "segments": [
                            {
                                "text": "The current saved state is unavailable.",
                                "factual": False,
                                "citation_handles": [],
                            }
                        ],
                        "coverage_statement": "Read the current saved state before deciding.",
                        "goal_next": {"status": "insufficient_context", "recommendation": None},
                    }
                ]
            },
            schema,
        )
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return CompletedProcess(command, 0, "", "")

    def repl(*args):
        contacts.append("broad fallback")
        raise AssertionError("A missing fact reopened the broad model tool session")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex"), runner=structured, tool_runner=repl
    )
    provider.run_goal_reasoning_with_tools(port)
    assert contacts == ["decision"]
    assert port.accepted.goal_next.status == "insufficient_context"


def test_execution_next_fits_compacts_hydrates_and_corrects_at_native_submit():
    from pathlib import Path
    from subprocess import CompletedProcess

    from tests.support.answer_basis import authored_answer

    turn = request()
    original = turn.context.visible_evidence[0]
    original = original.model_copy(update={"content": "Original approval text. " * 120})
    other = original.model_copy(
        update={
            "handle": original.handle.model_copy(update={"token": "other-original"}),
            "content": "Unneeded long history. " * 4000,
        }
    )
    context = turn.context.model_copy(update={"visible_evidence": (original, other)})
    operation = GoalNextTool(
        tool_id="simulator.inspect",
        version=7,
        effect="read",
        description="Inspect current state.",
        input_schema={"type": "object"},
        output_schema={"type": "object", "properties": {}},
    )
    offer = turn.goal_next_context.model_copy(
        update={
            "operations": GoalNextOperations(
                tools=(operation,),
                resource_ids=(),
                oneoff_available=False,
                handoffs=(),
            )
        }
    )
    turn = turn.model_copy(
        update={
            "context": context,
            "goal_next_context": offer,
            "max_input_characters": 24_000,
            "model_evidence_handles": (original.handle, other.handle),
        }
    )

    class Port(SavedPort):
        accepted = None

        def accept(self, response):
            self.accepted, self.completed, self.turn = response.calls[0], True, None

    port = Port([turn])
    packets = []

    def structured(command, prompt, workspace, timeout):
        schema_path = Path(command[command.index("--output-schema") + 1])
        schema_raw = schema_path.read_text()
        schema = json.loads(schema_raw)
        assert len(prompt) + len(schema_raw) <= turn.max_input_characters
        for feature in ("code_mode", "code_mode_only"):
            assert ("--disable", feature) in tuple(pairwise(command))
        packet = json.JSONDecoder().raw_decode(prompt.split("CURRENT EXECUTION NEXT\n", 1)[1])[0]
        packets.append(packet)
        current, past = packet["originals"]
        assert not past["complete"] and "content" not in past
        if len(packets) == 1:
            assert not current["complete"]
            result = {
                "calls": [
                    {
                        "tool": "read_goal_inputs",
                        "sources": [original.handle.token],
                        "operations": [
                            {"tool_id": operation.tool_id, "version": operation.version}
                        ],
                    }
                ]
            }
        else:
            assert current["complete"] and current["content"] == original.content
            assert (
                packet["current_goal_next"]["operations"]["tools"][0]["output_schema"]
                == operation.output_schema
            )
            if len(packets) == 3:
                assert "Correct the native response" in prompt
            citation = original.handle.token if len(packets) == 3 else "not-an-issued-original"
            result = authored_answer(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": "The approval is on record.",
                                    "factual": True,
                                    "basis": [citation],
                                }
                            ],
                            "coverage_statement": "The current observation establishes the scope.",
                            "goal_next": {"status": "no_next", "recommendation": None},
                        }
                    ]
                },
                schema,
            )
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        return CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex"), runner=structured
    )
    provider.run_goal_reasoning_with_tools(port)

    assert len(packets) == 3
    assert port.accepted.goal_next.status == "no_next"


def test_one_structured_invocation_reserves_one_physical_gateway_contact():
    from concurrent.futures import ThreadPoolExecutor
    from datetime import UTC, datetime, timedelta
    from threading import Event
    from types import SimpleNamespace

    import pytest

    from fyralis.foundation import PursuitDispatchDenied
    from fyralis.providers.pursuit_dispatch import (
        PursuitDispatch,
        PursuitGatewayAllowance,
        current_dispatch,
        one_provider_contact,
        pursuit_dispatch,
    )

    reserved = []
    reserving, finish = Event(), Event()

    def reserve(request, kind):
        reserved.append((request, kind))
        reserving.set()
        assert finish.wait(5)

    scope = PursuitDispatch(
        pursuit_id="sample",
        reserve=reserve,
        settle=lambda *args, **kwargs: None,
        allowance=lambda: SimpleNamespace(deadline=datetime.now(UTC) + timedelta(seconds=60)),
        provider_free=False,
        require_live_gate=lambda: None,
    )
    with pursuit_dispatch(scope), one_provider_contact():
        gateway = PursuitGatewayAllowance(
            current_dispatch(),
            model="example",
            record_response=lambda *_: None,
            call_timeout=1,
        )
        with ThreadPoolExecutor(max_workers=2) as pool:
            pending = pool.submit(gateway.reserve, "Goal Next", True, b"{}")
            try:
                assert reserving.wait(5)
                with pytest.raises(PursuitDispatchDenied):
                    pool.submit(gateway.reserve, "Goal Next", True, b"{}").result(timeout=2)
            finally:
                finish.set()
            first = pending.result(timeout=5)
    assert reserved == [(first, "model")]


def test_execution_next_completes_a_mixed_lookup_at_the_native_boundary():
    from pathlib import Path
    from subprocess import CompletedProcess

    from fyralis.semantic_loop.goal_next import GoalNextVerification
    from tests.support.answer_basis import authored_answer

    turn = request()
    source = turn.context.visible_evidence[0]
    lookup, verifier = (
        GoalNextTool(
            tool_id=tool_id,
            version=1,
            effect="read",
            description=description,
            input_schema={"type": "object"},
            output_schema={"type": "object", "properties": {"done": {"type": "boolean"}}},
        )
        for tool_id, description in (
            ("simulator.policy", "Read the current scoped policy."),
            ("simulator.verify", "Verify the independent result."),
        )
    )
    verification = GoalNextVerification(
        profile_id="independent-result",
        tool_id=verifier.tool_id,
        version=1,
        pointer="/done",
        expected=True,
        semantics="Check an independent result.",
        requires_resources=False,
        required_profiles=(),
    )
    offer = turn.goal_next_context.model_copy(
        update={
            "operations": GoalNextOperations(
                tools=(lookup, verifier),
                resource_ids=(),
                oneoff_available=True,
                handoffs=("factual",),
                verification_profiles=(verification,),
            )
        }
    )
    turn = turn.model_copy(update={"goal_next_context": offer, "max_input_characters": 28_000})

    class Port(SavedPort):
        accepted = None

        def accept(self, response):
            self.accepted, self.completed, self.turn = response.calls[0], True, None

    port = Port([turn])
    packets = []

    def structured(command, prompt, workspace, timeout):
        schema_raw = Path(command[command.index("--output-schema") + 1]).read_text()
        assert len(prompt) + len(schema_raw) <= turn.max_input_characters
        packet = json.JSONDecoder().raw_decode(prompt.split("CURRENT EXECUTION NEXT\n", 1)[1])[0]
        packets.append(packet)
        operations = {
            item["tool_id"]: item for item in packet["current_goal_next"]["operations"]["tools"]
        }
        assert operations[verifier.tool_id]["output_schema"] == verifier.output_schema
        if len(packets) == 1:
            assert packet["originals"][0]["complete"]
            assert "output_fields" in operations[lookup.tool_id]
            response = {
                "calls": [
                    {
                        "tool": "read_goal_inputs",
                        "sources": [source.handle.token],
                        "operations": [
                            {"tool_id": item.tool_id, "version": 1} for item in (lookup, verifier)
                        ],
                    }
                ]
            }
        else:
            assert len(packets) == 2 and "The single lookup is used." in prompt
            assert operations[lookup.tool_id]["output_schema"] == lookup.output_schema
            assert packet["originals"][0]["content"] == source.content
            response = authored_answer(
                {
                    "calls": [
                        {
                            "tool": "answer",
                            "segments": [
                                {
                                    "text": "The certificate is still unissued.",
                                    "factual": True,
                                    "basis": [source.handle.token],
                                }
                            ],
                            "coverage_statement": "The original shows the remaining condition.",
                            "goal_next": {"status": "no_next", "recommendation": None},
                        }
                    ]
                },
                json.loads(schema_raw),
            )
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        return CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(
        CodexCliConfig(executable="/providers-disabled/codex"), runner=structured
    )
    provider.run_goal_reasoning_with_tools(port)
    assert len(packets) == 2 and port.accepted.goal_next.status == "no_next"
