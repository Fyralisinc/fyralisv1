import asyncio
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from pydantic import SecretStr

from fyralis.app.slack_mcp_onboarding import (
    SLACK_MCP_INGESTION_SCOPES,
    SlackMcpOnboardingService,
    SlackMcpOnboardingSettingsV1,
    slack_mcp_vault_key_v1,
)
from fyralis.app.slack_mcp_runtime import (
    LocalSlackMcpConfigV1,
    LocalSlackMcpVaultCredentialV1,
    resolve_local_slack_mcp_token_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.connectors.mcp.oauth import (
    McpAuthorizationServerMetadataV1,
    McpOAuthMetadataV1,
    McpProtectedResourceMetadataV1,
)
from fyralis.connectors.mcp.types import McpToolCatalogV1, McpToolDefinitionV1
from fyralis.connectors.slack import (
    SlackDiscoveredConversationV1,
    SlackDiscoveryResultV1,
)
from fyralis.foundation import FrozenClock, TenantId


class FakeVault:
    def __init__(self) -> None:
        self.tokens: dict[str, str] = {}

    def put(self, key: str, value: SecretStr) -> None:
        self.tokens[key] = value.get_secret_value()

    def resolve(self, key: str) -> SecretStr:
        return SecretStr(self.tokens[key])


def _metadata() -> McpOAuthMetadataV1:
    scopes = tuple(sorted(SLACK_MCP_INGESTION_SCOPES))
    return McpOAuthMetadataV1(
        protected_resource=McpProtectedResourceMetadataV1(
            resource="https://mcp.slack.test",
            authorization_servers=("https://mcp.slack.test",),
            bearer_methods_supported=("header",),
            scopes_supported=scopes,
        ),
        authorization_server=McpAuthorizationServerMetadataV1(
            issuer="https://mcp.slack.test",
            authorization_endpoint="https://slack.test/oauth/v2_user/authorize",
            token_endpoint="https://slack.test/api/oauth.v2.user.access",
            response_types_supported=("code",),
            grant_types_supported=("authorization_code", "refresh_token"),
            token_endpoint_auth_methods_supported=("client_secret_post",),
            code_challenge_methods_supported=("S256",),
            scopes_supported=scopes,
        ),
    )


def _settings(tmp_path: Path) -> SlackMcpOnboardingSettingsV1:
    return SlackMcpOnboardingSettingsV1(
        tenant_id=TenantId("tenant-acme"),
        public_base_url="http://127.0.0.1:8787",
        slack_client_id="client-1",
        slack_client_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_TEST_SLACK_CLIENT_SECRET"
        ),
        mcp_server_url="https://mcp.slack.test/mcp",
        slack_api_origin="https://slack.test",
        vault_path=tmp_path / "credentials.gpg",
        handoff_configuration_path=tmp_path / "slack-mcp-ingestion.json",
    )


def test_oauth_flow_validates_catalog_and_channel_inventory_before_vaulting_token(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FYRALIS_TEST_SLACK_CLIENT_SECRET", "client-secret")
    vault = FakeVault()
    exchange: list[tuple[str, bytes]] = []
    catalog_tokens: list[str] = []
    inventory_tokens: list[str] = []

    def token_exchange(url: str, body: bytes) -> dict[str, object]:
        exchange.append((url, body))
        return {
            "ok": True,
            "access_token": "xoxb-synthetic-bot-token",
            "token_type": "bot",
            "scope": "commands",
            "team": {"id": "T-ACME"},
            "authed_user": {
                "id": "U-JANE",
                "access_token": "xoxp-synthetic-user-token",
                "token_type": "user",
                "scope": ",".join(SLACK_MCP_INGESTION_SCOPES),
            },
        }

    async def catalog_reader(authority, credential) -> McpToolCatalogV1:
        assert authority.credential_reference.startswith("secret://trial-vault/")
        catalog_tokens.append(credential.bearer_token.get_secret_value())
        return McpToolCatalogV1(
            protocol_version="2025-06-18",
            server_name="Slack MCP",
            server_version="1.0.0",
            tools=(
                McpToolDefinitionV1(
                    name="slack_read_channel",
                    input_schema={
                        "type": "object",
                        "properties": {"channel_id": {"type": "string"}},
                    },
                ),
                McpToolDefinitionV1(
                    name="slack_read_thread",
                    input_schema={
                        "type": "object",
                        "properties": {
                            "channel_id": {"type": "string"},
                            "message_ts": {"type": "string"},
                        },
                    },
                ),
            ),
        )

    def inventory_reader(token: SecretStr) -> SlackDiscoveryResultV1:
        inventory_tokens.append(token.get_secret_value())
        return SlackDiscoveryResultV1(
            workspace_id="T-ACME",
            workspace_name="Acme",
            authorizing_user_id="U-JANE",
            conversations=(
                SlackDiscoveredConversationV1(
                    conversation_id="C-PUBLIC",
                    display_name="general",
                    kind="public_channel",
                    is_member=True,
                ),
                SlackDiscoveredConversationV1(
                    conversation_id="C-PRIVATE",
                    display_name="leadership",
                    kind="private_channel",
                    is_member=True,
                ),
            ),
        )

    service = SlackMcpOnboardingService(
        _settings(tmp_path),
        vault,  # type: ignore[arg-type]
        clock=FrozenClock(datetime(2026, 11, 4, tzinfo=UTC)),
        state_factory=lambda: "one-time-state",
        metadata_discoverer=lambda _: _metadata(),
        token_exchange=token_exchange,
        catalog_reader=catalog_reader,
        inventory_reader=inventory_reader,
    )

    authorization = service.begin()
    parsed = urlsplit(authorization)
    query = parse_qs(parsed.query)
    assert parsed.path == "/oauth/v2_user/authorize"
    assert query["state"] == ["one-time-state"]
    assert set(query["scope"][0].split(",")) == set(SLACK_MCP_INGESTION_SCOPES)
    assert all("im:" not in scope and "mpim:" not in scope for scope in query["scope"])

    snapshot = asyncio.run(service.complete(state="one-time-state", code="temporary-code"))

    assert exchange[0][0].endswith("oauth.v2.user.access")
    posted = parse_qs(exchange[0][1].decode())
    assert posted["client_secret"] == ["client-secret"]
    key = slack_mcp_vault_key_v1("tenant-acme")
    assert vault.tokens[key] == "xoxp-synthetic-user-token"
    assert catalog_tokens == ["xoxp-synthetic-user-token"]
    assert inventory_tokens == ["xoxp-synthetic-user-token"]
    assert snapshot.phase == "connected"
    assert snapshot.channel_count == 2
    assert snapshot.public_channel_count == 1
    assert snapshot.private_channel_count == 1
    assert snapshot.mcp_catalog_digest is not None
    assert "xoxp" not in snapshot.model_dump_json()
    handoff = (tmp_path / "slack-mcp-ingestion.json").read_text()
    assert "xoxp" not in handoff
    assert '"token_environment_variable":null' in handoff
    assert '"token_vault"' in handoff


def test_http_ui_starts_oauth_and_renders_connected_status() -> None:
    from fyralis.app.slack_mcp_onboarding_http import SlackMcpOnboardingHttpApp

    class FakeService:
        def __init__(self) -> None:
            from fyralis.app.slack_mcp_onboarding import SlackMcpOnboardingSnapshotV1

            self.value = SlackMcpOnboardingSnapshotV1(tenant_id=TenantId("tenant-acme"))

        def begin(self) -> str:
            return "https://slack.test/oauth/v2_user/authorize?state=one-time"

        async def complete(self, *, state: str, code: str):
            from fyralis.app.slack_mcp_onboarding import SlackMcpOnboardingSnapshotV1

            assert (state, code) == ("one-time", "temporary-code")
            self.value = SlackMcpOnboardingSnapshotV1(
                phase="connected",
                tenant_id=TenantId("tenant-acme"),
                workspace_id="T-ACME",
                workspace_name="Acme <Secure>",
                authorizing_user_id="U-JANE",
                channel_count=2,
                public_channel_count=1,
                private_channel_count=1,
                mcp_server_name="Slack MCP",
                mcp_server_version="1.0.0",
                mcp_catalog_digest="a" * 64,
                discovered_tool_count=2,
                credential_reference="secret://trial-vault/tenant-acme/slack/user-token",
            )
            return self.value

        def fail(self, message: str = "failed") -> None:
            raise AssertionError(message)

        def snapshot(self):
            return self.value

    service = FakeService()
    app = SlackMcpOnboardingHttpApp(service)  # type: ignore[arg-type]
    page = app.handle("GET", "/")
    assert page.status == 200
    assert b"Connect Slack" in page.body
    start = app.handle("GET", "/oauth/slack/start")
    assert start.status == 200
    assert b"Continue to Slack" in start.body
    assert b"https://slack.test/" in start.body
    callback = app.handle("GET", "/oauth/slack/callback?state=one-time&code=temporary-code")
    assert callback.status == 303
    connected = app.handle("GET", "/").body.decode()
    assert "Connected" in connected
    assert "Acme &lt;Secure&gt;" in connected
    assert "tenant vault" in connected


def test_ingestion_runtime_resolves_the_oauth_vault_reference(monkeypatch, tmp_path: Path) -> None:
    class Stored:
        def resolve(self, key: str) -> SecretStr:
            assert key == slack_mcp_vault_key_v1("tenant-acme")
            return SecretStr("xoxp-vaulted")

    monkeypatch.setattr(
        "fyralis.app.slack_mcp_runtime.TrialSecretStore.from_environment",
        lambda path, passphrase_reference: Stored(),
    )
    configuration = LocalSlackMcpConfigV1(
        tenant_id="tenant-acme",
        source_instance_id="slack-mcp:T-ACME",
        connector_installation_id="slack-mcp:T-ACME",
        installation_generation=1,
        workspace_id="T-ACME",
        authorized_user_id="U-JANE",
        token_environment_variable=None,
        token_vault=LocalSlackMcpVaultCredentialV1(
            path=tmp_path / "credentials.gpg",
            key=slack_mcp_vault_key_v1("tenant-acme"),
        ),
        expected_tool_profile_digest="a" * 64,
        discover_public_and_private_channels=True,
        tools={
            "read_channel_tool": "slack_read_channel",
            "read_thread_tool": "slack_read_thread",
            "channel_id_argument": "channel_id",
            "thread_channel_id_argument": "channel_id",
            "thread_timestamp_argument": "message_ts",
        },
    )

    assert (
        resolve_local_slack_mcp_token_v1(configuration).get_secret_value()
        == "xoxp-vaulted"
    )
