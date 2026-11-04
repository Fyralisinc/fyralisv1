from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Protocol, cast

from pydantic import JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)

from .mcp_results import notion_result_object_v1
from .mcp_types import (
    NotionMcpCategory,
    NotionMcpCoverageDisposition,
    NotionMcpCoverageV1,
    NotionMcpDiscoveryPolicyV1,
    NotionMcpObservationV1,
    NotionMcpResourceKind,
    NotionMcpResourceReferenceV1,
    notion_observation_digest_v1,
)


class NotionMcpCallSession(Protocol):
    async def call(
        self,
        tool_name: str,
        arguments: dict[str, object],
        *,
        resource_kind: str,
        resource_id: str,
    ) -> McpCapturedExchangeV1: ...


@dataclass(frozen=True)
class NotionMcpSurfaceCollectionV1:
    observations: tuple[NotionMcpObservationV1, ...]
    coverage: tuple[NotionMcpCoverageV1, ...]


_GLOBAL_TOOLS: dict[NotionMcpCategory, tuple[str, ...]] = {
    NotionMcpCategory.DIRECTORY: (
        "notion-get-users",
        "notion-get-teams",
        "notion-get-groups",
    ),
    NotionMcpCategory.MEETING_NOTES: ("notion-query-meeting-notes",),
    NotionMcpCategory.SEARCH: ("notion-search", "notion-ai-search"),
    NotionMcpCategory.SKILLS_AND_AGENTS: (
        "notion-get-enabled-skills",
        "notion-search-agents",
        "notion-query-sessions",
    ),
}

_SCOPED_TOOLS: dict[NotionMcpCategory, tuple[str, ...]] = {
    NotionMcpCategory.DATABASE_ROWS: ("notion-query-data-sources",),
    NotionMcpCategory.COLLABORATION: (
        "notion-get-comments",
        "notion-get-suggested-edit",
    ),
    NotionMcpCategory.BACKLINKS: ("notion-list-page-backlinks",),
    NotionMcpCategory.VERSION_HISTORY: (
        "notion-get-version-changes",
        "notion-view-version",
    ),
    NotionMcpCategory.FILES: ("notion-get-file-download-urls",),
}

_ITEM_KEYS = (
    "results",
    "items",
    "users",
    "teams",
    "groups",
    "comments",
    "discussions",
    "backlinks",
    "versions",
    "meeting_notes",
    "files",
    "skills",
    "agents",
    "sessions",
    "events",
)

_BOUNDS = {
    "notion-list-recent-pages": 1000,
    "notion-get-groups": 100,
    "notion-get-enabled-skills": 50,
    "notion-search": 100,
    "notion-ai-search": 100,
}


async def collect_notion_mcp_surfaces_v1(
    session: NotionMcpCallSession,
    catalog: McpToolCatalogV1,
    resources: tuple[NotionMcpResourceReferenceV1, ...],
    policy: NotionMcpDiscoveryPolicyV1,
    approved_connected_source_types: tuple[str, ...],
) -> NotionMcpSurfaceCollectionV1:
    visible = {item.name: item for item in catalog.tools}
    observations: list[NotionMcpObservationV1] = []
    coverage: list[NotionMcpCoverageV1] = []
    for category, tools in _GLOBAL_TOOLS.items():
        if not _policy_requests(policy, category):
            continue
        selected = tuple(tool for tool in tools if tool in visible)
        if not selected:
            continue
        complete = True
        before = len(observations)
        for tool in selected:
            values, exhausted = await _enumerate(
                session, visible[tool].input_schema, tool, None, None
            )
            complete = complete and exhausted
            observations.extend(_observations(category, tool, values))
        coverage.append(_coverage(category, selected, observations[before:], complete))

    for category, tools in _SCOPED_TOOLS.items():
        if not _policy_requests(policy, category):
            continue
        selected = tuple(tool for tool in tools if tool in visible)
        if not selected:
            continue
        targets = _targets(category, resources)
        complete = bool(targets)
        before = len(observations)
        for target in targets:
            for tool in selected:
                values, exhausted = await _enumerate(
                    session, visible[tool].input_schema, tool, target, None
                )
                complete = complete and exhausted
                observations.extend(
                    _observations(category, tool, values, parent_id=target.resource_id)
                )
        if category is NotionMcpCategory.DATABASE_ROWS and complete:
            second = await _repeat_row_inventory(session, visible, selected, targets)
            first_rows = observations[before:]
            if _ordered_identity_digest(first_rows) != _ordered_identity_digest(second):
                raise McpIngestionError("Notion MCP row inventory changed between proof passes")
        coverage.append(_coverage(category, selected, observations[before:], complete))

    if policy.ingest_connected_sources and "notion-connector-search" in visible:
        tool = "notion-connector-search"
        start = len(observations)
        complete = True
        for source_type in approved_connected_source_types:
            values, exhausted = await _enumerate(
                session,
                visible[tool].input_schema,
                tool,
                None,
                source_type,
            )
            complete = complete and exhausted
            observations.extend(
                _observations(
                    NotionMcpCategory.CONNECTED_SOURCES,
                    tool,
                    values,
                    connected_source_type=source_type,
                )
            )
        coverage.append(
            _coverage(
                NotionMcpCategory.CONNECTED_SOURCES,
                (tool,),
                observations[start:],
                complete,
            )
        )
    return NotionMcpSurfaceCollectionV1(tuple(observations), tuple(coverage))


async def _repeat_row_inventory(
    session: NotionMcpCallSession,
    visible: dict[str, McpToolDefinitionV1],
    tools: tuple[str, ...],
    targets: tuple[NotionMcpResourceReferenceV1, ...],
) -> tuple[NotionMcpObservationV1, ...]:
    repeated: list[NotionMcpObservationV1] = []
    for target in targets:
        for tool in tools:
            schema = visible[tool].input_schema
            values, exhausted = await _enumerate(session, schema, tool, target, None)
            if not exhausted:
                return ()
            repeated.extend(
                _observations(
                    NotionMcpCategory.DATABASE_ROWS,
                    tool,
                    values,
                    parent_id=target.resource_id,
                )
            )
    return tuple(repeated)


async def _enumerate(
    session: NotionMcpCallSession,
    schema: dict[str, JsonValue],
    tool: str,
    target: NotionMcpResourceReferenceV1 | None,
    source_type: str | None,
) -> tuple[tuple[dict[str, JsonValue], ...], bool]:
    cursor: str | None = None
    seen: set[str] = set()
    values: list[dict[str, JsonValue]] = []
    while True:
        arguments = _arguments(schema, target, source_type, cursor)
        required = schema.get("required", [])
        if isinstance(required, list) and any(item not in arguments for item in required):
            return tuple(values), False
        try:
            exchange = await session.call(
                tool,
                arguments,
                resource_kind=f"notion_mcp_{tool.removeprefix('notion-')}",
                resource_id=(
                    target.resource_id if target is not None else source_type or "workspace"
                ),
            )
        except McpIngestionError:
            return tuple(values), False
        result, pagination_layers = _pagination_result(
            notion_result_object_v1(exchange, expected_tool=tool)
        )
        values.extend(_items(result))
        cursor = _cursor(pagination_layers)
        states = [
            layer[key]
            for layer in pagination_layers
            for key in ("has_more", "hasMore")
            if layer.get(key) is not None
        ]
        if any(type(state) is not bool for state in states) or len(set(states)) > 1:
            raise McpIngestionError(f"{tool} returned malformed continuation state")
        has_more = cast(bool, states[0]) if states else cursor is not None
        if not has_more and cursor is not None:
            raise McpIngestionError(f"{tool} returned a cursor after a terminal page")
        if cursor is None:
            return tuple(values), not has_more
        properties = schema.get("properties", {})
        if not isinstance(properties, dict) or not {"cursor", "start_cursor"} & set(properties):
            return tuple(values), False
        if cursor in seen:
            raise McpIngestionError(f"{tool} repeated a continuation cursor")
        seen.add(cursor)


def _arguments(
    schema: dict[str, JsonValue],
    target: NotionMcpResourceReferenceV1 | None,
    source_type: str | None,
    cursor: str | None,
) -> dict[str, object]:
    raw_properties = schema.get("properties")
    properties = raw_properties if isinstance(raw_properties, dict) else {}
    names = set(properties)
    arguments: dict[str, object] = {}
    if target is not None and "data" in names:
        data_source_url = target.url or f"collection://{target.resource_id}"
        data: dict[str, object] = {
            "mode": "rows",
            "data_source_url": data_source_url,
            "limit": 100,
        }
        data_schema = properties.get("data")
        data_properties: dict[str, JsonValue] = {}
        if isinstance(data_schema, dict):
            nested_properties = data_schema.get("properties")
            if isinstance(nested_properties, dict):
                data_properties = nested_properties
        if cursor is not None:
            nested_cursor = next(
                (item for item in ("cursor", "start_cursor") if item in data_properties),
                None,
            )
            if nested_cursor is not None:
                data[nested_cursor] = cursor
        arguments["data"] = data
    elif target is not None:
        candidates = (
            "data_source_id",
            "database_id",
            "page_id",
            "page",
            "id",
        )
        key = next((item for item in candidates if item in names), None)
        if key is not None:
            arguments[key] = target.resource_id
    if source_type is not None:
        key = next((item for item in ("source_type", "connector") if item in names), None)
        if key is not None:
            arguments[key] = source_type
    if "query" in names:
        arguments["query"] = ""
    if "scope" in names:
        arguments["scope"] = "workspace"
    if cursor is not None:
        key = next((item for item in ("cursor", "start_cursor") if item in names), None)
        if key is None:
            return arguments
        arguments[key] = cursor
    for key in ("page_size", "limit"):
        if key in names:
            arguments[key] = 100
            break
    return arguments


def _pagination_result(
    result: dict[str, JsonValue],
) -> tuple[dict[str, JsonValue], tuple[dict[str, JsonValue], ...]]:
    layers = [result]
    current = result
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
        layers.append(current)
    collections = [layer for layer in layers if any(key in layer for key in _ITEM_KEYS)]
    if len(collections) > 1:
        raise McpIngestionError("Notion MCP pagination wrapper has multiple item collections")
    return (collections[0] if collections else current), tuple(layers)


def _cursor(layers: tuple[dict[str, JsonValue], ...]) -> str | None:
    values = [
        layer[key]
        for layer in layers
        for key in ("nextCursor", "next_cursor", "cursor")
        if layer.get(key) is not None
    ]
    if any(type(value) is not str or not value for value in values):
        raise McpIngestionError("Notion MCP result has a malformed cursor")
    cursors = cast(list[str], values)
    if len(set(cursors)) > 1:
        raise McpIngestionError("Notion MCP result has conflicting cursors")
    return cursors[0] if cursors else None


def _items(result: dict[str, JsonValue]) -> tuple[dict[str, JsonValue], ...]:
    for key in _ITEM_KEYS:
        raw = result.get(key)
        if isinstance(raw, list):
            if not all(isinstance(item, dict) for item in raw):
                raise McpIngestionError("Notion MCP enumeration returned non-object items")
            return tuple(cast(dict[str, JsonValue], item) for item in raw)
    return (result,)


def _observations(
    category: NotionMcpCategory,
    tool: str,
    values: tuple[dict[str, JsonValue], ...],
    *,
    parent_id: str | None = None,
    connected_source_type: str | None = None,
) -> tuple[NotionMcpObservationV1, ...]:
    result: list[NotionMcpObservationV1] = []
    for value in values:
        stable_id = _stable_id(value)
        result.append(
            NotionMcpObservationV1(
                category=category,
                tool_name=tool,
                stable_id=stable_id,
                parent_id=parent_id,
                connected_source_type=connected_source_type,
                payload=value,
                semantic_digest=notion_observation_digest_v1(category, value),
            )
        )
    return tuple(result)


def _stable_id(value: dict[str, JsonValue]) -> str:
    for key in (
        "id",
        "page_id",
        "user_id",
        "discussion_id",
        "comment_id",
        "file_id",
        "session_id",
        "event_id",
    ):
        raw = value.get(key)
        if type(raw) is str and raw:
            return raw
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return f"observation:{hashlib.sha256(encoded).hexdigest()}"


def _targets(
    category: NotionMcpCategory,
    resources: tuple[NotionMcpResourceReferenceV1, ...],
) -> tuple[NotionMcpResourceReferenceV1, ...]:
    if category is NotionMcpCategory.DATABASE_ROWS:
        kinds = {NotionMcpResourceKind.DATABASE, NotionMcpResourceKind.DATA_SOURCE}
    else:
        kinds = {NotionMcpResourceKind.PAGE, NotionMcpResourceKind.FOLDER}
    return tuple(item for item in resources if item.kind in kinds)


def _coverage(
    category: NotionMcpCategory,
    tools: tuple[str, ...],
    observations: list[NotionMcpObservationV1] | tuple[NotionMcpObservationV1, ...],
    complete: bool,
) -> NotionMcpCoverageV1:
    bounds = [_BOUNDS[tool] for tool in tools if tool in _BOUNDS]
    disposition = (
        NotionMcpCoverageDisposition.BOUNDED_COMPLETE
        if complete and bounds
        else NotionMcpCoverageDisposition.COMPLETE
        if complete
        else NotionMcpCoverageDisposition.INCOMPLETE
    )
    return NotionMcpCoverageV1(
        category=category,
        disposition=disposition,
        tool_names=tools,
        item_count=len(observations),
        documented_bound=min(bounds) if bounds else None,
        reason=(
            None
            if complete
            else "Notion did not expose a complete callable enumeration for this category"
        ),
    )


def _ordered_identity_digest(
    observations: list[NotionMcpObservationV1] | tuple[NotionMcpObservationV1, ...],
) -> str:
    value = [item.stable_id for item in observations]
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def _policy_requests(
    policy: NotionMcpDiscoveryPolicyV1, category: NotionMcpCategory
) -> bool:
    return {
        NotionMcpCategory.DIRECTORY: True,
        NotionMcpCategory.DATABASE_ROWS: True,
        NotionMcpCategory.COLLABORATION: policy.ingest_comments,
        NotionMcpCategory.BACKLINKS: True,
        NotionMcpCategory.VERSION_HISTORY: policy.ingest_version_history,
        NotionMcpCategory.MEETING_NOTES: policy.ingest_meeting_notes,
        NotionMcpCategory.FILES: policy.ingest_files,
        NotionMcpCategory.SEARCH: True,
        NotionMcpCategory.SKILLS_AND_AGENTS: policy.ingest_skills_and_agents,
    }.get(category, False)
