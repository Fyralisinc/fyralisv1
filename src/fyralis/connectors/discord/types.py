from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Snowflake = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

DISCORD_SHIM_ENDPOINT = "http://127.0.0.1:8765/mcp"
DISCORD_READ_TOOLS = (
    "discord_get_current_application",
    "discord_list_channel_messages",
    "discord_list_guild_channels",
    "discord_list_thread_members",
)


class DiscordSelectedChannelV1(Contract):
    channel_id: Snowflake
    kind: Literal["text", "forum", "thread"]
    parent_channel_id: Snowflake | None = None

    @model_validator(mode="after")
    def thread_requires_parent(self) -> DiscordSelectedChannelV1:
        if (self.kind == "thread") != (self.parent_channel_id is not None):
            raise ValueError("Discord thread selection must name exactly one parent channel")
        return self


class DiscordMcpAuthorityV1(Contract):
    schema_version: Literal["discord-mcp-authority-v1"] = "discord-mcp-authority-v1"
    enabled: bool = False
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: Annotated[int, Field(ge=1)]
    application_id: Snowflake
    guild_id: Snowflake
    selected_channels: Annotated[tuple[DiscordSelectedChannelV1, ...], Field(min_length=1)]
    page_size: Annotated[int, Field(ge=1, le=100)] = 100
    maximum_calls: Annotated[int, Field(ge=1, le=10_000)] = 1_000
    maximum_items: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    mcp: McpInstallationAuthorityV1

    @field_validator("selected_channels")
    @classmethod
    def channels_are_unique_and_sorted(
        cls, values: tuple[DiscordSelectedChannelV1, ...]
    ) -> tuple[DiscordSelectedChannelV1, ...]:
        ids = [value.channel_id for value in values]
        if len(ids) != len(set(ids)):
            raise ValueError("Discord selected channels must be unique")
        return tuple(sorted(values, key=lambda value: value.channel_id))

    @model_validator(mode="after")
    def authority_is_exact_loopback_profile(self) -> DiscordMcpAuthorityV1:
        generic = self.mcp
        if (
            generic.enabled != self.enabled
            or generic.tenant_id != self.tenant_id
            or generic.source_instance_id != self.source_instance_id
            or generic.connector_installation_id != self.connector_installation_id
            or generic.installation_generation != self.installation_generation
        ):
            raise ValueError("Discord authority does not match generic MCP authority")
        if generic.source_type != "discord" or generic.server_url != DISCORD_SHIM_ENDPOINT:
            raise ValueError("Discord requires the exact Fyralis-owned loopback shim endpoint")
        if generic.allowed_tool_names != DISCORD_READ_TOOLS:
            raise ValueError("Discord authority requires exactly the qualified read tools")
        if generic.expected_tool_profile_digest is None:
            raise ValueError("Discord authority requires a pinned selected-tool profile")
        selected_ids = {item.channel_id for item in self.selected_channels}
        if any(
            item.parent_channel_id is not None and item.parent_channel_id not in selected_ids
            for item in self.selected_channels
        ):
            raise ValueError("Discord selected thread parent must also be selected")
        return self

    def channel(self, channel_id: str) -> DiscordSelectedChannelV1:
        matches = [item for item in self.selected_channels if item.channel_id == channel_id]
        if len(matches) != 1:
            raise ValueError("Discord channel is outside source authority")
        return matches[0]


class DiscordAttachmentMetadataV1(Contract):
    attachment_id: Snowflake
    filename: NonBlank
    size_bytes: Annotated[int, Field(ge=0)]
    content_type: NonBlank | None = None
    width: Annotated[int, Field(ge=1)] | None = None
    height: Annotated[int, Field(ge=1)] | None = None


class DiscordMessageRecordV1(Contract):
    record_kind: Literal["message"] = "message"
    application_id: Snowflake
    guild_id: Snowflake
    channel_id: Snowflake
    message_id: Snowflake
    author_id: Snowflake
    content: str
    created_at: AwareDatetime
    edited_at: AwareDatetime | None
    attachments: tuple[DiscordAttachmentMetadataV1, ...] = ()
    permission_disposition: Literal["accessible"] = "accessible"

    @model_validator(mode="after")
    def edit_follows_creation(self) -> DiscordMessageRecordV1:
        if self.edited_at is not None and self.edited_at < self.created_at:
            raise ValueError("Discord message edit predates creation")
        ids = [item.attachment_id for item in self.attachments]
        if len(ids) != len(set(ids)):
            raise ValueError("Discord message attachment IDs must be unique")
        return self

    @property
    def revision_key(self) -> str:
        return _semantic_digest(self.model_dump(mode="json"))


class DiscordThreadMemberRecordV1(Contract):
    record_kind: Literal["thread_member"] = "thread_member"
    application_id: Snowflake
    guild_id: Snowflake
    channel_id: Snowflake
    user_id: Snowflake
    joined_at: AwareDatetime
    flags: Annotated[int, Field(ge=0)]
    permission_disposition: Literal["accessible"] = "accessible"

    @property
    def revision_key(self) -> str:
        return _semantic_digest(self.model_dump(mode="json"))


DiscordNormalizedRecordV1 = DiscordMessageRecordV1 | DiscordThreadMemberRecordV1


class DiscordPermissionNarrowingV1(Contract):
    resource_kind: Literal["guild_channels", "channel_messages", "thread_members"]
    channel_id: Snowflake | None = None
    disposition: Literal["permission_narrowed"] = "permission_narrowed"
    deletion_claim: Literal[False] = False


class DiscordMcpRunV1(Contract):
    schema_version: Literal["discord-mcp-run-v1"] = "discord-mcp-run-v1"
    application_id: Snowflake
    guild_id: Snowflake
    observed_at: AwareDatetime
    exchanges: tuple[McpCapturedExchangeV1, ...]
    receipts: tuple[McpIngestionReceiptV1, ...]
    records: tuple[DiscordNormalizedRecordV1, ...]
    permission_narrowings: tuple[DiscordPermissionNarrowingV1, ...] = ()
    inventory_complete: Literal[False] = False
    deletion_claims: tuple[()] = ()

    @model_validator(mode="after")
    def custody_matches_exchanges(self) -> DiscordMcpRunV1:
        if len(self.exchanges) != len(self.receipts):
            raise ValueError("Discord run requires custody for every exchange")
        for exchange, receipt in zip(self.exchanges, self.receipts, strict=True):
            if hashlib.sha256(exchange.serialize()).hexdigest() != receipt.exchange_digest:
                raise ValueError("Discord run exchange custody digest changed")
        return self


def _semantic_digest(value: dict[str, JsonValue]) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()
