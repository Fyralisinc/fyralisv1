from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpIngestionReceiptV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .normalization import (
    FigmaMetadataOutlineV1,
    figma_content_has_motion_v1,
    normalize_figma_mcp_exchange_v1,
    parse_figma_metadata_outline_v1,
)
from .planning import FigmaScope, figma_call_plan_v1, figma_file_root_call_plans_v1
from .types import (
    FigmaKnownFileCoverageV1,
    FigmaMcpError,
    FigmaMcpInstallationAuthorityV1,
    FigmaMcpRunV1,
    FigmaMcpSnapshotV1,
    FigmaReadTool,
)


def build_figma_mcp_connector_v1[ClientT: McpProtocolClient](
    authority: FigmaMcpInstallationAuthorityV1,
    client_factory: Callable[[], ClientT],
    *,
    objects: RawObjectStore,
    broker: RawBroker,
) -> FigmaMcpConnectorV1:
    if not authority.enabled:
        raise FigmaMcpError("Figma MCP installation is disabled")
    return FigmaMcpConnectorV1(authority, client_factory(), objects=objects, broker=broker)


class FigmaMcpConnectorV1:
    def __init__(
        self,
        authority: FigmaMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        if not authority.enabled:
            raise FigmaMcpError("Figma MCP installation is disabled")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker

    async def ingest_known_files(self, *, observed_at: datetime) -> FigmaMcpRunV1:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise FigmaMcpError("Figma observation time must be timezone-aware")
        await self._validate_catalog()
        session = _CustodiedSession(
            self._authority, self._client, self._objects, self._broker, observed_at
        )
        root_plans = figma_file_root_call_plans_v1(self._authority, observed_at=observed_at)
        plans_by_file: dict[str, list[McpToolCallPlanV1]] = {
            known_file.file_key: [] for known_file in self._authority.known_files
        }
        for plan in root_plans:
            file_key = str(plan.arguments["fileKey"])
            plans_by_file[file_key].append(plan)
        coverage: list[FigmaKnownFileCoverageV1] = []
        for known_file in self._authority.known_files:
            file_snapshots: list[FigmaMcpSnapshotV1] = []
            inaccessible: list[str] = []
            if known_file.surface == "figjam":
                snapshot = await self._capture_or_mark_inaccessible(
                    session,
                    plans_by_file[known_file.file_key][0],
                    file_key=known_file.file_key,
                    node_id=None,
                    scope="file_root",
                    inaccessible=inaccessible,
                )
                if snapshot is not None:
                    file_snapshots.append(snapshot)
                coverage.append(
                    _coverage(
                        known_file.file_key,
                        known_file.surface,
                        (),
                        file_snapshots,
                        known_file.excluded_node_ids,
                        inaccessible,
                    )
                )
                continue
            root_metadata: FigmaMcpSnapshotV1 | None = None
            for plan in plans_by_file[known_file.file_key]:
                scope: FigmaScope = (
                    "file_root" if plan.tool_name == "get_metadata" else "file_context"
                )
                snapshot = await self._capture_or_mark_inaccessible(
                    session,
                    plan,
                    file_key=known_file.file_key,
                    node_id=None,
                    scope=scope,
                    inaccessible=inaccessible,
                )
                if snapshot is not None:
                    file_snapshots.append(snapshot)
                    if plan.tool_name == "get_metadata":
                        root_metadata = snapshot
            page_ids: tuple[str, ...] = ()
            if root_metadata is not None:
                root_outline = self._parse_outline(session, root_metadata, expected_node_id=None)
                page_ids = root_outline.page_ids
                for page_id in page_ids:
                    if page_id in known_file.excluded_node_ids:
                        continue
                    await self._ingest_page(
                        session,
                        file_key=known_file.file_key,
                        page_id=page_id,
                        snapshots=file_snapshots,
                        inaccessible=inaccessible,
                    )
            coverage.append(
                _coverage(
                    known_file.file_key,
                    known_file.surface,
                    page_ids,
                    file_snapshots,
                    known_file.excluded_node_ids,
                    inaccessible,
                )
            )
        known_keys = tuple(item.file_key for item in self._authority.known_files)
        return FigmaMcpRunV1(
            tenant_id=self._authority.tenant_id,
            source_instance_id=self._authority.source_instance_id,
            connector_installation_id=self._authority.connector_installation_id,
            installation_generation=self._authority.installation_generation,
            observed_at=observed_at,
            known_file_keys=known_keys,
            exchanges=tuple(session.exchanges),
            receipts=tuple(session.receipts),
            snapshots=tuple(session.snapshots),
            coverage=tuple(coverage),
            call_count=session.calls,
            item_count=session.items,
            total_custodied_exchange_bytes=session.total_custodied_exchange_bytes,
            maximum_total_result_bytes=self._authority.maximum_total_result_bytes,
            known_file_capture_complete=all(item.capture_complete for item in coverage),
        )

    async def _ingest_page(
        self,
        session: _CustodiedSession,
        *,
        file_key: str,
        page_id: str,
        snapshots: list[FigmaMcpSnapshotV1],
        inaccessible: list[str],
    ) -> None:
        metadata = await self._call(
            session, file_key=file_key, node_id=page_id, tool_name="get_metadata", scope="page"
        )
        snapshot = await self._normalize_or_mark_inaccessible(
            session,
            metadata,
            file_key=file_key,
            node_id=page_id,
            scope="page",
            inaccessible=inaccessible,
        )
        if snapshot is None:
            return
        snapshots.append(snapshot)
        outline = self._parse_outline(session, snapshot, expected_node_id=page_id)
        known_file = self._authority.known_file(file_key)
        for subtree_id in outline.subtree_ids:
            if subtree_id in known_file.excluded_node_ids:
                continue
            design = await self._read_tool(
                session,
                file_key=file_key,
                node_id=subtree_id,
                tool_name="get_design_context",
                snapshots=snapshots,
                inaccessible=inaccessible,
            )
            await self._read_tool(
                session,
                file_key=file_key,
                node_id=subtree_id,
                tool_name="get_variable_defs",
                snapshots=snapshots,
                inaccessible=inaccessible,
            )
            if subtree_id in outline.instance_subtree_ids:
                await self._read_tool(
                    session,
                    file_key=file_key,
                    node_id=subtree_id,
                    tool_name="get_code_connect_map",
                    snapshots=snapshots,
                    inaccessible=inaccessible,
                )
            if design is not None and figma_content_has_motion_v1(design.content):
                await self._read_tool(
                    session,
                    file_key=file_key,
                    node_id=subtree_id,
                    tool_name="get_motion_context",
                    snapshots=snapshots,
                    inaccessible=inaccessible,
                )

    async def _read_tool(
        self,
        session: _CustodiedSession,
        *,
        file_key: str,
        node_id: str,
        tool_name: FigmaReadTool,
        snapshots: list[FigmaMcpSnapshotV1],
        inaccessible: list[str],
    ) -> FigmaMcpSnapshotV1 | None:
        pair = await self._call(
            session,
            file_key=file_key,
            node_id=node_id,
            tool_name=tool_name,
            scope="subtree",
        )
        snapshot = await self._normalize_or_mark_inaccessible(
            session,
            pair,
            file_key=file_key,
            node_id=node_id,
            scope="subtree",
            inaccessible=inaccessible,
        )
        if snapshot is not None:
            snapshots.append(snapshot)
        return snapshot

    async def _call(
        self,
        session: _CustodiedSession,
        *,
        file_key: str,
        node_id: str | None,
        tool_name: FigmaReadTool,
        scope: FigmaScope,
    ) -> tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]:
        plan = figma_call_plan_v1(
            self._authority,
            file_key=file_key,
            node_id=node_id,
            tool_name=tool_name,
            scope=scope,
            observed_at=session.observed_at,
        )
        return await session.call(plan)

    async def _capture_or_mark_inaccessible(
        self,
        session: _CustodiedSession,
        plan: McpToolCallPlanV1,
        *,
        file_key: str,
        node_id: str | None,
        scope: FigmaScope,
        inaccessible: list[str],
    ) -> FigmaMcpSnapshotV1 | None:
        return await self._normalize_or_mark_inaccessible(
            session,
            await session.call(plan),
            file_key=file_key,
            node_id=node_id,
            scope=scope,
            inaccessible=inaccessible,
        )

    async def _normalize_or_mark_inaccessible(
        self,
        session: _CustodiedSession,
        pair: tuple[McpCapturedExchangeV1, McpIngestionReceiptV1],
        *,
        file_key: str,
        node_id: str | None,
        scope: FigmaScope,
        inaccessible: list[str],
    ) -> FigmaMcpSnapshotV1 | None:
        exchange, receipt = pair
        try:
            snapshot = normalize_figma_mcp_exchange_v1(
                self._authority,
                exchange,
                receipt,
                file_key=file_key,
                node_id=node_id,
                scope=scope,
            )
        except FigmaMcpError as error:
            if "reported inaccessible content" not in str(error):
                raise
            inaccessible.append(f"{node_id or 'root'}:{exchange.tool_definition.name}")
            return None
        session.snapshots.append(snapshot)
        return snapshot

    def _parse_outline(
        self,
        session: _CustodiedSession,
        snapshot: FigmaMcpSnapshotV1,
        *,
        expected_node_id: str | None,
    ) -> FigmaMetadataOutlineV1:
        outline = parse_figma_metadata_outline_v1(
            snapshot.content,
            expected_node_id=expected_node_id,
            maximum_items=self._authority.maximum_items - session.items,
            maximum_subtrees=self._authority.maximum_subtrees_per_page,
            maximum_depth=self._authority.maximum_traversal_depth,
        )
        session.count_items(outline.node_count)
        return outline

    async def _validate_catalog(self) -> McpToolCatalogV1:
        catalog = await self._client.discover()
        try:
            actual = catalog.profile_digest(self._authority.mcp.allowed_tool_names)
        except ValueError as error:
            raise McpIngestionError("Figma MCP catalog omitted a qualified read tool") from error
        if actual != self._authority.mcp.expected_tool_profile_digest:
            raise McpIngestionError("Figma MCP selected-tool profile changed")
        selected = tuple(
            tool for tool in catalog.tools if tool.name in self._authority.mcp.allowed_tool_names
        )
        if any(
            tool.annotations is None or tool.annotations.get("readOnlyHint") is not True
            for tool in selected
        ):
            raise McpIngestionError("Figma MCP selected tool is not qualified read-only")
        return catalog


class _CustodiedSession:
    def __init__(
        self,
        authority: FigmaMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        objects: RawObjectStore,
        broker: RawBroker,
        observed_at: datetime,
    ) -> None:
        self.authority = authority
        self.client = client
        self.objects = objects
        self.broker = broker
        self.observed_at = observed_at
        self.exchanges: list[McpCapturedExchangeV1] = []
        self.receipts: list[McpIngestionReceiptV1] = []
        self.snapshots: list[FigmaMcpSnapshotV1] = []
        self.calls = 0
        self.items = 0
        self.total_custodied_exchange_bytes = 0

    async def call(
        self, plan: McpToolCallPlanV1
    ) -> tuple[McpCapturedExchangeV1, McpIngestionReceiptV1]:
        if self.calls >= self.authority.maximum_calls:
            raise FigmaMcpError("Figma MCP call ceiling exceeded")
        self.calls += 1
        exchange = await execute_mcp_tool_call_v1(self.authority.mcp, plan, self.client)
        receipt = capture_mcp_exchange_v1(
            self.authority.mcp, plan, exchange, objects=self.objects, broker=self.broker
        )
        self.exchanges.append(exchange)
        self.receipts.append(receipt)
        self.total_custodied_exchange_bytes += len(exchange.serialize())
        if self.total_custodied_exchange_bytes > self.authority.maximum_total_result_bytes:
            raise FigmaMcpError("Figma MCP aggregate result-byte ceiling exceeded")
        return exchange, receipt

    def count_items(self, count: int) -> None:
        self.items += count
        if self.items > self.authority.maximum_items:
            raise FigmaMcpError("Figma MCP item ceiling exceeded")


def _coverage(
    file_key: str,
    surface: str,
    page_ids: tuple[str, ...],
    snapshots: list[FigmaMcpSnapshotV1],
    excluded_node_ids: tuple[str, ...],
    inaccessible: list[str],
) -> FigmaKnownFileCoverageV1:
    complete = not inaccessible
    discovery_blocked = any(
        target == "root:get_metadata" or target.endswith(":get_metadata") for target in inaccessible
    )
    return FigmaKnownFileCoverageV1(
        file_key=file_key,
        surface=surface,  # type: ignore[arg-type]
        discovered_page_ids=page_ids,
        captured_source_item_keys=tuple(item.source_item_key for item in snapshots),
        explicitly_excluded_node_ids=excluded_node_ids,
        inaccessible_targets=tuple(sorted(inaccessible)),
        coverage_gaps=(
            (
                "get_libraries:installation-level schema not provider-free qualified",
                "list_file_shaders:resource-source traversal not provider-free qualified",
            )
            if surface == "design"
            else ()
        ),
        applicability_dispositions=(
            (
                "get_code_connect_map:instance-bearing top-level subtrees only",
                "get_motion_context:design-context motion signal only",
            )
            if surface == "design"
            else ("get_figjam:whole known FigJam root",)
        ),
        planned_traversal_exhausted=not discovery_blocked,
        capture_complete=complete,
    )
