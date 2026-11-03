from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, cast

import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp_types import CallToolResult
from pydantic import JsonValue

from fyralis.connectors.mcp.types import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)


class McpIngestionError(Exception):
    """A credential-free MCP ingestion failure."""


class McpRateLimitError(McpIngestionError):
    def __init__(self, retry_after_seconds: float) -> None:
        if retry_after_seconds < 0 or retry_after_seconds > 300:
            raise ValueError("MCP retry delay must be between zero and 300 seconds")
        super().__init__("MCP server rate limited the call")
        self.retry_after_seconds = retry_after_seconds


class McpProtocolClient(Protocol):
    async def discover(self) -> McpToolCatalogV1: ...

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1: ...


class StreamableHttpMcpClientV1:
    def __init__(
        self,
        authority: McpInstallationAuthorityV1,
        credential: McpRuntimeCredentialV1 | None = None,
        *,
        auth: httpx2.Auth | None = None,
        timeout_seconds: float = 30,
        client_factory: Callable[..., httpx2.AsyncClient] = httpx2.AsyncClient,
    ) -> None:
        if not authority.enabled:
            raise McpIngestionError("MCP installation is disabled")
        if timeout_seconds <= 0 or timeout_seconds > 300:
            raise ValueError("MCP timeout must be between zero and 300 seconds")
        if (credential is None) == (auth is None):
            raise ValueError("MCP client requires exactly one credential or OAuth provider")
        self._authority = authority
        self._credential = credential
        self._auth = auth
        self._timeout_seconds = timeout_seconds
        self._client_factory = client_factory

    def __repr__(self) -> str:
        return (
            "StreamableHttpMcpClientV1("
            f"server_url={self._authority.server_url!r}, credential=**********)"
        )

    async def discover(self) -> McpToolCatalogV1:
        client_options = self._client_options()
        try:
            async with (
                self._client_factory(**client_options) as http_client,
                streamable_http_client(
                    self._authority.server_url,
                    http_client=http_client,
                ) as streams,
                ClientSession(*streams) as session,
            ):
                negotiated = await _negotiate(session, self._authority.protocol_mode)
                return await _catalog(session, negotiated)
        except Exception as error:
            retry_after = _retry_after(error)
            if retry_after is not None:
                raise McpRateLimitError(retry_after) from error
            raise McpIngestionError("MCP discovery failed") from error

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        client_options = self._client_options()
        try:
            async with (
                self._client_factory(**client_options) as http_client,
                streamable_http_client(
                    self._authority.server_url,
                    http_client=http_client,
                ) as streams,
                ClientSession(*streams) as session,
            ):
                negotiated = await _negotiate(session, self._authority.protocol_mode)
                catalog = await _catalog(session, negotiated)
                result = await session.call_tool(
                    tool_name,
                    arguments,
                    read_timeout_seconds=self._timeout_seconds,
                )
        except Exception as error:
            retry_after = _retry_after(error)
            if retry_after is not None:
                raise McpRateLimitError(retry_after) from error
            raise McpIngestionError("MCP discovery or tool call failed") from error
        if not isinstance(result, CallToolResult):
            raise McpIngestionError("MCP tool did not return a complete result")
        if result.is_error:
            raise McpIngestionError("MCP tool returned an error result")
        return McpExecutionV1(
            catalog=catalog,
            result=cast(
                dict[str, JsonValue], result.model_dump(mode="json", by_alias=True)
            ),
        )

    def _client_options(self) -> dict[str, object]:
        options: dict[str, object] = {"timeout": self._timeout_seconds}
        if self._credential is not None:
            options["headers"] = {
                "Authorization": f"Bearer {self._credential.bearer_token.get_secret_value()}"
            }
        else:
            options["auth"] = self._auth
        return options


async def _negotiate(session: ClientSession, mode: str) -> tuple[str, str, str]:
    if mode == "modern":
        await session.discover()
        server = session.server_info
        if session.protocol_version is None or server is None:
            raise McpIngestionError("modern MCP server omitted negotiated identity")
        return session.protocol_version, server.name, server.version
    initialized = await session.initialize()
    return (
        initialized.protocol_version,
        initialized.server_info.name,
        initialized.server_info.version,
    )


async def _catalog(session: ClientSession, negotiated: tuple[str, str, str]) -> McpToolCatalogV1:
    tools: list[McpToolDefinitionV1] = []
    cursor: str | None = None
    while True:
        params = None if cursor is None else {"cursor": cursor}
        listed = await session.list_tools(params=cast(Any, params))
        tools.extend(_tool_definition(item) for item in listed.tools)
        cursor = listed.next_cursor
        if cursor is None:
            break
    return McpToolCatalogV1(
        protocol_version=negotiated[0],
        server_name=negotiated[1],
        server_version=negotiated[2],
        tools=tuple(tools),
    )


def _tool_definition(value: object) -> McpToolDefinitionV1:
    dumped = cast(Any, value).model_dump(mode="json", by_alias=True)
    annotations = dumped.get("annotations")
    return McpToolDefinitionV1(
        name=dumped["name"],
        title=dumped.get("title"),
        description=dumped.get("description"),
        input_schema=dumped["inputSchema"],
        output_schema=dumped.get("outputSchema"),
        annotations=annotations,
    )


def _retry_after(error: Exception) -> float | None:
    current: BaseException | None = error
    while current is not None:
        response = getattr(current, "response", None)
        if response is not None and getattr(response, "status_code", None) == 429:
            raw = response.headers.get("Retry-After")
            if raw is None:
                return 1.0
            try:
                return min(float(raw), 300.0)
            except ValueError:
                return 1.0
        current = current.__cause__
    return None
