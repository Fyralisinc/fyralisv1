from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.figma import (
    FIGMA_MCP_ENDPOINT,
    FIGMA_READ_TOOLS,
    FigmaKnownFileCoverageV1,
    FigmaKnownFileV1,
    FigmaMcpError,
    FigmaMcpInstallationAuthorityV1,
    build_figma_mcp_connector_v1,
    figma_file_root_call_plans_v1,
    figma_read_tools_v1,
    figma_snapshot_evidence_candidate_v1,
    parse_figma_metadata_outline_v1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    capture_mcp_tool_call_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.connectors.runtime.custody import RawCustodyConflict

_FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "figma"
_OBSERVED = datetime(2026, 11, 4, 9, 15, tzinfo=UTC)


class _Client:
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        results: dict[tuple[str, str, str | None], dict[str, object]],
    ) -> None:
        self.catalog = catalog
        self.results = results
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        key = (tool_name, str(arguments["fileKey"]), arguments.get("nodeId"))
        result = self.results.get(key) or self.results[(tool_name, "*", None)]
        return McpExecutionV1(catalog=self.catalog, result=result)  # type: ignore[arg-type]


def _tool(name: str) -> McpToolDefinitionV1:
    properties: dict[str, object] = {
        "clientFrameworks": {"type": "array", "items": {"type": "string"}},
        "clientLanguages": {"type": "array", "items": {"type": "string"}},
        "fileKey": {"type": "string"},
        "nodeId": {"type": "string"},
        "recursive": {"type": "boolean"},
    }
    return McpToolDefinitionV1(
        name=name,
        description=f"Synthetic qualified {name}",
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "properties": properties,
            "required": ["fileKey"],
        },
        output_schema={"type": "object"},
        annotations={"readOnlyHint": True},
    )


def _catalog(*, extra: tuple[McpToolDefinitionV1, ...] = ()) -> McpToolCatalogV1:
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Figma MCP",
        server_version="fixture-2",
        tools=tuple(_tool(name) for name in FIGMA_READ_TOOLS) + extra,
    )


def _known_file(
    file_key: str = "AbCdEf123",
    surface: str = "design",
    excluded_node_ids: tuple[str, ...] = (),
) -> FigmaKnownFileV1:
    return FigmaKnownFileV1(
        file_key=file_key,
        surface=surface,
        required_compartments=frozenset({f"figma:file:{file_key}"}),
        excluded_node_ids=excluded_node_ids,
    )  # type: ignore[arg-type]


def _authority(
    *,
    enabled: bool = True,
    known_files: tuple[FigmaKnownFileV1, ...] | None = None,
    catalog: McpToolCatalogV1 | None = None,
    maximum_calls: int = 1_500,
    maximum_total_result_bytes: int = 134_217_728,
    maximum_items: int = 100_000,
    maximum_subtrees_per_page: int = 200,
    maximum_traversal_depth: int = 16,
    max_result_bytes: int = 8_388_608,
    credential_reference: str = "secret://environment/FIGMA_TOKEN",
) -> FigmaMcpInstallationAuthorityV1:
    catalog = catalog or _catalog()
    known_files = known_files or (_known_file(),)
    mcp = McpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-a",
        source_instance_id="figma:known-files",
        connector_installation_id="figma-installation",
        installation_generation=3,
        source_type="figma",
        server_url=FIGMA_MCP_ENDPOINT,
        credential_reference=credential_reference,
        allowed_tool_names=figma_read_tools_v1(known_files),
        expected_tool_profile_digest=catalog.profile_digest(figma_read_tools_v1(known_files)),
        max_result_bytes=max_result_bytes,
    )
    return FigmaMcpInstallationAuthorityV1(
        enabled=enabled,
        tenant_id="tenant-a",
        source_instance_id="figma:known-files",
        connector_installation_id="figma-installation",
        installation_generation=3,
        known_files=known_files,
        client_languages=("typescript",),
        client_frameworks=("react",),
        maximum_calls=maximum_calls,
        maximum_total_result_bytes=maximum_total_result_bytes,
        maximum_items=maximum_items,
        maximum_subtrees_per_page=maximum_subtrees_per_page,
        maximum_traversal_depth=maximum_traversal_depth,
        mcp=mcp,
    )


def _result(name: str) -> dict[str, object]:
    return json.loads((_FIXTURES / f"{name}_result.json").read_text())  # type: ignore[no-any-return]


def _results() -> dict[tuple[str, str, str | None], dict[str, object]]:
    return {
        ("get_metadata", "AbCdEf123", None): _result("metadata_root"),
        ("get_metadata", "AbCdEf123", "1:1"): _result("metadata_page_one"),
        ("get_metadata", "AbCdEf123", "2:2"): _result("metadata_page_two"),
        ("get_design_context", "AbCdEf123", "10:20"): _result("design_context_motion"),
        ("get_design_context", "AbCdEf123", "20:20"): _result("design_context"),
        ("get_design_context", "*", None): _result("design_context"),
        ("get_variable_defs", "*", None): _result("variable_defs"),
        ("get_code_connect_map", "*", None): _result("code_connect_map"),
        ("get_motion_context", "*", None): _result("motion_context"),
        ("get_figjam", "ZyXwVu987", None): _result("figjam"),
    }


def _run(
    authority: FigmaMcpInstallationAuthorityV1 | None = None,
    *,
    results: dict[tuple[str, str, str | None], dict[str, object]] | None = None,
    catalog: McpToolCatalogV1 | None = None,
    objects: InMemoryRawObjectStore | None = None,
    broker: InMemoryRawBroker | None = None,
):
    authority = authority or _authority()
    client = _Client(catalog or _catalog(), results or _results())
    objects = objects or InMemoryRawObjectStore()
    broker = broker or InMemoryRawBroker()
    connector = build_figma_mcp_connector_v1(
        authority, lambda: client, objects=objects, broker=broker
    )
    run = asyncio.run(connector.ingest_known_files(observed_at=_OBSERVED))
    return run, client, objects, broker


def test_disabled_by_default_rejects_before_client_construction() -> None:
    authority = _authority(enabled=False)
    constructed = False

    def factory() -> _Client:
        nonlocal constructed
        constructed = True
        return _Client(_catalog(), _results())

    with pytest.raises(FigmaMcpError, match="disabled"):
        build_figma_mcp_connector_v1(
            authority,
            factory,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )
    assert constructed is False


def test_authority_is_known_file_not_node_selection_and_rejects_write_profile() -> None:
    assert _authority().mcp.allowed_tool_names == tuple(
        tool for tool in FIGMA_READ_TOOLS if tool != "get_figjam"
    )
    assert _authority(known_files=(_known_file("ZyXwVu987", "figjam"),)).mcp.allowed_tool_names == (
        "get_figjam",
    )
    authority = _authority(
        known_files=(
            _known_file("ZyXwVu987", "figjam"),
            _known_file("AbCdEf123", "design"),
        )
    )
    assert [item.file_key for item in authority.known_files] == ["AbCdEf123", "ZyXwVu987"]
    with pytest.raises(ValidationError, match="known file roots"):
        _authority(known_files=(_known_file(), _known_file()))

    shared = authority.mcp.model_dump(mode="python")
    for change in (
        {"server_url": "https://community.example.test/mcp"},
        {"allowed_tool_names": (*FIGMA_READ_TOOLS, "use_figma")},
        {"expected_tool_profile_digest": None},
    ):
        with pytest.raises((ValidationError, ValueError)):
            FigmaMcpInstallationAuthorityV1(
                **{
                    **authority.model_dump(mode="python", exclude={"mcp"}),
                    "mcp": McpInstallationAuthorityV1(**{**shared, **change}),
                }
            )


def test_root_plans_have_no_node_selection_and_use_only_read_tools() -> None:
    authority = _authority(known_files=(_known_file(), _known_file("ZyXwVu987", "figjam")))
    plans = figma_file_root_call_plans_v1(authority, observed_at=_OBSERVED)

    assert [plan.tool_name for plan in plans] == [
        "get_metadata",
        "get_figjam",
    ]
    assert all("nodeId" not in plan.arguments for plan in plans)
    assert all(plan.tool_name in FIGMA_READ_TOOLS for plan in plans)
    assert all(plan.raw_stream_name == "fyralis.v1.raw.figma" for plan in plans)


def test_connector_discovers_every_page_and_traverses_supported_known_file_content() -> None:
    authority = _authority(known_files=(_known_file(), _known_file("ZyXwVu987", "figjam")))
    run, client, objects, broker = _run(authority)

    assert run.call_count == 14
    assert 0 < run.total_custodied_exchange_bytes <= run.maximum_total_result_bytes
    assert objects.write_count == broker.publish_count == 14
    assert run.known_file_capture_complete is True
    assert run.workspace_complete is False
    assert run.lifecycle_disposition == "absence_is_not_deletion"
    assert run.coverage[0].discovered_page_ids == ("1:1", "2:2")
    assert run.coverage[0].planned_traversal_exhausted is True
    assert {
        "version_history:not exposed by the selected MCP read profile",
        "binary_assets:durable bytes are not exposed; temporary asset URLs are not custody",
        "workspace_inventory:no authenticated-user or workspace file inventory is exposed",
        "get_libraries:installation-level schema not provider-free qualified",
        "list_file_shaders:resource-source traversal not provider-free qualified",
    } <= set(run.coverage[0].coverage_gaps)
    assert run.coverage[0].workspace_complete is False
    assert run.coverage[0].version_history_complete is False
    assert run.coverage[0].binary_asset_capture_complete is False
    assert run.coverage[0].absence_is_deletion_evidence is False
    assert run.coverage[1].surface == "figjam"
    assert {call[0] for call in client.calls} == set(FIGMA_READ_TOOLS)
    assert any(
        name == "get_motion_context" and arguments["recursive"] is True
        for name, arguments in client.calls
    )
    assert any(name == "get_code_connect_map" for name, _ in client.calls)
    assert {
        arguments.get("nodeId") for name, arguments in client.calls if name == "get_design_context"
    } >= {
        "10:20",
        "10:30",
        "10:40",
    }
    assert all(snapshot.exchange_digest for snapshot in run.snapshots)

    design = next(item for item in run.snapshots if item.tool_name == "get_design_context")
    candidate = figma_snapshot_evidence_candidate_v1(authority, design, run.coverage[0])
    assert candidate.source_item_key == design.source_item_key
    assert candidate.source_updated_at is None
    assert candidate.access.required_compartments == frozenset({"figma:file:AbCdEf123"})


def test_explicit_exclusion_is_reported_and_not_silently_sampled() -> None:
    authority = _authority(known_files=(_known_file(excluded_node_ids=("2:2",)),))
    run, client, _, _ = _run(authority)

    assert run.known_file_capture_complete is True
    assert run.coverage[0].explicitly_excluded_node_ids == ("2:2",)
    assert not any(arguments.get("nodeId") == "2:2" for _, arguments in client.calls)


def test_access_narrowing_rejects_previously_custodied_snapshot() -> None:
    authority = _authority()
    run, _, _, _ = _run(authority)
    snapshot = next(item for item in run.snapshots if item.node_id == "10:20")
    narrowed = _authority(known_files=(_known_file("ZyXwVu987", "figjam"),))

    with pytest.raises(FigmaMcpError, match="outside known-file authority"):
        figma_snapshot_evidence_candidate_v1(narrowed, snapshot, run.coverage[0])
    with pytest.raises(FigmaMcpError, match="disabled"):
        figma_snapshot_evidence_candidate_v1(_authority(enabled=False), snapshot, run.coverage[0])


def test_inaccessible_required_root_is_custodied_and_receipt_does_not_claim_completeness() -> None:
    results = _results()
    results[("get_metadata", "AbCdEf123", None)] = {
        "content": [{"type": "text", "text": "provider detail must not escape"}],
        "isError": True,
    }
    run, _, objects, broker = _run(results=results)

    assert objects.write_count == broker.publish_count == 1
    assert run.known_file_capture_complete is False
    assert run.coverage[0].capture_complete is False
    assert run.coverage[0].planned_traversal_exhausted is False
    assert run.coverage[0].inaccessible_targets == ("root:get_metadata",)

    with pytest.raises(ValidationError, match="contradicts"):
        FigmaKnownFileCoverageV1(
            file_key="AbCdEf123",
            surface="design",
            captured_source_item_keys=(),
            inaccessible_targets=("root:get_metadata",),
            planned_traversal_exhausted=True,
            capture_complete=True,
        )


def test_inaccessible_known_subtree_is_terminal_but_not_capture_complete() -> None:
    results = _results()
    results[("get_design_context", "AbCdEf123", "10:20")] = {
        "content": [{"type": "text", "text": "provider detail must not escape"}],
        "isError": True,
    }
    run, _, _, _ = _run(results=results)

    assert run.known_file_capture_complete is False
    assert run.coverage[0].planned_traversal_exhausted is True
    assert run.coverage[0].capture_complete is False
    assert run.coverage[0].inaccessible_targets == ("10:20:get_design_context",)


def test_evidence_requires_exact_complete_current_run_coverage() -> None:
    authority = _authority()
    complete_run, _, _, _ = _run(authority)
    snapshot = next(
        item
        for item in complete_run.snapshots
        if item.node_id == "10:20" and item.tool_name == "get_design_context"
    )
    inaccessible_results = _results()
    inaccessible_results[("get_design_context", "AbCdEf123", "10:20")] = {
        "content": [{"type": "text", "text": "access narrowed"}],
        "isError": True,
    }
    current_run, _, _, _ = _run(authority, results=inaccessible_results)

    with pytest.raises(FigmaMcpError, match="current-run coverage"):
        figma_snapshot_evidence_candidate_v1(authority, snapshot, current_run.coverage[0])

    fabricated = snapshot.model_copy(
        update={"source_item_key": f"{snapshot.source_item_key}:uncaptured"}
    )
    with pytest.raises(FigmaMcpError, match="current-run coverage"):
        figma_snapshot_evidence_candidate_v1(authority, fabricated, complete_run.coverage[0])


def test_selected_schema_drift_stops_while_unrelated_catalog_growth_is_tolerated() -> None:
    base = _catalog()
    authority = _authority(catalog=base)
    unrelated = _catalog(extra=(McpToolDefinitionV1(name="create_design", input_schema={}),))
    _run(authority, catalog=unrelated)

    drifted = base.model_copy(
        update={
            "tools": tuple(
                item.model_copy(update={"input_schema": {"type": "object"}})
                if item.name == "get_metadata"
                else item
                for item in base.tools
            )
        }
    )
    with pytest.raises(McpIngestionError, match="profile changed"):
        _run(authority, catalog=drifted)


@pytest.mark.parametrize(
    "xml, message",
    [
        ("<figma><frame name='missing id' /></figma>", "stable node identity"),
        ("<!DOCTYPE figma [<!ENTITY x 'boom'>]><figma />", "forbidden"),
        ("<figma><script id='10:20' /></figma>", "unknown node type"),
        ("<figma><frame id='10:20'/><frame id='10:20'/></figma>", "repeated"),
        ("<figma><frame id='10:20'><group id='10:21'/></frame></figma>", "depth"),
    ],
)
def test_hostile_metadata_repeated_ids_and_depth_are_rejected(xml: str, message: str) -> None:
    with pytest.raises(FigmaMcpError, match=message):
        parse_figma_metadata_outline_v1(
            xml,
            expected_node_id="10:20",
            maximum_items=10,
            maximum_subtrees=10,
            maximum_depth=1,
        )


def test_changed_or_binary_non_figjam_result_shape_is_rejected_after_custody() -> None:
    results = _results()
    results[("get_design_context", "AbCdEf123", "10:20")] = {
        "content": [{"type": "image", "data": "AAAA", "mimeType": "image/png"}],
        "isError": False,
    }
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(FigmaMcpError, match="binary content"):
        _run(results=results, objects=objects, broker=broker)
    assert objects.write_count == broker.publish_count == 3


def test_call_item_and_subtree_ceilings_fail_instead_of_sampling() -> None:
    with pytest.raises(FigmaMcpError, match="call ceiling"):
        _run(_authority(maximum_calls=1))
    with pytest.raises(FigmaMcpError, match="item ceiling"):
        _run(_authority(maximum_items=2))
    with pytest.raises(FigmaMcpError, match="subtree ceiling"):
        _run(_authority(maximum_subtrees_per_page=1))

    oversized = _results()
    oversized[("get_design_context", "AbCdEf123", "10:20")] = {
        "content": [{"type": "text", "text": "motion " + ("x" * 2_000)}],
        "isError": False,
    }
    with pytest.raises(McpIngestionError, match="byte bound"):
        _run(_authority(max_result_bytes=1_024), results=oversized)


def test_aggregate_result_byte_ceiling_fails_after_custody_and_replays_idempotently() -> None:
    authority = _authority(maximum_total_result_bytes=1_024)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(FigmaMcpError, match="aggregate result-byte ceiling"):
        _run(authority, objects=objects, broker=broker)
    first_writes = (objects.write_count, broker.publish_count)
    assert first_writes == (1, 1)

    with pytest.raises(FigmaMcpError, match="aggregate result-byte ceiling"):
        _run(authority, objects=objects, broker=broker)
    assert (objects.write_count, broker.publish_count) == first_writes


def test_same_plan_replay_is_idempotent_and_changed_bytes_conflict() -> None:
    authority = _authority()
    plan = figma_file_root_call_plans_v1(authority, observed_at=_OBSERVED)[0]
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    client = _Client(_catalog(), _results())

    first = asyncio.run(
        capture_mcp_tool_call_v1(authority.mcp, plan, client, objects=objects, broker=broker)
    )
    second = asyncio.run(
        capture_mcp_tool_call_v1(authority.mcp, plan, client, objects=objects, broker=broker)
    )
    assert first == second
    assert objects.write_count == broker.publish_count == 1

    changed = _results()
    changed[("get_metadata", "AbCdEf123", None)] = _result("metadata_root")
    changed[("get_metadata", "AbCdEf123", None)]["content"][0]["text"] = (  # type: ignore[index]
        '<figma><canvas id="9:9" name="Changed" /></figma>'
    )
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        asyncio.run(
            capture_mcp_tool_call_v1(
                authority.mcp,
                plan,
                _Client(_catalog(), changed),
                objects=objects,
                broker=broker,
            )
        )


def test_post_custody_parse_failure_is_recoverable_and_public_error_is_secret_free() -> None:
    secret = "top-secret-figma-token-name"
    authority = _authority(credential_reference=f"secret://environment/{secret}")
    results = _results()
    results[("get_metadata", "AbCdEf123", None)] = {
        "content": [{"type": "text", "text": "<figma><script id='1:1'/></figma>"}],
        "isError": False,
    }
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(FigmaMcpError, match="unknown node type") as raised:
        _run(authority, results=results, objects=objects, broker=broker)
    assert secret not in str(raised.value)
    assert "<script" not in str(raised.value)
    assert objects.write_count == broker.publish_count == 1

    with pytest.raises(FigmaMcpError, match="unknown node type"):
        _run(authority, results=results, objects=objects, broker=broker)
    assert objects.write_count == broker.publish_count == 1
