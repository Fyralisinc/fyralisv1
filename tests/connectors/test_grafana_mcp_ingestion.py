from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from fyralis.connectors.grafana import (
    GRAFANA_MCP_TOOLS,
    GrafanaAcquisitionLimitsV1,
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
    GrafanaMcpIngestionV1,
    GrafanaMcpInstallationAuthorityV1,
    GrafanaMcpShapeError,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    deserialize_mcp_exchange_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 4, 12, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "grafana" / "mcp_v1"
CATALOG_FIXTURE = (
    Path(__file__).parent / "fixtures" / "grafana" / "mcp_v2_2_0" / "selected_tool_catalog.json"
)


def _fixture(name: str) -> object:
    return json.loads((FIXTURES / name).read_bytes())


def _catalog() -> McpToolCatalogV1:
    return McpToolCatalogV1.model_validate_json(CATALOG_FIXTURE.read_bytes(), strict=True)


def _authority(
    *,
    catalog: McpToolCatalogV1 | None = None,
    selected_folder_uids: tuple[str, ...] = (),
    limits: GrafanaAcquisitionLimitsV1 | None = None,
) -> GrafanaMcpInstallationAuthorityV1:
    catalog = catalog or _catalog()
    source = GrafanaInstallationConfigV1(
        tenant_id="tenant-synthetic",
        source_instance_id="grafana:synthetic",
        connector_installation_id="grafana-installation-synthetic",
        installation_generation=3,
        enabled=True,
        base_url="https://grafana.example.invalid",
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_SERVICE_ACCOUNT_TOKEN"
        ),
        expected_organization_id=42,
        expected_organization_name="Synthetic Operations",
        api_profile=GrafanaApiProfileV1.APP_PLATFORM_V1,
        expected_major_version=12,
        selected_folder_uids=selected_folder_uids,
        selected_dashboard_uids=("dashboard-checkout",),
        selected_alert_rule_uids=("rule-checkout-latency",),
        annotation_scopes=(GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),),
        limits=limits or GrafanaAcquisitionLimitsV1(),
    )
    mcp = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        installation_generation=source.installation_generation,
        source_type="grafana",
        server_url="https://mcp-grafana.example.invalid/mcp",
        credential_reference="secret://environment/FYRALIS_GRAFANA_MCP_TOKEN",
        allowed_tool_names=GRAFANA_MCP_TOOLS,
        expected_tool_profile_digest=catalog.profile_digest(GRAFANA_MCP_TOOLS),
    )
    return GrafanaMcpInstallationAuthorityV1(
        source=source,
        mcp=mcp,
        expected_principal_login="fyralis-service-account",
    )


class _Client:
    def __init__(self, catalog: McpToolCatalogV1) -> None:
        self.catalog = catalog
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.principal_login = "fyralis-service-account"
        self.principal_organizations: bool | None = True
        self.dashboard_uid: str | None = "dashboard-checkout"
        self.dashboard_is_v2 = False

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        if tool_name == "user_info":
            structured = _fixture("principal.json")
            assert isinstance(structured, dict)
            structured["login"] = self.principal_login
            if self.principal_organizations is not True:
                structured["orgs"] = [] if self.principal_organizations is False else None
        elif tool_name == "get_dashboard_by_uid":
            structured = _fixture("dashboard.json")
            assert isinstance(structured, dict)
            dashboard = structured["dashboard"]
            assert isinstance(dashboard, dict)
            if self.dashboard_uid is None:
                dashboard.pop("uid", None)
            else:
                dashboard["uid"] = self.dashboard_uid
            structured["isV2"] = self.dashboard_is_v2
        elif tool_name == "alerting_rules_read":
            structured = _fixture("alert_rule.json")
        elif tool_name == "get_annotations":
            structured = _fixture("annotations.json")
        else:  # pragma: no cover
            raise AssertionError(tool_name)
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "content": [{"type": "text", "text": "sanitized Grafana fixture"}],
                "structuredContent": structured,
                "isError": False,
            },
            derived_structured_content=structured,  # type: ignore[arg-type]
        )


def _run(
    authority: GrafanaMcpInstallationAuthorityV1,
    client: _Client,
    *,
    verified_organization: tuple[int, str] | None = None,
):
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    result = asyncio.run(
        GrafanaMcpIngestionV1(
            authority,
            client,
            objects=objects,
            broker=broker,
            verified_organization=verified_organization,
        ).ingest(
            observed_at=NOW,
            annotation_from_milliseconds=1_793_699_000_000,
            annotation_to_milliseconds=1_793_701_000_000,
            poll_revision=7,
        )
    )
    return result, objects, broker


def test_grafana_mcp_custodies_exact_calls_and_reuses_native_resource_semantics() -> None:
    catalog = _catalog()
    result, objects, broker = _run(_authority(catalog=catalog), _Client(catalog))

    assert result.manifest.complete is True
    assert result.manifest.dashboard_uids == ("dashboard-checkout",)
    assert result.manifest.alert_rule_uids == ("rule-checkout-latency",)
    assert len(result.configuration_resources) == 2
    assert {item.uid for item in result.configuration_resources} == {
        "dashboard-checkout",
        "rule-checkout-latency",
    }
    assert result.annotations[0].annotation_id == "501"
    assert objects.write_count == 4
    assert broker.publish_count == 4
    receipt = result.call_receipts[1][1]
    replayed = deserialize_mcp_exchange_v1(objects.read(receipt.custody.object_receipt.object_key))
    assert hashlib.sha256(replayed.serialize()).hexdigest() == receipt.exchange_digest


def test_grafana_mcp_verifies_principal_and_organization_before_source_reads() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.principal_login = "unexpected-user"

    with pytest.raises(McpIngestionError, match="unexpected principal"):
        _run(_authority(catalog=catalog), client)

    assert client.calls == [("user_info", {})]


def test_grafana_mcp_accepts_missing_service_account_memberships_only_with_native_proof() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.principal_organizations = None

    with pytest.raises(McpIngestionError, match="unexpected organization"):
        _run(_authority(catalog=catalog), client)
    assert client.calls == [("user_info", {})]

    client = _Client(catalog)
    client.principal_organizations = None
    result, _, _ = _run(
        _authority(catalog=catalog),
        client,
        verified_organization=(42, "Synthetic Operations"),
    )
    assert result.principal.current_organization_id == 42
    assert result.principal.current_organization_name == "Synthetic Operations"

    with pytest.raises(ValueError, match="verified organization"):
        _run(
            _authority(catalog=catalog),
            _Client(catalog),
            verified_organization=(43, "Other Organization"),
        )

    client = _Client(catalog)
    client.principal_organizations = False
    with pytest.raises(McpIngestionError, match="organization identity"):
        _run(_authority(catalog=catalog), client)
    assert client.calls == [("user_info", {})]


def test_grafana_mcp_rejects_selected_resource_mismatch_after_custody() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.dashboard_uid = "dashboard-other"
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GrafanaMcpShapeError, match="selected dashboard"):
        asyncio.run(
            GrafanaMcpIngestionV1(
                _authority(catalog=catalog), client, objects=objects, broker=broker
            ).ingest(
                observed_at=NOW,
                annotation_from_milliseconds=1_793_699_000_000,
                annotation_to_milliseconds=1_793_701_000_000,
                poll_revision=7,
            )
        )

    assert objects.write_count == 2
    assert broker.publish_count == 2


def test_grafana_mcp_pins_schema_and_admits_no_query_or_write_tools() -> None:
    approved = _catalog()
    dashboard = next(tool for tool in approved.tools if tool.name == "get_dashboard_by_uid")
    changed = approved.model_copy(
        update={
            "tools": tuple(
                tool.model_copy(update={"input_schema": {**tool.input_schema, "required": []}})
                if tool.name == dashboard.name
                else tool
                for tool in approved.tools
            )
        }
    )
    with pytest.raises(McpIngestionError, match="tool profile changed"):
        _run(_authority(catalog=approved), _Client(changed))

    authority = _authority(catalog=approved)
    with pytest.raises(ValueError, match="exact metadata-only tool set"):
        GrafanaMcpInstallationAuthorityV1(
            source=authority.source,
            expected_principal_login=authority.expected_principal_login,
            mcp=authority.mcp.model_copy(
                update={"allowed_tool_names": (*GRAFANA_MCP_TOOLS, "query_prometheus")}
            ),
        )


@pytest.mark.parametrize("status", [403, 404])
def test_grafana_mcp_does_not_treat_forbidden_or_missing_dashboard_as_deletion(
    status: int,
) -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def inaccessible(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if tool_name == "get_dashboard_by_uid":
            raise McpIngestionError(f"synthetic Grafana {status}")
        return await original_execute(tool_name, arguments)

    client.execute = inaccessible  # type: ignore[method-assign]
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(McpIngestionError, match=str(status)):
        asyncio.run(
            GrafanaMcpIngestionV1(
                _authority(catalog=catalog), client, objects=objects, broker=broker
            ).ingest(
                observed_at=NOW,
                annotation_from_milliseconds=1_793_699_000_000,
                annotation_to_milliseconds=1_793_701_000_000,
                poll_revision=7,
            )
        )
    assert objects.write_count == 1
    assert broker.publish_count == 1


def test_grafana_mcp_rejects_folder_inventory_and_generation_drift() -> None:
    with pytest.raises(ValueError, match="folder inventory"):
        _authority(selected_folder_uids=("folder-ops",))

    authority = _authority()
    with pytest.raises(ValueError, match="does not match generic MCP authority"):
        GrafanaMcpInstallationAuthorityV1(
            source=authority.source,
            expected_principal_login=authority.expected_principal_login,
            mcp=authority.mcp.model_copy(update={"installation_generation": 4}),
        )


def test_grafana_mcp_splits_saturated_annotation_windows_before_normalization() -> None:
    catalog = _catalog()
    authority = _authority(
        catalog=catalog,
        limits=GrafanaAcquisitionLimitsV1(
            annotation_page_size=2,
            minimum_annotation_slice_milliseconds=1_000,
        ),
    )
    client = _Client(catalog)
    original_execute = client.execute

    async def saturated_then_complete(
        tool_name: str, arguments: dict[str, object]
    ) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name != "get_annotations":
            return execution
        fixture = _fixture("annotations.json")
        assert isinstance(fixture, dict)
        payload = fixture["Payload"]
        assert isinstance(payload, list)
        item = payload[0]
        assert isinstance(item, dict)
        if arguments["from"] == 1_793_699_000_000 and arguments["to"] == 1_793_701_000_000:
            second = {**item, "id": 502}
            structured: object = {"Payload": [item, second]}
        else:
            structured = {"Payload": [{**item, "id": int(arguments["from"]) // 1_000_000 % 10_000}]}
        return execution.model_copy(
            update={
                "result": {**execution.result, "structuredContent": structured},
                "derived_structured_content": structured,
            }
        )

    client.execute = saturated_then_complete  # type: ignore[method-assign]
    result, objects, broker = _run(authority, client)

    annotation_pages = [page for page in result.derived_pages if page.kind == "annotations"]
    assert len(annotation_pages) == 2
    assert all(page.saturated is False for page in annotation_pages)
    assert len(result.annotations) == 2
    assert objects.write_count == 6
    assert broker.publish_count == 6


def test_grafana_mcp_same_qualified_cycle_replays_deterministically() -> None:
    catalog = _catalog()
    authority = _authority(catalog=catalog)

    first, _, _ = _run(authority, _Client(catalog))
    second, _, _ = _run(authority, _Client(catalog))

    assert first.manifest == second.manifest
    assert first.derived_pages == second.derived_pages
    assert first.configuration_resources == second.configuration_resources
    assert first.annotations == second.annotations


def test_grafana_mcp_rejects_annotation_outside_requested_scope_after_custody() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    original_execute = client.execute

    async def wrong_scope(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name != "get_annotations":
            return execution
        fixture = _fixture("annotations.json")
        assert isinstance(fixture, dict)
        payload = fixture["Payload"]
        assert isinstance(payload, list) and isinstance(payload[0], dict)
        structured: object = {"Payload": [{**payload[0], "dashboardUID": "dashboard-other"}]}
        return execution.model_copy(
            update={
                "result": {**execution.result, "structuredContent": structured},
                "derived_structured_content": structured,
            }
        )

    client.execute = wrong_scope  # type: ignore[method-assign]
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(GrafanaMcpShapeError, match="escaped its dashboard scope"):
        asyncio.run(
            GrafanaMcpIngestionV1(
                _authority(catalog=catalog), client, objects=objects, broker=broker
            ).ingest(
                observed_at=NOW,
                annotation_from_milliseconds=1_793_699_000_000,
                annotation_to_milliseconds=1_793_701_000_000,
                poll_revision=7,
            )
        )

    assert objects.write_count == 4
    assert broker.publish_count == 4


def test_grafana_mcp_accepts_v2_dashboard_identity_from_selected_uid() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.dashboard_is_v2 = True
    client.dashboard_uid = None

    result, _, _ = _run(_authority(catalog=catalog), client)

    dashboard = next(
        item for item in result.configuration_resources if item.uid.startswith("dashboard")
    )
    assert dashboard.uid == "dashboard-checkout"


def test_grafana_mcp_rejects_missing_v1_dashboard_identity_after_custody() -> None:
    catalog = _catalog()
    client = _Client(catalog)
    client.dashboard_uid = None
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GrafanaMcpShapeError, match="selected dashboard"):
        asyncio.run(
            GrafanaMcpIngestionV1(
                _authority(catalog=catalog), client, objects=objects, broker=broker
            ).ingest(
                observed_at=NOW,
                annotation_from_milliseconds=1_793_699_000_000,
                annotation_to_milliseconds=1_793_701_000_000,
                poll_revision=7,
            )
        )

    assert objects.write_count == 2
    assert broker.publish_count == 2


@pytest.mark.parametrize("conflict", [False, True])
def test_grafana_mcp_deduplicates_adjacent_annotation_boundaries_or_rejects_conflict(
    conflict: bool,
) -> None:
    catalog = _catalog()
    authority = _authority(
        catalog=catalog,
        limits=GrafanaAcquisitionLimitsV1(max_annotation_slice_milliseconds=1_000_000),
    )
    client = _Client(catalog)
    original_execute = client.execute

    async def boundary_duplicate(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original_execute(tool_name, arguments)
        if tool_name != "get_annotations":
            return execution
        fixture = _fixture("annotations.json")
        assert isinstance(fixture, dict)
        payload = fixture["Payload"]
        assert isinstance(payload, list) and isinstance(payload[0], dict)
        item = {**payload[0], "time": 1_793_700_000_000, "timeEnd": 1_793_700_000_000}
        if conflict and arguments["from"] == 1_793_700_000_000:
            item["text"] = "conflicting boundary annotation"
        structured: object = {"Payload": [item]}
        return execution.model_copy(
            update={
                "result": {**execution.result, "structuredContent": structured},
                "derived_structured_content": structured,
            }
        )

    client.execute = boundary_duplicate  # type: ignore[method-assign]
    if conflict:
        with pytest.raises(McpIngestionError, match="annotation identity conflict"):
            _run(authority, client)
    else:
        result, _, _ = _run(authority, client)
        assert tuple(item.annotation_id for item in result.annotations) == ("501",)
