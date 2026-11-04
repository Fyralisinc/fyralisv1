from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import Field, SecretStr, field_validator

from fyralis.app.slack_mcp_runtime import (
    LocalSlackMcpConfigV1,
    LocalSlackMcpVaultCredentialV1,
    slack_mcp_catalog_bindings_v1,
)
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.trial_onboarding_oauth import TrialSecretStore
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    SlackDiscoveryClientV1,
    SlackDiscoveryConfigV1,
    SlackDiscoveryResultV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
    validate_trial_base_url,
)
from fyralis.connectors.mcp import (
    McpInstallationAuthorityV1,
    McpOAuthMetadataV1,
    McpRuntimeCredentialV1,
    McpToolCatalogV1,
    StreamableHttpMcpClientV1,
    discover_mcp_oauth_metadata_v1,
)
from fyralis.foundation import Clock, Contract, SourceInstanceId, SystemClock, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
SLACK_MCP_INGESTION_SCOPES = (
    "channels:history",
    "channels:read",
    "groups:history",
    "groups:read",
)


class SlackMcpOnboardingError(ValueError):
    """A browser-safe Slack MCP onboarding failure."""


class SlackMcpOnboardingSettingsV1(Contract):
    tenant_id: TenantId
    public_base_url: str
    slack_client_id: NonBlank
    slack_client_secret_reference: EnvironmentSecretReferenceV1
    mcp_server_url: NonBlank = "https://mcp.slack.com/mcp"
    slack_api_origin: str = "https://slack.com"
    requested_scopes: tuple[NonBlank, ...] = SLACK_MCP_INGESTION_SCOPES
    state_ttl_seconds: int = Field(default=600, ge=60, le=1800)
    vault_path: Path
    vault_passphrase_environment_variable: NonBlank = "FYRALIS_SLACK_MCP_DEMO_VAULT_PASSPHRASE"
    handoff_configuration_path: Path

    @field_validator("public_base_url", "slack_api_origin")
    @classmethod
    def base_urls_are_safe(cls, value: str) -> str:
        return validate_trial_base_url(value)

    @field_validator("requested_scopes")
    @classmethod
    def only_channel_ingestion_scopes(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if tuple(sorted(value)) != tuple(sorted(SLACK_MCP_INGESTION_SCOPES)):
            raise ValueError("Slack MCP demo must request only public/private channel scopes")
        return tuple(sorted(value))

    @field_validator("vault_path", "handoff_configuration_path")
    @classmethod
    def local_paths_are_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Slack MCP demo output paths must be absolute")
        return value


class SlackMcpOnboardingSnapshotV1(Contract):
    phase: Literal["disconnected", "authorizing", "connected", "failed"] = "disconnected"
    tenant_id: TenantId
    workspace_id: str | None = None
    workspace_name: str | None = None
    authorizing_user_id: str | None = None
    channel_count: int = Field(default=0, ge=0)
    public_channel_count: int = Field(default=0, ge=0)
    private_channel_count: int = Field(default=0, ge=0)
    mcp_server_name: str | None = None
    mcp_server_version: str | None = None
    mcp_catalog_digest: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    discovered_tool_count: int = Field(default=0, ge=0)
    credential_reference: str | None = None
    handoff_configuration_path: str | None = None
    failure: str | None = None


@dataclass(frozen=True)
class _PendingAuthorization:
    expires_at: datetime
    metadata: McpOAuthMetadataV1


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class SlackMcpOnboardingService:
    """Disposable local OAuth UX that hands a vaulted user token to the real MCP client."""

    def __init__(
        self,
        settings: SlackMcpOnboardingSettingsV1,
        vault: TrialSecretStore,
        *,
        clock: Clock | None = None,
        state_factory: Callable[[], str] | None = None,
        metadata_discoverer: Callable[[str], McpOAuthMetadataV1] | None = None,
        token_exchange: Callable[[str, bytes], dict[str, object]] | None = None,
        catalog_reader: Callable[
            [McpInstallationAuthorityV1, McpRuntimeCredentialV1], Awaitable[McpToolCatalogV1]
        ]
        | None = None,
        inventory_reader: Callable[[SecretStr], SlackDiscoveryResultV1] | None = None,
    ) -> None:
        self._settings = settings
        self._vault = vault
        self._clock = clock or SystemClock()
        self._state_factory = state_factory or (lambda: secrets.token_urlsafe(32))
        self._metadata_discoverer = metadata_discoverer or discover_mcp_oauth_metadata_v1
        self._token_exchange = token_exchange or self._post_form
        self._catalog_reader = catalog_reader or self._discover_catalog
        self._inventory_reader = inventory_reader or self._discover_inventory
        self._states: dict[str, _PendingAuthorization] = {}
        self._issued_states: set[str] = set()
        self._lock = threading.Lock()
        self._snapshot = SlackMcpOnboardingSnapshotV1(tenant_id=settings.tenant_id)

    def begin(self) -> str:
        metadata = self._metadata_discoverer(self._settings.mcp_server_url)
        supported = set(metadata.protected_resource.scopes_supported) & set(
            metadata.authorization_server.scopes_supported
        )
        if not set(self._settings.requested_scopes) <= supported:
            raise SlackMcpOnboardingError("Slack MCP metadata omitted required ingestion scopes")
        if "header" not in metadata.protected_resource.bearer_methods_supported:
            raise SlackMcpOnboardingError("Slack MCP does not advertise bearer-header support")
        if "client_secret_post" not in (
            metadata.authorization_server.token_endpoint_auth_methods_supported
        ):
            raise SlackMcpOnboardingError("Slack MCP does not advertise confidential OAuth")
        state = self._state_factory()
        with self._lock:
            if not state or len(state) > 1024 or state in self._issued_states:
                raise SlackMcpOnboardingError("could not issue a unique OAuth state")
            self._states[state] = _PendingAuthorization(
                expires_at=self._clock.now() + timedelta(seconds=self._settings.state_ttl_seconds),
                metadata=metadata,
            )
            self._issued_states.add(state)
            self._snapshot = SlackMcpOnboardingSnapshotV1(
                phase="authorizing", tenant_id=self._settings.tenant_id
            )
        query = urlencode(
            {
                "client_id": self._settings.slack_client_id,
                "redirect_uri": self._redirect_uri,
                "response_type": "code",
                "scope": ",".join(self._settings.requested_scopes),
                "state": state,
            }
        )
        return f"{metadata.authorization_server.authorization_endpoint}?{query}"

    async def complete(self, *, state: str, code: str) -> SlackMcpOnboardingSnapshotV1:
        pending = self._consume_state(state)
        if not code or len(code) > 4096:
            raise SlackMcpOnboardingError("Slack returned an invalid authorization code")
        secret = os.environ.get(self._settings.slack_client_secret_reference.variable_name)
        if not secret:
            raise SlackMcpOnboardingError("Slack client secret is unavailable")
        body = urlencode(
            {
                "client_id": self._settings.slack_client_id,
                "client_secret": secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": self._redirect_uri,
            }
        ).encode()
        payload = self._token_exchange(pending.metadata.authorization_server.token_endpoint, body)
        token, workspace_id, oauth_user_id, granted = self._parse_token_response(payload)
        if not set(self._settings.requested_scopes) <= granted:
            raise SlackMcpOnboardingError("Slack did not grant all required channel scopes")

        vaulted_token = token
        key = slack_mcp_vault_key_v1(self._settings.tenant_id)
        credential_reference = f"secret://trial-vault/{key}"
        authority = McpInstallationAuthorityV1(
            enabled=True,
            tenant_id=self._settings.tenant_id,
            source_instance_id=SourceInstanceId(f"slack-mcp:{workspace_id}"),
            connector_installation_id=f"slack-mcp:{workspace_id}",
            installation_generation=1,
            source_type="slack",
            server_url=self._settings.mcp_server_url,
            credential_reference=credential_reference,
            allowed_tool_names=("slack_read_channel", "slack_read_thread"),
        )
        catalog = await self._catalog_reader(
            authority, McpRuntimeCredentialV1(bearer_token=vaulted_token)
        )
        bindings = slack_mcp_catalog_bindings_v1(catalog)
        inventory = self._inventory_reader(vaulted_token)
        if inventory.workspace_id != workspace_id:
            raise SlackMcpOnboardingError("Slack inventory workspace differs from OAuth identity")
        if oauth_user_id is not None and inventory.authorizing_user_id != oauth_user_id:
            raise SlackMcpOnboardingError("Slack inventory identity differs from OAuth identity")
        user_id = inventory.authorizing_user_id
        public_count = sum(item.kind == "public_channel" for item in inventory.conversations)
        private_count = sum(item.kind == "private_channel" for item in inventory.conversations)
        if public_count + private_count != len(inventory.conversations):
            raise SlackMcpOnboardingError("Slack inventory returned a prohibited DM resource")
        handoff = LocalSlackMcpConfigV1(
            tenant_id=str(self._settings.tenant_id),
            source_instance_id=f"slack-mcp:{workspace_id}",
            connector_installation_id=f"slack-mcp:{workspace_id}",
            installation_generation=1,
            workspace_id=workspace_id,
            authorized_user_id=user_id,
            server_url=self._settings.mcp_server_url,
            token_environment_variable=None,
            token_vault=LocalSlackMcpVaultCredentialV1(
                path=self._settings.vault_path,
                key=key,
                passphrase_environment_variable=(
                    self._settings.vault_passphrase_environment_variable
                ),
            ),
            expected_tool_profile_digest=catalog.profile_digest(
                (bindings.read_channel_tool, bindings.read_thread_tool)
            ),
            discover_public_and_private_channels=True,
            tools=bindings,
        )
        self._vault.put(key, token)
        write_private_contract(self._settings.handoff_configuration_path, handoff)
        snapshot = SlackMcpOnboardingSnapshotV1(
            phase="connected",
            tenant_id=self._settings.tenant_id,
            workspace_id=workspace_id,
            workspace_name=inventory.workspace_name,
            authorizing_user_id=user_id,
            channel_count=len(inventory.conversations),
            public_channel_count=public_count,
            private_channel_count=private_count,
            mcp_server_name=catalog.server_name,
            mcp_server_version=catalog.server_version,
            mcp_catalog_digest=catalog.digest,
            discovered_tool_count=len(catalog.tools),
            credential_reference=credential_reference,
            handoff_configuration_path=str(self._settings.handoff_configuration_path),
        )
        with self._lock:
            self._snapshot = snapshot
        return snapshot

    def fail(self, message: str = "Slack onboarding failed safely") -> None:
        with self._lock:
            self._snapshot = SlackMcpOnboardingSnapshotV1(
                phase="failed",
                tenant_id=self._settings.tenant_id,
                failure=message,
            )

    def snapshot(self) -> SlackMcpOnboardingSnapshotV1:
        with self._lock:
            return self._snapshot

    def _consume_state(self, state: str) -> _PendingAuthorization:
        with self._lock:
            pending = self._states.pop(state, None)
        if pending is None:
            raise SlackMcpOnboardingError("OAuth state is invalid or already used")
        if self._clock.now() >= pending.expires_at:
            raise SlackMcpOnboardingError("OAuth state expired")
        return pending

    def _parse_token_response(
        self, payload: dict[str, object]
    ) -> tuple[SecretStr, str, str | None, frozenset[str]]:
        if payload.get("ok") is not True:
            raise SlackMcpOnboardingError("Slack rejected the authorization exchange")
        raw_user = payload.get("authed_user")
        user = raw_user if type(raw_user) is dict else {}
        nested_token = user.get("access_token")
        token = _nonblank(
            nested_token if nested_token is not None else payload.get("access_token"),
            "Slack user access token",
        )
        token_type = (
            user.get("token_type") if nested_token is not None else payload.get("token_type")
        )
        if token_type not in (None, "user", "bearer", "Bearer"):
            raise SlackMcpOnboardingError("Slack did not return a user token")
        team = _object(payload.get("team"), "Slack team")
        workspace_id = _nonblank(team.get("id"), "Slack workspace ID")
        raw_user_id = user.get("id") if user else payload.get("user_id")
        user_id = (
            _nonblank(raw_user_id, "Slack authorizing user ID")
            if raw_user_id is not None
            else None
        )
        raw_scopes = user.get("scope") or payload.get("scope")
        if type(raw_scopes) is not str:
            raise SlackMcpOnboardingError("Slack omitted granted scopes")
        granted = frozenset(
            item.strip()
            for item in raw_scopes.replace(" ", ",").split(",")
            if item.strip()
        )
        return SecretStr(token), workspace_id, user_id, granted

    async def _discover_catalog(
        self,
        authority: McpInstallationAuthorityV1,
        credential: McpRuntimeCredentialV1,
    ) -> McpToolCatalogV1:
        return await StreamableHttpMcpClientV1(authority, credential).discover()

    def _discover_inventory(self, token: SecretStr) -> SlackDiscoveryResultV1:
        return SlackDiscoveryClientV1(
            SlackDiscoveryConfigV1(
                base_url=self._settings.slack_api_origin,
                include_private_channels=True,
                include_direct_messages=False,
                http_limits=SourceHttpLimitsV1(),
            ),
            SourceRuntimeCredentialV1(secret=token),
        ).discover()

    def _post_form(self, url: str, body: bytes) -> dict[str, object]:
        request = Request(
            url,
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        try:
            with build_opener(ProxyHandler({}), _NoRedirects()).open(
                request, timeout=30
            ) as response:
                raw = response.read(1_048_577)
        except (HTTPError, URLError, TimeoutError) as error:
            raise SlackMcpOnboardingError("Slack token exchange failed") from error
        if len(raw) > 1_048_576:
            raise SlackMcpOnboardingError("Slack token response exceeded the byte bound")
        try:
            payload = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise SlackMcpOnboardingError("Slack token response was not valid JSON") from error
        if type(payload) is not dict or any(type(key) is not str for key in payload):
            raise SlackMcpOnboardingError("Slack token response was malformed")
        return payload

    @property
    def _redirect_uri(self) -> str:
        return f"{self._settings.public_base_url}/oauth/slack/callback"


def slack_mcp_vault_key_v1(tenant_id: str) -> str:
    digest = hashlib.sha256(tenant_id.encode()).hexdigest()[:16].upper()
    return f"FYRALIS_SLACK_MCP_TOKEN_{digest}"


def _object(value: object, name: str) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise SlackMcpOnboardingError(f"{name} was malformed")
    return value


def _nonblank(value: object, name: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 4096:
        raise SlackMcpOnboardingError(f"{name} was malformed")
    return value
