from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors.mcp import McpInstallationAuthorityV1
from fyralis.foundation import Contract

from .types import TelegramInstallationConfigV1

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
GitCommit = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]

TELEGRAM_MCP_TOOLS = (
    "get_me",
    "get_messages",
    "get_messages_after",
    "list_chats",
    "wait_for_events",
)


class TelegramMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["telegram-mcp-installation-authority-v1"] = (
        "telegram-mcp-installation-authority-v1"
    )
    source: TelegramInstallationConfigV1
    mcp: McpInstallationAuthorityV1
    expected_account_user_id: Annotated[int, Field(ge=1)]
    server_source_commit: GitCommit

    @model_validator(mode="after")
    def authorities_are_consistent(self) -> TelegramMcpInstallationAuthorityV1:
        source = self.source
        mcp = self.mcp
        if (
            source.tenant_id != mcp.tenant_id
            or source.source_instance_id != mcp.source_instance_id
            or source.connector_installation_id != mcp.connector_installation_id
            or source.installation_generation != mcp.installation_generation
            or source.enabled != mcp.enabled
        ):
            raise ValueError("Telegram source and MCP authorities disagree")
        if mcp.source_type != "telegram":
            raise ValueError("Telegram MCP authority requires the Telegram source type")
        if mcp.allowed_tool_names != TELEGRAM_MCP_TOOLS:
            raise ValueError("Telegram MCP authority requires the exact qualification tool set")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Telegram MCP authority requires a pinned selected profile")
        if self.expected_account_user_id != source.expected_account_user_id:
            raise ValueError("Telegram MCP expected principal differs from native authority")
        return self

    @property
    def selected_chat_ids(self) -> tuple[int, ...]:
        return tuple(item.chat_id for item in self.source.selected_dialogs)


class TelegramMcpPrincipalV1(Contract):
    user_id: Annotated[int, Field(ge=1)]
    display_name: Annotated[str, Field(min_length=1, max_length=1024)]
    is_bot: bool


class TelegramMcpChatInventoryV1(Contract):
    chat_ids: tuple[int, ...]
    inventory_complete: Literal[False] = False


class TelegramMcpIncrementalPageV1(Contract):
    chat_id: int
    message_ids: tuple[Annotated[int, Field(ge=1)], ...]
    has_more: bool
    authoritative_history: Literal[False] = False


class TelegramMcpWakeupV1(Contract):
    boot: Annotated[str, Field(min_length=1, max_length=1024)]
    last_sequence: Annotated[int, Field(ge=0)]
    event_count: Annotated[int, Field(ge=0)]
    requires_rehydration: bool
    lifecycle_complete: Literal[False] = False
    deletion_facts: Literal[0] = 0


CapabilityVerdict = Literal[
    "MCP_REPLACE_NATIVE",
    "HYBRID_MCP_NATIVE",
    "NATIVE_REMAINS_OWNER",
    "PROVIDER_FREE_ONLY",
    "INCONCLUSIVE",
]


class TelegramMcpCapabilityComparisonV1(Contract):
    schema_version: Literal["telegram-mcp-capability-comparison-v1"] = (
        "telegram-mcp-capability-comparison-v1"
    )
    selected_scope_matches: bool
    message_coordinates_match: bool
    connection_verification: CapabilityVerdict
    selected_chat_discovery: CapabilityVerdict
    historical_capture: CapabilityVerdict
    incremental_hydration: CapabilityVerdict
    wakeup: CapabilityVerdict
    edit_lifecycle: CapabilityVerdict
    delete_lifecycle: CapabilityVerdict
    raw_custody: CapabilityVerdict
    active_owner: Literal["tdlib"] = "tdlib"
    production_activation: Literal[False] = False


__all__ = [
    "TELEGRAM_MCP_TOOLS",
    "CapabilityVerdict",
    "TelegramMcpCapabilityComparisonV1",
    "TelegramMcpChatInventoryV1",
    "TelegramMcpIncrementalPageV1",
    "TelegramMcpInstallationAuthorityV1",
    "TelegramMcpPrincipalV1",
    "TelegramMcpWakeupV1",
]
