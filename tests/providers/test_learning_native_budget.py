"""Expanded Learning exploration must fit without relaxing non-Learning tool budgets."""

import asyncio

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.learning_material import material_context
from fyralis.semantic_loop.scientific_learning import LearningBudgetPaused
from tests.support.providers_learning_material import request_with_entries


@pytest.mark.parametrize("chunks", [(128,), (64, 64)])
def test_learning_read_allowance_exceeds_old_pass_cap_and_still_terminates(chunks):
    material = material_context(request_with_entries()).model_dump(mode="json")
    calls = []

    def prepare(payload):
        calls.append(payload)
        return material

    with CodexSearchMcpServer(
        None, learning_pass_tools={"prepare_learning_question": prepare}
    ) as server:

        async def drive(count, last):
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                for _ in range(count):
                    result = await session.call_tool(
                        "prepare_learning_question", {"seed_id": material["seed_id"]}
                    )
                    assert not result.is_error, result
                if not last:
                    return
                exhausted = await session.call_tool(
                    "prepare_learning_question", {"seed_id": material["seed_id"]}
                )
                assert exhausted.is_error
                assert "budget exhausted" in exhausted.content[0].text
                assert len(calls) == 128

        for index, count in enumerate(chunks):
            asyncio.run(drive(count, index == len(chunks) - 1))


def test_budget_checkpoint_precedes_abort_and_blocks_further_tools():
    material = material_context(request_with_entries()).model_dump(mode="json")
    checkpoints = []
    reads = []

    def prepare(payload):
        reads.append(payload)
        return material

    def checkpoint(tool, payload):
        checkpoints.append((tool, payload))
        return {"status": "budget_paused", "reason": "tool_budget"}

    with CodexSearchMcpServer(
        None,
        learning_pass_tools={"prepare_learning_question": prepare},
        learning_budget_checkpoint=checkpoint,
    ) as server:

        async def drive():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                for _ in range(128):
                    result = await session.call_tool(
                        "prepare_learning_question", {"seed_id": "seed"}
                    )
                    assert not result.is_error
                for _ in range(2):
                    stopped = await session.call_tool(
                        "prepare_learning_question", {"seed_id": "seed"}
                    )
                    assert (
                        stopped.is_error and stopped.structured_content["status"] == "budget_paused"
                    )
                assert len(reads) == 128 and checkpoints == [
                    ("prepare_learning_question", {"seed_id": "seed"})
                ]
                with pytest.raises(LearningBudgetPaused, match="checkpoint saved"):
                    server.raise_if_host_defect()

        asyncio.run(drive())
