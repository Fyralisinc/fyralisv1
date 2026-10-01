"""The native provider advertises and delivers provisional identity context."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.providers.shared_identity_fixture import SharedFixture
from tests.support.providers_shared_identity_core import final


def test_native_resolve_read_is_callable_and_returns_context_delta():
    fixture = SharedFixture()
    calls = []

    def resolve(batch):
        calls.append(batch)
        return {"status": "prepared", "published": False}, fixture.turn

    def runner(command, prompt, workspace, timeout, environment, abort=None):
        assert "resolve_and_read" in prompt
        assert "resolve_and_read" in " ".join(command)
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def exercise():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                assert "resolve_and_read" in names
                assert "apply_identity_decisions" not in names
                result = await session.call_tool(
                    "resolve_and_read", {"batch": {"sources": [], "finish": True}}
                )
                assert not result.is_error
                assert result.structured_content["published"] is False
                assert "context_delta" in result.structured_content
                invalid = await session.call_tool(
                    "resolve_and_read",
                    {"batch": {"sources": [], "finish": True}, "tenant": "spoof"},
                )
                assert invalid.is_error

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"result": {"identity_batch": None, **final()}})
        )
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    provider.propose_atomic_joint_batch(
        fixture.turn,
        [{"source": "S1", "passages": []}],
        fixture.search,
        lambda _: {},
        lambda: fixture.turn,
        resolve_and_read=resolve,
    )
    assert len(calls) == 1
