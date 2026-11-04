from __future__ import annotations

from datetime import datetime
from typing import cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpInstallationAuthorityV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_types import (
    GOOGLE_DOCS_MCP_TOOLS,
    GOOGLE_DRIVE_MCP_DRIVE_TOOLS,
    GOOGLE_PEOPLE_MCP_TOOLS,
    GOOGLE_SHEETS_MCP_TOOLS,
    GoogleDriveMcpCycleManifestV1,
    GoogleDriveMcpFileSnapshotV1,
    GoogleDriveMcpInstallationAuthorityV1,
    GoogleDriveMcpPrincipalV1,
    GoogleDriveMcpRunResultV1,
    GoogleDriveMcpSelectedResourceV1,
    google_drive_mcp_exchange_digest_v1,
)


class GoogleDriveMcpShapeError(McpIngestionError):
    """A custodied Google Workspace MCP result did not match its pinned read profile."""


class GoogleDriveMcpIngestionV1:
    def __init__(
        self,
        authority: GoogleDriveMcpInstallationAuthorityV1,
        *,
        people_client: McpProtocolClient,
        drive_client: McpProtocolClient,
        docs_client: McpProtocolClient,
        sheets_client: McpProtocolClient,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.source.enabled:
            raise ValueError("Google Drive MCP ingestion requires enabled authority")
        self._authority = authority
        self._clients = {
            "people": people_client,
            "drive": drive_client,
            "docs": docs_client,
            "sheets": sheets_client,
        }
        self._objects = objects
        self._broker = broker
        self._exchanges: list[McpCapturedExchangeV1] = []
        self._receipts: list[tuple[str, McpIngestionReceiptV1]] = []
        self._calls = 0
        self._used = False

    async def snapshot(
        self,
        *,
        observed_at: datetime,
    ) -> GoogleDriveMcpRunResultV1:
        if self._used:
            raise McpIngestionError("Google Drive MCP ingestion instances are single-use")
        self._used = True
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Google Drive MCP observation time must be timezone-aware")

        catalogs = await self._discover_catalogs()
        principal = _principal(
            await self._call(
                "people",
                "get_user_profile",
                {},
                resource_kind="google_drive_mcp_principal",
                resource_id="current",
                observed_at=observed_at,
            )
        )
        if principal.email_address != self._authority.expected_principal_email:
            raise McpIngestionError("Google Drive MCP authorized an unexpected principal")

        selected_snapshots: list[GoogleDriveMcpFileSnapshotV1] = []
        for resource in self._authority.selected_resources:
            selected_snapshots.append(
                await self._snapshot_resource(resource, observed_at=observed_at)
            )
        snapshots = tuple(selected_snapshots)
        manifest = GoogleDriveMcpCycleManifestV1(
            installation_generation=self._authority.source.installation_generation,
            principal_email=principal.email_address,
            service_catalog_digests=tuple(
                (service, catalog.digest) for service, catalog in catalogs.items()
            ),
            service_profile_digests=tuple(
                (
                    service,
                    catalog.profile_digest(self._service_authority(service).allowed_tool_names),
                )
                for service, catalog in catalogs.items()
            ),
            exchange_digests=tuple(
                google_drive_mcp_exchange_digest_v1(exchange) for exchange in self._exchanges
            ),
            selected_file_ids=tuple(item.file_id for item in snapshots),
            complete=True,
        )
        return GoogleDriveMcpRunResultV1(
            catalogs=tuple(catalogs.items()),
            principal=principal,
            snapshots=snapshots,
            manifest=manifest,
            exchanges=tuple(self._exchanges),
            call_receipts=tuple(self._receipts),
        )

    async def _discover_catalogs(self) -> dict[str, McpToolCatalogV1]:
        selected_tools = {
            "people": GOOGLE_PEOPLE_MCP_TOOLS,
            "drive": GOOGLE_DRIVE_MCP_DRIVE_TOOLS,
            "docs": GOOGLE_DOCS_MCP_TOOLS,
            "sheets": GOOGLE_SHEETS_MCP_TOOLS,
        }
        catalogs: dict[str, McpToolCatalogV1] = {}
        for service in ("people", "drive", "docs", "sheets"):
            catalog = await self._clients[service].discover()
            try:
                profile = catalog.profile_digest(selected_tools[service])
            except ValueError as error:
                raise McpIngestionError(
                    f"Google Drive MCP {service} catalog omitted a required tool"
                ) from error
            if profile != self._service_authority(service).expected_tool_profile_digest:
                label = "Drive" if service == "drive" else service.title()
                raise McpIngestionError(f"Google Drive MCP {label} selected tool profile changed")
            catalogs[service] = catalog
        return catalogs

    async def _snapshot_resource(
        self,
        selected: GoogleDriveMcpSelectedResourceV1,
        *,
        observed_at: datetime,
    ) -> GoogleDriveMcpFileSnapshotV1:
        metadata = _metadata(
            await self._call(
                "drive",
                "get_file_metadata",
                {"fileId": selected.file_id, "excludeContentSnippets": True},
                resource_kind="google_drive_mcp_file_metadata",
                resource_id=selected.file_id,
                observed_at=observed_at,
            ),
            selected,
        )
        permissions = _permissions(
            await self._call(
                "drive",
                "get_file_permissions",
                {"fileId": selected.file_id},
                resource_kind="google_drive_mcp_file_permissions",
                resource_id=selected.file_id,
                observed_at=observed_at,
            )
        )

        values: tuple[dict[str, JsonValue], ...] = ()
        if selected.content_kind == "google_doc":
            content = _identity_content(
                await self._call(
                    "docs",
                    "read_doc",
                    {"documentId": selected.file_id, "commentsIncluded": False},
                    resource_kind="google_drive_mcp_doc_content",
                    resource_id=selected.file_id,
                    observed_at=observed_at,
                ),
                label="document",
                file_id=selected.file_id,
                identity_field="documentId",
            )
        elif selected.content_kind == "google_sheet":
            content = _identity_content(
                await self._call(
                    "sheets",
                    "get_spreadsheet",
                    {
                        "spreadsheetId": selected.file_id,
                        "includeGridData": False,
                        "fields": [
                            "spreadsheetId",
                            "properties",
                            "sheets.properties",
                        ],
                        "commentsIncluded": False,
                    },
                    resource_kind="google_drive_mcp_sheet_metadata",
                    resource_id=selected.file_id,
                    observed_at=observed_at,
                ),
                label="spreadsheet",
                file_id=selected.file_id,
                identity_field="spreadsheetId",
            )
            selected_values: list[dict[str, JsonValue]] = []
            for sheet_range in selected.sheet_ranges:
                selected_values.append(
                    _sheet_values(
                        await self._call(
                            "sheets",
                            "get_values",
                            {"spreadsheetId": selected.file_id, "range": sheet_range},
                            resource_kind="google_drive_mcp_sheet_values",
                            resource_id=f"{selected.file_id}/{sheet_range}",
                            observed_at=observed_at,
                        ),
                        requested_range=sheet_range,
                    )
                )
            values = tuple(selected_values)
        else:
            content = _object(
                await self._call(
                    "drive",
                    "read_file_content",
                    {"fileId": selected.file_id, "includeComments": False},
                    resource_kind="google_drive_mcp_file_content",
                    resource_id=selected.file_id,
                    observed_at=observed_at,
                ),
                label="file content",
            )
            if type(content.get("fileContent")) is not str:
                raise GoogleDriveMcpShapeError("Google Drive MCP file content has invalid fields")
        return GoogleDriveMcpFileSnapshotV1(
            file_id=selected.file_id,
            root_file_id=selected.root_file_id,
            content_kind=selected.content_kind,
            metadata=metadata,
            permissions=permissions,
            content=content,
            sheet_values=values,
        )

    async def _call(
        self,
        service: str,
        tool_name: str,
        arguments: dict[str, JsonValue],
        *,
        resource_kind: str,
        resource_id: str,
        observed_at: datetime,
    ) -> McpCapturedExchangeV1:
        self._calls += 1
        if self._calls > self._authority.limits.max_requests:
            raise McpIngestionError("Google Drive MCP request bound exceeded")
        authority = self._service_authority(service)
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                authority,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.google_drive",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(authority, plan, self._clients[service])
        receipt = capture_mcp_exchange_v1(
            authority,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        self._exchanges.append(exchange)
        self._receipts.append((f"{service}.{tool_name}", receipt))
        return exchange

    def _service_authority(self, service: str) -> McpInstallationAuthorityV1:
        return {
            "people": self._authority.people_mcp,
            "drive": self._authority.drive_mcp,
            "docs": self._authority.docs_mcp,
            "sheets": self._authority.sheets_mcp,
        }[service]


def _structured(exchange: McpCapturedExchangeV1, *, label: str) -> JsonValue:
    value = exchange.derived_structured_content
    exact = exchange.result.get("structuredContent")
    if exact is None or value is None:
        raise GoogleDriveMcpShapeError(f"Google Drive MCP {label} has no exact structured result")
    if exact != value:
        raise GoogleDriveMcpShapeError(
            f"Google Drive MCP {label} derived content disagrees with exact result"
        )
    return value


def _object(exchange: McpCapturedExchangeV1, *, label: str) -> dict[str, JsonValue]:
    value = _structured(exchange, label=label)
    if type(value) is not dict:
        raise GoogleDriveMcpShapeError(f"Google Drive MCP {label} is not an object")
    return value


def _principal(exchange: McpCapturedExchangeV1) -> GoogleDriveMcpPrincipalV1:
    value = _object(exchange, label="principal")
    if set(value) != {"name", "emailAddress"}:
        raise GoogleDriveMcpShapeError("Google Drive MCP principal has invalid fields")
    try:
        return GoogleDriveMcpPrincipalV1(
            name=cast(str, value["name"]),
            email_address=cast(str, value["emailAddress"]),
        )
    except ValueError as error:
        raise GoogleDriveMcpShapeError("Google Drive MCP principal has invalid values") from error


def _metadata(
    exchange: McpCapturedExchangeV1,
    selected: GoogleDriveMcpSelectedResourceV1,
) -> dict[str, JsonValue]:
    value = _object(exchange, label="metadata")
    if value.get("id") != selected.file_id or value.get("parentId") != selected.expected_parent_id:
        raise GoogleDriveMcpShapeError(
            "Google Drive MCP metadata escaped selected resource authority"
        )
    if value.get("mimeType") != selected.expected_mime_type:
        raise GoogleDriveMcpShapeError("Google Drive MCP metadata content kind changed")
    return value


def _permissions(exchange: McpCapturedExchangeV1) -> tuple[dict[str, JsonValue], ...]:
    value = _object(exchange, label="permissions")
    if set(value) != {"permissions"} or type(value["permissions"]) is not list:
        raise GoogleDriveMcpShapeError("Google Drive MCP permissions have invalid fields")
    permissions: list[dict[str, JsonValue]] = []
    allowed = {"role", "displayName", "type", "emailAddress", "view"}
    for raw in value["permissions"]:
        if type(raw) is not dict or not set(raw) <= allowed:
            raise GoogleDriveMcpShapeError("Google Drive MCP permission is malformed")
        permissions.append(raw)
    return tuple(permissions)


def _identity_content(
    exchange: McpCapturedExchangeV1,
    *,
    label: str,
    file_id: str,
    identity_field: str,
) -> dict[str, JsonValue]:
    value = _object(exchange, label=label)
    if set(value) != {"content"} or type(value["content"]) is not dict:
        raise GoogleDriveMcpShapeError(f"Google Drive MCP {label} has invalid fields")
    content = value["content"]
    if content.get(identity_field) != file_id:
        raise GoogleDriveMcpShapeError(f"Google Drive MCP {label} identity changed")
    return value


def _sheet_values(exchange: McpCapturedExchangeV1, *, requested_range: str) -> dict[str, JsonValue]:
    value = _object(exchange, label="sheet values")
    if set(value) != {"range", "values"} or value["range"] != requested_range:
        raise GoogleDriveMcpShapeError("Google Drive MCP sheet values escaped selected range")
    if type(value["values"]) is not list:
        raise GoogleDriveMcpShapeError("Google Drive MCP sheet values are malformed")
    return value


__all__ = ["GoogleDriveMcpIngestionV1", "GoogleDriveMcpShapeError"]
