from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import TypeVar, cast

from pydantic import model_validator

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    SourceCapabilityOwnershipV1,
)
from fyralis.foundation import Contract

from .mcp_types import GrafanaMcpInstallationAuthorityV1
from .types import GrafanaAnnotationScopeV1, GrafanaInstallationConfigV1

T = TypeVar("T")


class GrafanaAcquisitionSurfaceV1(StrEnum):
    CONNECTION_VERIFICATION = "connection_verification"
    COMPLETE_DISCOVERY = "complete_discovery"
    SELECTED_DASHBOARD_READ = "selected_dashboard_read"
    SELECTED_ALERT_RULE_READ = "selected_alert_rule_read"
    BOUNDED_ANNOTATION_READ = "bounded_annotation_read"
    INCREMENTAL_SCAN = "incremental_scan"
    SIGNED_WEBHOOK_WAKEUP = "signed_webhook_wakeup"
    RECONCILIATION = "reconciliation"
    DELETION_REVOCATION_ACCESS = "deletion_revocation_access"
    SAVED_TELEMETRY_QUERY = "saved_telemetry_query"
    CANONICAL_LIFECYCLE = "canonical_lifecycle"
    NORMALIZED_WRITER = "normalized_writer"


class GrafanaCapabilityRouteV1(Contract):
    surface: GrafanaAcquisitionSurfaceV1
    capability: AcquisitionCapabilityV1
    active_owner: AcquisitionOwnerV1

    @model_validator(mode="after")
    def shared_pipeline_owns_only_normalized_writer(self) -> GrafanaCapabilityRouteV1:
        if (self.active_owner is AcquisitionOwnerV1.SHARED_PIPELINE) != (
            self.surface is GrafanaAcquisitionSurfaceV1.NORMALIZED_WRITER
        ):
            raise ValueError("Grafana shared pipeline must own only the normalized writer")
        return self


GRAFANA_CAPABILITY_ROUTES_V1 = (
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.CONNECTION_VERIFICATION,
        capability=AcquisitionCapabilityV1.CONNECTION,
        active_owner=AcquisitionOwnerV1.MCP,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.COMPLETE_DISCOVERY,
        capability=AcquisitionCapabilityV1.RESOURCE_DISCOVERY,
        active_owner=AcquisitionOwnerV1.NATIVE,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.SELECTED_DASHBOARD_READ,
        capability=AcquisitionCapabilityV1.ITEM_HYDRATION,
        active_owner=AcquisitionOwnerV1.MCP,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.SELECTED_ALERT_RULE_READ,
        capability=AcquisitionCapabilityV1.ITEM_HYDRATION,
        active_owner=AcquisitionOwnerV1.MCP,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.BOUNDED_ANNOTATION_READ,
        capability=AcquisitionCapabilityV1.HISTORICAL_BACKFILL,
        active_owner=AcquisitionOwnerV1.MCP,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.INCREMENTAL_SCAN,
        capability=AcquisitionCapabilityV1.INCREMENTAL_SCAN,
        active_owner=AcquisitionOwnerV1.NATIVE,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.SIGNED_WEBHOOK_WAKEUP,
        capability=AcquisitionCapabilityV1.LIVE_WAKEUP,
        active_owner=AcquisitionOwnerV1.NATIVE,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.RECONCILIATION,
        capability=AcquisitionCapabilityV1.RECONCILIATION,
        active_owner=AcquisitionOwnerV1.NATIVE,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.DELETION_REVOCATION_ACCESS,
        capability=AcquisitionCapabilityV1.DELETION_REVOCATION,
        active_owner=AcquisitionOwnerV1.NATIVE,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.SAVED_TELEMETRY_QUERY,
        capability=AcquisitionCapabilityV1.FRESH_RETRIEVAL,
        active_owner=AcquisitionOwnerV1.NATIVE,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.CANONICAL_LIFECYCLE,
        capability=AcquisitionCapabilityV1.RECONCILIATION,
        active_owner=AcquisitionOwnerV1.NATIVE,
    ),
    GrafanaCapabilityRouteV1(
        surface=GrafanaAcquisitionSurfaceV1.NORMALIZED_WRITER,
        capability=AcquisitionCapabilityV1.CANONICAL_WRITER,
        active_owner=AcquisitionOwnerV1.SHARED_PIPELINE,
    ),
)

if (
    len({route.surface for route in GRAFANA_CAPABILITY_ROUTES_V1})
    != len(GRAFANA_CAPABILITY_ROUTES_V1)
    or {route.surface for route in GRAFANA_CAPABILITY_ROUTES_V1}
    != set(GrafanaAcquisitionSurfaceV1)
):  # pragma: no cover - import-time contract guard
    raise RuntimeError("Grafana capability matrix must contain every surface exactly once")


def _route(surface: GrafanaAcquisitionSurfaceV1) -> GrafanaCapabilityRouteV1:
    return next(route for route in GRAFANA_CAPABILITY_ROUTES_V1 if route.surface is surface)


def _comparable_authority(configuration: GrafanaInstallationConfigV1) -> dict[str, object]:
    basis = cast(dict[str, object], configuration.model_dump(mode="json"))
    basis["selected_folder_uids"] = []
    audiences = cast(list[dict[str, object]], basis["resource_audiences"])
    basis["resource_audiences"] = [
        audience for audience in audiences if audience.get("resource_kind") != "folder"
    ]
    return basis


class GrafanaOwnedAcquisitionV1:
    """Guard one production acquisition call behind the explicit Grafana owner matrix."""

    def __init__(
        self,
        *,
        native_authority: GrafanaInstallationConfigV1,
        mcp_authority: GrafanaMcpInstallationAuthorityV1,
        ownership: SourceCapabilityOwnershipV1,
    ) -> None:
        if not native_authority.enabled or not mcp_authority.source.enabled:
            raise ValueError("Grafana owned acquisition requires enabled authorities")
        if ownership.source != "grafana":
            raise ValueError("Grafana owned acquisition requires Grafana ownership")
        if (
            native_authority.expected_organization_id
            != mcp_authority.source.expected_organization_id
            or native_authority.expected_organization_name
            != mcp_authority.source.expected_organization_name
        ):
            raise ValueError("native and MCP Grafana organization authority differs")
        if (
            native_authority.selected_dashboard_uids
            != mcp_authority.source.selected_dashboard_uids
            or native_authority.selected_alert_rule_uids
            != mcp_authority.source.selected_alert_rule_uids
            or native_authority.annotation_scopes != mcp_authority.source.annotation_scopes
        ):
            raise ValueError("native and MCP Grafana selected authority differs")
        if _comparable_authority(native_authority) != mcp_authority.source.model_dump(mode="json"):
            raise ValueError("native and MCP Grafana source authority differs")
        for route in GRAFANA_CAPABILITY_ROUTES_V1:
            if ownership.resolve(route.capability).active_owner is not route.active_owner:
                raise ValueError("Grafana ownership manifest differs from the surface matrix")
        self._native_authority = native_authority
        self._mcp_authority = mcp_authority
        self._ownership = ownership

    def execute(
        self,
        surface: GrafanaAcquisitionSurfaceV1,
        *,
        native: Callable[[], T],
        mcp: Callable[[], T],
        shared_pipeline: Callable[[], T],
        resource_uid: str | None = None,
        annotation_scope: GrafanaAnnotationScopeV1 | None = None,
        annotation_from_milliseconds: int | None = None,
        annotation_to_milliseconds: int | None = None,
    ) -> T:
        """Invoke exactly one owner; owner failure is surfaced without an automatic fallback."""

        route = _route(surface)
        self._validate_request(
            surface,
            resource_uid=resource_uid,
            annotation_scope=annotation_scope,
            annotation_from_milliseconds=annotation_from_milliseconds,
            annotation_to_milliseconds=annotation_to_milliseconds,
        )
        if route.active_owner is AcquisitionOwnerV1.MCP:
            return mcp()
        if route.active_owner is AcquisitionOwnerV1.NATIVE:
            return native()
        if route.active_owner is AcquisitionOwnerV1.SHARED_PIPELINE:
            return shared_pipeline()
        raise ValueError("Grafana acquisition surface is unsupported")

    def _validate_request(
        self,
        surface: GrafanaAcquisitionSurfaceV1,
        *,
        resource_uid: str | None,
        annotation_scope: GrafanaAnnotationScopeV1 | None,
        annotation_from_milliseconds: int | None,
        annotation_to_milliseconds: int | None,
    ) -> None:
        source = self._mcp_authority.source
        if surface is GrafanaAcquisitionSurfaceV1.SELECTED_DASHBOARD_READ:
            if resource_uid not in source.selected_dashboard_uids:
                raise ValueError("Grafana MCP dashboard is outside selected dashboard authority")
        elif surface is GrafanaAcquisitionSurfaceV1.SELECTED_ALERT_RULE_READ:
            if resource_uid not in source.selected_alert_rule_uids:
                raise ValueError("Grafana MCP alert rule is outside selected alert-rule authority")
        elif surface is GrafanaAcquisitionSurfaceV1.BOUNDED_ANNOTATION_READ:
            if annotation_scope not in source.annotation_scopes:
                raise ValueError(
                    "Grafana MCP annotation scope is outside selected annotation scope"
                )
            start = annotation_from_milliseconds
            end = annotation_to_milliseconds
            if start is None or end is None or start < 0 or end <= start:
                raise ValueError("Grafana MCP annotation window must be increasing")
            if end - start > source.limits.max_annotation_slice_milliseconds:
                raise ValueError("Grafana MCP annotation window exceeds the bounded slice")


__all__ = [
    "GRAFANA_CAPABILITY_ROUTES_V1",
    "GrafanaAcquisitionSurfaceV1",
    "GrafanaCapabilityRouteV1",
    "GrafanaOwnedAcquisitionV1",
]
