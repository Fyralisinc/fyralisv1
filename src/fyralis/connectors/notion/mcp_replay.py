from __future__ import annotations

import hashlib
from datetime import datetime

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpExecutionV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawBroker,
    RawObjectStore,
)

from .mcp_ingestion import NotionMcpIngestionV1
from .mcp_types import (
    NotionMcpInstallationAuthorityV1,
    NotionMcpRunResultV1,
    notion_mcp_capture_id_v1,
)


def custody_notion_mcp_run_v1(
    authority: NotionMcpInstallationAuthorityV1,
    run: NotionMcpRunResultV1,
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> tuple[McpIngestionReceiptV1, ...]:
    manifest = run.manifest
    if (
        manifest.tenant_id != authority.tenant_id
        or manifest.source_instance_id != authority.source_instance_id
        or manifest.connector_installation_id != authority.connector_installation_id
        or manifest.installation_generation != authority.installation_generation
        or manifest.auth_profile != authority.auth_profile
        or manifest.workspace_id != authority.expected_workspace_id
    ):
        raise McpIngestionError("Notion MCP run authority changed before custody")
    if run.manifest.tool_catalog_digest != run.catalog.digest:
        raise McpIngestionError("Notion MCP run catalog changed before custody")
    exchange_digests = tuple(
        hashlib.sha256(exchange.serialize()).hexdigest() for exchange in run.exchanges
    )
    if manifest.exchange_digests != exchange_digests:
        raise McpIngestionError("Notion MCP run exchange digest changed before custody")
    receipts: list[McpIngestionReceiptV1] = []
    for call_ordinal, exchange in enumerate(run.exchanges):
        plan = _plan(authority, exchange, call_ordinal=call_ordinal)
        receipts.append(
            capture_mcp_exchange_v1(
                authority.mcp,
                plan,
                exchange,
                objects=objects,
                broker=broker,
            )
        )
    return tuple(receipts)


async def replay_notion_mcp_run_v1(
    authority: NotionMcpInstallationAuthorityV1,
    run: NotionMcpRunResultV1,
) -> NotionMcpRunResultV1:
    client = _CapturedNotionClient(run.catalog, run.exchanges)
    replay = await NotionMcpIngestionV1(
        authority,
        client,
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    ).ingest(observed_at=run.manifest.observed_at)
    client.assert_exhausted()
    if replay.manifest.digest != run.manifest.digest or replay.snapshots != run.snapshots:
        raise McpIngestionError("Notion MCP offline replay diverged from captured output")
    return replay


class _CapturedNotionClient:
    def __init__(
        self,
        catalog: McpToolCatalogV1,
        exchanges: tuple[McpCapturedExchangeV1, ...],
    ) -> None:
        self._catalog = catalog
        self._exchanges = list(exchanges)
        self._offset = 0

    async def discover(self) -> McpToolCatalogV1:
        return self._catalog

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        if self._offset >= len(self._exchanges):
            raise McpIngestionError("Notion MCP replay requested an uncaptured call")
        exchange = self._exchanges[self._offset]
        if exchange.tool_definition.name != tool_name or exchange.arguments != arguments:
            raise McpIngestionError("Notion MCP replay call order or arguments diverged")
        self._offset += 1
        return McpExecutionV1(
            catalog=self._catalog,
            result=exchange.result,
            derived_structured_content=exchange.derived_structured_content,
        )

    def assert_exhausted(self) -> None:
        if self._offset != len(self._exchanges):
            raise McpIngestionError("Notion MCP replay left captured calls unused")


def _plan(
    authority: NotionMcpInstallationAuthorityV1,
    exchange: McpCapturedExchangeV1,
    *,
    call_ordinal: int,
) -> McpToolCallPlanV1:
    observed_at: datetime = exchange.observed_at
    return McpToolCallPlanV1(
        capture_id=notion_mcp_capture_id_v1(
            authority.mcp,
            resource_kind=exchange.resource_kind,
            resource_id=exchange.resource_id,
            tool_name=exchange.tool_definition.name,
            arguments=exchange.arguments,
            observed_at=observed_at,
            call_ordinal=call_ordinal,
        ),
        resource_kind=exchange.resource_kind,
        resource_id=exchange.resource_id,
        raw_stream_name="fyralis.v1.raw.notion",
        tool_name=exchange.tool_definition.name,
        arguments=exchange.arguments,
        observed_at=observed_at,
    )
