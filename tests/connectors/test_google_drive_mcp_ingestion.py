from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import JsonValue

from fyralis.connectors.google_drive import (
    GOOGLE_DOCS_MCP_TOOLS,
    GOOGLE_DRIVE_MCP_DRIVE_TOOLS,
    GOOGLE_PEOPLE_MCP_TOOLS,
    GOOGLE_SHEETS_MCP_TOOLS,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveMcpIngestionV1,
    GoogleDriveMcpInstallationAuthorityV1,
    GoogleDriveMcpLimitsV1,
    GoogleDriveMcpRunResultV1,
    GoogleDriveMcpSelectedResourceV1,
    GoogleDriveMcpShapeError,
    GoogleDriveTrustedRootV1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCustodyConflict,
)
from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId

NOW = datetime(2026, 11, 4, 8, tzinfo=UTC)
FIXTURES = Path(__file__).parent / "fixtures" / "google_drive" / "mcp_v1"


def _fixture(name: str) -> JsonValue:
    return json.loads((FIXTURES / name).read_bytes())


def _tool(
    name: str, properties: dict[str, JsonValue], required: tuple[str, ...] = ()
) -> McpToolDefinitionV1:
    return McpToolDefinitionV1(
        name=name,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
        annotations={"readOnlyHint": True, "destructiveHint": False},
    )


def _catalogs(*, changed_drive_schema: bool = False) -> dict[str, McpToolCatalogV1]:
    string = {"type": "string"}
    boolean = {"type": "boolean"}
    drive = McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="google-drive-mcp",
        server_version="fixture-1",
        tools=(
            _tool(
                "get_file_metadata",
                {
                    "fileId": string,
                    "excludeContentSnippets": boolean,
                    "snippetVerbosity": string,
                },
                () if changed_drive_schema else ("fileId",),
            ),
            _tool("get_file_permissions", {"fileId": string}, ("fileId",)),
            _tool(
                "read_file_content",
                {"fileId": string, "includeComments": boolean},
                ("fileId",),
            ),
            _tool(
                "search_files",
                {
                    "query": string,
                    "pageToken": string,
                    "pageSize": {"type": "integer"},
                    "excludeContentSnippets": boolean,
                },
                ("query",),
            ),
        ),
    )
    docs = McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="google-docs-mcp",
        server_version="fixture-1",
        tools=(
            _tool("read_doc", {"documentId": string, "commentsIncluded": boolean}, ("documentId",)),
        ),
    )
    sheets = McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="google-sheets-mcp",
        server_version="fixture-1",
        tools=(
            _tool(
                "get_spreadsheet",
                {
                    "spreadsheetId": string,
                    "includeGridData": boolean,
                    "fields": {"type": "array"},
                    "ranges": {"type": "array"},
                    "commentsIncluded": boolean,
                },
                ("spreadsheetId",),
            ),
            _tool(
                "get_values", {"spreadsheetId": string, "range": string}, ("spreadsheetId", "range")
            ),
        ),
    )
    people = McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="google-people-mcp",
        server_version="fixture-1",
        tools=(_tool("get_user_profile", {}),),
    )
    return {"drive": drive, "docs": docs, "sheets": sheets, "people": people}


def _mcp(
    source: GoogleDriveInstallationAuthorityV1,
    *,
    service: str,
    url: str,
    tools: tuple[str, ...],
    catalog: McpToolCatalogV1,
    max_result_bytes: int = 8_388_608,
) -> McpInstallationAuthorityV1:
    return McpInstallationAuthorityV1(
        enabled=True,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
        installation_generation=source.installation_generation,
        source_type="google_drive",
        protocol_mode="modern",
        server_url=url,
        credential_reference=f"secret://google/{service}",
        allowed_tool_names=tools,
        expected_tool_profile_digest=catalog.profile_digest(tools),
        max_result_bytes=max_result_bytes,
    )


def _authority(
    *,
    catalogs: dict[str, McpToolCatalogV1] | None = None,
    generation: int = 3,
    enabled: bool = True,
    max_result_bytes: int = 8_388_608,
) -> GoogleDriveMcpInstallationAuthorityV1:
    catalogs = catalogs or _catalogs()
    source = GoogleDriveInstallationAuthorityV1(
        enabled=enabled,
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id=SourceInstanceId("google-drive:synthetic"),
        connector_installation_id="google-drive-installation-synthetic",
        installation_generation=generation,
        provider_principal_id="permission-synthetic",
        selected_roots=(
            GoogleDriveTrustedRootV1(
                root_file_id="folder-root",
                display_name="Synthetic selected root",
                access_ceiling=AccessLabel(
                    tenant_id=TenantId("tenant-synthetic"),
                    required_compartments=frozenset({"drive-folder-root"}),
                ),
            ),
        ),
    )
    return GoogleDriveMcpInstallationAuthorityV1(
        source=source,
        expected_principal_email="operator@example.invalid",
        people_mcp=_mcp(
            source,
            service="people",
            url="https://people.googleapis.com/mcp/v1",
            tools=GOOGLE_PEOPLE_MCP_TOOLS,
            catalog=catalogs["people"],
            max_result_bytes=max_result_bytes,
        ),
        drive_mcp=_mcp(
            source,
            service="drive",
            url="https://drivemcp.googleapis.com/mcp/v1",
            tools=GOOGLE_DRIVE_MCP_DRIVE_TOOLS,
            catalog=catalogs["drive"],
            max_result_bytes=max_result_bytes,
        ),
        docs_mcp=_mcp(
            source,
            service="docs",
            url="https://docsmcp.googleapis.com/mcp/v1",
            tools=GOOGLE_DOCS_MCP_TOOLS,
            catalog=catalogs["docs"],
            max_result_bytes=max_result_bytes,
        ),
        sheets_mcp=_mcp(
            source,
            service="sheets",
            url="https://sheetsmcp.googleapis.com/mcp/v1",
            tools=GOOGLE_SHEETS_MCP_TOOLS,
            catalog=catalogs["sheets"],
            max_result_bytes=max_result_bytes,
        ),
        selected_resources=(
            GoogleDriveMcpSelectedResourceV1(
                root_file_id="folder-root",
                file_id="doc-brief",
                expected_parent_id="folder-root",
                content_kind="google_doc",
                expected_mime_type="application/vnd.google-apps.document",
            ),
            GoogleDriveMcpSelectedResourceV1(
                root_file_id="folder-root",
                file_id="pdf-contract",
                expected_parent_id="folder-root",
                content_kind="drive_file",
                expected_mime_type="application/pdf",
            ),
            GoogleDriveMcpSelectedResourceV1(
                root_file_id="folder-root",
                file_id="sheet-plan",
                expected_parent_id="folder-root",
                content_kind="google_sheet",
                expected_mime_type="application/vnd.google-apps.spreadsheet",
                sheet_ranges=("Roadmap!A1:B3",),
            ),
        ),
        limits=GoogleDriveMcpLimitsV1(max_requests=32),
    )


class _Client:
    def __init__(self, service: str, catalog: McpToolCatalogV1) -> None:
        self.service = service
        self.catalog = catalog
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.principal_email = "operator@example.invalid"
        self.malformed_tool: str | None = None
        self.metadata_parent = "folder-root"
        self.metadata_mime_type: str | None = None
        self.huge = False
        self.failure: Exception | None = None

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        if self.failure is not None:
            raise self.failure
        if tool_name == "get_user_profile":
            structured: JsonValue = {
                "name": "Synthetic Operator",
                "emailAddress": self.principal_email,
            }
        elif tool_name == "get_file_metadata":
            structured = _fixture(f"metadata_{arguments['fileId']}.json")
            assert isinstance(structured, dict)
            structured["parentId"] = self.metadata_parent
            if self.metadata_mime_type is not None:
                structured["mimeType"] = self.metadata_mime_type
        elif tool_name == "get_file_permissions":
            structured = _fixture("permissions.json")
        elif tool_name == "read_file_content":
            structured = _fixture("file_content.json")
        elif tool_name == "read_doc":
            structured = _fixture("doc_content.json")
        elif tool_name == "get_spreadsheet":
            structured = _fixture("sheet_metadata.json")
        elif tool_name == "get_values":
            structured = _fixture("sheet_values.json")
        else:  # pragma: no cover
            raise AssertionError(tool_name)
        if tool_name == self.malformed_tool:
            structured = {"unexpected": True}
        if self.huge:
            structured = {"payload": "x" * 4096}
        return McpExecutionV1(
            catalog=self.catalog,
            result={
                "content": [{"type": "text", "text": "sanitized Google fixture"}],
                "structuredContent": structured,
                "isError": False,
            },
            derived_structured_content=structured,  # type: ignore[arg-type]
        )


def _clients(catalogs: dict[str, McpToolCatalogV1]) -> dict[str, _Client]:
    return {name: _Client(name, catalog) for name, catalog in catalogs.items()}


def _run(
    authority: GoogleDriveMcpInstallationAuthorityV1,
    clients: dict[str, _Client],
    *,
    objects: InMemoryRawObjectStore | None = None,
    broker: InMemoryRawBroker | None = None,
) -> tuple[GoogleDriveMcpRunResultV1, InMemoryRawObjectStore, InMemoryRawBroker]:
    objects = objects or InMemoryRawObjectStore()
    broker = broker or InMemoryRawBroker()
    result = asyncio.run(
        GoogleDriveMcpIngestionV1(
            authority,
            people_client=clients["people"],
            drive_client=clients["drive"],
            docs_client=clients["docs"],
            sheets_client=clients["sheets"],
            objects=objects,
            broker=broker,
        ).snapshot(observed_at=NOW)
    )
    return result, objects, broker


def test_google_drive_mcp_custodies_bounded_selected_snapshots_without_inventory_claims() -> None:
    catalogs = _catalogs()
    result, objects, broker = _run(_authority(catalogs=catalogs), _clients(catalogs))

    assert result.manifest.complete is True
    assert result.manifest.inventory_complete is False
    assert result.manifest.selected_file_ids == ("doc-brief", "pdf-contract", "sheet-plan")
    assert [item.content_kind for item in result.snapshots] == [
        "google_doc",
        "drive_file",
        "google_sheet",
    ]
    assert result.snapshots[0].content["content"]["documentId"] == "doc-brief"
    assert result.snapshots[1].content["fileContent"].startswith("Synthetic contract")
    assert result.snapshots[2].sheet_values[0]["range"] == "Roadmap!A1:B3"
    assert objects.write_count == broker.publish_count == 11


def test_google_drive_mcp_verifies_principal_before_drive_reads() -> None:
    catalogs = _catalogs()
    clients = _clients(catalogs)
    clients["people"].principal_email = "other@example.invalid"

    with pytest.raises(McpIngestionError, match="unexpected principal"):
        _run(_authority(catalogs=catalogs), clients)

    assert clients["drive"].calls == []


def test_google_drive_mcp_rejects_authority_generation_and_scope_drift() -> None:
    catalogs = _catalogs()
    authority = _authority(catalogs=catalogs)
    with pytest.raises(ValueError, match="does not match source authority"):
        GoogleDriveMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(mode="python"),
                "drive_mcp": authority.drive_mcp.model_copy(update={"installation_generation": 4}),
            }
        )
    with pytest.raises(ValueError, match="modern protocol discovery"):
        GoogleDriveMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(mode="python"),
                "drive_mcp": authority.drive_mcp.model_copy(update={"protocol_mode": "legacy"}),
            }
        )
    with pytest.raises(ValueError, match="does not match source authority"):
        GoogleDriveMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(mode="python"),
                "drive_mcp": authority.drive_mcp.model_copy(
                    update={"tenant_id": "tenant-other", "source_type": "google_drive_other"}
                ),
            }
        )


@pytest.mark.parametrize("extra_tool", ["search_files", "create_file"])
def test_google_drive_mcp_rejects_search_and_write_tool_expansion(extra_tool: str) -> None:
    catalogs = _catalogs()
    authority = _authority(catalogs=catalogs)
    with pytest.raises(ValueError, match="exact read-only Drive tool set"):
        GoogleDriveMcpInstallationAuthorityV1(
            **{
                **authority.model_dump(mode="python"),
                "drive_mcp": authority.drive_mcp.model_copy(
                    update={"allowed_tool_names": (*GOOGLE_DRIVE_MCP_DRIVE_TOOLS, extra_tool)}
                ),
            }
        )


def test_google_drive_mcp_selected_resource_requires_exact_non_folder_mime() -> None:
    with pytest.raises(ValueError, match="Doc MIME"):
        GoogleDriveMcpSelectedResourceV1(
            root_file_id="folder-root",
            file_id="doc-brief",
            expected_parent_id="folder-root",
            content_kind="google_doc",
            expected_mime_type="application/pdf",
        )
    with pytest.raises(ValueError, match="ordinary file MIME"):
        GoogleDriveMcpSelectedResourceV1(
            root_file_id="folder-root",
            file_id="folder-child",
            expected_parent_id="folder-root",
            content_kind="drive_file",
            expected_mime_type="application/vnd.google-apps.folder",
        )


@pytest.mark.parametrize(
    ("returned_mime", "custodied_calls"),
    [
        ("application/vnd.google-apps.folder", 2),
        ("application/vnd.google-apps.document", 5),
        ("", 2),
    ],
)
def test_google_drive_mcp_rejects_selected_file_mime_drift_after_custody(
    returned_mime: str,
    custodied_calls: int,
) -> None:
    catalogs = _catalogs()
    clients = _clients(catalogs)
    clients["drive"].metadata_mime_type = returned_mime
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GoogleDriveMcpShapeError, match="content kind changed"):
        _run(_authority(catalogs=catalogs), clients, objects=objects, broker=broker)

    assert objects.write_count == broker.publish_count == custodied_calls


def test_google_drive_mcp_disabled_installation_and_returned_scope_fail_closed() -> None:
    catalogs = _catalogs()
    enabled = _authority(catalogs=catalogs)
    disabled_source = enabled.source.model_copy(update={"enabled": False})
    disabled = enabled.model_copy(
        update={
            "source": disabled_source,
            "people_mcp": enabled.people_mcp.model_copy(update={"enabled": False}),
            "drive_mcp": enabled.drive_mcp.model_copy(update={"enabled": False}),
            "docs_mcp": enabled.docs_mcp.model_copy(update={"enabled": False}),
            "sheets_mcp": enabled.sheets_mcp.model_copy(update={"enabled": False}),
        }
    )
    with pytest.raises(ValueError, match="enabled authority"):
        GoogleDriveMcpIngestionV1(
            disabled,
            people_client=_clients(catalogs)["people"],
            drive_client=_clients(catalogs)["drive"],
            docs_client=_clients(catalogs)["docs"],
            sheets_client=_clients(catalogs)["sheets"],
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )

    clients = _clients(catalogs)
    clients["drive"].metadata_parent = "outside-root"
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with pytest.raises(GoogleDriveMcpShapeError, match="escaped selected resource"):
        _run(enabled, clients, objects=objects, broker=broker)
    assert objects.write_count == broker.publish_count == 2
    with pytest.raises(ValueError, match="selected root"):
        GoogleDriveMcpInstallationAuthorityV1(
            **{
                **enabled.model_dump(mode="python"),
                "selected_resources": (
                    enabled.selected_resources[0].model_copy(update={"root_file_id": "other-root"}),
                ),
            }
        )


def test_google_drive_mcp_pins_each_selected_service_schema() -> None:
    approved = _catalogs()
    changed = _catalogs(changed_drive_schema=True)
    clients = _clients(changed)

    with pytest.raises(McpIngestionError, match="Drive selected tool profile changed"):
        _run(_authority(catalogs=approved), clients)


def test_google_drive_mcp_ingestion_instance_is_single_use() -> None:
    catalogs = _catalogs()
    clients = _clients(catalogs)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    ingestion = GoogleDriveMcpIngestionV1(
        _authority(catalogs=catalogs),
        people_client=clients["people"],
        drive_client=clients["drive"],
        docs_client=clients["docs"],
        sheets_client=clients["sheets"],
        objects=objects,
        broker=broker,
    )
    asyncio.run(ingestion.snapshot(observed_at=NOW))
    with pytest.raises(McpIngestionError, match="single-use"):
        asyncio.run(ingestion.snapshot(observed_at=NOW))
    assert objects.write_count == broker.publish_count == 11


def test_google_drive_mcp_custodies_before_rejecting_shape_or_scope() -> None:
    catalogs = _catalogs()
    clients = _clients(catalogs)
    clients["drive"].malformed_tool = "get_file_metadata"
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(GoogleDriveMcpShapeError, match="metadata"):
        _run(_authority(catalogs=catalogs), clients, objects=objects, broker=broker)

    assert objects.write_count == broker.publish_count == 2


def test_google_drive_mcp_replay_is_idempotent_and_conflicting_bytes_fail() -> None:
    catalogs = _catalogs()
    authority = _authority(catalogs=catalogs)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    first, _, _ = _run(authority, _clients(catalogs), objects=objects, broker=broker)
    replay, _, _ = _run(authority, _clients(catalogs), objects=objects, broker=broker)
    assert replay == first
    assert objects.write_count == broker.publish_count == 11

    changed = _clients(catalogs)
    changed["docs"].malformed_tool = "read_doc"
    with pytest.raises(RawCustodyConflict, match="different bytes"):
        _run(authority, changed, objects=objects, broker=broker)


def test_google_drive_mcp_rejects_text_only_and_oversized_results() -> None:
    catalogs = _catalogs()
    clients = _clients(catalogs)
    original = clients["people"].execute

    async def text_only(tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        execution = await original(tool_name, arguments)
        return execution.model_copy(
            update={
                "result": {
                    "content": [
                        {"type": "text", "text": '{"emailAddress":"operator@example.invalid"}'}
                    ],
                    "isError": False,
                }
            }
        )

    clients["people"].execute = text_only  # type: ignore[method-assign]
    with pytest.raises(GoogleDriveMcpShapeError, match="no exact structured result"):
        _run(_authority(catalogs=catalogs), clients)

    clients = _clients(catalogs)
    clients["people"].huge = True
    with pytest.raises(McpIngestionError, match="byte bound"):
        _run(_authority(catalogs=catalogs, max_result_bytes=1024), clients)


@pytest.mark.parametrize("status", [401, 403, 429])
def test_google_drive_mcp_provider_failures_are_secret_free(status: int) -> None:
    catalogs = _catalogs()
    clients = _clients(catalogs)
    clients["people"].failure = McpIngestionError(f"MCP server returned HTTP {status}")
    with pytest.raises(McpIngestionError, match=str(status)) as captured:
        _run(_authority(catalogs=catalogs), clients)
    assert "secret://" not in str(captured.value)


def test_google_drive_mcp_timeout_and_request_ceiling_fail_closed() -> None:
    catalogs = _catalogs()
    clients = _clients(catalogs)
    clients["people"].failure = McpIngestionError("MCP request timed out")
    with pytest.raises(McpIngestionError, match="timed out"):
        _run(_authority(catalogs=catalogs), clients)

    authority = _authority(catalogs=catalogs).model_copy(
        update={"limits": GoogleDriveMcpLimitsV1(max_requests=1)}
    )
    with pytest.raises(McpIngestionError, match="request bound"):
        _run(authority, _clients(catalogs))
