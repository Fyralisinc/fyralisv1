from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
)
from fyralis.foundation import Contract

from .types import (
    GrafanaAnnotationRevisionV1,
    GrafanaInstallationConfigV1,
    GrafanaOperationalResourceRevisionV1,
    GrafanaRawPageV1,
)

NonBlank = Annotated[str, Field(min_length=1, max_length=4096, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

GRAFANA_MCP_TOOLS = (
    "alerting_rules_read",
    "get_annotations",
    "get_dashboard_by_uid",
    "user_info",
)


class GrafanaMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["grafana-mcp-installation-authority-v1"] = (
        "grafana-mcp-installation-authority-v1"
    )
    source: GrafanaInstallationConfigV1
    mcp: McpInstallationAuthorityV1
    expected_principal_login: NonBlank

    @model_validator(mode="after")
    def authorities_are_consistent(self) -> GrafanaMcpInstallationAuthorityV1:
        source = self.source
        mcp = self.mcp
        if (
            source.tenant_id != mcp.tenant_id
            or source.source_instance_id != mcp.source_instance_id
            or source.connector_installation_id != mcp.connector_installation_id
            or source.installation_generation != mcp.installation_generation
            or source.enabled != mcp.enabled
        ):
            raise ValueError("Grafana authority does not match generic MCP authority")
        if mcp.source_type != "grafana":
            raise ValueError("Grafana MCP authority requires the Grafana source type")
        if mcp.allowed_tool_names != GRAFANA_MCP_TOOLS:
            raise ValueError("Grafana MCP authority requires the exact metadata-only tool set")
        if mcp.expected_tool_profile_digest is None:
            raise ValueError("Grafana MCP authority requires a pinned read-tool profile")
        if source.selected_folder_uids:
            raise ValueError("Grafana MCP does not qualify folder inventory completeness")
        return self


class GrafanaMcpPrincipalV1(Contract):
    login: NonBlank
    email: str
    name: str
    current_organization_id: Annotated[int, Field(ge=1)]
    current_organization_name: NonBlank


class GrafanaMcpCycleManifestV1(Contract):
    schema_version: Literal["grafana-mcp-cycle-manifest-v1"] = "grafana-mcp-cycle-manifest-v1"
    installation_generation: Annotated[int, Field(ge=1)]
    principal_login: NonBlank
    organization_id: Annotated[int, Field(ge=1)]
    tool_catalog_digest: Sha256Hex
    tool_profile_digest: Sha256Hex
    exchange_digests: tuple[Sha256Hex, ...]
    dashboard_uids: tuple[NonBlank, ...]
    alert_rule_uids: tuple[NonBlank, ...]
    annotation_ids: tuple[NonBlank, ...]
    complete: bool


class GrafanaMcpRunResultV1(Contract):
    catalog: McpToolCatalogV1
    principal: GrafanaMcpPrincipalV1
    manifest: GrafanaMcpCycleManifestV1
    derived_pages: tuple[GrafanaRawPageV1, ...]
    configuration_resources: tuple[GrafanaOperationalResourceRevisionV1, ...]
    annotations: tuple[GrafanaAnnotationRevisionV1, ...]
    exchanges: tuple[McpCapturedExchangeV1, ...]
    call_receipts: tuple[tuple[NonBlank, McpIngestionReceiptV1], ...]


def grafana_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "GRAFANA_MCP_TOOLS",
    "GrafanaMcpCycleManifestV1",
    "GrafanaMcpInstallationAuthorityV1",
    "GrafanaMcpPrincipalV1",
    "GrafanaMcpRunResultV1",
    "grafana_mcp_exchange_digest_v1",
]
