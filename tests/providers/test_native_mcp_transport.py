"""Injected native transport obeys the same issued tool deadline as the real CLI."""

import asyncio
from contextlib import asynccontextmanager

import pytest

from fyralis.providers.codex_cli import _mcp_command_config
from tests.support import native_mcp


@pytest.mark.parametrize("provider_timeout,tool_timeout", ((120.0, 96.0), (0.125, 0.1)))
def test_native_test_client_binds_read_deadline_to_issued_cli_policy(
    monkeypatch,
    provider_timeout,
    tool_timeout,
):
    seen = {}

    @asynccontextmanager
    async def http(**kwargs):
        seen.update(kwargs)
        yield "http"

    @asynccontextmanager
    async def stream(url, *, http_client):
        assert http_client == "http"
        assert url == "http://localhost:1/mcp"
        yield ("read", "write")

    class Session:
        def __init__(self, *streams, read_timeout_seconds):
            assert streams == ("read", "write")
            seen["request_timeout"] = read_timeout_seconds

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def initialize(self):
            seen["initialized"] = True

    monkeypatch.setattr(native_mcp.httpx2, "AsyncClient", http)
    monkeypatch.setattr(native_mcp, "streamable_http_client", stream)
    monkeypatch.setattr(native_mcp, "ClientSession", Session)
    command = _mcp_command_config("http://localhost:1/mcp", "TEST_BEARER", provider_timeout)

    async def run():
        async with native_mcp.client(command, {"TEST_BEARER": "test-token"}):
            assert seen["initialized"]

    asyncio.run(run())
    assert seen["headers"] == {"Authorization": "Bearer test-token"}
    assert seen["request_timeout"] == tool_timeout
    assert seen["timeout"].read == tool_timeout
    assert (seen["timeout"].connect, seen["timeout"].write, seen["timeout"].pool) == (5, 5, 5)
