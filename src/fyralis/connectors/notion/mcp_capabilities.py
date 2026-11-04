from __future__ import annotations

from collections.abc import Iterable

from pydantic import JsonValue

from fyralis.connectors.mcp import McpToolCatalogV1

from .mcp_types import (
    NotionMcpCategory,
    NotionMcpCoverageDisposition,
    NotionMcpCoverageV1,
    NotionMcpInstallationAuthorityV1,
)

_BASE_REQUIRED_TOOLS: dict[NotionMcpCategory, tuple[tuple[str, ...], ...]] = {
    NotionMcpCategory.IDENTITY: (("notion-get-self",),),
    NotionMcpCategory.PAGES: (("notion-fetch",),),
    NotionMcpCategory.PAGE_METADATA: (("notion-fetch",),),
    NotionMcpCategory.DATABASES: (("notion-fetch",),),
    NotionMcpCategory.DATABASE_ROWS: (("notion-query-data-sources", "notion-fetch"),),
    NotionMcpCategory.DIRECTORY: (
        ("notion-get-users", "notion-get-teams", "notion-get-groups"),
    ),
    NotionMcpCategory.COLLABORATION: (
        ("notion-get-comments", "notion-get-suggested-edit"),
        ("notion-get-comments",),
    ),
    NotionMcpCategory.BACKLINKS: (("notion-list-page-backlinks",),),
    NotionMcpCategory.VERSION_HISTORY: (
        ("notion-view-version", "notion-get-version-changes"),
    ),
    NotionMcpCategory.MEETING_NOTES: (("notion-query-meeting-notes",),),
    NotionMcpCategory.FILES: (("notion-fetch", "notion-get-file-download-urls"),),
    NotionMcpCategory.SEARCH: (("notion-search",), ("notion-ai-search",)),
    NotionMcpCategory.CONNECTED_SOURCES: (("notion-connector-search", "notion-fetch"),),
    NotionMcpCategory.SKILLS_AND_AGENTS: (
        (
            "notion-get-enabled-skills",
            "notion-download-skill",
            "notion-search-agents",
            "notion-query-sessions",
            "notion-list-session-events",
            "notion-read-session-event",
        ),
    ),
}


def notion_capability_preview_v1(
    authority: NotionMcpInstallationAuthorityV1,
    catalog: McpToolCatalogV1,
    tool_access: dict[str, dict[str, JsonValue]],
) -> tuple[NotionMcpCoverageV1, ...]:
    visible = {item.name for item in catalog.tools}
    coverage: list[NotionMcpCoverageV1] = []
    for category in NotionMcpCategory:
        if not _requested(authority, category):
            coverage.append(
                NotionMcpCoverageV1(
                    category=category,
                    disposition=NotionMcpCoverageDisposition.NOT_REQUESTED,
                    reason="installation policy excludes this category",
                )
            )
            continue
        alternatives = _alternatives(authority, category)
        selected = next(
            (candidate for candidate in alternatives if set(candidate) <= visible),
            None,
        )
        if selected is None:
            partial = _largest_visible(alternatives, visible)
            coverage.append(
                NotionMcpCoverageV1(
                    category=category,
                    disposition=NotionMcpCoverageDisposition.UNAVAILABLE,
                    tool_names=partial,
                    reason="required tools are absent from the live MCP catalog",
                )
            )
            continue
        access_disposition = _access_disposition(selected, tool_access)
        if access_disposition is not None:
            coverage.append(
                NotionMcpCoverageV1(
                    category=category,
                    disposition=access_disposition,
                    tool_names=selected,
                    reason="Notion reports that this tool set is not currently available",
                )
            )
            continue
        coverage.append(
            NotionMcpCoverageV1(
                category=category,
                disposition=NotionMcpCoverageDisposition.INCOMPLETE,
                tool_names=selected,
                reason="tools are available but the category has not been enumerated",
            )
        )
    return tuple(sorted(coverage, key=lambda item: item.category.value))


def _alternatives(
    authority: NotionMcpInstallationAuthorityV1, category: NotionMcpCategory
) -> tuple[tuple[str, ...], ...]:
    if category is NotionMcpCategory.SIDEBAR:
        tools: list[str] = []
        policy = authority.discovery_policy
        if policy.ingest_private_sidebar:
            tools.append("notion-list-private-pages")
        if policy.ingest_shared_sidebar:
            tools.append("notion-list-shared-pages")
        if policy.ingest_favorites:
            tools.append("notion-list-favorite-pages")
        if policy.ingest_recent:
            tools.append("notion-list-recent-pages")
        return (tuple(tools),)
    return _BASE_REQUIRED_TOOLS[category]


def _requested(
    authority: NotionMcpInstallationAuthorityV1, category: NotionMcpCategory
) -> bool:
    policy = authority.discovery_policy
    if category is NotionMcpCategory.COLLABORATION:
        return policy.ingest_comments
    if category is NotionMcpCategory.VERSION_HISTORY:
        return policy.ingest_version_history
    if category is NotionMcpCategory.MEETING_NOTES:
        return policy.ingest_meeting_notes
    if category is NotionMcpCategory.FILES:
        return policy.ingest_files
    if category is NotionMcpCategory.CONNECTED_SOURCES:
        return policy.ingest_connected_sources
    if category is NotionMcpCategory.SKILLS_AND_AGENTS:
        return policy.ingest_skills_and_agents
    if category is NotionMcpCategory.SIDEBAR:
        return any(
            (
                policy.ingest_private_sidebar,
                policy.ingest_shared_sidebar,
                policy.ingest_favorites,
                policy.ingest_recent,
            )
        )
    return True


def _largest_visible(
    alternatives: tuple[tuple[str, ...], ...], visible: set[str]
) -> tuple[str, ...]:
    candidates = [
        tuple(item for item in alternative if item in visible) for alternative in alternatives
    ]
    return max(candidates, key=len, default=())


def _access_disposition(
    tools: Iterable[str], tool_access: dict[str, dict[str, JsonValue]]
) -> NotionMcpCoverageDisposition | None:
    statuses = {
        _status(tool_access.get(_access_key(tool)))
        for tool in tools
        if tool_access.get(_access_key(tool)) is not None
    }
    if statuses & {"plan_required", "upgrade_required", "full_version_required"}:
        return NotionMcpCoverageDisposition.PLAN_REQUIRED
    if "not_enabled" in statuses:
        return NotionMcpCoverageDisposition.UNAVAILABLE
    return None


def _access_key(tool: str) -> str:
    if tool == "notion-ai-search":
        return "ai_search"
    if tool == "notion-connector-search":
        return "connector_search"
    return tool.removeprefix("notion-").replace("-", "_")


def _status(value: dict[str, JsonValue] | None) -> str | None:
    if value is None:
        return None
    status = value.get("status")
    return status if type(status) is str else None
