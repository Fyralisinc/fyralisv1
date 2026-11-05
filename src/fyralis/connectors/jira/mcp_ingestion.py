from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Annotated, Literal, cast

from pydantic import AwareDatetime, Field, JsonValue

from fyralis.connectors.mcp import (
    McpCapturedExchangeV1,
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpProtocolClient,
    McpToolCallPlanV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
    capture_mcp_exchange_v1,
    execute_mcp_tool_call_v1,
    mcp_capture_id_v1,
)
from fyralis.connectors.runtime import RawBroker, RawObjectStore
from fyralis.foundation import Clock, Contract, SystemClock

NonBlank = Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]

JIRA_MCP_REQUIRED_TOOLS = (
    "atlassianUserInfo",
    "getAccessibleAtlassianResources",
    "listJiraIssueChangelogs",
    "listJiraIssueComments",
    "listJiraProjects",
    "searchJiraIssuesUsingJql",
)


class JiraMcpContractError(McpIngestionError):
    """A safe failure in a catalog-qualified Jira MCP result."""


class JiraMcpPrincipalV1(Contract):
    account_id: NonBlank
    display_name: NonBlank


class JiraMcpSiteV1(Contract):
    cloud_id: NonBlank
    display_name: NonBlank
    url: NonBlank


class JiraMcpProjectV1(Contract):
    project_id: NonBlank
    project_key: NonBlank
    display_name: NonBlank
    project_type: NonBlank = "software"


class JiraMcpObservationV1(Contract):
    stage: Literal["raw", "normalized", "canonical_candidate", "rejected"]
    resource_kind: NonBlank
    source_id: NonBlank
    display_key: str | None = None
    project_id: str | None = None
    observed_at: AwareDatetime
    reason: str | None = None


class JiraMcpIngestionSummaryV1(Contract):
    raw_captures: int = Field(ge=0)
    normalized_observations: int = Field(ge=0)
    canonical_candidates: int = Field(ge=0)
    rejected: int = Field(ge=0)


class JiraMcpToolBindingsV1(Contract):
    user_info: Literal["atlassianUserInfo"] = "atlassianUserInfo"
    resources: Literal["getAccessibleAtlassianResources"] = "getAccessibleAtlassianResources"
    projects: Literal["listJiraProjects"] = "listJiraProjects"
    issues: Literal["searchJiraIssuesUsingJql"] = "searchJiraIssuesUsingJql"
    comments: Literal["listJiraIssueComments"] = "listJiraIssueComments"
    changelogs: Literal["listJiraIssueChangelogs"] = "listJiraIssueChangelogs"


def jira_mcp_catalog_bindings_v1(catalog: McpToolCatalogV1) -> JiraMcpToolBindingsV1:
    tools = {tool.name: tool for tool in catalog.tools}
    missing = sorted(set(JIRA_MCP_REQUIRED_TOOLS) - set(tools))
    if missing:
        raise JiraMcpContractError("Jira MCP catalog omitted required read tools")
    for name in JIRA_MCP_REQUIRED_TOOLS:
        annotations = tools[name].annotations or {}
        if annotations.get("readOnlyHint") is False:
            raise JiraMcpContractError("Jira MCP read profile contains a non-read-only tool")
    return JiraMcpToolBindingsV1()


def jira_mcp_tool_arguments_v1(
    definition: McpToolDefinitionV1,
    values: Mapping[str, JsonValue],
) -> dict[str, JsonValue]:
    """Bind only catalog-declared fields and reject unknown required arguments."""

    schema = definition.input_schema
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    if type(properties) is not dict or type(required) is not list:
        raise JiraMcpContractError("Jira MCP tool input schema is malformed")
    if any(type(name) is not str for name in required):
        raise JiraMcpContractError("Jira MCP tool required fields are malformed")
    arguments = {name: value for name, value in values.items() if name in properties}
    missing = [name for name in cast(list[str], required) if name not in arguments]
    if missing:
        raise JiraMcpContractError("Jira MCP tool has an unsupported required argument")
    return arguments


def parse_jira_mcp_principal_v1(value: JsonValue | None) -> JiraMcpPrincipalV1:
    item = _identity_object(value)
    try:
        account_id = _first_string(item, ("accountId", "account_id", "id"), "account ID")
    except JiraMcpContractError as error:
        raise JiraMcpContractError(
            f"Jira MCP omitted account ID; response keys were {sorted(item)}"
        ) from error
    display_name = _optional_string(item, ("displayName", "display_name", "name"))
    return JiraMcpPrincipalV1(
        account_id=account_id,
        display_name=display_name or "Atlassian account",
    )


def _identity_object(value: JsonValue | None) -> dict[str, JsonValue]:
    item = _object(value, "authenticated user")
    if any(key in item for key in ("accountId", "account_id", "id")):
        return item
    for envelope in ("user", "profile", "data", "result"):
        nested = item.get(envelope)
        if type(nested) is dict and any(key in nested for key in ("accountId", "account_id", "id")):
            return nested
    return item


def parse_jira_mcp_sites_v1(value: JsonValue | None) -> tuple[JiraMcpSiteV1, ...]:
    items = _collection(value, ("resources", "sites", "values", "results"), "sites")
    sites: list[JiraMcpSiteV1] = []
    for raw in items:
        item = _object(raw, "site")
        url = _first_string(item, ("url",), "site URL")
        sites.append(
            JiraMcpSiteV1(
                cloud_id=_first_string(item, ("id", "cloudId", "cloud_id"), "cloud ID"),
                display_name=_optional_string(item, ("name", "displayName")) or url,
                url=url,
            )
        )
    if not sites:
        raise JiraMcpContractError("Atlassian MCP returned no accessible Jira site")
    return tuple(sorted(sites, key=lambda item: (item.display_name.casefold(), item.cloud_id)))


def parse_jira_mcp_projects_v1(value: JsonValue | None) -> tuple[JiraMcpProjectV1, ...]:
    items = _collection(value, ("projects", "values", "results"), "projects")
    projects: list[JiraMcpProjectV1] = []
    for raw in items:
        item = _object(raw, "Project")
        project_id = _first_string(item, ("id", "projectId"), "Project ID")
        project_key = _first_string(item, ("key", "projectKey"), "Project key")
        name = _optional_string(item, ("name", "displayName")) or project_key
        project_type = _optional_string(item, ("projectTypeKey", "projectType", "type"))
        projects.append(
            JiraMcpProjectV1(
                project_id=project_id,
                project_key=project_key,
                display_name=name,
                project_type=project_type or "software",
            )
        )
    return tuple(sorted(projects, key=lambda item: (item.display_name.casefold(), item.project_id)))


class JiraMcpIngestionRunner:
    """Small executable Jira MCP core: qualify, custody, parse and report observations."""

    def __init__(
        self,
        authority: McpInstallationAuthorityV1,
        client: McpProtocolClient,
        *,
        objects: RawObjectStore,
        broker: RawBroker,
        clock: Clock | None = None,
        max_pages: int = 1_000,
    ) -> None:
        if authority.source_type != "jira":
            raise ValueError("Jira MCP runner requires Jira authority")
        if max_pages < 1 or max_pages > 100_000:
            raise ValueError("Jira MCP page bound is invalid")
        self._authority = authority
        self._client = client
        self._objects = objects
        self._broker = broker
        self._clock = clock or SystemClock()
        self._max_pages = max_pages
        self._catalog: McpToolCatalogV1 | None = None

    async def identity_and_sites(self) -> tuple[JiraMcpPrincipalV1, tuple[JiraMcpSiteV1, ...]]:
        catalog = await self._qualified_catalog()
        principal_result = await self._custody(
            catalog,
            tool_name="atlassianUserInfo",
            resource_kind="jira_principal",
            resource_id="principal",
            values={},
        )
        resources_result = await self._custody(
            catalog,
            tool_name="getAccessibleAtlassianResources",
            resource_kind="jira_sites",
            resource_id="sites",
            values={},
        )
        return (
            parse_jira_mcp_principal_v1(principal_result.derived_structured_content),
            parse_jira_mcp_sites_v1(resources_result.derived_structured_content),
        )

    async def projects(self, cloud_id: str) -> tuple[JiraMcpProjectV1, ...]:
        catalog = await self._qualified_catalog()
        projects: dict[str, JiraMcpProjectV1] = {}
        cursor: str | None = None
        seen_cursors: set[str] = set()
        for _ in range(self._max_pages):
            values: dict[str, JsonValue] = {
                "cloudId": cloud_id,
                "maxResults": 100,
                "limit": 100,
            }
            if cursor is not None:
                values.update({"cursor": cursor, "nextPageToken": cursor, "startAt": cursor})
            result = await self._custody(
                catalog,
                tool_name="listJiraProjects",
                resource_kind="jira_projects",
                resource_id=f"site/{cloud_id}/projects/page/{len(seen_cursors)}",
                values=values,
            )
            for project in parse_jira_mcp_projects_v1(result.derived_structured_content):
                existing = projects.get(project.project_id)
                if existing is not None and existing != project:
                    raise JiraMcpContractError("Jira MCP Project identity changed during inventory")
                projects[project.project_id] = project
            cursor = _next_cursor(result.derived_structured_content)
            if cursor is None:
                return tuple(
                    sorted(projects.values(), key=lambda item: (item.display_name, item.project_id))
                )
            if cursor in seen_cursors:
                raise JiraMcpContractError("Jira MCP Project inventory repeated a cursor")
            seen_cursors.add(cursor)
        raise JiraMcpContractError("Jira MCP Project inventory exceeded the page bound")

    async def ingest(
        self,
        *,
        cloud_id: str,
        projects: tuple[JiraMcpProjectV1, ...],
        include_comments: bool,
        include_changelogs: bool,
        observe: Callable[[JiraMcpObservationV1], None],
    ) -> JiraMcpIngestionSummaryV1:
        if not projects:
            raise ValueError("Jira MCP ingestion requires at least one Project")
        catalog = await self._qualified_catalog()
        selected = {project.project_id: project for project in projects}
        counts = {"raw": 0, "normalized": 0, "canonical": 0, "rejected": 0}
        for project in projects:
            await self._ingest_project(
                catalog,
                cloud_id=cloud_id,
                project=project,
                selected_project_ids=frozenset(selected),
                include_comments=include_comments,
                include_changelogs=include_changelogs,
                observe=observe,
                counts=counts,
            )
        return JiraMcpIngestionSummaryV1(
            raw_captures=counts["raw"],
            normalized_observations=counts["normalized"],
            canonical_candidates=counts["canonical"],
            rejected=counts["rejected"],
        )

    async def _ingest_project(
        self,
        catalog: McpToolCatalogV1,
        *,
        cloud_id: str,
        project: JiraMcpProjectV1,
        selected_project_ids: frozenset[str],
        include_comments: bool,
        include_changelogs: bool,
        observe: Callable[[JiraMcpObservationV1], None],
        counts: dict[str, int],
    ) -> None:
        cursor: str | None = None
        seen_cursors: set[str] = set()
        for page in range(self._max_pages):
            values: dict[str, JsonValue] = {
                "cloudId": cloud_id,
                "jql": f'project = "{project.project_key}" ORDER BY updated ASC, id ASC',
                "maxResults": 50,
                "limit": 50,
                "fields": [
                    "assignee",
                    "created",
                    "description",
                    "issuetype",
                    "labels",
                    "priority",
                    "project",
                    "reporter",
                    "status",
                    "summary",
                    "updated",
                ],
            }
            if cursor is not None:
                values.update({"cursor": cursor, "nextPageToken": cursor, "startAt": cursor})
            exchange = await self._custody(
                catalog,
                tool_name="searchJiraIssuesUsingJql",
                resource_kind="jira_project_issues",
                resource_id=f"project/{project.project_id}/page/{page}",
                values=values,
            )
            counts["raw"] += 1
            observe(
                _observation(
                    "raw",
                    "jira_project_issues",
                    project.project_id,
                    project,
                    observed_at=self._clock.now(),
                )
            )
            issues = _issue_records(exchange.derived_structured_content)
            for issue in issues:
                issue_id = _first_string(issue, ("id", "issueId"), "issue ID")
                issue_key = _first_string(issue, ("key", "issueKey"), "issue key")
                returned_project = _issue_project_id(issue)
                if returned_project not in selected_project_ids:
                    counts["rejected"] += 1
                    observe(
                        JiraMcpObservationV1(
                            stage="rejected",
                            resource_kind="jira_issue",
                            source_id=issue_id,
                            display_key=issue_key,
                            project_id=returned_project,
                            observed_at=self._clock.now(),
                            reason="Project outside selected authority",
                        )
                    )
                    continue
                if returned_project != project.project_id:
                    raise JiraMcpContractError("Jira issue escaped its Project inventory call")
                counts["normalized"] += 1
                counts["canonical"] += 1
                observe(
                    JiraMcpObservationV1(
                        stage="normalized",
                        resource_kind="jira_issue",
                        source_id=issue_id,
                        display_key=issue_key,
                        project_id=project.project_id,
                        observed_at=self._clock.now(),
                    )
                )
                observe(
                    JiraMcpObservationV1(
                        stage="canonical_candidate",
                        resource_kind="jira_issue",
                        source_id=issue_id,
                        display_key=issue_key,
                        project_id=project.project_id,
                        observed_at=self._clock.now(),
                    )
                )
                if include_comments:
                    await self._ingest_children(
                        catalog,
                        cloud_id=cloud_id,
                        project=project,
                        issue_id=issue_id,
                        issue_key=issue_key,
                        tool_name="listJiraIssueComments",
                        collection_names=("comments", "values", "results"),
                        resource_kind="jira_issue_comment",
                        observe=observe,
                        counts=counts,
                    )
                if include_changelogs:
                    await self._ingest_children(
                        catalog,
                        cloud_id=cloud_id,
                        project=project,
                        issue_id=issue_id,
                        issue_key=issue_key,
                        tool_name="listJiraIssueChangelogs",
                        collection_names=("changelogs", "histories", "values", "results"),
                        resource_kind="jira_issue_changelog",
                        observe=observe,
                        counts=counts,
                    )
            cursor = _next_cursor(exchange.derived_structured_content)
            if cursor is None:
                return
            if cursor in seen_cursors:
                raise JiraMcpContractError("Jira MCP issue inventory repeated a cursor")
            seen_cursors.add(cursor)
        raise JiraMcpContractError("Jira MCP issue inventory exceeded the page bound")

    async def _ingest_children(
        self,
        catalog: McpToolCatalogV1,
        *,
        cloud_id: str,
        project: JiraMcpProjectV1,
        issue_id: str,
        issue_key: str,
        tool_name: str,
        collection_names: tuple[str, ...],
        resource_kind: str,
        observe: Callable[[JiraMcpObservationV1], None],
        counts: dict[str, int],
    ) -> None:
        cursor: str | None = None
        seen_cursors: set[str] = set()
        for page in range(self._max_pages):
            values: dict[str, JsonValue] = {
                "cloudId": cloud_id,
                "issueId": issue_id,
                "issueKey": issue_key,
                "issueIdOrKey": issue_key,
                "maxResults": 50 if tool_name == "listJiraIssueChangelogs" else 100,
                "limit": 100,
                "startAt": 0,
            }
            if cursor is not None:
                values.update({"cursor": cursor, "nextPageToken": cursor, "startAt": cursor})
            exchange = await self._custody(
                catalog,
                tool_name=tool_name,
                resource_kind=resource_kind,
                resource_id=f"project/{project.project_id}/issue/{issue_id}/page/{page}",
                values=values,
            )
            counts["raw"] += 1
            observe(
                _observation(
                    "raw",
                    resource_kind,
                    issue_id,
                    project,
                    issue_key,
                    observed_at=self._clock.now(),
                )
            )
            children = _collection(
                exchange.derived_structured_content, collection_names, resource_kind
            )
            for raw in children:
                item = _object(raw, resource_kind)
                child_id = _first_string(item, ("id", "historyId"), "stable child ID")
                counts["normalized"] += 1
                counts["canonical"] += 1
                observe(
                    JiraMcpObservationV1(
                        stage="normalized",
                        resource_kind=resource_kind,
                        source_id=child_id,
                        display_key=issue_key,
                        project_id=project.project_id,
                        observed_at=self._clock.now(),
                    )
                )
                observe(
                    JiraMcpObservationV1(
                        stage="canonical_candidate",
                        resource_kind=resource_kind,
                        source_id=child_id,
                        display_key=issue_key,
                        project_id=project.project_id,
                        observed_at=self._clock.now(),
                    )
                )
            cursor = _next_cursor(exchange.derived_structured_content)
            if cursor is None:
                return
            if cursor in seen_cursors:
                raise JiraMcpContractError("Jira MCP child inventory repeated a cursor")
            seen_cursors.add(cursor)
        raise JiraMcpContractError("Jira MCP child inventory exceeded the page bound")

    async def _qualified_catalog(self) -> McpToolCatalogV1:
        if self._catalog is not None:
            return self._catalog
        catalog = await self._client.discover()
        jira_mcp_catalog_bindings_v1(catalog)
        profile = catalog.profile_digest(self._authority.allowed_tool_names)
        if (
            self._authority.expected_tool_profile_digest is not None
            and profile != self._authority.expected_tool_profile_digest
        ):
            raise JiraMcpContractError("Jira MCP selected tool profile changed")
        self._catalog = catalog
        return catalog

    async def _custody(
        self,
        catalog: McpToolCatalogV1,
        *,
        tool_name: str,
        resource_kind: str,
        resource_id: str,
        values: Mapping[str, JsonValue],
    ) -> McpCapturedExchangeV1:
        definition = _tool(catalog, tool_name)
        arguments = jira_mcp_tool_arguments_v1(definition, values)
        observed_at = self._clock.now()
        plan = McpToolCallPlanV1(
            capture_id=mcp_capture_id_v1(
                self._authority,
                resource_kind=resource_kind,
                resource_id=resource_id,
                tool_name=tool_name,
                arguments=arguments,
                observed_at=observed_at,
            ),
            resource_kind=resource_kind,
            resource_id=resource_id,
            raw_stream_name="fyralis.v1.raw.jira",
            tool_name=tool_name,
            arguments=arguments,
            observed_at=observed_at,
        )
        exchange = await execute_mcp_tool_call_v1(self._authority, plan, self._client)
        capture_mcp_exchange_v1(
            self._authority,
            plan,
            exchange,
            objects=self._objects,
            broker=self._broker,
        )
        return exchange


def _tool(catalog: McpToolCatalogV1, name: str) -> McpToolDefinitionV1:
    tools = [tool for tool in catalog.tools if tool.name == name]
    if len(tools) != 1:
        raise JiraMcpContractError("Jira MCP catalog tool is absent or ambiguous")
    return tools[0]


def _observation(
    stage: Literal["raw", "normalized", "canonical_candidate", "rejected"],
    resource_kind: str,
    source_id: str,
    project: JiraMcpProjectV1,
    display_key: str | None = None,
    *,
    observed_at: datetime | None = None,
) -> JiraMcpObservationV1:
    return JiraMcpObservationV1(
        stage=stage,
        resource_kind=resource_kind,
        source_id=source_id,
        display_key=display_key or project.project_key,
        project_id=project.project_id,
        observed_at=observed_at or SystemClock().now(),
    )


def _object(value: object, label: str) -> dict[str, JsonValue]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise JiraMcpContractError(f"Jira MCP returned malformed {label}")
    return cast(dict[str, JsonValue], value)


def _collection(value: object, names: tuple[str, ...], label: str) -> list[JsonValue]:
    if type(value) is list:
        return cast(list[JsonValue], value)
    item = _object(value, label)
    for name in names:
        candidate = item.get(name)
        if type(candidate) is list:
            return candidate
    data = item.get("data")
    if type(data) is dict:
        return _collection(cast(JsonValue, data), names, label)
    raise JiraMcpContractError(f"Jira MCP returned malformed {label} collection")


def _issue_records(value: object) -> list[dict[str, JsonValue]]:
    return [
        _object(item, "issue")
        for item in _collection(value, ("issues", "values", "results"), "issues")
    ]


def _issue_project_id(issue: dict[str, JsonValue]) -> str:
    fields = issue.get("fields")
    if type(fields) is not dict:
        raise JiraMcpContractError("Jira issue omitted Project ID")
    project = fields.get("project")
    if type(project) is not dict:
        raise JiraMcpContractError("Jira issue omitted Project ID")
    project_id = _optional_string(project, ("id", "projectId"))
    if project_id is None:
        raise JiraMcpContractError("Jira issue omitted Project ID")
    return project_id


def _next_cursor(value: object) -> str | None:
    if type(value) is not dict:
        raise JiraMcpContractError("Jira MCP returned malformed pagination state")
    item = cast(dict[str, JsonValue], value)
    layers = [item]
    data = item.get("data")
    if type(data) is dict:
        layers.append(data)
    is_last_values = [layer["isLast"] for layer in layers if layer.get("isLast") is not None]
    has_more_values = [layer["hasMore"] for layer in layers if layer.get("hasMore") is not None]
    if any(type(value) is not bool for value in is_last_values):
        raise JiraMcpContractError("Jira MCP returned malformed pagination state")
    if any(type(value) is not bool for value in has_more_values):
        raise JiraMcpContractError("Jira MCP returned malformed pagination state")
    if len(set(is_last_values)) > 1 or len(set(has_more_values)) > 1:
        raise JiraMcpContractError("Jira MCP returned conflicting pagination state")
    is_last = cast(bool, is_last_values[0]) if is_last_values else None
    has_more = cast(bool, has_more_values[0]) if has_more_values else None
    if is_last is True and has_more is True:
        raise JiraMcpContractError("Jira MCP returned conflicting pagination state")
    cursors = [cursor for layer in layers if (cursor := _explicit_cursor(layer)) is not None]
    if len(set(cursors)) > 1:
        raise JiraMcpContractError("Jira MCP returned conflicting pagination cursors")
    cursor = cursors[0] if cursors else None
    if is_last is True or has_more is False:
        if cursor is not None:
            raise JiraMcpContractError("Jira MCP returned a cursor after a terminal page")
        return None
    if cursor is not None:
        return cursor
    pagination = layers[-1]
    start = pagination.get("startAt")
    maximum = pagination.get("maxResults")
    total = pagination.get("total")
    if all(type(number) is int and number >= 0 for number in (start, maximum, total)):
        assert isinstance(start, int) and isinstance(maximum, int) and isinstance(total, int)
        following = start + maximum
        return str(following) if following < total else None
    if is_last is False or has_more is True:
        raise JiraMcpContractError("Jira MCP indicated more pages without a cursor")
    return None


def _explicit_cursor(item: dict[str, JsonValue]) -> str | None:
    present = [
        item[name]
        for name in ("nextPageToken", "nextCursor", "cursor")
        if item.get(name) is not None
    ]
    if any(type(value) is not str or not value for value in present):
        raise JiraMcpContractError("Jira MCP returned a malformed pagination cursor")
    cursors = cast(list[str], present)
    if len(set(cursors)) > 1:
        raise JiraMcpContractError("Jira MCP returned conflicting pagination cursors")
    return cursors[0] if cursors else None


def _first_string(value: dict[str, JsonValue], names: tuple[str, ...], label: str) -> str:
    found = _optional_string(value, names)
    if found is None:
        raise JiraMcpContractError(f"Jira MCP omitted {label}")
    return found


def _optional_string(value: dict[str, JsonValue], names: tuple[str, ...]) -> str | None:
    for name in names:
        candidate = value.get(name)
        if type(candidate) in {str, int} and str(candidate).strip():
            return str(candidate)
    return None


def compact_jira_mcp_result_v1(value: JsonValue | None) -> bytes:
    """Stable derived bytes for adapter fixtures; exact MCP exchange remains the custody truth."""

    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


__all__ = [
    "JIRA_MCP_REQUIRED_TOOLS",
    "JiraMcpContractError",
    "JiraMcpIngestionRunner",
    "JiraMcpIngestionSummaryV1",
    "JiraMcpObservationV1",
    "JiraMcpPrincipalV1",
    "JiraMcpProjectV1",
    "JiraMcpSiteV1",
    "JiraMcpToolBindingsV1",
    "compact_jira_mcp_result_v1",
    "jira_mcp_catalog_bindings_v1",
    "jira_mcp_tool_arguments_v1",
    "parse_jira_mcp_principal_v1",
    "parse_jira_mcp_projects_v1",
    "parse_jira_mcp_sites_v1",
]
