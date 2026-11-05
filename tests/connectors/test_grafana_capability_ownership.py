from __future__ import annotations

from collections.abc import Callable

import pytest

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    NativePathStatusV1,
    QualificationLevelV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.connectors.grafana.capability_ownership import (
    GRAFANA_CAPABILITY_ROUTES_V1,
    GrafanaAcquisitionSurfaceV1,
    GrafanaOwnedAcquisitionV1,
)
from fyralis.connectors.grafana.mcp_adoption import grafana_live_mcp_ownership_manifest_v1
from fyralis.connectors.grafana.mcp_types import (
    GRAFANA_MCP_TOOLS,
    GrafanaMcpInstallationAuthorityV1,
)
from fyralis.connectors.grafana.types import (
    GrafanaAnnotationScopeV1,
    GrafanaApiProfileV1,
    GrafanaInstallationConfigV1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp import McpInstallationAuthorityV1


def _native_configuration(**updates: object) -> GrafanaInstallationConfigV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "grafana:synthetic",
        "connector_installation_id": "grafana-installation-synthetic",
        "installation_generation": 3,
        "enabled": True,
        "base_url": "https://grafana.example.invalid",
        "credential_reference": EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_GRAFANA_SERVICE_ACCOUNT_TOKEN"
        ),
        "expected_organization_id": 42,
        "expected_organization_name": "Synthetic Operations",
        "api_profile": GrafanaApiProfileV1.APP_PLATFORM_V1,
        "expected_major_version": 12,
        "selected_folder_uids": ("folder-operations",),
        "selected_dashboard_uids": ("dashboard-checkout",),
        "selected_alert_rule_uids": ("rule-checkout-latency",),
        "annotation_scopes": (
            GrafanaAnnotationScopeV1(dashboard_uid="dashboard-checkout"),
        ),
    }
    values.update(updates)
    return GrafanaInstallationConfigV1.model_validate(values)


def _mcp_authority(
    native: GrafanaInstallationConfigV1,
    **source_updates: object,
) -> GrafanaMcpInstallationAuthorityV1:
    source_values = native.model_dump(mode="python")
    source_values["selected_folder_uids"] = ()
    source_values["resource_audiences"] = ()
    source_values.update(source_updates)
    source = GrafanaInstallationConfigV1.model_validate(source_values)
    return GrafanaMcpInstallationAuthorityV1(
        source=source,
        mcp=McpInstallationAuthorityV1(
            enabled=True,
            tenant_id=source.tenant_id,
            source_instance_id=source.source_instance_id,
            connector_installation_id=source.connector_installation_id,
            installation_generation=source.installation_generation,
            source_type="grafana",
            server_url="https://mcp-grafana.example.invalid/mcp",
            credential_reference="secret://environment/FYRALIS_GRAFANA_MCP_TOKEN",
            allowed_tool_names=GRAFANA_MCP_TOOLS,
            expected_tool_profile_digest="a" * 64,
        ),
        expected_principal_login="fyralis-service-account",
    )


def _manifest() -> SourceCapabilityOwnershipV1:
    return grafana_live_mcp_ownership_manifest_v1(
        profile_digest="a" * 64,
        proof_digest="b" * 64,
        proof_reference="qualification://grafana/live-20261105",
    )


def _owned(
    native: GrafanaInstallationConfigV1 | None = None,
    mcp: GrafanaMcpInstallationAuthorityV1 | None = None,
) -> GrafanaOwnedAcquisitionV1:
    native = native or _native_configuration()
    return GrafanaOwnedAcquisitionV1(
        native_authority=native,
        mcp_authority=mcp or _mcp_authority(native),
        ownership=_manifest(),
    )


def _called(calls: list[str], label: str, result: str) -> Callable[[], str]:
    def invoke() -> str:
        calls.append(label)
        return result

    return invoke


def test_grafana_live_manifest_activates_only_the_qualified_mcp_categories() -> None:
    manifest = _manifest()
    mcp_capabilities = {
        row.capability
        for row in manifest.capabilities
        if row.active_owner is AcquisitionOwnerV1.MCP
    }

    assert mcp_capabilities == {
        AcquisitionCapabilityV1.CONNECTION,
        AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        AcquisitionCapabilityV1.ITEM_HYDRATION,
    }
    for capability in mcp_capabilities:
        row = manifest.resolve(capability)
        assert row.native_path_status is NativePathStatusV1.PRESERVED
        qualification = next(
            item
            for item in row.qualifications
            if item.qualification_id == row.selected_mcp_qualification_id
        )
        assert qualification.level is QualificationLevelV1.LIVE

    assert manifest.resolve(AcquisitionCapabilityV1.RESOURCE_DISCOVERY).active_owner is (
        AcquisitionOwnerV1.NATIVE
    )
    assert manifest.resolve(AcquisitionCapabilityV1.INCREMENTAL_SCAN).active_owner is (
        AcquisitionOwnerV1.NATIVE
    )
    assert manifest.resolve(AcquisitionCapabilityV1.CANONICAL_WRITER).active_owner is (
        AcquisitionOwnerV1.SHARED_PIPELINE
    )


def test_grafana_surface_matrix_keeps_lifecycle_and_query_ownership_native() -> None:
    owners = {route.surface: route.active_owner for route in GRAFANA_CAPABILITY_ROUTES_V1}

    assert set(owners) == set(GrafanaAcquisitionSurfaceV1)
    assert {surface for surface, owner in owners.items() if owner is AcquisitionOwnerV1.MCP} == {
        GrafanaAcquisitionSurfaceV1.CONNECTION_VERIFICATION,
        GrafanaAcquisitionSurfaceV1.SELECTED_DASHBOARD_READ,
        GrafanaAcquisitionSurfaceV1.SELECTED_ALERT_RULE_READ,
        GrafanaAcquisitionSurfaceV1.BOUNDED_ANNOTATION_READ,
    }
    assert owners[GrafanaAcquisitionSurfaceV1.COMPLETE_DISCOVERY] is AcquisitionOwnerV1.NATIVE
    assert owners[GrafanaAcquisitionSurfaceV1.INCREMENTAL_SCAN] is AcquisitionOwnerV1.NATIVE
    assert owners[GrafanaAcquisitionSurfaceV1.SIGNED_WEBHOOK_WAKEUP] is AcquisitionOwnerV1.NATIVE
    assert owners[GrafanaAcquisitionSurfaceV1.RECONCILIATION] is AcquisitionOwnerV1.NATIVE
    assert (
        owners[GrafanaAcquisitionSurfaceV1.DELETION_REVOCATION_ACCESS]
        is AcquisitionOwnerV1.NATIVE
    )
    assert owners[GrafanaAcquisitionSurfaceV1.SAVED_TELEMETRY_QUERY] is AcquisitionOwnerV1.NATIVE
    assert owners[GrafanaAcquisitionSurfaceV1.CANONICAL_LIFECYCLE] is AcquisitionOwnerV1.NATIVE
    assert (
        owners[GrafanaAcquisitionSurfaceV1.NORMALIZED_WRITER]
        is AcquisitionOwnerV1.SHARED_PIPELINE
    )


def test_owned_composition_invokes_exactly_one_selected_path() -> None:
    owned = _owned()
    calls: list[str] = []

    dashboard = owned.execute(
        GrafanaAcquisitionSurfaceV1.SELECTED_DASHBOARD_READ,
        resource_uid="dashboard-checkout",
        native=_called(calls, "native", "native-dashboard"),
        mcp=_called(calls, "mcp", "mcp-dashboard"),
        shared_pipeline=_called(calls, "shared", "shared-dashboard"),
    )
    telemetry = owned.execute(
        GrafanaAcquisitionSurfaceV1.SAVED_TELEMETRY_QUERY,
        native=_called(calls, "native", "native-telemetry"),
        mcp=_called(calls, "mcp", "mcp-telemetry"),
        shared_pipeline=_called(calls, "shared", "shared-telemetry"),
    )
    lifecycle = owned.execute(
        GrafanaAcquisitionSurfaceV1.CANONICAL_LIFECYCLE,
        native=_called(calls, "native", "native-lifecycle"),
        mcp=_called(calls, "mcp", "mcp-lifecycle"),
        shared_pipeline=_called(calls, "shared", "shared-lifecycle"),
    )
    normalized = owned.execute(
        GrafanaAcquisitionSurfaceV1.NORMALIZED_WRITER,
        native=_called(calls, "native", "native-normalized"),
        mcp=_called(calls, "mcp", "mcp-normalized"),
        shared_pipeline=_called(calls, "shared", "shared-normalized"),
    )

    assert (dashboard, telemetry, lifecycle, normalized) == (
        "mcp-dashboard",
        "native-telemetry",
        "native-lifecycle",
        "shared-normalized",
    )
    assert calls == ["mcp", "native", "native", "shared"]


def test_mcp_unavailable_never_silently_retries_the_native_path() -> None:
    owned = _owned()
    calls: list[str] = []

    def unavailable() -> str:
        calls.append("mcp")
        raise RuntimeError("MCP unavailable")

    with pytest.raises(RuntimeError, match="MCP unavailable"):
        owned.execute(
            GrafanaAcquisitionSurfaceV1.SELECTED_ALERT_RULE_READ,
            resource_uid="rule-checkout-latency",
            native=_called(calls, "native", "native-rule"),
            mcp=unavailable,
            shared_pipeline=_called(calls, "shared", "shared-rule"),
        )

    assert calls == ["mcp"]


@pytest.mark.parametrize(
    ("source_updates", "message"),
    [
        ({"expected_organization_id": 43}, "organization"),
        ({"selected_alert_rule_uids": ("rule-other",)}, "selected authority"),
    ],
)
def test_owned_composition_rejects_mismatched_mcp_authority(
    source_updates: dict[str, object], message: str
) -> None:
    native = _native_configuration()

    with pytest.raises(ValueError, match=message):
        _owned(native, _mcp_authority(native, **source_updates))


def test_mcp_selected_reads_fail_closed_before_any_path_is_called() -> None:
    owned = _owned()
    calls: list[str] = []

    with pytest.raises(ValueError, match="selected dashboard"):
        owned.execute(
            GrafanaAcquisitionSurfaceV1.SELECTED_DASHBOARD_READ,
            resource_uid="dashboard-not-authorized",
            native=_called(calls, "native", "native-dashboard"),
            mcp=_called(calls, "mcp", "mcp-dashboard"),
            shared_pipeline=_called(calls, "shared", "shared-dashboard"),
        )
    with pytest.raises(ValueError, match="annotation scope"):
        owned.execute(
            GrafanaAcquisitionSurfaceV1.BOUNDED_ANNOTATION_READ,
            annotation_scope=GrafanaAnnotationScopeV1(
                dashboard_uid="dashboard-not-authorized"
            ),
            annotation_from_milliseconds=1,
            annotation_to_milliseconds=2,
            native=_called(calls, "native", "native-annotation"),
            mcp=_called(calls, "mcp", "mcp-annotation"),
            shared_pipeline=_called(calls, "shared", "shared-annotation"),
        )

    assert calls == []


def test_mcp_surface_has_no_provider_query_or_write_expansion() -> None:
    mcp_routes = tuple(
        route
        for route in GRAFANA_CAPABILITY_ROUTES_V1
        if route.active_owner is AcquisitionOwnerV1.MCP
    )

    assert GRAFANA_MCP_TOOLS == (
        "alerting_rules_read",
        "get_annotations",
        "get_dashboard_by_uid",
        "user_info",
    )
    assert all("telemetry" not in route.surface.value for route in mcp_routes)
    assert all("write" not in route.surface.value for route in mcp_routes)
