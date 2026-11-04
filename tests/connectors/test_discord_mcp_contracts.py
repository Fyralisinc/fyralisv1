from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.discord import (
    DISCORD_READ_TOOLS,
    DISCORD_SHIM_ENDPOINT,
    DiscordMcpAuthorityV1,
    DiscordSelectedChannelV1,
    build_discord_mcp_connector_v1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import SourceInstanceId, TenantId

_FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "discord"


def catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1.model_validate_json((_FIXTURES / "catalog.json").read_bytes())


def authority(
    *, enabled: bool = True, mcp_changes: dict[str, object] | None = None
) -> DiscordMcpAuthorityV1:
    selected = catalog()
    values: dict[str, object] = {
        "enabled": enabled,
        "tenant_id": "tenant-1",
        "source_instance_id": "discord:guild-1",
        "connector_installation_id": "discord-installation",
        "installation_generation": 1,
        "source_type": "discord",
        "server_url": DISCORD_SHIM_ENDPOINT,
        "credential_reference": "secret://vault/discord-shim-token",
        "allowed_tool_names": DISCORD_READ_TOOLS,
        "expected_tool_profile_digest": selected.profile_digest(DISCORD_READ_TOOLS),
    }
    values.update({} if mcp_changes is None else mcp_changes)
    return DiscordMcpAuthorityV1(
        enabled=enabled,
        tenant_id=TenantId("tenant-1"),
        source_instance_id=SourceInstanceId("discord:guild-1"),
        connector_installation_id="discord-installation",
        installation_generation=1,
        application_id="100000000000000001",
        guild_id="200000000000000002",
        selected_channels=(
            DiscordSelectedChannelV1(channel_id="300000000000000003", kind="text"),
            DiscordSelectedChannelV1(channel_id="400000000000000004", kind="forum"),
            DiscordSelectedChannelV1(
                channel_id="500000000000000005",
                kind="thread",
                parent_channel_id="400000000000000004",
            ),
        ),
        page_size=2,
        mcp=McpInstallationAuthorityV1.model_validate(values),
    )


def test_disabled_by_default_fails_before_client_construction() -> None:
    constructed = 0

    class NeverClient:
        async def discover(self) -> McpToolCatalogV1:
            raise AssertionError("disabled connector discovered tools")

        async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
            raise AssertionError((tool_name, arguments))

    def factory() -> NeverClient:
        nonlocal constructed
        constructed += 1
        return NeverClient()

    with pytest.raises(Exception, match="disabled"):
        build_discord_mcp_connector_v1(
            authority(enabled=False),
            factory,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )
    assert constructed == 0


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"server_url": "https://community.example.test/discord"}, "loopback"),
        ({"server_url": "http://localhost:8765/mcp"}, "loopback"),
        ({"allowed_tool_names": (*DISCORD_READ_TOOLS, "discord_send_message")}, "read tools"),
        ({"expected_tool_profile_digest": None}, "pinned"),
    ],
)
def test_remote_community_ambiguous_or_write_profiles_are_rejected(
    changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        authority(mcp_changes=changes)


def test_selected_profile_tolerates_unrelated_growth_and_rejects_selected_drift() -> None:
    base = catalog()
    digest = base.profile_digest(DISCORD_READ_TOOLS)
    grown = base.model_copy(
        update={
            "tools": (
                *base.tools,
                McpToolDefinitionV1(
                    name="discord_send_message",
                    input_schema={"type": "object"},
                    annotations={"readOnlyHint": False},
                ),
            )
        }
    )
    changed = base.model_copy(
        update={
            "tools": tuple(
                tool.model_copy(update={"input_schema": {"type": "object"}})
                if tool.name == "discord_list_channel_messages"
                else tool
                for tool in base.tools
            )
        }
    )
    assert grown.profile_digest(DISCORD_READ_TOOLS) == digest
    assert changed.profile_digest(DISCORD_READ_TOOLS) != digest


def test_thread_parent_and_snowflake_fences_are_strict() -> None:
    with pytest.raises(ValidationError):
        DiscordSelectedChannelV1(channel_id="not-a-snowflake", kind="text")
    with pytest.raises(ValidationError, match="parent"):
        DiscordSelectedChannelV1(channel_id="123", kind="thread")
