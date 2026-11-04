import asyncio
import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpRateLimitError,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.miro import (
    MIRO_READ_TOOLS,
    MiroMcpAuthorityV2,
    MiroMcpConnectorV2,
    build_miro_mcp_connector_v2,
    miro_evidence_candidate_v2,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
    RawCustodyError,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId

_FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "miro"
_OBSERVED = datetime(2026, 11, 4, 9, tzinfo=UTC)


def _catalog() -> McpToolCatalogV1:
    value = json.loads((_FIXTURES / "catalog-v2.json").read_text())
    value["tools"] = tuple(value["tools"])
    return McpToolCatalogV1.model_validate(value)


def _calls() -> list[dict[str, object]]:
    return json.loads((_FIXTURES / "team-run-v2.json").read_text())  # type: ignore[no-any-return]


def _authority(
    *,
    maximum_calls: int = 100,
    maximum_items: int = 1000,
    maximum_total_result_bytes: int = 10_000_000,
    excluded_board_ids: tuple[str, ...] = (),
    catalog: McpToolCatalogV1 | None = None,
) -> MiroMcpAuthorityV2:
    selected = _catalog() if catalog is None else catalog
    generic = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=TenantId("tenant-1"),
        source_instance_id=SourceInstanceId("miro:team-1"),
        connector_installation_id="miro-installation",
        installation_generation=1,
        source_type="miro",
        server_url="https://mcp.miro.com",
        credential_reference="secret://vault/miro-token",
        allowed_tool_names=MIRO_READ_TOOLS,
        expected_tool_profile_digest=selected.profile_digest(MIRO_READ_TOOLS),
    )
    return MiroMcpAuthorityV2(
        enabled=True,
        tenant_id=TenantId("tenant-1"),
        source_instance_id=SourceInstanceId("miro:team-1"),
        connector_installation_id="miro-installation",
        installation_generation=1,
        team_id="team-1",
        excluded_board_ids=excluded_board_ids,
        maximum_calls=maximum_calls,
        maximum_items=maximum_items,
        maximum_total_result_bytes=maximum_total_result_bytes,
        mcp=generic,
    )


class _FixtureClient:
    def __init__(
        self,
        calls: list[dict[str, object]],
        *,
        failure_at: int | None = None,
        failure: Exception | None = None,
        catalog: McpToolCatalogV1 | None = None,
    ) -> None:
        self.catalog = _catalog() if catalog is None else catalog
        self.calls = copy.deepcopy(calls)
        self.offset = 0
        self.failure_at = failure_at
        self.failure = failure

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if self.failure_at == self.offset:
            assert self.failure is not None
            raise self.failure
        expected = self.calls[self.offset]
        assert (tool_name, arguments) == (expected["tool"], expected["arguments"])
        self.offset += 1
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "structuredContent": cast(JsonValue, expected["structuredContent"]),
                "isError": cast(bool, expected.get("isError", False)),
            },
        )


def _connector(
    client: _FixtureClient,
    objects: InMemoryRawObjectStore | None = None,
    broker: InMemoryRawBroker | None = None,
    *,
    authority: MiroMcpAuthorityV2 | None = None,
) -> tuple[MiroMcpConnectorV2, InMemoryRawObjectStore, InMemoryRawBroker]:
    object_store = InMemoryRawObjectStore() if objects is None else objects
    raw_broker = InMemoryRawBroker() if broker is None else broker
    connector = build_miro_mcp_connector_v2(
        _authority() if authority is None else authority,
        lambda: client,
        objects=object_store,
        broker=raw_broker,
    )
    return connector, object_store, raw_broker


def test_team_discovery_traversal_and_current_read_context_are_custodied() -> None:
    connector, objects, broker = _connector(_FixtureClient(_calls()))
    run = asyncio.run(connector.ingest_team(observed_at=_OBSERVED))

    assert len(run.exchanges) == len(run.receipts) == 20
    assert objects.write_count == broker.publish_count == 20
    assert run.coverage.discovered_board_ids == ("board-1", "board-2")
    assert run.coverage.observed_board_ids == ("board-1", "board-2")
    assert run.coverage.unassigned_board_ids == ("board-2",)
    assert run.coverage.unsearchable_board_ids == ()
    assert run.coverage.mcp_discoverable_coverage_complete is True
    assert run.coverage.board_capture_complete is True
    assert run.coverage.discovery_surfaces_exhausted is True
    assert run.coverage.board_search_enumeration_available is True
    assert run.coverage.certified_team_inventory_complete is False
    assert run.coverage.absence_is_deletion_evidence is False
    assert run.coverage.current_board_absence_disposition == "absence_is_not_deletion"
    assert run.coverage.discovery_gaps == ()
    kinds = {record.resource_kind for record in run.records}
    assert {
        "identity",
        "space",
        "section",
        "board",
        "board_space",
        "access_role",
        "canvas_search",
        "canvas_svg",
        "comment",
        "table",
        "image",
        "prototype",
        "blog_post",
    } <= kinds
    raw = objects.read(run.receipts[0].custody.object_receipt.object_key)
    assert deserialize_mcp_exchange_v1(raw) == run.exchanges[0]
    assert run.deletion_claims == ()


def test_optional_board_exclusion_narrows_coverage_without_selected_boards() -> None:
    calls = _calls()[:16]
    connector, _, _ = _connector(
        _FixtureClient(calls), authority=_authority(excluded_board_ids=("board-2",))
    )
    run = asyncio.run(connector.ingest_team(observed_at=_OBSERVED))
    assert run.coverage.discovered_board_ids == ("board-1", "board-2")
    assert run.coverage.excluded_board_ids == ("board-2",)
    assert run.coverage.observed_board_ids == ("board-1",)


def test_query_required_search_schema_is_an_explicit_coverage_gap() -> None:
    base = _catalog()
    changed = base.model_copy(
        update={
            "tools": tuple(
                tool.model_copy(
                    update={
                        "input_schema": {
                            **tool.input_schema,
                            "required": ["team_id", "query"],
                        }
                    }
                )
                if tool.name == "board_search_boards"
                else tool
                for tool in base.tools
            )
        }
    )
    calls = _calls()
    del calls[6]
    connector, _, _ = _connector(
        _FixtureClient(calls, catalog=changed), authority=_authority(catalog=changed)
    )
    run = asyncio.run(connector.ingest_team(observed_at=_OBSERVED))
    assert run.coverage.mcp_discoverable_coverage_complete is False
    assert run.coverage.discovery_methods == ("space_traversal",)
    assert run.coverage.unsearchable_board_ids == ("board-1",)
    assert [(gap.board_id, gap.disposition) for gap in run.coverage.discovery_gaps] == [
        ("board-1", "unsearchable")
    ]
    assert any("required a query" in gap for gap in run.coverage.coverage_gaps)


def test_catalog_growth_is_tolerated_and_selected_schema_drift_stops_before_calls() -> None:
    base = _catalog()
    grown = base.model_copy(
        update={
            "tools": (
                *base.tools,
                McpToolDefinitionV1(
                    name="board_delete",
                    input_schema={"type": "object"},
                    annotations={"readOnlyHint": False},
                ),
            )
        }
    )
    connector, _, _ = _connector(_FixtureClient(_calls(), catalog=grown))
    assert len(asyncio.run(connector.ingest_team(observed_at=_OBSERVED)).records) > 10

    changed = base.model_copy(
        update={
            "tools": tuple(
                tool.model_copy(update={"input_schema": {"type": "object"}})
                if tool.name == "canvas_read_as_svg"
                else tool
                for tool in base.tools
            )
        }
    )
    drifted, objects, _ = _connector(_FixtureClient(_calls(), catalog=changed))
    with pytest.raises(McpIngestionError, match="profile changed"):
        asyncio.run(drifted.ingest_team(observed_at=_OBSERVED))
    assert objects.write_count == 0


def test_exact_replay_is_idempotent_and_different_bytes_conflict() -> None:
    calls = _calls()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    first, _, _ = _connector(_FixtureClient(calls), objects, broker)
    replay, _, _ = _connector(_FixtureClient(calls), objects, broker)
    first_run = asyncio.run(first.ingest_team(observed_at=_OBSERVED))
    replay_run = asyncio.run(replay.ingest_team(observed_at=_OBSERVED))
    assert first_run.receipts == replay_run.receipts
    assert objects.write_count == broker.publish_count == 20

    changed = copy.deepcopy(calls)
    changed[0]["structuredContent"]["display_name"] = "changed"  # type: ignore[index]
    conflicting, _, _ = _connector(_FixtureClient(changed), objects, broker)
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        asyncio.run(conflicting.ingest_team(observed_at=_OBSERVED))


def test_access_narrowing_quota_and_strict_shape_fail_without_deletion_claims() -> None:
    calls = _calls()
    client = _FixtureClient(calls, failure_at=7, failure=McpIngestionError("access denied"))
    connector, objects, _ = _connector(client)
    with pytest.raises(McpIngestionError, match="access denied"):
        asyncio.run(connector.ingest_team(observed_at=_OBSERVED))
    assert client.offset == 7
    assert objects.write_count == 7

    limited = _FixtureClient(calls, failure_at=0, failure=McpRateLimitError(30))
    quota_connector, quota_objects, _ = _connector(limited)
    with pytest.raises(McpRateLimitError, match="rate limited"):
        asyncio.run(quota_connector.ingest_team(observed_at=_OBSERVED))
    assert limited.offset == 0
    assert quota_objects.write_count == 0

    hostile = copy.deepcopy(calls)
    hostile[1]["structuredContent"]["provider_debug"] = "bearer super-secret"  # type: ignore[index]
    strict_connector, strict_objects, _ = _connector(_FixtureClient(hostile))
    with pytest.raises(McpIngestionError) as error:
        asyncio.run(strict_connector.ingest_team(observed_at=_OBSERVED))
    assert "super-secret" not in str(error.value)
    assert strict_objects.write_count == 2


def test_custodied_board_access_error_becomes_inaccessible_terminal_disposition() -> None:
    calls = _calls()[:16]
    calls[15]["isError"] = True
    calls[15]["structuredContent"] = {"message": "not accessible"}
    connector, objects, _ = _connector(_FixtureClient(calls))
    run = asyncio.run(connector.ingest_team(observed_at=_OBSERVED))
    assert run.coverage.observed_board_ids == ("board-1",)
    assert run.coverage.inaccessible_board_ids == ("board-2",)
    assert [(gap.board_id, gap.disposition) for gap in run.coverage.discovery_gaps] == [
        ("board-2", "inaccessible")
    ]
    assert run.coverage.all_discovered_boards_disposed is True
    assert run.coverage.board_capture_complete is False
    assert run.coverage.absence_is_deletion_evidence is False
    assert objects.write_count == 16


@pytest.mark.parametrize(
    "svg, message",
    [
        ("<!DOCTYPE svg [<!ENTITY x 'boom'>]><svg>&x;</svg>", "forbidden"),
        (
            '<svg><g data-miro-id="same"/><g data-miro-id="same"/></svg>',
            "repeated",
        ),
        ('<svg><g data-miro-type="table"/></svg>', "omitted"),
    ],
)
def test_svg_hostile_declarations_and_id_shapes_fail_after_custody(svg: str, message: str) -> None:
    calls = _calls()
    calls[10]["structuredContent"]["svg"] = svg  # type: ignore[index]
    connector, objects, _ = _connector(_FixtureClient(calls))
    with pytest.raises(McpIngestionError, match=message):
        asyncio.run(connector.ingest_team(observed_at=_OBSERVED))
    assert objects.write_count == 11


def test_duplicate_discovery_ids_and_hostile_cursor_fail_closed() -> None:
    duplicate = _calls()
    duplicate[6]["structuredContent"]["boards"].append(  # type: ignore[index,union-attr]
        {"id": "board-1", "name": "Launch"}
    )
    connector, _, _ = _connector(_FixtureClient(duplicate))
    with pytest.raises(McpIngestionError, match="repeated"):
        asyncio.run(connector.ingest_team(observed_at=_OBSERVED))

    hostile_cursor = _calls()
    hostile_cursor[1]["structuredContent"]["next_cursor"] = " bad "  # type: ignore[index]
    cursor_connector, _, _ = _connector(_FixtureClient(hostile_cursor))
    with pytest.raises(McpIngestionError, match="cursor"):
        asyncio.run(cursor_connector.ingest_team(observed_at=_OBSERVED))

    repeated_cursor = _calls()
    repeated_cursor[1]["structuredContent"]["next_cursor"] = "spaces-2"  # type: ignore[index]
    repeated_cursor.insert(
        2,
        {
            "tool": "space_list",
            "arguments": {"team_id": "team-1", "cursor": "spaces-2"},
            "structuredContent": {
                "team_id": "team-1",
                "spaces": [],
                "next_cursor": "spaces-2",
            },
        },
    )
    repeated_connector, _, _ = _connector(_FixtureClient(repeated_cursor))
    with pytest.raises(McpIngestionError, match="cursor"):
        asyncio.run(repeated_connector.ingest_team(observed_at=_OBSERVED))


def test_cycle_item_call_and_total_byte_bounds_fail_closed() -> None:
    cycle = _calls()
    cycle[5]["structuredContent"]["children"] = [  # type: ignore[index]
        {"id": "space-1", "kind": "section", "name": "cycle"}
    ]
    connector, _, _ = _connector(_FixtureClient(cycle))
    with pytest.raises(McpIngestionError, match="repeated a parent"):
        asyncio.run(connector.ingest_team(observed_at=_OBSERVED))

    item_bounded, _, _ = _connector(_FixtureClient(_calls()), authority=_authority(maximum_items=1))
    with pytest.raises(McpIngestionError, match="item ceiling"):
        asyncio.run(item_bounded.ingest_team(observed_at=_OBSERVED))

    call_bounded, _, _ = _connector(_FixtureClient(_calls()), authority=_authority(maximum_calls=1))
    with pytest.raises(McpIngestionError, match="call ceiling"):
        asyncio.run(call_bounded.ingest_team(observed_at=_OBSERVED))

    byte_bounded, _, _ = _connector(
        _FixtureClient(_calls()), authority=_authority(maximum_total_result_bytes=1024)
    )
    with pytest.raises(McpIngestionError, match="byte ceiling"):
        asyncio.run(byte_bounded.ingest_team(observed_at=_OBSERVED))


def test_failure_before_custody_and_retry_after_partial_publish_are_safe() -> None:
    calls = _calls()
    failing_objects = InMemoryRawObjectStore(fail_writes=True)
    before, _, _ = _connector(_FixtureClient(calls), failing_objects, InMemoryRawBroker())
    with pytest.raises(RawCustodyError):
        asyncio.run(before.ingest_team(observed_at=_OBSERVED))
    assert failing_objects.write_count == 0

    objects = InMemoryRawObjectStore()
    failing_broker = InMemoryRawBroker(fail_publishes=True)
    partial, _, _ = _connector(_FixtureClient(calls), objects, failing_broker)
    with pytest.raises(RawCustodyError):
        asyncio.run(partial.ingest_team(observed_at=_OBSERVED))
    assert objects.write_count == 1
    recovered, _, broker = _connector(_FixtureClient(calls), objects, InMemoryRawBroker())
    run = asyncio.run(recovered.ingest_team(observed_at=_OBSERVED))
    assert run.coverage.observed_board_ids == ("board-1", "board-2")
    assert objects.write_count == broker.publish_count == 20


def test_evidence_bridge_is_in_memory_and_rejects_scope_escape() -> None:
    connector, _, _ = _connector(_FixtureClient(_calls()))
    run = asyncio.run(connector.ingest_team(observed_at=_OBSERVED))
    record = next(record for record in run.records if record.resource_kind == "canvas_svg")
    access = AccessLabel(
        tenant_id=TenantId("tenant-1"),
        required_compartments=frozenset({"miro:board:board-1"}),
    )
    candidate = miro_evidence_candidate_v2(_authority(), run.coverage, record, access)
    assert candidate.source_item_key.startswith("board:board-1:canvas_svg")
    with pytest.raises(ValueError, match="access"):
        miro_evidence_candidate_v2(
            _authority(),
            run.coverage,
            record,
            AccessLabel(tenant_id=TenantId("tenant-1"), required_compartments=frozenset()),
        )
    with pytest.raises(ValueError, match="escaped"):
        miro_evidence_candidate_v2(
            _authority(excluded_board_ids=("board-1",)), run.coverage, record, access
        )


def test_evidence_bridge_requires_current_observed_board_disposition() -> None:
    connector, _, _ = _connector(_FixtureClient(_calls()))
    run = asyncio.run(connector.ingest_team(observed_at=_OBSERVED))
    record = next(record for record in run.records if record.resource_kind == "canvas_svg")
    access = AccessLabel(
        tenant_id=TenantId("tenant-1"),
        required_compartments=frozenset({"miro:board:board-1"}),
    )
    inaccessible = run.coverage.model_copy(
        update={
            "observed_board_ids": ("board-2",),
            "inaccessible_board_ids": ("board-1",),
            "board_capture_complete": False,
        }
    )
    with pytest.raises(ValueError, match="escaped"):
        miro_evidence_candidate_v2(_authority(), inaccessible, record, access)

    undiscovered = record.model_copy(
        update={"board_id": "board-fabricated", "resource_id": "board-fabricated"}
    )
    fabricated_access = AccessLabel(
        tenant_id=TenantId("tenant-1"),
        required_compartments=frozenset({"miro:board:board-fabricated"}),
    )
    with pytest.raises(ValueError, match="escaped"):
        miro_evidence_candidate_v2(_authority(), run.coverage, undiscovered, fabricated_access)

    wrong_team = run.coverage.model_copy(update={"team_id": "team-other"})
    with pytest.raises(ValueError, match="coverage"):
        miro_evidence_candidate_v2(_authority(), wrong_team, record, access)
