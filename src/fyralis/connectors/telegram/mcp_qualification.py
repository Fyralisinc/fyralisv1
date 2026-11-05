from __future__ import annotations

import json
from urllib.parse import urlsplit

from pydantic import JsonValue

from fyralis.connectors.mcp import McpCapturedExchangeV1, McpToolCatalogV1

from .mcp_types import (
    TELEGRAM_MCP_TOOLS,
    CapabilityVerdict,
    TelegramMcpCapabilityComparisonV1,
    TelegramMcpChatInventoryV1,
    TelegramMcpIncrementalPageV1,
    TelegramMcpInstallationAuthorityV1,
    TelegramMcpPrincipalV1,
    TelegramMcpWakeupV1,
)

TELEGRAM_MCP_RELEASE = "2.0.1"
TELEGRAM_MCP_SDK_VERSION = "1.30.0"
TELEGRAM_MCP_SOURCE_COMMIT = "0246df8c3c99818d68f50e8591b2d3dda8363f81"
TELEGRAM_MCP_SELECTED_PROFILE_DIGEST = (
    "d6662f6a3e4800aaa57667c28afe38bdb12cffa780976df1d36198c069b9268d"
)
TELEGRAM_MCP_REQUIRED_ENVIRONMENT = (
    "TELEGRAM_EXPOSED_TOOLS=read-only",
    "TELEGRAM_TRANSCRIBE=off",
    "MCP_TRANSPORT=http",
    "MCP_HOST=127.0.0.1",
)


def validate_telegram_mcp_local_authority_v1(
    authority: TelegramMcpInstallationAuthorityV1,
) -> None:
    parsed = urlsplit(authority.mcp.server_url)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or parsed.port is None
        or parsed.path != "/mcp"
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("Telegram MCP qualification requires an exact IPv4 loopback /mcp URL")
    if authority.mcp.protocol_mode != "modern":
        raise ValueError("Telegram MCP qualification requires modern discovery")
    if authority.server_source_commit != TELEGRAM_MCP_SOURCE_COMMIT:
        raise ValueError("Telegram MCP server source commit is not the reviewed pin")


def validate_telegram_mcp_catalog_v1(
    catalog: McpToolCatalogV1,
    *,
    expected_profile_digest: str = TELEGRAM_MCP_SELECTED_PROFILE_DIGEST,
) -> None:
    if (
        catalog.protocol_version != "2026-07-28"
        or catalog.server_name != "telegram"
        or catalog.server_version != TELEGRAM_MCP_SDK_VERSION
    ):
        raise ValueError("Telegram MCP server identity changed from the reviewed release")
    try:
        profile_digest = catalog.profile_digest(TELEGRAM_MCP_TOOLS)
    except ValueError as error:
        raise ValueError("Telegram MCP selected tool profile is incomplete") from error
    if profile_digest != expected_profile_digest:
        raise ValueError("Telegram MCP selected tool profile changed")
    selected = {tool.name: tool for tool in catalog.tools if tool.name in TELEGRAM_MCP_TOOLS}
    for name in TELEGRAM_MCP_TOOLS:
        if (selected[name].annotations or {}).get("readOnlyHint") is not True:
            raise ValueError(f"Telegram MCP selected tool {name} is not read-only")
    for tool in catalog.tools:
        if (tool.annotations or {}).get("readOnlyHint") is not True:
            raise ValueError("Telegram MCP server exposed a tool outside read-only mode")


def parse_telegram_mcp_principal_v1(
    exchange: McpCapturedExchangeV1,
    *,
    expected_user_id: int,
) -> TelegramMcpPrincipalV1:
    payload = _json_text(exchange, "get_me")
    user_id = _integer(payload.get("id"), "Telegram MCP principal identity")
    if user_id != expected_user_id:
        raise ValueError("Telegram MCP principal differs from the native authority")
    first_name = payload.get("first_name")
    last_name = payload.get("last_name")
    if type(first_name) is not str or not first_name.strip():
        raise ValueError("Telegram MCP principal display name is malformed")
    if last_name is not None and type(last_name) is not str:
        raise ValueError("Telegram MCP principal last name is malformed")
    bot = payload.get("bot", payload.get("is_bot", False))
    if type(bot) is not bool:
        raise ValueError("Telegram MCP principal bot marker is malformed")
    display_name = " ".join(
        item for item in (first_name.strip(), (last_name or "").strip()) if item
    )
    return TelegramMcpPrincipalV1(
        user_id=user_id,
        display_name=display_name,
        is_bot=bot,
    )


def parse_telegram_mcp_chat_inventory_v1(
    exchange: McpCapturedExchangeV1,
    *,
    selected_chat_ids: tuple[int, ...],
) -> TelegramMcpChatInventoryV1:
    payload = _json_text(exchange, "list_chats")
    results = payload.get("results")
    if type(results) is not list:
        raise ValueError("Telegram MCP chat inventory is malformed")
    observed: set[int] = set()
    for raw in results:
        if type(raw) is not dict:
            raise ValueError("Telegram MCP chat inventory item is malformed")
        observed.add(_integer(raw.get("chat_id"), "Telegram MCP chat identity"))
    selected = set(selected_chat_ids)
    if selected - observed:
        raise ValueError("Telegram MCP inventory omitted a selected chat")
    if observed - selected:
        raise ValueError("Telegram MCP inventory escaped the selected chat allowlist")
    return TelegramMcpChatInventoryV1(chat_ids=tuple(sorted(set(selected_chat_ids))))


def parse_telegram_mcp_incremental_page_v1(
    exchange: McpCapturedExchangeV1,
    *,
    expected_chat_id: int,
) -> TelegramMcpIncrementalPageV1:
    payload = _json_text(exchange, "get_messages_after")
    chat_id = _integer(payload.get("chat_id"), "Telegram MCP incremental chat identity")
    if chat_id != expected_chat_id:
        raise ValueError("Telegram MCP incremental chat identity changed")
    raw_messages = payload.get("messages")
    has_more = payload.get("has_more")
    if type(raw_messages) is not list or type(has_more) is not bool:
        raise ValueError("Telegram MCP incremental page is malformed")
    identities: list[int] = []
    for raw in raw_messages:
        if type(raw) is not dict:
            raise ValueError("Telegram MCP incremental message is malformed")
        identities.append(_integer(raw.get("id"), "Telegram MCP message identity"))
    if len(identities) != len(set(identities)) or identities != sorted(identities):
        raise ValueError("Telegram MCP incremental messages are not unique and ordered")
    return TelegramMcpIncrementalPageV1(
        chat_id=chat_id,
        message_ids=tuple(identities),
        has_more=has_more,
    )


def parse_telegram_mcp_wakeup_v1(exchange: McpCapturedExchangeV1) -> TelegramMcpWakeupV1:
    payload = _json_text(exchange, "wait_for_events")
    boot = payload.get("boot")
    last_sequence = payload.get("last_seq")
    events = payload.get("events")
    gap = payload.get("gap")
    reset = payload.get("reset", False)
    if (
        type(boot) is not str
        or not boot
        or type(last_sequence) is not int
        or last_sequence < 0
        or type(events) is not list
        or type(gap) is not bool
        or type(reset) is not bool
    ):
        raise ValueError("Telegram MCP wake-up result is malformed")
    return TelegramMcpWakeupV1(
        boot=boot,
        last_sequence=last_sequence,
        event_count=len(events),
        requires_rehydration=gap or reset,
    )


def compare_telegram_mcp_capabilities_v1(
    *,
    native_selected_chat_ids: tuple[int, ...],
    mcp_selected_chat_ids: tuple[int, ...],
    native_message_coordinates: tuple[tuple[int, int], ...],
    mcp_message_coordinates: tuple[tuple[int, int], ...],
    provider_access: bool,
    restart_gap_observed: bool,
) -> TelegramMcpCapabilityComparisonV1:
    selected_scope_matches = tuple(sorted(native_selected_chat_ids)) == tuple(
        sorted(mcp_selected_chat_ids)
    )
    message_coordinates_match = tuple(sorted(native_message_coordinates)) == tuple(
        sorted(mcp_message_coordinates)
    )
    if not provider_access:
        bounded: CapabilityVerdict = "PROVIDER_FREE_ONLY"
    elif selected_scope_matches and message_coordinates_match:
        bounded = "HYBRID_MCP_NATIVE"
    else:
        bounded = "INCONCLUSIVE"
    return TelegramMcpCapabilityComparisonV1(
        selected_scope_matches=selected_scope_matches,
        message_coordinates_match=message_coordinates_match,
        connection_verification=bounded,
        selected_chat_discovery=bounded,
        historical_capture=bounded,
        incremental_hydration=bounded,
        wakeup="NATIVE_REMAINS_OWNER" if restart_gap_observed else "INCONCLUSIVE",
        edit_lifecycle="NATIVE_REMAINS_OWNER",
        delete_lifecycle="NATIVE_REMAINS_OWNER",
        raw_custody="NATIVE_REMAINS_OWNER",
    )


def _json_text(exchange: McpCapturedExchangeV1, expected_tool: str) -> dict[str, JsonValue]:
    if exchange.tool_definition.name != expected_tool:
        raise ValueError("Telegram MCP exchange used the wrong tool")
    content = exchange.result.get("content")
    if type(content) is not list or len(content) != 1:
        raise ValueError("Telegram MCP exchange content is malformed")
    item = content[0]
    if type(item) is not dict or item.get("type") != "text":
        raise ValueError("Telegram MCP exchange text result is malformed")
    text = item.get("text")
    if type(text) is not str:
        raise ValueError("Telegram MCP exchange text result is malformed")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("Telegram MCP exchange did not return JSON") from error
    if type(payload) is not dict:
        raise ValueError("Telegram MCP exchange JSON is not an object")
    return payload


def _integer(value: object, label: str) -> int:
    if type(value) is not int:
        raise ValueError(f"{label} is malformed")
    return value


__all__ = [
    "TELEGRAM_MCP_RELEASE",
    "TELEGRAM_MCP_REQUIRED_ENVIRONMENT",
    "TELEGRAM_MCP_SDK_VERSION",
    "TELEGRAM_MCP_SELECTED_PROFILE_DIGEST",
    "TELEGRAM_MCP_SOURCE_COMMIT",
    "compare_telegram_mcp_capabilities_v1",
    "parse_telegram_mcp_chat_inventory_v1",
    "parse_telegram_mcp_incremental_page_v1",
    "parse_telegram_mcp_principal_v1",
    "parse_telegram_mcp_wakeup_v1",
    "validate_telegram_mcp_catalog_v1",
    "validate_telegram_mcp_local_authority_v1",
]
