from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, JsonValue, field_validator, model_validator

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
)
from fyralis.foundation import Contract

from .types import GoogleDriveId, GoogleDriveInstallationAuthorityV1, NonBlank

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

GOOGLE_PEOPLE_MCP_TOOLS = ("get_user_profile",)
GOOGLE_DRIVE_MCP_DRIVE_TOOLS = (
    "get_file_metadata",
    "get_file_permissions",
    "read_file_content",
)
GOOGLE_DOCS_MCP_TOOLS = ("read_doc",)
GOOGLE_SHEETS_MCP_TOOLS = ("get_spreadsheet", "get_values")

_OFFICIAL_ENDPOINTS = {
    "people": "https://people.googleapis.com/mcp/v1",
    "drive": "https://drivemcp.googleapis.com/mcp/v1",
    "docs": "https://docsmcp.googleapis.com/mcp/v1",
    "sheets": "https://sheetsmcp.googleapis.com/mcp/v1",
}


class GoogleDriveMcpLimitsV1(Contract):
    max_requests: Annotated[int, Field(ge=1, le=10_000)] = 100


class GoogleDriveMcpSelectedResourceV1(Contract):
    root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    expected_parent_id: GoogleDriveId | None = None
    content_kind: Literal["drive_file", "google_doc", "google_sheet"]
    expected_mime_type: NonBlank
    sheet_ranges: Annotated[tuple[NonBlank, ...], Field(max_length=100)] = ()

    @model_validator(mode="after")
    def ranges_match_content_kind(self) -> GoogleDriveMcpSelectedResourceV1:
        if self.content_kind == "google_sheet" and not self.sheet_ranges:
            raise ValueError("Google Drive MCP Sheet selection requires explicit ranges")
        if self.content_kind != "google_sheet" and self.sheet_ranges:
            raise ValueError("Google Drive MCP ranges are restricted to selected Sheets")
        if len(self.sheet_ranges) != len(set(self.sheet_ranges)):
            raise ValueError("Google Drive MCP Sheet ranges must be unique")
        if (
            self.content_kind == "google_doc"
            and self.expected_mime_type != "application/vnd.google-apps.document"
        ):
            raise ValueError("Google Drive MCP Doc MIME must be exact")
        if (
            self.content_kind == "google_sheet"
            and self.expected_mime_type != "application/vnd.google-apps.spreadsheet"
        ):
            raise ValueError("Google Drive MCP Sheet MIME must be exact")
        if self.content_kind == "drive_file" and self.expected_mime_type.startswith(
            "application/vnd.google-apps."
        ):
            raise ValueError("Google Drive MCP ordinary file MIME cannot be Google-native")
        return self


class GoogleDriveMcpInstallationAuthorityV1(Contract):
    schema_version: Literal["google-drive-mcp-installation-authority-v1"] = (
        "google-drive-mcp-installation-authority-v1"
    )
    source: GoogleDriveInstallationAuthorityV1
    expected_principal_email: NonBlank
    people_mcp: McpInstallationAuthorityV1
    drive_mcp: McpInstallationAuthorityV1
    docs_mcp: McpInstallationAuthorityV1
    sheets_mcp: McpInstallationAuthorityV1
    selected_resources: Annotated[
        tuple[GoogleDriveMcpSelectedResourceV1, ...], Field(min_length=1, max_length=10_000)
    ]
    limits: GoogleDriveMcpLimitsV1 = Field(default_factory=GoogleDriveMcpLimitsV1)

    @field_validator("selected_resources")
    @classmethod
    def resources_are_unique_and_sorted(
        cls, values: tuple[GoogleDriveMcpSelectedResourceV1, ...]
    ) -> tuple[GoogleDriveMcpSelectedResourceV1, ...]:
        identifiers = [item.file_id for item in values]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Google Drive MCP selected resources must be unique")
        return tuple(sorted(values, key=lambda item: item.file_id))

    @model_validator(mode="after")
    def authorities_are_consistent(self) -> GoogleDriveMcpInstallationAuthorityV1:
        expected = (
            self.source.tenant_id,
            self.source.source_instance_id,
            self.source.connector_installation_id,
            self.source.installation_generation,
            self.source.enabled,
        )
        authorities = {
            "people": (self.people_mcp, GOOGLE_PEOPLE_MCP_TOOLS),
            "drive": (self.drive_mcp, GOOGLE_DRIVE_MCP_DRIVE_TOOLS),
            "docs": (self.docs_mcp, GOOGLE_DOCS_MCP_TOOLS),
            "sheets": (self.sheets_mcp, GOOGLE_SHEETS_MCP_TOOLS),
        }
        for service, (authority, tools) in authorities.items():
            actual = (
                authority.tenant_id,
                authority.source_instance_id,
                authority.connector_installation_id,
                authority.installation_generation,
                authority.enabled,
            )
            if actual != expected or authority.source_type != "google_drive":
                raise ValueError(
                    f"Google Drive MCP {service} authority does not match source authority"
                )
            if authority.server_url != _OFFICIAL_ENDPOINTS[service]:
                raise ValueError(
                    f"Google Drive MCP {service} authority requires the official endpoint"
                )
            if authority.protocol_mode != "modern":
                raise ValueError(
                    f"Google Drive MCP {service} authority requires modern protocol discovery"
                )
            if authority.allowed_tool_names != tools:
                label = "Drive" if service == "drive" else service.title()
                raise ValueError(f"Google Drive MCP requires the exact read-only {label} tool set")
            if authority.expected_tool_profile_digest is None:
                raise ValueError(
                    f"Google Drive MCP {service} authority requires a pinned tool profile"
                )
        roots = {item.root_file_id for item in self.source.selected_roots}
        if any(item.root_file_id not in roots for item in self.selected_resources):
            raise ValueError("Google Drive MCP selected resource is outside a selected root")
        return self


class GoogleDriveMcpPrincipalV1(Contract):
    name: NonBlank
    email_address: NonBlank


class GoogleDriveMcpFileSnapshotV1(Contract):
    file_id: GoogleDriveId
    root_file_id: GoogleDriveId
    content_kind: Literal["drive_file", "google_doc", "google_sheet"]
    metadata: dict[str, JsonValue]
    permissions: tuple[dict[str, JsonValue], ...]
    content: dict[str, JsonValue]
    sheet_values: tuple[dict[str, JsonValue], ...] = ()


class GoogleDriveMcpCycleManifestV1(Contract):
    schema_version: Literal["google-drive-mcp-cycle-manifest-v1"] = (
        "google-drive-mcp-cycle-manifest-v1"
    )
    installation_generation: Annotated[int, Field(ge=1)]
    principal_email: NonBlank
    service_catalog_digests: tuple[tuple[NonBlank, Sha256Hex], ...]
    service_profile_digests: tuple[tuple[NonBlank, Sha256Hex], ...]
    exchange_digests: tuple[Sha256Hex, ...]
    selected_file_ids: tuple[GoogleDriveId, ...]
    inventory_complete: Literal[False] = False
    complete: bool


class GoogleDriveMcpRunResultV1(Contract):
    catalogs: tuple[tuple[NonBlank, McpToolCatalogV1], ...]
    principal: GoogleDriveMcpPrincipalV1
    snapshots: tuple[GoogleDriveMcpFileSnapshotV1, ...]
    manifest: GoogleDriveMcpCycleManifestV1
    exchanges: tuple[McpCapturedExchangeV1, ...]
    call_receipts: tuple[tuple[NonBlank, McpIngestionReceiptV1], ...]


def google_drive_mcp_exchange_digest_v1(exchange: McpCapturedExchangeV1) -> str:
    return hashlib.sha256(exchange.serialize()).hexdigest()


__all__ = [
    "GOOGLE_DOCS_MCP_TOOLS",
    "GOOGLE_DRIVE_MCP_DRIVE_TOOLS",
    "GOOGLE_PEOPLE_MCP_TOOLS",
    "GOOGLE_SHEETS_MCP_TOOLS",
    "GoogleDriveMcpCycleManifestV1",
    "GoogleDriveMcpFileSnapshotV1",
    "GoogleDriveMcpInstallationAuthorityV1",
    "GoogleDriveMcpLimitsV1",
    "GoogleDriveMcpPrincipalV1",
    "GoogleDriveMcpRunResultV1",
    "GoogleDriveMcpSelectedResourceV1",
    "google_drive_mcp_exchange_digest_v1",
]
