import asyncio
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from fyralis.app.jira_mcp_onboarding import (
    JIRA_MCP_CORE_SCOPES,
    JiraMcpOnboardingService,
    JiraMcpOnboardingSettingsV1,
    jira_mcp_vault_key_v1,
)
from fyralis.app.jira_mcp_onboarding_http import JiraMcpOnboardingHttpApp
from fyralis.connectors.jira.mcp_ingestion import (
    JIRA_MCP_REQUIRED_TOOLS,
    JiraMcpIngestionRunner,
)
from fyralis.connectors.mcp import (
    McpAuthorizationServerMetadataV1,
    McpExecutionV1,
    McpInstallationAuthorityV1,
    McpOAuthMetadataV1,
    McpProtectedResourceMetadataV1,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    McpToolDefinitionV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import FrozenClock, TenantId


class _Vault:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def put(self, key: str, value: SecretStr) -> None:
        self.values[key] = value.get_secret_value()

    def resolve(self, key: str) -> SecretStr:
        return SecretStr(self.values[key])


def _metadata() -> McpOAuthMetadataV1:
    return McpOAuthMetadataV1(
        protected_resource=McpProtectedResourceMetadataV1(
            resource="https://mcp.atlassian.test/v2/mcp",
            authorization_servers=("https://auth.atlassian.test/issuer",),
            scopes_supported=JIRA_MCP_CORE_SCOPES,
        ),
        authorization_server=McpAuthorizationServerMetadataV1(
            issuer="https://auth.atlassian.test/issuer",
            authorization_endpoint="https://auth.atlassian.test/authorize",
            token_endpoint="https://auth.atlassian.test/token",
            registration_endpoint="https://auth.atlassian.test/issuer/dcr/register",
            response_types_supported=("code",),
            grant_types_supported=("authorization_code", "refresh_token"),
            token_endpoint_auth_methods_supported=("none",),
            code_challenge_methods_supported=("S256",),
            scopes_supported=JIRA_MCP_CORE_SCOPES,
        ),
    )


def _catalog() -> McpToolCatalogV1:
    required = {
        "listJiraProjects": ("cloudId",),
        "searchJiraIssuesUsingJql": ("cloudId", "jql"),
        "listJiraIssueComments": ("cloudId", "issueIdOrKey"),
        "listJiraIssueChangelogs": ("cloudId", "issueIdOrKey"),
    }
    tools = []
    for name in JIRA_MCP_REQUIRED_TOOLS:
        fields = required.get(name, ())
        tools.append(
            McpToolDefinitionV1(
                name=name,
                input_schema={
                    "type": "object",
                    "properties": {
                        field: {"type": "string"}
                        for field in ("cloudId", "issueIdOrKey", "jql", "maxResults")
                    },
                    "required": list(fields),
                },
                annotations={"readOnlyHint": True},
            )
        )
    return McpToolCatalogV1(
        protocol_version="2025-11-25",
        server_name="Atlassian MCP",
        server_version="2",
        tools=tuple(tools),
    )


class _Client:
    async def discover(self) -> McpToolCatalogV1:
        return _catalog()

    async def execute(self, tool_name: str, arguments: dict[str, object]) -> McpExecutionV1:
        values = {
            "atlassianUserInfo": {"accountId": "account-1", "displayName": "Jane Admin"},
            "getAccessibleAtlassianResources": [
                {"id": "cloud-1", "name": "Acme Jira", "url": "https://acme.atlassian.net"}
            ],
            "listJiraProjects": {
                "projects": [
                    {"id": "10001", "key": "ENG", "name": "Engineering"},
                    {"id": "10002", "key": "OPS", "name": "Operations"},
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
            "listJiraIssueComments": {"comments": [{"id": "30001"}], "isLast": True},
            "listJiraIssueChangelogs": {"histories": [{"id": "40001"}], "isLast": True},
        }
        return McpExecutionV1(
            catalog=_catalog(),
            result={"structuredContent": values[tool_name]},
            derived_structured_content=values[tool_name],  # type: ignore[arg-type]
        )


def _settings(tmp_path: Path) -> JiraMcpOnboardingSettingsV1:
    return JiraMcpOnboardingSettingsV1(
        tenant_id=TenantId("tenant-acme"),
        tenant_display_name="Acme",
        tenant_admin_display_name="Jane",
        public_base_url="http://127.0.0.1:8788",
        mcp_server_url="https://mcp.atlassian.test/v2/mcp?tools=all",
        vault_path=tmp_path / "jira.gpg",
    )


def test_oauth_project_selection_starts_ingestion_and_updates_observations(tmp_path: Path) -> None:
    vault = _Vault()
    registrations = []

    async def runner_factory(authority, credential):
        assert credential.bearer_token.get_secret_value() == "access-token"
        return JiraMcpIngestionRunner(
            authority,
            _Client(),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            clock=FrozenClock(datetime(2026, 11, 4, 8, tzinfo=UTC)),
        )

    service = JiraMcpOnboardingService(
        _settings(tmp_path),
        vault,
        clock=FrozenClock(datetime(2026, 11, 4, 8, tzinfo=UTC)),
        state_factory=lambda: "one-time-state",
        verifier_factory=lambda: "v" * 64,
        metadata_discoverer=lambda _: _metadata(),
        register_client=lambda url, body: (
            registrations.append((url, body)) or {"client_id": "dcr-client"}
        ),
        token_exchange=lambda url, body: {
            "access_token": "access-token",
            "refresh_token": "refresh-token",
            "token_type": "Bearer",
            "scope": " ".join(JIRA_MCP_CORE_SCOPES),
        },
        runner_factory=runner_factory,
    )

    authorization = service.begin()
    query = parse_qs(urlsplit(authorization).query)
    assert query["state"] == ["one-time-state"]
    assert query["code_challenge_method"] == ["S256"]
    assert set(query["scope"][0].split()) == set(JIRA_MCP_CORE_SCOPES)
    assert registrations[0][1]["token_endpoint_auth_method"] == "none"

    ready = asyncio.run(service.complete(state="one-time-state", code="temporary-code"))
    assert ready.phase == "selecting_scope"
    assert len(ready.projects) == 2
    vault_key = jira_mcp_vault_key_v1("tenant-acme")
    assert vault.values[vault_key] == "access-token"
    assert vault.values[f"{vault_key}_REFRESH"] == "refresh-token"
    assert vault.values[f"{vault_key}_CLIENT_ID"] == "dcr-client"
    assert "access-token" not in ready.model_dump_json()

    service.activate(
        cloud_id="cloud-1",
        project_mode="selected",
        project_ids=("10001",),
        modules=("issues", "comments", "changelogs"),
        audience_confirmed=True,
        csrf_token=service.csrf_token,
    )
    completed = service.wait_for_ingestion()

    assert completed.phase == "connected"
    assert completed.selected_project_ids == ("10001",)
    assert completed.raw_captures == 3
    assert completed.normalized_observations == 3
    assert completed.canonical_candidates == 3
    assert {item.display_key for item in completed.recent} >= {"ENG-1"}


def test_http_landing_treats_viewer_as_tenant_admin(tmp_path: Path) -> None:
    service = JiraMcpOnboardingService(
        _settings(tmp_path),
        _Vault(),
        metadata_discoverer=lambda _: _metadata(),
    )
    response = JiraMcpOnboardingHttpApp(service).handle("GET", "/")

    assert response.status == 200
    rendered = response.body.decode()
    assert "Acme" in rendered
    assert "Jane · Admin" in rendered
    assert "Connect Jira" in rendered
    assert "No API token" in rendered


def test_setup_form_submits_required_issues_module(tmp_path: Path) -> None:
    vault = _Vault()

    async def runner_factory(
        authority: McpInstallationAuthorityV1, credential: McpRuntimeCredentialV1
    ) -> JiraMcpIngestionRunner:
        return JiraMcpIngestionRunner(
            authority,
            _Client(),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )

    service = JiraMcpOnboardingService(
        _settings(tmp_path),
        vault,
        state_factory=lambda: "state",
        verifier_factory=lambda: "v" * 64,
        metadata_discoverer=lambda _: _metadata(),
        register_client=lambda url, body: {"client_id": "client"},
        token_exchange=lambda url, body: {
            "access_token": "access",
            "token_type": "Bearer",
            "scope": " ".join(JIRA_MCP_CORE_SCOPES),
        },
        runner_factory=runner_factory,
    )
    service.begin()
    asyncio.run(service.complete(state="state", code="code"))

    rendered = JiraMcpOnboardingHttpApp(service).handle("GET", "/").body.decode()

    assert '<input type="hidden" name="modules" value="issues">' in rendered
    assert 'name=modules value="issues"' not in rendered


def test_stored_connection_resumes_without_another_oauth_exchange(tmp_path: Path) -> None:
    vault = _Vault()
    vault.values[jira_mcp_vault_key_v1("tenant-acme")] = "stored-access-token"

    async def runner_factory(
        authority: McpInstallationAuthorityV1, credential: McpRuntimeCredentialV1
    ) -> JiraMcpIngestionRunner:
        assert credential.bearer_token.get_secret_value() == "stored-access-token"
        return JiraMcpIngestionRunner(
            authority,
            _Client(),
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
        )

    service = JiraMcpOnboardingService(_settings(tmp_path), vault, runner_factory=runner_factory)

    resumed = asyncio.run(service.resume_stored_connection())

    assert resumed.phase == "selecting_scope"
    assert resumed.connection_id is not None
    assert {project.project_key for project in resumed.projects} == {"ENG", "OPS"}


def test_activation_validation_keeps_project_selection_recoverable(tmp_path: Path) -> None:
    service = JiraMcpOnboardingService(
        _settings(tmp_path),
        _Vault(),
        metadata_discoverer=lambda _: _metadata(),
    )
    service._snapshot = service.snapshot().model_copy(update={"phase": "selecting_scope"})

    service.fail("Jira data module selection is invalid")

    assert service.snapshot().phase == "selecting_scope"
    assert service.snapshot().failure == "Jira data module selection is invalid"


def test_pre_connection_failure_offers_a_fresh_oauth_attempt(tmp_path: Path) -> None:
    service = JiraMcpOnboardingService(
        _settings(tmp_path),
        _Vault(),
        metadata_discoverer=lambda _: _metadata(),
    )
    service.fail("Atlassian authorized the connection, but Jira MCP verification failed")

    response = JiraMcpOnboardingHttpApp(service).handle("GET", "/")

    assert response.status == 200
    rendered = response.body.decode()
    assert "Jira MCP verification failed" in rendered
    assert "Connect Jira" in rendered


def test_duplicate_callback_does_not_replace_an_existing_failure(tmp_path: Path) -> None:
    service = JiraMcpOnboardingService(
        _settings(tmp_path),
        _Vault(),
        metadata_discoverer=lambda _: _metadata(),
    )
    service.fail("Encrypted credential storage failed")

    response = JiraMcpOnboardingHttpApp(service).handle(
        "GET", "/oauth/atlassian/callback?state=already-used&code=replayed"
    )

    assert response.status == 303
    assert service.snapshot().failure == "Encrypted credential storage failed"
