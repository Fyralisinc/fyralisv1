from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.telegram import (
    TELEGRAM_MCP_SELECTED_PROFILE_DIGEST,
    TELEGRAM_MCP_SOURCE_COMMIT,
    TELEGRAM_MCP_TOOLS,
    TelegramChatKindV1,
    TelegramDialogAudienceV1,
    TelegramInstallationConfigV1,
    TelegramMcpCapabilityComparisonV1,
    TelegramMcpInstallationAuthorityV1,
    TelegramSelectedDialogV1,
    compare_telegram_mcp_capabilities_v1,
    parse_telegram_mcp_chat_inventory_v1,
    parse_telegram_mcp_incremental_page_v1,
    parse_telegram_mcp_principal_v1,
    parse_telegram_mcp_wakeup_v1,
    validate_telegram_mcp_catalog_v1,
    validate_telegram_mcp_local_authority_v1,
)


def installation_config(
    *, selected_dialogs: tuple[TelegramSelectedDialogV1, ...]
) -> TelegramInstallationConfigV1:
    non_private = tuple(
        TelegramDialogAudienceV1(
            chat_id=item.chat_id,
            allowed_principal_ids=("principal-owner",),
        )
        for item in selected_dialogs
        if item.kind is not TelegramChatKindV1.PRIVATE
    )
    return TelegramInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="telegram:synthetic",
        connector_installation_id="telegram-installation-synthetic",
        installation_generation=3,
        enabled=True,
        api_id_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_TELEGRAM_API_ID"),
        api_hash_reference=EnvironmentSecretReferenceV1(variable_name="FYRALIS_TELEGRAM_API_HASH"),
        session_encryption_key_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_TELEGRAM_SESSION_ENCRYPTION_KEY"
        ),
        expected_account_user_id=991,
        account_owner_principal_id="principal-owner",
        selected_dialogs=selected_dialogs,
        dialog_audiences=non_private,
    )


def _tool(name: str, *, read_only: bool = True) -> McpToolDefinitionV1:
    return McpToolDefinitionV1(
        name=name,
        input_schema={"type": "object"},
        output_schema={"type": "object"},
        annotations={"readOnlyHint": read_only},
    )


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="telegram",
        server_version="1.30.0",
        tools=tuple(_tool(name) for name in TELEGRAM_MCP_TOOLS),
    )


def _authority(
    *, server_url: str = "http://127.0.0.1:18765/mcp"
) -> TelegramMcpInstallationAuthorityV1:
    source = installation_config(
        selected_dialogs=(
            TelegramSelectedDialogV1(chat_id=-1002001, kind=TelegramChatKindV1.SUPERGROUP),
            TelegramSelectedDialogV1(chat_id=-1002002, kind=TelegramChatKindV1.CHANNEL),
        )
    )
    catalog = _catalog()
    return TelegramMcpInstallationAuthorityV1(
        source=source,
        mcp=McpInstallationAuthorityV1(
            enabled=True,
            tenant_id=source.tenant_id,
            source_instance_id=source.source_instance_id,
            connector_installation_id=source.connector_installation_id,
            installation_generation=source.installation_generation,
            source_type="telegram",
            protocol_mode="legacy",
            server_url=server_url,
            credential_reference="secret://environment/FYRALIS_TELEGRAM_MCP_CALLER_TOKEN",
            allowed_tool_names=TELEGRAM_MCP_TOOLS,
            expected_tool_profile_digest=catalog.profile_digest(TELEGRAM_MCP_TOOLS),
        ),
        expected_account_user_id=source.expected_account_user_id,
        server_source_commit=TELEGRAM_MCP_SOURCE_COMMIT,
    )


def _exchange(tool: str, text: str) -> McpCapturedExchangeV1:
    catalog = _catalog()
    return McpCapturedExchangeV1(
        tenant_id="tenant-synthetic",
        source_instance_id="telegram:synthetic",
        connector_installation_id="telegram-installation-synthetic",
        installation_generation=3,
        source_type="telegram",
        server_url="http://127.0.0.1:18765/mcp",
        protocol_version=catalog.protocol_version,
        server_name=catalog.server_name,
        server_version=catalog.server_version,
        tool_catalog_digest=catalog.digest,
        tool_profile_digest=catalog.profile_digest(TELEGRAM_MCP_TOOLS),
        tool_definition=next(item for item in catalog.tools if item.name == tool),
        resource_kind="telegram_qualification",
        resource_id=tool,
        arguments={},
        result={"content": [{"type": "text", "text": text}], "isError": False},
        observed_at=datetime(2026, 11, 5, tzinfo=UTC),
    )


def test_authority_is_loopback_exact_scope_and_source_pinned() -> None:
    authority = _authority()
    validate_telegram_mcp_local_authority_v1(authority)
    assert authority.selected_chat_ids == (-1002002, -1002001)
    assert authority.mcp.allowed_tool_names == TELEGRAM_MCP_TOOLS

    with pytest.raises(ValueError, match="loopback"):
        validate_telegram_mcp_local_authority_v1(
            _authority(server_url="https://telegram-mcp.example.invalid/mcp")
        )
    with pytest.raises(ValueError, match="standard MCP initialization"):
        validate_telegram_mcp_local_authority_v1(
            _authority().model_copy(
                update={"mcp": _authority().mcp.model_copy(update={"protocol_mode": "modern"})}
            )
        )


def test_source_lock_pins_reviewed_git_distribution_not_ambiguous_pypi_name() -> None:
    lock = json.loads(
        (
            Path(__file__).parents[2]
            / "src/fyralis/connectors/telegram/telegram_mcp_source_lock_v1.json"
        ).read_bytes()
    )
    assert lock["source_commit"] == TELEGRAM_MCP_SOURCE_COMMIT
    assert lock["protocol_version"] == "2025-11-25"
    assert lock["selected_profile_digest"] == TELEGRAM_MCP_SELECTED_PROFILE_DIGEST
    assert tuple(lock["selected_tools"]) == TELEGRAM_MCP_TOOLS
    assert "PyPI" in lock["distribution_note"]
    with pytest.raises(ValueError, match="source commit"):
        validate_telegram_mcp_local_authority_v1(
            _authority().model_copy(update={"server_source_commit": "0" * 40})
        )


def test_catalog_rejects_schema_drift_or_non_read_only_selected_tool() -> None:
    catalog = _catalog()
    validate_telegram_mcp_catalog_v1(
        catalog,
        expected_profile_digest=catalog.profile_digest(TELEGRAM_MCP_TOOLS),
    )
    assert catalog.profile_digest(TELEGRAM_MCP_TOOLS) != TELEGRAM_MCP_SELECTED_PROFILE_DIGEST

    bad = catalog.model_copy(
        update={
            "tools": tuple(
                _tool(item.name, read_only=item.name != "get_messages") for item in catalog.tools
            )
        }
    )
    with pytest.raises(ValueError, match="not read-only"):
        validate_telegram_mcp_catalog_v1(
            bad,
            expected_profile_digest=bad.profile_digest(TELEGRAM_MCP_TOOLS),
        )
    with pytest.raises(ValueError, match="profile"):
        validate_telegram_mcp_catalog_v1(catalog, expected_profile_digest="0" * 64)
    exposed_write = catalog.model_copy(
        update={"tools": (*catalog.tools, _tool("send_message", read_only=False))}
    )
    with pytest.raises(ValueError, match="outside read-only mode"):
        validate_telegram_mcp_catalog_v1(
            exposed_write,
            expected_profile_digest=exposed_write.profile_digest(TELEGRAM_MCP_TOOLS),
        )


def test_parsers_fail_closed_on_wrong_principal_chat_or_malformed_incremental_result() -> None:
    principal = parse_telegram_mcp_principal_v1(
        _exchange("get_me", '{"id": 991, "name": "Synthetic", "type": "user"}'),
        expected_user_id=991,
    )
    assert principal.user_id == 991
    assert principal.display_name == "Synthetic"
    assert principal.is_bot is False
    with pytest.raises(ValueError, match="principal"):
        parse_telegram_mcp_principal_v1(
            _exchange("get_me", '{"id": 992, "name": "Other", "type": "user"}'),
            expected_user_id=991,
        )

    inventory = parse_telegram_mcp_chat_inventory_v1(
        _exchange(
            "list_chats",
            json.dumps(
                {
                    "results": [
                        {"chat_id": -1002001, "title": "Engineering", "type": "Supergroup"},
                        {"chat_id": -1002002, "title": "Announcements", "type": "Channel"},
                    ]
                }
            ),
        ),
        selected_chat_ids=(-1002002, -1002001),
    )
    assert inventory.chat_ids == (-1002002, -1002001)
    with pytest.raises(ValueError, match="selected chat"):
        parse_telegram_mcp_chat_inventory_v1(
            _exchange(
                "list_chats",
                '{"results":[{"chat_id":-1002001,"title":"Engineering","type":"Supergroup"}]}',
            ),
            selected_chat_ids=(-1002002, -1002001),
        )
    with pytest.raises(ValueError, match="escaped"):
        parse_telegram_mcp_chat_inventory_v1(
            _exchange(
                "list_chats",
                '{"results":['
                '{"chat_id":-1002001,"title":"Engineering","type":"Supergroup"},'
                '{"chat_id":-1002002,"title":"Announcements","type":"Channel"},'
                '{"chat_id":-1002999,"title":"Outside","type":"Supergroup"}]}',
            ),
            selected_chat_ids=(-1002002, -1002001),
        )

    incremental = parse_telegram_mcp_incremental_page_v1(
        _exchange(
            "get_messages_after",
            '{"chat_id":-1002001,"chat_type":"supergroup","has_more":false,'
            '"messages":[{"id":10,"text":"bounded"}]}',
        ),
        expected_chat_id=-1002001,
    )
    assert incremental.message_ids == (10,)
    with pytest.raises(ValueError, match="chat identity"):
        parse_telegram_mcp_incremental_page_v1(
            _exchange(
                "get_messages_after",
                '{"chat_id":-1002999,"chat_type":"supergroup","has_more":false,'
                '"messages":[{"id":10,"text":"wrong"}]}',
            ),
            expected_chat_id=-1002001,
        )


def test_event_gap_is_a_rehydration_signal_not_lifecycle_or_deletion_truth() -> None:
    wakeup = parse_telegram_mcp_wakeup_v1(
        _exchange(
            "wait_for_events",
            '{"boot":"boot-2","reset":true,"gap":true,"last_seq":9,"events":[]}',
        )
    )
    assert wakeup.requires_rehydration is True
    assert wakeup.lifecycle_complete is False
    assert wakeup.deletion_facts == 0


def test_capability_comparison_keeps_tdlib_owner_until_live_parity() -> None:
    comparison = compare_telegram_mcp_capabilities_v1(
        native_selected_chat_ids=(-1002002, -1002001),
        mcp_selected_chat_ids=(-1002002, -1002001),
        native_message_coordinates=((-1002001, 10), (-1002002, 20)),
        mcp_message_coordinates=((-1002001, 10), (-1002002, 20)),
        provider_access=False,
        restart_gap_observed=True,
    )
    assert isinstance(comparison, TelegramMcpCapabilityComparisonV1)
    assert comparison.connection_verification == "PROVIDER_FREE_ONLY"
    assert comparison.historical_capture == "PROVIDER_FREE_ONLY"
    assert comparison.wakeup == "NATIVE_REMAINS_OWNER"
    assert comparison.edit_lifecycle == "NATIVE_REMAINS_OWNER"
    assert comparison.delete_lifecycle == "NATIVE_REMAINS_OWNER"
    assert comparison.active_owner == "tdlib"
