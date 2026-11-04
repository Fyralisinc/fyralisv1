from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.notion.mcp_surfaces import collect_notion_mcp_surfaces_v1
from fyralis.connectors.notion.mcp_types import (
    NotionMcpCategory,
    NotionMcpDiscoveryPolicyV1,
    NotionMcpResourceKind,
    NotionMcpResourceReferenceV1,
    notion_observation_digest_v1,
)

NOW = datetime(2026, 11, 3, tzinfo=UTC)
DATA_SOURCE = "33333333-3333-3333-3333-333333333333"


def _definition(name: str, *properties: str) -> McpToolDefinitionV1:
    return McpToolDefinitionV1(
        name=name,
        input_schema={
            "type": "object",
            "properties": {item: {"type": "string"} for item in properties},
        },
    )


class _Session:
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        *,
        unsafe_rows: bool = False,
        wrapped_users: bool = False,
    ) -> None:
        self.catalog = catalog
        self.unsafe_rows = unsafe_rows
        self.wrapped_users = wrapped_users
        self.row_pass = 0

    async def call(
        self,
        tool_name: str,
        arguments: dict[str, object],
        *,
        resource_kind: str,
        resource_id: str,
    ) -> McpCapturedExchangeV1:
        result: dict[str, object]
        if tool_name == "notion-query-data-sources":
            cursor = arguments.get("cursor")
            offset = int(str(cursor)) if cursor is not None else 0
            if offset == 0:
                self.row_pass += 1
            limit = 100
            end = min(offset + limit, 205)
            result = {
                "results": [
                    {"id": f"row-{index:03d}", "properties": {"Ordinal": index}}
                    for index in range(offset, end)
                ],
                "has_more": end < 205,
            }
            if end < 205 and not self.unsafe_rows:
                result["next_cursor"] = str(end)
        elif tool_name == "notion-get-users":
            if self.wrapped_users and arguments.get("cursor") is None:
                result = {
                    "data": {
                        "users": [{"id": "user-1", "name": "Fyralis"}],
                        "has_more": True,
                        "next_cursor": "users-2",
                    }
                }
            elif self.wrapped_users:
                result = {
                    "data": {
                        "users": [{"id": "user-2", "name": "Alpen"}],
                        "has_more": False,
                    }
                }
            else:
                result = {"users": [{"id": "user-1", "name": "Fyralis"}], "has_more": False}
        elif tool_name == "notion-get-groups":
            result = {
                "groups": [{"id": f"group-{index:03d}"} for index in range(100)],
                "has_more": False,
            }
        elif tool_name == "notion-connector-search":
            result = {
                "results": [{"id": "slack-result-1", "title": "A Slack result"}],
                "has_more": False,
            }
        else:
            result = {"results": [], "has_more": False}
        definition = next(item for item in self.catalog.tools if item.name == tool_name)
        return McpCapturedExchangeV1(
            tenant_id="tenant-alpen",
            source_instance_id="notion:alpen",
            connector_installation_id="notion-alpen",
            installation_generation=1,
            source_type="notion",
            server_url="https://mcp.notion.com/mcp",
            protocol_version=self.catalog.protocol_version,
            server_name=self.catalog.server_name,
            server_version=self.catalog.server_version,
            tool_catalog_digest=self.catalog.digest,
            tool_profile_digest=self.catalog.profile_digest(
                tuple(item.name for item in self.catalog.tools)
            ),
            tool_definition=definition,
            arguments=arguments,
            result={"isError": False, "structuredContent": result},
            resource_kind=resource_kind,
            resource_id=resource_id,
            observed_at=NOW,
        )


def _catalog(*, safe_rows: bool = True) -> McpToolCatalogV1:
    row_properties = ("data_source_id", "cursor", "page_size") if safe_rows else (
        "data_source_id",
        "page_size",
    )
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Notion MCP",
        server_version="1",
        tools=(
            _definition("notion-query-data-sources", *row_properties),
            _definition("notion-get-users", "cursor", "page_size"),
            _definition("notion-connector-search", "source_type", "query", "cursor"),
        ),
    )


def test_rows_over_100_are_exhausted_twice_and_connected_results_stay_separate() -> None:
    catalog = _catalog()
    session = _Session(catalog)
    policy = NotionMcpDiscoveryPolicyV1(ingest_connected_sources=True)
    result = asyncio.run(
        collect_notion_mcp_surfaces_v1(
            session,
            catalog,
            (
                NotionMcpResourceReferenceV1(
                    kind=NotionMcpResourceKind.DATA_SOURCE,
                    resource_id=DATA_SOURCE,
                ),
            ),
            policy,
            ("slack",),
        )
    )

    rows = [item for item in result.observations if item.category == "database_rows"]
    connected = [item for item in result.observations if item.category == "connected_sources"]
    coverage = {item.category: item for item in result.coverage}
    assert len(rows) == 205
    assert rows[-1].payload["properties"] == {"Ordinal": 204}
    assert session.row_pass == 2
    assert coverage[NotionMcpCategory.DATABASE_ROWS].disposition == "complete"
    assert connected[0].connected_source_type == "slack"
    assert connected[0].category == "connected_sources"


def test_has_more_without_supported_cursor_is_incomplete() -> None:
    catalog = _catalog(safe_rows=False)
    session = _Session(catalog, unsafe_rows=True)
    result = asyncio.run(
        collect_notion_mcp_surfaces_v1(
            session,
            catalog,
            (
                NotionMcpResourceReferenceV1(
                    kind=NotionMcpResourceKind.DATA_SOURCE,
                    resource_id=DATA_SOURCE,
                ),
            ),
            NotionMcpDiscoveryPolicyV1(),
            (),
        )
    )
    coverage = {item.category: item for item in result.coverage}
    assert coverage[NotionMcpCategory.DATABASE_ROWS].disposition == "incomplete"
    assert coverage[NotionMcpCategory.DATABASE_ROWS].item_count == 100


def test_cursor_inside_result_wrapper_is_exhausted_without_losing_items() -> None:
    catalog = _catalog()
    session = _Session(catalog, wrapped_users=True)

    result = asyncio.run(
        collect_notion_mcp_surfaces_v1(
            session,
            catalog,
            (),
            NotionMcpDiscoveryPolicyV1(),
            (),
        )
    )

    directory = [item for item in result.observations if item.category == "directory"]
    coverage = {item.category: item for item in result.coverage}
    assert [item.stable_id for item in directory] == ["user-1", "user-2"]
    assert coverage[NotionMcpCategory.DIRECTORY].disposition == "complete"


def test_documented_group_cap_saturation_stays_explicit() -> None:
    catalog = McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Notion MCP",
        server_version="1",
        tools=(_definition("notion-get-groups", "cursor", "page_size"),),
    )

    result = asyncio.run(
        collect_notion_mcp_surfaces_v1(
            _Session(catalog),
            catalog,
            (),
            NotionMcpDiscoveryPolicyV1(),
            (),
        )
    )

    coverage = {item.category: item for item in result.coverage}
    assert coverage[NotionMcpCategory.DIRECTORY].disposition == "bounded_complete"
    assert coverage[NotionMcpCategory.DIRECTORY].documented_bound == 100
    assert coverage[NotionMcpCategory.DIRECTORY].item_count == 100


def test_file_semantic_digest_excludes_temporary_download_url() -> None:
    first = {"id": "file-1", "name": "roadmap.pdf", "download_url": "https://one"}
    second = {"id": "file-1", "name": "roadmap.pdf", "download_url": "https://two"}
    assert notion_observation_digest_v1(NotionMcpCategory.FILES, first) == (
        notion_observation_digest_v1(NotionMcpCategory.FILES, second)
    )
