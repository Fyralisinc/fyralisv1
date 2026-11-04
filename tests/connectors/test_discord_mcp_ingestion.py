import asyncio
import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue

from fyralis.connectors.discord import (
    DISCORD_READ_TOOLS,
    DISCORD_SHIM_ENDPOINT,
    DiscordMcpAuthorityV1,
    DiscordMcpConnectorV1,
    DiscordMessageRecordV1,
    DiscordSelectedChannelV1,
    build_discord_mcp_connector_v1,
    discord_evidence_candidate_v1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawCustodyError,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId

_FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "discord"
_OBSERVED = datetime(2026, 11, 4, 9, tzinfo=UTC)


def calls() -> list[dict[str, object]]:
    return json.loads((_FIXTURES / "selected_channels.json").read_text())  # type: ignore[no-any-return]


def catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1.model_validate_json((_FIXTURES / "catalog.json").read_bytes())


def authority(*, enabled: bool = True) -> DiscordMcpAuthorityV1:
    selected = catalog()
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
        mcp=McpInstallationAuthorityV1(
            enabled=enabled,
            tenant_id=TenantId("tenant-1"),
            source_instance_id=SourceInstanceId("discord:guild-1"),
            connector_installation_id="discord-installation",
            installation_generation=1,
            source_type="discord",
            server_url=DISCORD_SHIM_ENDPOINT,
            credential_reference="secret://vault/discord-shim-token",
            allowed_tool_names=DISCORD_READ_TOOLS,
            expected_tool_profile_digest=selected.profile_digest(DISCORD_READ_TOOLS),
        ),
    )


class FixtureClient:
    def __init__(
        self,
        scripted: list[dict[str, object]],
        *,
        selected_catalog: McpToolCatalogV1 | None = None,
        fail_at: int | None = None,
    ) -> None:
        self.scripted = copy.deepcopy(scripted)
        self.catalog = catalog() if selected_catalog is None else selected_catalog
        self.offset = 0
        self.fail_at = fail_at

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if self.fail_at == self.offset:
            raise McpIngestionError("Discord shim unavailable bearer should-not-leak")
        expected = self.scripted[self.offset]
        assert (tool_name, arguments) == (expected["tool"], expected["arguments"])
        self.offset += 1
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "isError": False,
                "structuredContent": cast(JsonValue, expected["structuredContent"]),
            },
        )


def connector(
    client: FixtureClient,
    *,
    objects: InMemoryRawObjectStore | None = None,
    broker: InMemoryRawBroker | None = None,
    maximum_calls: int = 100,
    maximum_items: int = 100,
) -> tuple[DiscordMcpConnectorV1, InMemoryRawObjectStore, InMemoryRawBroker]:
    store = InMemoryRawObjectStore() if objects is None else objects
    bus = InMemoryRawBroker() if broker is None else broker
    auth = authority().model_copy(
        update={"maximum_calls": maximum_calls, "maximum_items": maximum_items}
    )
    return (
        build_discord_mcp_connector_v1(auth, lambda: client, objects=store, broker=bus),
        store,
        bus,
    )


def test_exact_calls_are_custodied_before_strict_normalization_and_evidence() -> None:
    source, objects, broker = connector(FixtureClient(calls()))
    run = asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    assert len(run.exchanges) == len(run.receipts) == 6
    assert [item.record_kind for item in run.records] == ["message", "message", "thread_member"]
    assert objects.write_count == broker.publish_count == 6
    raw = objects.read(run.receipts[2].custody.object_receipt.object_key)
    assert deserialize_mcp_exchange_v1(raw) == run.exchanges[2]
    message = cast(DiscordMessageRecordV1, run.records[0])
    assert message.edited_at is not None
    assert message.attachments[0].filename == "plan.pdf"
    access = AccessLabel(
        tenant_id=TenantId("tenant-1"),
        required_compartments=frozenset(
            {"discord:guild:200000000000000002:channel:300000000000000003"}
        ),
    )
    candidate = discord_evidence_candidate_v1(authority(), message, access)
    assert candidate.source_item_key.endswith(message.message_id)
    assert "Attachment: plan.pdf" in candidate.content
    assert run.inventory_complete is False and run.deletion_claims == ()


def test_exact_v3_replay_is_idempotent_and_different_bytes_conflict() -> None:
    store = InMemoryRawObjectStore()
    bus = InMemoryRawBroker()
    first, _, _ = connector(FixtureClient(calls()), objects=store, broker=bus)
    replay, _, _ = connector(FixtureClient(calls()), objects=store, broker=bus)
    first_run = asyncio.run(first.ingest_selected_channels(observed_at=_OBSERVED))
    replay_run = asyncio.run(replay.ingest_selected_channels(observed_at=_OBSERVED))
    assert first_run.receipts == replay_run.receipts
    assert store.write_count == bus.publish_count == 6

    changed = calls()
    changed[2]["structuredContent"]["messages"][0]["content"] = "different"  # type: ignore[index]
    conflict, _, _ = connector(FixtureClient(changed), objects=store, broker=bus)
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        asyncio.run(conflict.ingest_selected_channels(observed_at=_OBSERVED))


def test_selected_schema_drift_stops_before_custody_but_unrelated_growth_is_tolerated() -> None:
    base = catalog()
    grown = base.model_copy(
        update={
            "tools": (
                *base.tools,
                McpToolDefinitionV1(
                    name="discord_ban_member",
                    input_schema={"type": "object"},
                    annotations={"readOnlyHint": False},
                ),
            )
        }
    )
    good, _, _ = connector(FixtureClient(calls(), selected_catalog=grown))
    assert len(asyncio.run(good.ingest_selected_channels(observed_at=_OBSERVED)).records) == 3

    drifted = base.model_copy(
        update={
            "tools": tuple(
                tool.model_copy(update={"description": "changed"})
                if tool.name == "discord_get_current_application"
                else tool
                for tool in base.tools
            )
        }
    )
    bad, objects, _ = connector(FixtureClient(calls(), selected_catalog=drifted))
    with pytest.raises(McpIngestionError, match="profile changed"):
        asyncio.run(bad.ingest_selected_channels(observed_at=_OBSERVED))
    assert objects.write_count == 0


def test_repeated_tokens_items_and_call_item_bounds_fail_closed() -> None:
    repeated_token = calls()
    repeated_token[3]["structuredContent"]["next_before"] = "700000000000000007"  # type: ignore[index]
    source, _, _ = connector(FixtureClient(repeated_token))
    with pytest.raises(McpIngestionError, match="repeated a token"):
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))

    repeated_item = calls()
    repeated_item[3]["structuredContent"]["messages"] = copy.deepcopy(  # type: ignore[index]
        repeated_item[2]["structuredContent"]["messages"]  # type: ignore[index]
    )
    repeated_item[3]["structuredContent"]["next_before"] = None  # type: ignore[index]
    source, _, _ = connector(FixtureClient(repeated_item))
    with pytest.raises(McpIngestionError, match="repeated an item"):
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))

    source, _, _ = connector(FixtureClient(calls()), maximum_calls=1)
    with pytest.raises(McpIngestionError, match="call ceiling"):
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    source, _, _ = connector(FixtureClient(calls()), maximum_items=1)
    with pytest.raises(McpIngestionError, match="item ceiling"):
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))


def test_permission_narrowing_is_retained_without_absence_or_deletion_claim() -> None:
    narrowed = calls()[:2]
    narrowed[1]["structuredContent"] = {
        "disposition": "permission_narrowed",
        "guild_id": "200000000000000002",
        "channels": [],
    }
    source, _, _ = connector(FixtureClient(narrowed))
    run = asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    assert run.records == ()
    assert run.permission_narrowings[0].deletion_claim is False
    assert run.deletion_claims == ()


def test_hostile_unknown_fields_and_authority_escape_fail_after_exact_custody_secret_free() -> None:
    hostile = calls()
    hostile[2]["structuredContent"]["provider_debug"] = "bearer super-secret"  # type: ignore[index]
    source, objects, _ = connector(FixtureClient(hostile))
    with pytest.raises(McpIngestionError) as error:
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    assert "super-secret" not in str(error.value)
    assert objects.write_count == 3

    failing, objects, _ = connector(FixtureClient(calls(), fail_at=0))
    with pytest.raises(McpIngestionError) as error:
        asyncio.run(failing.ingest_selected_channels(observed_at=_OBSERVED))
    assert "should-not-leak" not in str(error.value)
    assert objects.write_count == 0

    escaped = calls()
    escaped[2]["structuredContent"]["messages"][0]["guild_id"] = "299999999999999999"  # type: ignore[index]
    source, objects, _ = connector(FixtureClient(escaped))
    with pytest.raises(McpIngestionError, match="escaped"):
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    assert objects.write_count == 3


def test_failure_before_and_after_object_custody_recovers_without_duplicate_output() -> None:
    failed_store = InMemoryRawObjectStore(fail_writes=True)
    source, _, _ = connector(FixtureClient(calls()), objects=failed_store)
    with pytest.raises(RawCustodyError):
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    assert failed_store.write_count == 0

    store = InMemoryRawObjectStore()
    failed_bus = InMemoryRawBroker(fail_publishes=True)
    source, _, _ = connector(FixtureClient(calls()), objects=store, broker=failed_bus)
    with pytest.raises(RawCustodyError):
        asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    assert store.write_count == 1
    recovered, _, bus = connector(FixtureClient(calls()), objects=store)
    run = asyncio.run(recovered.ingest_selected_channels(observed_at=_OBSERVED))
    assert len(run.records) == 3
    assert store.write_count == bus.publish_count == 6


def test_evidence_bridge_rejects_wrong_access_thread_metadata_and_disabled_authority() -> None:
    source, _, _ = connector(FixtureClient(calls()))
    run = asyncio.run(source.ingest_selected_channels(observed_at=_OBSERVED))
    message = run.records[0]
    with pytest.raises(ValueError, match="access"):
        discord_evidence_candidate_v1(
            authority(),
            message,
            AccessLabel(tenant_id=TenantId("tenant-1"), required_compartments=frozenset()),
        )
    with pytest.raises(ValueError, match="metadata"):
        discord_evidence_candidate_v1(
            authority(),
            run.records[-1],
            AccessLabel(tenant_id=TenantId("tenant-1"), required_compartments=frozenset()),
        )
    with pytest.raises(ValueError, match="disabled"):
        discord_evidence_candidate_v1(
            authority(enabled=False),
            message,
            AccessLabel(tenant_id=TenantId("tenant-1"), required_compartments=frozenset()),
        )
