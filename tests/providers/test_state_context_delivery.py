"""Captured Rook delta contract through real MCP transport, with a test-only consumer.

This verifies recoverable content and merge semantics, not what the live model printed/read.
"""

import asyncio
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer

CASES = json.loads(
    (Path(__file__).parent / "fixtures/state_context_delivery/rook.json").read_text()
)["cases"]


@pytest.mark.parametrize("case", CASES, ids=["evan", "sara"])
def test_nonempty_identity_then_empty_finish_then_search_retains_existing_answer(case):
    packets = iter(copy.deepcopy(case["packets"]))
    context = {o["object"]: copy.deepcopy(o) for o in case["initial_objects"]}

    def take(tool):
        packet = next(packets)
        assert packet["tool"] == tool
        return packet["context_delta"]

    def accept(_):
        return {
            "status": "accepted",
            "state_ready": True,
            "context_delta": take("apply_identity_decisions"),
        }

    async def exercise(server):
        target = None
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as session,
        ):
            await session.initialize()
            for index, packet in enumerate(case["packets"]):
                tool = packet["tool"]
                arguments = (
                    {"batch": {"sources": [], "finish": True}}
                    if tool == "apply_identity_decisions"
                    else {"questions": ["Find the existing task status and assignee."]}
                )
                result = await session.call_tool(tool, arguments)
                assert not result.is_error
                delta = result.structured_content["context_delta"]
                assert delta == packet["context_delta"]
                if index == 1:
                    assert delta == {}
                    assert "retain all previously issued State" in result.content[0].text
                # Keyed partial upserts merge owner fields. A supplied beliefs list replaces
                # that owner's list; absent fields retain their previous values.
                objects = delta.get("objects", {})
                for key in objects.get("remove", []):
                    context.pop(key, None)
                for owner in objects.get("upsert", []):
                    context.setdefault(owner["object"], {}).update(copy.deepcopy(owner))
                actual = next(
                    b
                    for o in context.values()
                    for b in o.get("current_beliefs", [])
                    if b["belief"] == case["target"]
                )
                if target is None:
                    target = copy.deepcopy(actual)
                    # State appears once in structured data, never duplicated as text.
                    assert json.dumps(result.model_dump(mode="json")).count(case["target"]) == 1
                assert actual == target
            assert next(packets, None) is None
        assert target is not None
        assert ("recovering" if case["call"] == 11 else "in-progress") in target["current_answer"]

    with CodexSearchMcpServer(
        lambda _: SimpleNamespace(model_dump=lambda **_: {}),
        refresh_context=lambda: take("search_memory"),
        identity_batch_tools={"lookup": lambda _: {}, "apply": accept},
    ) as server:
        asyncio.run(exercise(server))
