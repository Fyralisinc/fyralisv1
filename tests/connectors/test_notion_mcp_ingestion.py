from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpRateLimitError,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.notion.mcp_ingestion import NotionMcpIngestionV1
from fyralis.connectors.notion.mcp_replay import (
    custody_notion_mcp_run_v1,
    replay_notion_mcp_run_v1,
)
from fyralis.connectors.notion.mcp_types import (
    NotionMcpAuthProfile,
    NotionMcpCategory,
    NotionMcpInstallationAuthorityV1,
    NotionMcpResourceKind,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore

NOW = datetime(2026, 11, 3, 12, tzinfo=UTC)
PARENT = "11111111-1111-1111-1111-111111111111"
CHILD = "22222222-2222-2222-2222-222222222222"
DATABASE = "33333333-3333-3333-3333-333333333333"
BLOCK = "44444444-4444-4444-4444-444444444444"


class _NotionClient:
    def __init__(self, catalog: McpToolCatalogV1) -> None:
        self.catalog = catalog
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def discover(self) -> McpToolCatalogV1:
        return self.catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        return McpExecutionV1(
            catalog=self.catalog,
            result={"isError": False, "structuredContent": self._result(tool_name, arguments)},
        )

    def _result(self, tool: str, arguments: dict[str, object]) -> object:
        if tool == "notion-get-self":
            return {
                "workspace": {"id": "workspace-alpen", "name": "Alpen"},
                "user": {
                    "type": "person",
                    "id": "user-fyralis",
                    "name": "Fyralis Notion",
                    "email": "fyralis-notion@alpen.com",
                },
            }
        if tool == "notion-get-tool-access":
            return {"current_tool_access": {}}
        if tool == "notion-list-private-pages":
            if arguments.get("cursor") is None:
                return {"results": [], "nextCursor": "private-2"}
            return {
                "results": [
                    {
                        "type": "page",
                        "id": PARENT,
                        "url": f"https://www.notion.so/alpen/{PARENT.replace('-', '')}",
                    }
                ]
            }
        if tool in {
            "notion-list-shared-pages",
            "notion-list-favorite-pages",
            "notion-list-recent-pages",
        }:
            return {"results": []}
        if tool == "notion-fetch":
            target = str(arguments["id"])
            if PARENT in target or PARENT.replace("-", "") in target:
                return {
                    "id": PARENT,
                    "type": "page",
                    "title": "Parent",
                    "url": f"https://www.notion.so/alpen/{PARENT.replace('-', '')}",
                    "page_last_edited_at": "2026-11-03T11:00:00Z",
                    "text": (
                        f'<page url="https://www.notion.so/alpen/{CHILD.replace("-", "")}">'
                        "Child</page>\n"
                        f'<database url="https://www.notion.so/alpen/{DATABASE.replace("-", "")}">'
                        "Database</database>"
                    ),
                    "truncated": True,
                    "unknown_block_count": 1,
                    "unknown_block_ids": [BLOCK],
                }
            if CHILD in target or CHILD.replace("-", "") in target:
                return {
                    "id": CHILD,
                    "type": "page",
                    "title": "Child",
                    "page_last_edited_at": "2026-11-03T10:00:00Z",
                    "text": "Child body",
                }
            if DATABASE in target or DATABASE.replace("-", "") in target:
                return {
                    "id": DATABASE,
                    "type": "database",
                    "title": "Database",
                    "page_last_edited_at": "2026-11-03T09:00:00Z",
                    "text": "Schema",
                }
            if BLOCK in target:
                return {"id": BLOCK, "type": "block", "title": "", "text": "Omitted body"}
        raise AssertionError((tool, arguments))


class _RateLimitedNotionClient(_NotionClient):
    def __init__(self, catalog: McpToolCatalogV1) -> None:
        super().__init__(catalog)
        self.limited = False

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if not self.limited:
            self.limited = True
            raise McpRateLimitError(0)
        return await super().execute(tool_name, arguments)


class _MalformedIdentityClient(_NotionClient):
    def _result(self, tool: str, arguments: dict[str, object]) -> object:
        if tool == "notion-get-self":
            return {"workspace": {}, "user": {}}
        return super()._result(tool, arguments)


class _WrappedSidebarClient(_NotionClient):
    def _result(self, tool: str, arguments: dict[str, object]) -> object:
        if tool == "notion-list-private-pages":
            if arguments.get("cursor") is None:
                return {"data": {"results": [], "nextCursor": "wrapped-2"}}
            return {"data": {"results": [], "hasMore": False}}
        return super()._result(tool, arguments)


def _catalog() -> McpToolCatalogV1:
    names = {
        "notion-get-self",
        "notion-get-tool-access",
        "notion-fetch",
        "notion-list-private-pages",
        "notion-list-shared-pages",
        "notion-list-favorite-pages",
        "notion-list-recent-pages",
    }
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Notion MCP",
        server_version="1",
        tools=tuple(
            McpToolDefinitionV1(name=name, input_schema={"type": "object"}) for name in names
        ),
    )


def _authority(catalog: McpToolCatalogV1) -> NotionMcpInstallationAuthorityV1:
    tools = tuple(item.name for item in catalog.tools)
    generic = McpInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-alpen",
        source_instance_id="notion:alpen",
        connector_installation_id="notion-alpen",
        installation_generation=1,
        source_type="notion",
        server_url="https://mcp.notion.com/mcp",
        credential_reference="secret://vault/notion-alpen",
        allowed_tool_names=tools,
        expected_tool_profile_digest=catalog.profile_digest(tools),
    )
    return NotionMcpInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-alpen",
        source_instance_id="notion:alpen",
        connector_installation_id="notion-alpen",
        installation_generation=1,
        auth_profile=NotionMcpAuthProfile.OAUTH_FULL_DISCOVERY,
        expected_workspace_id="workspace-alpen",
        expected_principal_id="user-fyralis",
        expected_principal_email="fyralis-notion@alpen.com",
        mcp=generic,
    )


def test_oauth_discovery_exhausts_cursors_and_reaches_stable_fixed_point() -> None:
    catalog = _catalog()
    client = _NotionClient(catalog)
    direct_objects = InMemoryRawObjectStore()
    direct_broker = InMemoryRawBroker()

    result = asyncio.run(
        NotionMcpIngestionV1(
            _authority(catalog),
            client,
            objects=direct_objects,
            broker=direct_broker,
        ).ingest(observed_at=NOW)
    )

    resources = {(item.kind, item.resource_id) for item in result.manifest.resources}
    assert resources == {
        (NotionMcpResourceKind.PAGE, PARENT),
        (NotionMcpResourceKind.PAGE, CHILD),
        (NotionMcpResourceKind.DATABASE, DATABASE),
        (NotionMcpResourceKind.BLOCK, BLOCK),
    }
    assert (
        "notion-list-private-pages",
        {"limit": 200, "cursor": "private-2"},
    ) in client.calls
    assert len(result.snapshots) == 3
    coverage = {item.category: item for item in result.manifest.coverage}
    assert coverage[NotionMcpCategory.IDENTITY].disposition == "complete"
    assert coverage[NotionMcpCategory.SIDEBAR].disposition == "bounded_complete"
    assert coverage[NotionMcpCategory.PAGES].disposition == "incomplete"
    assert coverage[NotionMcpCategory.DATABASES].item_count == 1
    assert coverage[NotionMcpCategory.DIRECTORY].disposition == "unavailable"
    assert len(result.manifest.exchange_digests) == len(result.exchanges)
    assert direct_objects.write_count == len(result.exchanges)
    assert direct_broker.publish_count == len(result.exchanges)

    replay = asyncio.run(replay_notion_mcp_run_v1(_authority(catalog), result))
    assert replay.manifest.digest == result.manifest.digest
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    receipts = custody_notion_mcp_run_v1(
        _authority(catalog), result, objects=objects, broker=broker
    )
    retry_receipts = custody_notion_mcp_run_v1(
        _authority(catalog), result, objects=objects, broker=broker
    )
    assert receipts == retry_receipts
    assert len(receipts) == len(result.exchanges)
    assert len({receipt.capture_id for receipt in receipts}) == len(result.exchanges)
    assert objects.write_count == len(receipts)
    assert broker.publish_count == len(receipts)

    tampered_manifest = result.manifest.model_copy(
        update={"exchange_digests": ("0" * 64, *result.manifest.exchange_digests[1:])}
    )
    with pytest.raises(McpIngestionError, match="exchange digest"):
        custody_notion_mcp_run_v1(
            _authority(catalog),
            result.model_copy(update={"manifest": tampered_manifest}),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )


def test_wrong_oauth_principal_fails_before_content_discovery() -> None:
    catalog = _catalog()
    client = _NotionClient(catalog)
    authority = _authority(catalog).model_copy(update={"expected_principal_id": "wrong"})

    try:
        asyncio.run(
            NotionMcpIngestionV1(
                authority,
                client,
                objects=InMemoryRawObjectStore(),
                broker=InMemoryRawBroker(),
            ).ingest(observed_at=NOW)
        )
    except Exception as error:
        assert "unexpected principal" in str(error)
    else:
        raise AssertionError("wrong principal was accepted")
    assert [name for name, _ in client.calls] == ["notion-get-self"]


def test_rate_limit_retry_reuses_original_observation_identity() -> None:
    catalog = _catalog()
    client = _RateLimitedNotionClient(catalog)
    result = asyncio.run(
        NotionMcpIngestionV1(
            _authority(catalog),
            client,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        ).ingest(observed_at=NOW)
    )

    assert client.limited
    assert result.exchanges[0].observed_at == NOW
    assert result.exchanges[0].tool_definition.name == "notion-get-self"


def test_unrelated_server_tool_does_not_invalidate_selected_profile() -> None:
    catalog = _catalog()
    authority = _authority(catalog)
    expanded = catalog.model_copy(
        update={
            "tools": (
                *catalog.tools,
                McpToolDefinitionV1(
                    name="notion-unapproved-admin-tool",
                    input_schema={"type": "object"},
                ),
            )
        }
    )

    result = asyncio.run(
        NotionMcpIngestionV1(
            authority,
            _NotionClient(expanded),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        ).ingest(observed_at=NOW)
    )

    assert result.catalog.digest != catalog.digest
    assert result.exchanges[0].tool_profile_digest == authority.mcp.expected_tool_profile_digest


def test_each_exchange_enters_v3_custody_before_identity_parsing() -> None:
    catalog = _catalog()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    with pytest.raises(McpIngestionError, match="malformed"):
        asyncio.run(
            NotionMcpIngestionV1(
                _authority(catalog),
                _MalformedIdentityClient(catalog),
                objects=objects,
                broker=broker,
            ).ingest(observed_at=NOW)
        )

    assert objects.write_count == 1
    assert broker.publish_count == 1


def test_sidebar_cursor_inside_result_wrapper_is_exhausted() -> None:
    catalog = _catalog()
    client = _WrappedSidebarClient(catalog)

    asyncio.run(
        NotionMcpIngestionV1(
            _authority(catalog),
            client,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        ).ingest(observed_at=NOW)
    )

    assert (
        "notion-list-private-pages",
        {"limit": 200, "cursor": "wrapped-2"},
    ) in client.calls
