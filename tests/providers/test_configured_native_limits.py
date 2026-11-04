import asyncio
import subprocess

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.providers.codex_transport import CodexCliConfig, CodexCliProtocolError
from fyralis.providers.learning_material import material_context
from fyralis.semantic_loop.runtime import SemanticLoop
from tests.semantic_loop.test_native_goal_state_selection import request_and_state
from tests.support.providers_codex_cli import _output_path, _request
from tests.support.providers_learning_material import request_with_entries


@pytest.mark.parametrize("mode", ["goal", "learning"])
def test_configured_tool_limit_through_sdk_counts_invalid_calls_and_preserves_checkpoint(mode):
    reads, checkpoints = [], []
    name = "read_goal_reasoning" if mode == "goal" else "prepare_learning_question"
    view = (
        {"status": "available"}
        if mode == "goal"
        else material_context(request_with_entries()).model_dump(mode="json")
    )
    kwargs = {
        "goal_reasoning_tools" if mode == "goal" else "learning_pass_tools": {
            name: lambda args: reads.append(args) or view
        }
    }
    if mode == "learning":
        kwargs["learning_budget_checkpoint"] = lambda name, args: (
            checkpoints.append((name, args)) or {"status": "budget_paused"}
        )
    with CodexSearchMcpServer(None, tool_call_limit=2, **kwargs) as server:

        async def drive():
            async with (
                httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
                streamable_http_client(server.url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                invalid = await session.call_tool(name, {"unauthorized_limit": 100})
                assert invalid.is_error and not reads
                args = {"view": "changes"} if mode == "goal" else {"seed_id": "seed"}
                accepted = await session.call_tool(name, args)
                assert not accepted.is_error and len(reads) == 1
                exhausted = await session.call_tool(name, args)
                assert exhausted.is_error and len(reads) == 1
                assert len(checkpoints) == (1 if mode == "learning" else 0)

        asyncio.run(drive())


def test_context_target_reaches_native_turn_and_absent_target_keeps_old_digest_shape():
    request, state = request_and_state("gap")
    assert "native_context_characters" not in request.config.model_dump(mode="json")
    changed = request.model_copy(
        update={"config": request.config.model_copy(update={"native_context_characters": 24000})}
    )
    turn = SemanticLoop(None, None, None, None, None, None)._turn_request(changed, state)
    assert turn.max_input_characters == 24000
    assert request.config.native_context_characters is None


def test_configured_response_size_enforced_at_existing_transport_boundary():
    def runner(command, prompt, workspace, timeout):
        _output_path(command).write_bytes(b"x" * 101)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    provider = CodexCliProvider(CodexCliConfig(model="scripted", response_bytes=100), runner=runner)
    with pytest.raises(CodexCliProtocolError) as error:
        provider.deliberate(_request())
    assert error.value.failure_category == "protocol_response_too_large"
