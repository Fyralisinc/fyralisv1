"""A host defect kills a native client before it can receive repair feedback."""

import os
import sys
import time
from types import SimpleNamespace

import pytest

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import _run_process
from fyralis.semantic_loop.belief_reconciliation import reconciliation_request
from fyralis.semantic_loop.errors import SemanticHostDefect
from tests.support.providers_native_belief_search import native_turn


def test_missing_signal_type_is_a_host_defect():
    turn = native_turn()
    evidence = turn.context.visible_evidence[0].model_copy(update={"signal_type": None})
    turn = turn.model_copy(
        update={"context": turn.context.model_copy(update={"visible_evidence": (evidence,)})}
    )
    with pytest.raises(SemanticHostDefect, match="requires signal types"):
        reconciliation_request(turn)


@pytest.mark.parametrize(
    ("tool", "failure"),
    [
        ("search_memory", SemanticHostDefect),
        ("stage_state_changes", SemanticHostDefect),
        ("apply_identity_decisions", SemanticHostDefect),
        ("prepare_learning_question", SemanticHostDefect),
    ],
)
def test_host_defect_prevents_tool_response_and_kills_client(tmp_path, tool, failure):
    marker = tmp_path / "received-response"
    events = []

    def broken(*_):
        raise failure("trusted context cannot be delivered")

    def search(_):
        return SimpleNamespace(model_dump=lambda **_: {})

    kwargs = (
        {"refresh_context": broken}
        if tool == "search_memory"
        else {"state_review_tools": {"stage": broken, "amend": broken}}
    )
    if tool == "apply_identity_decisions":
        kwargs = {"identity_batch_tools": {"apply": broken, "lookup": broken}}
    if tool == "prepare_learning_question":
        kwargs = {
            "learning_pass_tools": {"prepare_learning_question": lambda _: {"bad": "host output"}}
        }
    with CodexSearchMcpServer(
        None if tool == "prepare_learning_question" else search, **kwargs
    ) as server:
        code = (
            """
import asyncio, os
from pathlib import Path
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def run():
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": "Bearer " + os.environ["TEST_TOKEN"]}
        ) as client,
        streamable_http_client(os.environ["TEST_URL"], http_client=client) as streams,
        ClientSession(*streams) as session,
    ):
        await session.initialize()
        await session.call_tool(TOOL, ARGS)
        Path(MARKER).touch()
asyncio.run(run())
""".replace("TOOL", repr(tool))
            .replace(
                "ARGS",
                repr(
                    {"questions": ["What changed?"]}
                    if tool == "search_memory"
                    else {"batch": {"sources": [], "finish": True}}
                    if tool == "apply_identity_decisions"
                    else {"seed_id": "selected-question"}
                    if tool == "prepare_learning_question"
                    else {"submission": {}}
                ),
            )
            .replace("MARKER", repr(str(marker)))
        )
        started = time.monotonic()
        with pytest.raises(failure):
            _run_process(
                (sys.executable, "-c", code),
                "",
                tmp_path,
                15,
                child_environment={"TEST_TOKEN": server.token, "TEST_URL": server.url},
                diagnostic_sink=events.append,
                abort=server.raise_if_host_defect,
            )
        assert time.monotonic() - started < 10
        assert not marker.exists()
        pid = next(e["pid"] for e in events if e["event"] == "process_started")
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    assert not marker.exists()
