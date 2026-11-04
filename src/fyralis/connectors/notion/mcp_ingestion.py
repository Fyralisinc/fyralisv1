from __future__ import annotations

import asyncio
import hashlib
from collections import deque
from datetime import datetime
from typing import cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpProtocolClient,
    McpRateLimitError,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore

from .mcp_capabilities import notion_capability_preview_v1
from .mcp_results import (
    notion_content_references_v1,
    notion_id_from_target_v1,
    notion_identity_v1,
    notion_resource_reference_v1,
    notion_result_object_v1,
    notion_tool_access_v1,
)
from .mcp_surfaces import collect_notion_mcp_surfaces_v1
from .mcp_types import (
    NotionMcpCategory,
    NotionMcpCoverageDisposition,
    NotionMcpCoverageV1,
    NotionMcpCycleManifestV1,
    NotionMcpInstallationAuthorityV1,
    NotionMcpPageSnapshotV1,
    NotionMcpResourceKind,
    NotionMcpResourceReferenceV1,
    NotionMcpRunResultV1,
    notion_mcp_capture_id_v1,
)

_SIDEBAR_TOOLS = (
    "notion-list-private-pages",
    "notion-list-shared-pages",
    "notion-list-favorite-pages",
    "notion-list-recent-pages",
)


class NotionMcpIngestionV1:
    def __init__(
        self,
        authority: NotionMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
        maximum_snapshot_rounds: int = 3,
    ) -> None:
        if not authority.enabled:
            raise ValueError("Notion MCP ingestion requires enabled authority")
        if maximum_snapshot_rounds < 1 or maximum_snapshot_rounds > 10:
            raise ValueError("Notion MCP snapshot rounds must be between one and ten")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker
        self._maximum_snapshot_rounds = maximum_snapshot_rounds

    async def ingest(self, *, observed_at: datetime) -> NotionMcpRunResultV1:
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Notion MCP observation time must be timezone-aware")
        session = _NotionCallSession(
            self._authority,
            self._client,
            observed_at,
            objects=self._objects,
            broker=self._broker,
        )
        catalog = await self._client.discover()
        self._validate_catalog(catalog)
        visible = {item.name for item in catalog.tools}
        if "notion-get-self" not in visible:
            raise McpIngestionError("Notion MCP catalog omitted identity")
        identity_exchange = await session.call(
            "notion-get-self",
            {},
            resource_kind="notion_mcp_identity",
            resource_id="self",
        )
        identity = notion_identity_v1(identity_exchange)
        self._validate_identity(identity.workspace_id, identity.user_id, identity.user_email)

        tool_access: dict[str, dict[str, JsonValue]] = {}
        if "notion-get-tool-access" in visible:
            access_exchange = await session.call(
                "notion-get-tool-access",
                {},
                resource_kind="notion_mcp_tool_access",
                resource_id="current",
            )
            tool_access = notion_tool_access_v1(access_exchange)
        coverage = {
            item.category: item
            for item in notion_capability_preview_v1(self._authority, catalog, tool_access)
        }
        coverage[NotionMcpCategory.IDENTITY] = NotionMcpCoverageV1(
            category=NotionMcpCategory.IDENTITY,
            disposition=NotionMcpCoverageDisposition.COMPLETE,
            tool_names=("notion-get-self",),
            item_count=1,
        )

        resources: dict[tuple[NotionMcpResourceKind, str], NotionMcpResourceReferenceV1] = {}
        sidebar_complete = await self._sidebar_seeds(session, visible, resources)
        for seed in self._authority.approved_seed_urls:
            reference = NotionMcpResourceReferenceV1(
                kind=NotionMcpResourceKind.PAGE,
                resource_id=notion_id_from_target_v1(seed),
                url=seed,
            )
            resources[(reference.kind, reference.resource_id)] = reference
        if sidebar_complete:
            disposition = (
                NotionMcpCoverageDisposition.BOUNDED_COMPLETE
                if self._authority.discovery_policy.ingest_recent
                else NotionMcpCoverageDisposition.COMPLETE
            )
            coverage[NotionMcpCategory.SIDEBAR] = NotionMcpCoverageV1(
                category=NotionMcpCategory.SIDEBAR,
                disposition=disposition,
                tool_names=tuple(
                    tool
                    for tool in _SIDEBAR_TOOLS
                    if tool in visible and self._sidebar_requested(tool)
                ),
                item_count=len(resources),
                documented_bound=1000 if disposition == "bounded_complete" else None,
            )

        snapshots, stable, truncation_complete = await self._fixed_point_fetch(
            session, visible, resources
        )
        page_count = sum(
            item.resource.kind in {NotionMcpResourceKind.PAGE, NotionMcpResourceKind.FOLDER}
            for item in snapshots.values()
        )
        page_complete = stable and truncation_complete
        page_reason = None if page_complete else "snapshot drift or unresolved page truncation"
        for category in (NotionMcpCategory.PAGES, NotionMcpCategory.PAGE_METADATA):
            coverage[category] = NotionMcpCoverageV1(
                category=category,
                disposition=(
                    NotionMcpCoverageDisposition.COMPLETE
                    if page_complete
                    else NotionMcpCoverageDisposition.INCOMPLETE
                ),
                tool_names=("notion-fetch",) if "notion-fetch" in visible else (),
                item_count=page_count,
                reason=page_reason,
            )
        database_count = sum(
            item.resource.kind
            in {
                NotionMcpResourceKind.DATABASE,
                NotionMcpResourceKind.DATA_SOURCE,
                NotionMcpResourceKind.VIEW,
            }
            for item in snapshots.values()
        )
        if "notion-fetch" in visible:
            coverage[NotionMcpCategory.DATABASES] = NotionMcpCoverageV1(
                category=NotionMcpCategory.DATABASES,
                disposition=(
                    NotionMcpCoverageDisposition.COMPLETE
                    if stable and truncation_complete
                    else NotionMcpCoverageDisposition.INCOMPLETE
                ),
                tool_names=("notion-fetch",),
                item_count=database_count,
                reason=None if stable and truncation_complete else page_reason,
            )

        surfaces = await collect_notion_mcp_surfaces_v1(
            session,
            catalog,
            tuple(resources.values()),
            self._authority.discovery_policy,
            self._authority.approved_connected_source_types,
        )
        for item in surfaces.coverage:
            coverage[item.category] = item

        exchanges = tuple(session.exchanges)
        manifest = NotionMcpCycleManifestV1(
            tenant_id=self._authority.tenant_id,
            source_instance_id=self._authority.source_instance_id,
            connector_installation_id=self._authority.connector_installation_id,
            installation_generation=self._authority.installation_generation,
            auth_profile=self._authority.auth_profile,
            workspace_id=identity.workspace_id,
            principal_id=identity.user_id,
            observed_at=observed_at,
            tool_catalog_digest=catalog.digest,
            exchange_digests=tuple(
                hashlib.sha256(exchange.serialize()).hexdigest() for exchange in exchanges
            ),
            resources=tuple(resources.values()),
            coverage=tuple(coverage.values()),
        )
        return NotionMcpRunResultV1(
            catalog=catalog,
            manifest=manifest,
            snapshots=tuple(snapshots.values()),
            observations=surfaces.observations,
            exchanges=exchanges,
        )

    def _validate_catalog(self, catalog: McpToolCatalogV1) -> None:
        expected = self._authority.mcp.expected_tool_profile_digest
        if (
            expected is not None
            and catalog.profile_digest(self._authority.mcp.allowed_tool_names) != expected
        ):
            raise McpIngestionError(
                "Notion MCP selected tool profile changed from approved version"
            )

    def _validate_identity(
        self, workspace_id: str, principal_id: str, principal_email: str | None
    ) -> None:
        if workspace_id != self._authority.expected_workspace_id:
            raise McpIngestionError("Notion MCP authorized an unexpected workspace")
        if self._authority.expected_principal_id is not None:
            if principal_id != self._authority.expected_principal_id:
                raise McpIngestionError("Notion MCP authorized an unexpected principal")
            if principal_email != self._authority.expected_principal_email:
                raise McpIngestionError("Notion MCP authorized an unexpected principal email")

    async def _sidebar_seeds(
        self,
        session: _NotionCallSession,
        visible: set[str],
        resources: dict[tuple[NotionMcpResourceKind, str], NotionMcpResourceReferenceV1],
    ) -> bool:
        requested = [
            tool
            for tool in _SIDEBAR_TOOLS
            if self._sidebar_requested(tool) and tool in visible
        ]
        if len(requested) != sum(self._sidebar_requested(tool) for tool in _SIDEBAR_TOOLS):
            return False
        for tool in requested:
            cursor: str | None = None
            seen_cursors: set[str] = set()
            while True:
                arguments: dict[str, object] = {"limit": 200}
                if cursor is not None:
                    arguments["cursor"] = cursor
                exchange = await session.call(
                    tool,
                    arguments,
                    resource_kind="notion_mcp_sidebar",
                    resource_id=f"{tool}/{cursor or 'first'}",
                )
                results, cursor, has_more = _paginated_results(exchange)
                for raw in results:
                    reference = notion_resource_reference_v1(raw)
                    resources[(reference.kind, reference.resource_id)] = reference
                if cursor is None:
                    if has_more:
                        raise McpIngestionError(
                            "Notion MCP sidebar indicated more pages without a cursor"
                        )
                    break
                if cursor in seen_cursors:
                    raise McpIngestionError("Notion MCP sidebar cursor repeated")
                seen_cursors.add(cursor)
        return True

    def _sidebar_requested(self, tool: str) -> bool:
        policy = self._authority.discovery_policy
        return {
            "notion-list-private-pages": policy.ingest_private_sidebar,
            "notion-list-shared-pages": policy.ingest_shared_sidebar,
            "notion-list-favorite-pages": policy.ingest_favorites,
            "notion-list-recent-pages": policy.ingest_recent,
        }[tool]

    async def _fixed_point_fetch(
        self,
        session: _NotionCallSession,
        visible: set[str],
        resources: dict[tuple[NotionMcpResourceKind, str], NotionMcpResourceReferenceV1],
    ) -> tuple[
        dict[tuple[NotionMcpResourceKind, str], NotionMcpPageSnapshotV1], bool, bool
    ]:
        if "notion-fetch" not in visible:
            return {}, False, False
        snapshots: dict[tuple[NotionMcpResourceKind, str], NotionMcpPageSnapshotV1] = {}
        pending: deque[NotionMcpResourceReferenceV1] = deque(resources.values())
        stable = False
        truncation_complete = True
        for _round in range(self._maximum_snapshot_rounds):
            while pending:
                reference = pending.popleft()
                key = (reference.kind, reference.resource_id)
                if key in snapshots:
                    continue
                snapshot = await self._fetch_snapshot(session, reference)
                actual_key = (snapshot.resource.kind, snapshot.resource.resource_id)
                if actual_key != key:
                    resources.pop(key, None)
                    snapshots.pop(key, None)
                snapshots[actual_key] = snapshot
                resources[actual_key] = snapshot.resource
                if snapshot.truncated:
                    if snapshot.unknown_block_count:
                        truncation_complete = False
                    for block_id in snapshot.unknown_block_ids:
                        block = NotionMcpResourceReferenceV1(
                            kind=NotionMcpResourceKind.BLOCK,
                            resource_id=block_id,
                            parent_id=snapshot.resource.resource_id,
                        )
                        block_key = (block.kind, block.resource_id)
                        if block_key not in resources:
                            resources[block_key] = block
                for disclosed in snapshot.disclosed_references:
                    disclosed_key = (disclosed.kind, disclosed.resource_id)
                    if disclosed_key not in resources:
                        if len(resources) >= self._authority.maximum_resources:
                            raise McpIngestionError(
                                "Notion MCP discovery exceeded its resource bound"
                            )
                        resources[disclosed_key] = disclosed
                        if disclosed.kind is NotionMcpResourceKind.BLOCK:
                            truncation_complete = False
                        else:
                            pending.append(disclosed)

            changed = False
            closing: dict[tuple[NotionMcpResourceKind, str], NotionMcpPageSnapshotV1] = {}
            for key, opening in sorted(snapshots.items(), key=lambda item: item[0]):
                if opening.resource.kind is NotionMcpResourceKind.BLOCK:
                    closing[key] = opening
                    continue
                value = await self._fetch_snapshot(session, opening.resource)
                closing_key = (value.resource.kind, value.resource.resource_id)
                closing[closing_key] = value
                if (
                    value.last_edited_at != opening.last_edited_at
                    or value.content_digest != opening.content_digest
                ):
                    changed = True
                if value.truncated:
                    if value.unknown_block_count:
                        truncation_complete = False
                    for block_id in value.unknown_block_ids:
                        block = NotionMcpResourceReferenceV1(
                            kind=NotionMcpResourceKind.BLOCK,
                            resource_id=block_id,
                            parent_id=value.resource.resource_id,
                        )
                        block_key = (block.kind, block.resource_id)
                        if block_key not in resources:
                            resources[block_key] = block
                for disclosed in value.disclosed_references:
                    disclosed_key = (disclosed.kind, disclosed.resource_id)
                    if disclosed_key not in resources:
                        resources[disclosed_key] = disclosed
                        if disclosed.kind is NotionMcpResourceKind.BLOCK:
                            truncation_complete = False
                        else:
                            pending.append(disclosed)
            snapshots = closing
            if not changed and not pending:
                stable = True
                break
        return snapshots, stable, truncation_complete

    async def _fetch_snapshot(
        self, session: _NotionCallSession, reference: NotionMcpResourceReferenceV1
    ) -> NotionMcpPageSnapshotV1:
        target = reference.url or reference.resource_id
        exchange = await session.call(
            "notion-fetch",
            {"id": target},
            resource_kind=f"notion_mcp_{reference.kind.value}",
            resource_id=reference.resource_id,
        )
        value = notion_result_object_v1(exchange, expected_tool="notion-fetch")
        resource = _fetched_reference(value, reference)
        content = _content(value)
        disclosed = notion_content_references_v1(content, parent_id=resource.resource_id)
        unknown_ids = _string_array(value.get("unknown_block_ids"), "unknown block IDs")
        unknown_count = value.get("unknown_block_count", len(unknown_ids))
        if type(unknown_count) is not int or unknown_count < 0:
            raise McpIngestionError("Notion MCP fetch returned malformed unknown block count")
        truncated = value.get("truncated", False)
        if type(truncated) is not bool:
            raise McpIngestionError("Notion MCP fetch returned malformed truncation state")
        return NotionMcpPageSnapshotV1(
            resource=resource,
            title=_optional_text(value.get("title")) or "",
            url=_optional_text(value.get("url")) or resource.url,
            path=_optional_text(value.get("path")),
            last_edited_at=_optional_text(value.get("page_last_edited_at")),
            icon=value.get("icon"),
            cover=value.get("cover"),
            content=content,
            content_digest=hashlib.sha256(content.encode()).hexdigest(),
            disclosed_references=disclosed,
            truncated=truncated,
            unknown_block_count=unknown_count,
            unknown_block_ids=unknown_ids,
        )


class _NotionCallSession:
    def __init__(
        self,
        authority: NotionMcpInstallationAuthorityV1,
        client: McpProtocolClient,
        observed_at: datetime,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
    ) -> None:
        self._authority = authority
        self._client = client
        self._observed_at = observed_at
        self._objects = objects
        self._broker = broker
        self.exchanges: list[McpCapturedExchangeV1] = []

    async def call(
        self,
        tool_name: str,
        arguments: dict[str, object],
        *,
        resource_kind: str,
        resource_id: str,
    ) -> McpCapturedExchangeV1:
        if len(self.exchanges) >= self._authority.maximum_calls:
            raise McpIngestionError("Notion MCP ingestion exceeded its call bound")
        json_arguments = cast(dict[str, JsonValue], arguments)
        generic = self._authority.mcp
        plan = McpToolCallPlanV1(
            capture_id=notion_mcp_capture_id_v1(
                generic,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=json_arguments,
                observed_at=self._observed_at,
                call_ordinal=len(self.exchanges),
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.notion",
            tool_name=tool_name,
            arguments=json_arguments,
            observed_at=self._observed_at,
        )
        for attempt in range(4):
            try:
                exchange = await execute_mcp_tool_call_v1(generic, plan, self._client)
                break
            except McpRateLimitError as error:
                if attempt == 3:
                    raise
                await asyncio.sleep(error.retry_after_seconds)
            except McpIngestionError as error:
                raise McpIngestionError(
                    f"Notion MCP read tool {tool_name!r} failed for {resource_kind!r}"
                ) from error
        capture_mcp_exchange_v1(
            generic,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        self.exchanges.append(exchange)
        return exchange


def _paginated_results(
    exchange: McpCapturedExchangeV1,
) -> tuple[tuple[dict[str, JsonValue], ...], str | None, bool]:
    value = notion_result_object_v1(exchange)
    candidates = [value]
    current = value
    for _ in range(4):
        nested = [
            current[key]
            for key in ("data", "result")
            if type(current.get(key)) is dict
        ]
        if not nested:
            break
        if len(nested) != 1:
            raise McpIngestionError("Notion MCP pagination wrapper is ambiguous")
        current = cast(dict[str, JsonValue], nested[0])
        candidates.append(current)
    result_candidates = [item for item in candidates if "results" in item]
    if len(result_candidates) != 1:
        raise McpIngestionError("Notion MCP paginated result omitted one results collection")
    raw_results = result_candidates[0].get("results")
    if type(raw_results) is not list:
        raise McpIngestionError("Notion MCP paginated result omitted results")
    if any(type(item) is not dict for item in raw_results):
        raise McpIngestionError("Notion MCP paginated result contains a non-object")
    cursors = [
        candidate[key]
        for candidate in candidates
        for key in ("nextCursor", "next_cursor", "cursor")
        if candidate.get(key) is not None
    ]
    if any(type(cursor) is not str or not cursor for cursor in cursors):
        raise McpIngestionError("Notion MCP result has a malformed cursor")
    typed_cursors = cast(list[str], cursors)
    if len(set(typed_cursors)) > 1:
        raise McpIngestionError("Notion MCP result has conflicting cursors")
    states = [
        candidate[key]
        for candidate in candidates
        for key in ("hasMore", "has_more")
        if candidate.get(key) is not None
    ]
    if any(type(state) is not bool for state in states) or len(set(states)) > 1:
        raise McpIngestionError("Notion MCP result has malformed continuation state")
    cursor = typed_cursors[0] if typed_cursors else None
    has_more = cast(bool, states[0]) if states else cursor is not None
    if not has_more and cursor is not None:
        raise McpIngestionError("Notion MCP returned a cursor after a terminal page")
    return tuple(cast(dict[str, JsonValue], item) for item in raw_results), cursor, has_more


def _fetched_reference(
    value: dict[str, JsonValue], fallback: NotionMcpResourceReferenceV1
) -> NotionMcpResourceReferenceV1:
    raw_id = value.get("id", fallback.resource_id)
    if type(raw_id) is not str or not raw_id:
        raise McpIngestionError("Notion MCP fetch omitted resource identity")
    raw_type = value.get("type")
    metadata = value.get("metadata")
    if raw_type is None and type(metadata) is dict:
        raw_type = metadata.get("type")
    aliases = {"data-source": "data_source", "saved_view": "view"}
    if type(raw_type) is str:
        raw_type = aliases.get(raw_type, raw_type)
    kind = fallback.kind
    if raw_type in {item.value for item in NotionMcpResourceKind}:
        kind = NotionMcpResourceKind(cast(str, raw_type))
    url = _optional_text(value.get("url")) or fallback.url
    return NotionMcpResourceReferenceV1(
        kind=kind,
        resource_id=raw_id,
        url=url,
        parent_id=fallback.parent_id,
    )


def _content(value: dict[str, JsonValue]) -> str:
    present = [value.get(key) for key in ("text", "content", "markdown") if key in value]
    if len(present) != 1 or type(present[0]) is not str:
        raise McpIngestionError("Notion MCP fetch did not return one Markdown content field")
    return present[0]


def _string_array(value: JsonValue | None, name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if type(value) is not list or any(type(item) is not str or not item for item in value):
        raise McpIngestionError(f"Notion MCP fetch returned malformed {name}")
    return tuple(cast(list[str], value))


def _optional_text(value: JsonValue | None) -> str | None:
    if value is None:
        return None
    if type(value) is not str:
        raise McpIngestionError("Notion MCP fetch returned malformed text metadata")
    return value
