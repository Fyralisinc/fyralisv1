"""Registered document continuation reaches the host only through its current wire contract."""

import asyncio

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.providers.codex_search_mcp import CodexSearchMcpServer


def test_document_section_wire_success_rejection_and_current_authority():
    seen = []
    authorized = True
    selected = "h_document_section"
    expected = {
        "sections": [{"evidence": selected, "adjacent_evidence": ["h_next_section"]}],
        "context_delta": {"evidence": {"upsert": [{"handle": "h_next_section"}]}},
    }

    def read(handles):
        seen.append(handles)
        if handles != (selected,) or not authorized:
            raise ValueError("unissued or no longer visible")
        return expected

    async def exercise(server):
        nonlocal authorized
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            assert {tool.name for tool in (await sdk.list_tools()).tools} == {
                "search_memory",
                "read_document_sections",
            }
            for invalid in (
                {"evidence": []},
                {"evidence": [selected] * 9},
                {"evidence": [selected], "tenant": "override"},
            ):
                result = await sdk.call_tool("read_document_sections", invalid)
                assert result.is_error
                assert result.structured_content["error"] == (
                    "read_document_sections_invalid_arguments"
                )
                assert seen == []
            first = await sdk.call_tool("read_document_sections", {"evidence": [selected]})
            assert not first.is_error and first.structured_content == expected
            unissued = await sdk.call_tool("read_document_sections", {"evidence": ["h_forged"]})
            assert unissued.structured_content["error"] == "document_read_rejected"
            assert unissued.structured_content["path"] == "/evidence"
            authorized = False
            revoked = await sdk.call_tool("read_document_sections", {"evidence": [selected]})
            assert revoked.structured_content["error"] == "document_read_rejected"
            authorized = True
            restored = await sdk.call_tool("read_document_sections", {"evidence": [selected]})
            assert not restored.is_error and restored.structured_content == expected

    def search(_request):
        raise AssertionError("Document continuation must not issue a Search")

    with CodexSearchMcpServer(search, read_document_sections=read) as server:
        asyncio.run(exercise(server))
    assert seen == [(selected,), ("h_forged",), (selected,), (selected,)]
