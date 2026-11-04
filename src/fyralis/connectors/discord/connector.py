from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpRateLimitError,
    McpToolCallPlanV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .parsing import (
    parse_application_v1,
    parse_guild_channels_v1,
    parse_message_page_v1,
    parse_thread_member_page_v1,
)
from .types import (
    DISCORD_READ_TOOLS,
    DiscordMcpAuthorityV1,
    DiscordMcpRunV1,
    DiscordNormalizedRecordV1,
    DiscordPermissionNarrowingV1,
)


def build_discord_mcp_connector_v1[ClientT: McpProtocolClient](
    authority: DiscordMcpAuthorityV1,
    client_factory: Callable[[], ClientT],
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> DiscordMcpConnectorV1:
    if not authority.enabled:
        raise McpIngestionError("Discord MCP shim is disabled")
    return DiscordMcpConnectorV1(authority, client_factory(), objects=objects, broker=broker)


class DiscordMcpConnectorV1:
    def __init__(
        self,
        authority: DiscordMcpAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.enabled:
            raise McpIngestionError("Discord MCP shim is disabled")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker

    async def ingest_selected_channels(self, *, observed_at: datetime) -> DiscordMcpRunV1:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Discord observation time must be timezone-aware")
        await self._validate_catalog()
        session = _CustodiedSession(
            self._authority, self._client, self._objects, self._broker, observed_at
        )
        application = await session.call(
            "discord_get_current_application",
            {},
            resource_kind="discord_application",
            resource_id=f"application/{self._authority.application_id}",
        )
        parse_application_v1(application, self._authority)
        channels = await session.call(
            "discord_list_guild_channels",
            {"guild_id": self._authority.guild_id},
            resource_kind="discord_guild_channels",
            resource_id=f"guild/{self._authority.guild_id}/channels",
        )
        narrowing = parse_guild_channels_v1(channels, self._authority)
        narrowings: list[DiscordPermissionNarrowingV1] = []
        if narrowing is not None:
            narrowings.append(narrowing)
            return self._run(observed_at, session, (), narrowings)

        records: list[DiscordNormalizedRecordV1] = []
        seen_items: set[tuple[str, str]] = set()
        for channel in self._authority.selected_channels:
            if channel.kind != "forum":
                await self._messages(session, channel.channel_id, records, narrowings, seen_items)
            if channel.kind == "thread":
                await self._members(session, channel.channel_id, records, narrowings, seen_items)
        return self._run(observed_at, session, tuple(records), narrowings)

    async def _validate_catalog(self) -> None:
        try:
            catalog = await self._client.discover()
        except McpRateLimitError:
            raise
        except Exception as error:
            raise McpIngestionError("Discord MCP catalog discovery failed") from error
        try:
            digest = catalog.profile_digest(DISCORD_READ_TOOLS)
        except ValueError as error:
            raise McpIngestionError("Discord MCP catalog omitted a qualified read tool") from error
        if digest != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Discord MCP selected-tool profile changed")
        selected = [tool for tool in catalog.tools if tool.name in DISCORD_READ_TOOLS]
        if any(
            tool.annotations is None or tool.annotations.get("readOnlyHint") is not True
            for tool in selected
        ):
            raise McpIngestionError("Discord MCP selected tool is not qualified read-only")

    async def _messages(
        self,
        session: _CustodiedSession,
        channel_id: str,
        records: list[DiscordNormalizedRecordV1],
        narrowings: list[DiscordPermissionNarrowingV1],
        seen_items: set[tuple[str, str]],
    ) -> None:
        token: str | None = None
        seen_tokens: set[str] = set()
        while True:
            arguments: dict[str, JsonValue] = {
                "guild_id": self._authority.guild_id,
                "channel_id": channel_id,
                "limit": self._authority.page_size,
            }
            if token is not None:
                arguments["before"] = token
            exchange = await session.call(
                "discord_list_channel_messages",
                arguments,
                resource_kind="discord_channel_messages",
                resource_id=f"guild/{self._authority.guild_id}/channel/{channel_id}/messages",
            )
            page, next_token, narrowing = parse_message_page_v1(
                exchange, self._authority, channel_id
            )
            if narrowing is not None:
                narrowings.append(narrowing)
                return
            session.count_items(len(page))
            self._append_unique(records, page, seen_items)
            token = _advance_token(next_token, seen_tokens)
            if token is None:
                return

    async def _members(
        self,
        session: _CustodiedSession,
        channel_id: str,
        records: list[DiscordNormalizedRecordV1],
        narrowings: list[DiscordPermissionNarrowingV1],
        seen_items: set[tuple[str, str]],
    ) -> None:
        token: str | None = None
        seen_tokens: set[str] = set()
        while True:
            arguments: dict[str, JsonValue] = {
                "guild_id": self._authority.guild_id,
                "channel_id": channel_id,
                "limit": self._authority.page_size,
            }
            if token is not None:
                arguments["after"] = token
            exchange = await session.call(
                "discord_list_thread_members",
                arguments,
                resource_kind="discord_thread_members",
                resource_id=f"guild/{self._authority.guild_id}/thread/{channel_id}/members",
            )
            page, next_token, narrowing = parse_thread_member_page_v1(
                exchange, self._authority, channel_id
            )
            if narrowing is not None:
                narrowings.append(narrowing)
                return
            session.count_items(len(page))
            self._append_unique(records, page, seen_items)
            token = _advance_token(next_token, seen_tokens)
            if token is None:
                return

    @staticmethod
    def _append_unique(
        target: list[DiscordNormalizedRecordV1],
        page: tuple[DiscordNormalizedRecordV1, ...],
        seen: set[tuple[str, str]],
    ) -> None:
        for item in page:
            identity = (
                item.record_kind,
                item.message_id if item.record_kind == "message" else item.user_id,
            )
            if identity in seen:
                raise McpIngestionError("Discord pagination repeated an item")
            seen.add(identity)
            target.append(item)

    def _run(
        self,
        observed_at: datetime,
        session: _CustodiedSession,
        records: tuple[DiscordNormalizedRecordV1, ...],
        narrowings: list[DiscordPermissionNarrowingV1],
    ) -> DiscordMcpRunV1:
        return DiscordMcpRunV1(
            application_id=self._authority.application_id,
            guild_id=self._authority.guild_id,
            observed_at=observed_at,
            exchanges=tuple(session.exchanges),
            receipts=tuple(session.receipts),
            records=records,
            permission_narrowings=tuple(narrowings),
        )


class _CustodiedSession:
    def __init__(
        self,
        authority: DiscordMcpAuthorityV1,
        client: McpProtocolClient,
        objects: RawObjectStore,
        broker: RawBroker,
        observed_at: datetime,
    ) -> None:
        self.authority = authority
        self.client = client
        self.objects = objects
        self.broker = broker
        self.observed_at = observed_at
        self.calls = 0
        self.items = 0
        self.exchanges: list[McpCapturedExchangeV1] = []
        self.receipts: list[McpIngestionReceiptV1] = []

    async def call(
        self,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
    ) -> McpCapturedExchangeV1:
        if tool_name not in DISCORD_READ_TOOLS:
            raise McpIngestionError("Discord MCP write or unknown tool is forbidden")
        if self.calls >= self.authority.maximum_calls:
            raise McpIngestionError("Discord MCP call ceiling exceeded")
        self.calls += 1
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self.authority.mcp,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=self.observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.discord",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=self.observed_at,
        )
        try:
            exchange = await execute_mcp_tool_call_v1(self.authority.mcp, plan, self.client)
        except McpRateLimitError:
            raise
        except Exception as error:
            raise McpIngestionError("Discord MCP shim call failed") from error
        receipt = capture_mcp_exchange_v1(
            self.authority.mcp, plan, exchange, objects=self.objects, broker=self.broker
        )
        self.exchanges.append(exchange)
        self.receipts.append(receipt)
        return exchange

    def count_items(self, count: int) -> None:
        self.items += count
        if self.items > self.authority.maximum_items:
            raise McpIngestionError("Discord MCP item ceiling exceeded")


def _advance_token(next_token: str | None, seen: set[str]) -> str | None:
    if next_token is None:
        return None
    if next_token in seen:
        raise McpIngestionError("Discord MCP pagination repeated a token")
    seen.add(next_token)
    return next_token
