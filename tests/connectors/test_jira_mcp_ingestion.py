import asyncio
from datetime import UTC, datetime

import pytest

from fyralis.connectors.jira.mcp_ingestion import (
    JIRA_MCP_REQUIRED_TOOLS,
    JiraMcpContractError,
    JiraMcpIngestionRunner,
    JiraMcpProjectV1,
    jira_mcp_tool_arguments_v1,
    parse_jira_mcp_principal_v1,
    parse_jira_mcp_projects_v1,
    parse_jira_mcp_sites_v1,
)
from fyralis.connectors.mcp import (
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import FrozenClock


def _tool(name: str, required: tuple[str, ...] = ()) -> McpToolDefinitionV1:
    properties = {
        field: {"type": "string"}
        for field in (
            "cloudId",
            "issueIdOrKey",
            "jql",
            "maxResults",
            "nextPageToken",
        )
    }
    return McpToolDefinitionV1(
        name=name,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": list(required),
        },
        annotations={"readOnlyHint": True},
    )


def _catalog() -> McpToolCatalogV1:
    required = {
        "listJiraProjects": ("cloudId",),
        "searchJiraIssuesUsingJql": ("cloudId", "jql"),
        "listJiraIssueComments": ("cloudId", "issueIdOrKey"),
        "listJiraIssueChangelogs": ("cloudId", "issueIdOrKey"),
    }
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Atlassian MCP",
        server_version="2",
        tools=tuple(_tool(name, required.get(name, ())) for name in JIRA_MCP_REQUIRED_TOOLS),
    )


class _Client:
    def __init__(self, overrides: dict[str, object] | None = None) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []
        self.overrides = overrides or {}

    async def discover(self) -> McpToolCatalogV1:
        return _catalog()

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        self.calls.append((tool_name, arguments))
        values = {
            "atlassianUserInfo": {"accountId": "account-1", "displayName": "Jane Admin"},
            "getAccessibleAtlassianResources": [
                {"id": "cloud-1", "name": "Acme Jira", "url": "https://acme.atlassian.net"}
            ],
            "listJiraProjects": {
                "projects": [
                    {"id": "10001", "key": "ENG", "name": "Engineering", "type": "software"}
                ],
                "isLast": True,
            },
            "searchJiraIssuesUsingJql": {
                "issues": [
                    {
                        "id": "20001",
                        "key": "ENG-1",
                        "fields": {"project": {"id": "10001"}},
                    }
                ],
                "isLast": True,
            },
            "listJiraIssueComments": {
                "comments": [{"id": "30001"}],
                "isLast": True,
            },
            "listJiraIssueChangelogs": {
                "histories": [{"id": "40001"}],
                "isLast": True,
            },
        }
        value = self.overrides.get(tool_name, values[tool_name])
        return McpExecutionV1(
            catalog=_catalog(),
            result={"structuredContent": value},
            derived_structured_content=value,  # type: ignore[arg-type]
        )


def _authority() -> McpInstallationAuthorityV1:
    return McpInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-a",
        source_instance_id="jira-mcp:cloud-1",
        connector_installation_id="jira-mcp:cloud-1",
        installation_generation=1,
        source_type="jira",
        server_url="https://mcp.atlassian.com/v2/mcp?tools=all",
        credential_reference="secret://test/jira",
        allowed_tool_names=JIRA_MCP_REQUIRED_TOOLS,
    )


def test_parses_sites_and_projects_without_manual_identifiers() -> None:
    sites = parse_jira_mcp_sites_v1(
        [{"id": "cloud-1", "name": "Acme", "url": "https://acme.atlassian.net"}]
    )
    projects = parse_jira_mcp_projects_v1(
        {"projects": [{"id": "10001", "key": "ENG", "name": "Engineering"}]}
    )

    assert sites[0].cloud_id == "cloud-1"
    assert projects[0].project_key == "ENG"


def test_sparse_inventory_uses_authoritative_locator_labels() -> None:
    sites = parse_jira_mcp_sites_v1([{"id": "cloud-1", "url": "https://acme.atlassian.net"}])
    projects = parse_jira_mcp_projects_v1({"projects": [{"id": "10001", "key": "ENG"}]})

    assert sites[0].display_name == "https://acme.atlassian.net"
    assert projects[0].display_name == "ENG"


def test_parses_oauth_identity_profile_envelope() -> None:
    principal = parse_jira_mcp_principal_v1(
        {
            "profile": {
                "account_id": "account-oauth",
                "displayName": "OAuth Admin",
                "emailAddress": "admin@example.invalid",
            }
        }
    )

    assert principal.account_id == "account-oauth"
    assert principal.display_name == "OAuth Admin"


def test_sparse_oauth_identity_keeps_account_authority_without_a_display_name() -> None:
    principal = parse_jira_mcp_principal_v1({"profile": {"account_id": "account-service"}})

    assert principal.account_id == "account-service"
    assert principal.display_name == "Atlassian account"


def test_tool_arguments_reject_unqualified_required_schema_growth() -> None:
    definition = McpToolDefinitionV1(
        name="listJiraProjects",
        input_schema={
            "type": "object",
            "properties": {"cloudId": {"type": "string"}, "newRequired": {"type": "string"}},
            "required": ["cloudId", "newRequired"],
        },
    )

    with pytest.raises(JiraMcpContractError, match="unsupported required"):
        jira_mcp_tool_arguments_v1(definition, {"cloudId": "cloud-1"})


def test_runner_custodies_and_reports_issue_comment_and_changelog_observations() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    observations = []
    client = _Client()
    runner = JiraMcpIngestionRunner(
        _authority(),
        client,
        objects=objects,
        broker=broker,
        clock=FrozenClock(datetime(2026, 11, 4, 8, tzinfo=UTC)),
    )

    principal, sites = asyncio.run(runner.identity_and_sites())
    projects = asyncio.run(runner.projects(sites[0].cloud_id))
    result = asyncio.run(
        runner.ingest(
            cloud_id=sites[0].cloud_id,
            projects=(
                JiraMcpProjectV1(
                    project_id="10001",
                    project_key="ENG",
                    display_name="Engineering",
                ),
            ),
            include_comments=True,
            include_changelogs=True,
            observe=observations.append,
        )
    )

    assert principal.account_id == "account-1"
    assert projects[0].project_id == "10001"
    assert result.raw_captures == 3
    assert result.normalized_observations == 3
    assert result.canonical_candidates == 3
    assert broker.publish_count == 3
    assert {item.resource_kind for item in observations} >= {
        "jira_issue",
        "jira_issue_comment",
        "jira_issue_changelog",
    }
    child_arguments = {name: arguments for name, arguments in client.calls}
    assert child_arguments["listJiraIssueComments"]["maxResults"] == 100
    assert child_arguments["listJiraIssueChangelogs"]["maxResults"] == 50


def test_issue_without_project_id_fails_closed_after_raw_custody() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    client = _Client(
        {
            "searchJiraIssuesUsingJql": {
                "issues": [{"id": "20001", "key": "ENG-1", "fields": {}}],
                "isLast": True,
            }
        }
    )
    runner = JiraMcpIngestionRunner(
        _authority(),
        client,
        objects=objects,
        broker=broker,
        clock=FrozenClock(datetime(2026, 11, 4, 8, tzinfo=UTC)),
    )

    with pytest.raises(JiraMcpContractError, match="omitted Project ID"):
        asyncio.run(
            runner.ingest(
                cloud_id="cloud-1",
                projects=(
                    JiraMcpProjectV1(
                        project_id="10001",
                        project_key="ENG",
                        display_name="Engineering",
                    ),
                ),
                include_comments=False,
                include_changelogs=False,
                observe=lambda _item: None,
            )
        )

    assert objects.write_count == 1
    assert broker.publish_count == 1


@pytest.mark.parametrize(
    "page",
    [
        {"projects": [], "hasMore": True},
        {"projects": [], "nextCursor": "same", "nextPageToken": "different"},
    ],
)
def test_project_pagination_fails_closed_on_missing_or_conflicting_cursor(page: object) -> None:
    runner = JiraMcpIngestionRunner(
        _authority(),
        _Client({"listJiraProjects": page}),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )

    with pytest.raises(JiraMcpContractError, match="cursor"):
        asyncio.run(runner.projects("cloud-1"))


def test_repeated_issue_cursor_fails_closed() -> None:
    runner = JiraMcpIngestionRunner(
        _authority(),
        _Client(
            {
                "searchJiraIssuesUsingJql": {
                    "issues": [],
                    "hasMore": True,
                    "nextPageToken": "repeat",
                }
            }
        ),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )

    with pytest.raises(JiraMcpContractError, match=r"repeated.*cursor"):
        asyncio.run(
            runner.ingest(
                cloud_id="cloud-1",
                projects=(
                    JiraMcpProjectV1(
                        project_id="10001",
                        project_key="ENG",
                        display_name="Engineering",
                    ),
                ),
                include_comments=False,
                include_changelogs=False,
                observe=lambda _item: None,
            )
        )


def test_child_without_stable_id_is_not_fabricated_from_page_position() -> None:
    runner = JiraMcpIngestionRunner(
        _authority(),
        _Client(
            {
                "listJiraIssueComments": {
                    "comments": [{"body": "No provider identity"}],
                    "isLast": True,
                }
            }
        ),
        objects=InMemoryRawObjectStore(),
        broker=InMemoryRawBroker(),
    )

    with pytest.raises(JiraMcpContractError, match="stable child ID"):
        asyncio.run(
            runner.ingest(
                cloud_id="cloud-1",
                projects=(
                    JiraMcpProjectV1(
                        project_id="10001",
                        project_key="ENG",
                        display_name="Engineering",
                    ),
                ),
                include_comments=True,
                include_changelogs=False,
                observe=lambda _item: None,
            )
        )
