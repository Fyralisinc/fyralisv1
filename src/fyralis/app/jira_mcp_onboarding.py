from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import threading
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import Field, SecretStr, field_validator

from fyralis.app.trial_onboarding_oauth import TrialOAuthError, TrialSecretStore
from fyralis.connectors.http import validate_trial_base_url
from fyralis.connectors.jira.mcp_ingestion import (
    JIRA_MCP_REQUIRED_TOOLS,
    JiraMcpIngestionRunner,
    JiraMcpObservationV1,
    JiraMcpPrincipalV1,
    JiraMcpProjectV1,
    JiraMcpSiteV1,
)
from fyralis.connectors.mcp import (
    McpIngestionError,
    McpInstallationAuthorityV1,
    McpOAuthMetadataV1,
    McpRuntimeCredentialV1,
    StreamableHttpMcpClientV1,
    discover_mcp_oauth_metadata_v1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import Clock, Contract, SourceInstanceId, SystemClock, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=2048, pattern=r"\S")]
JIRA_MCP_CORE_SCOPES = (
    "offline_access",
    "read:account",
    "read:jira:agent-interface",
    "read:me",
    "search:jira:agent-interface",
)
JIRA_MCP_MODULES = ("issues", "comments", "changelogs")
_LOGGER = logging.getLogger(__name__)


class JiraMcpOnboardingError(ValueError):
    """A browser-safe Jira MCP onboarding failure."""


class JiraMcpSecretStore(Protocol):
    def put(self, key: str, value: SecretStr) -> None: ...

    def resolve(self, key: str) -> SecretStr: ...


class JiraMcpOnboardingSettingsV1(Contract):
    tenant_id: TenantId
    tenant_display_name: NonBlank = "Acme tenant"
    tenant_admin_display_name: NonBlank = "Tenant administrator"
    public_base_url: NonBlank
    mcp_server_url: NonBlank = "https://mcp.atlassian.com/v2/mcp?tools=all"
    requested_scopes: tuple[NonBlank, ...] = JIRA_MCP_CORE_SCOPES
    state_ttl_seconds: int = Field(default=600, ge=60, le=1800)
    vault_path: Path
    vault_passphrase_environment_variable: NonBlank = "FYRALIS_JIRA_MCP_DEMO_VAULT_PASSPHRASE"

    @field_validator("public_base_url")
    @classmethod
    def public_base_is_loopback(cls, value: str) -> str:
        return validate_trial_base_url(value)

    @field_validator("requested_scopes")
    @classmethod
    def scopes_are_exact_core(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if set(value) != set(JIRA_MCP_CORE_SCOPES):
            raise ValueError("Jira MCP onboarding must request only the core read scopes")
        return tuple(sorted(value))

    @field_validator("vault_path")
    @classmethod
    def vault_path_is_absolute(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Jira MCP vault path must be absolute")
        return value


class JiraMcpOnboardingSnapshotV1(Contract):
    phase: Literal[
        "disconnected",
        "authorizing",
        "selecting_scope",
        "queued",
        "syncing",
        "connected",
        "degraded",
        "reconnect_required",
    ] = "disconnected"
    tenant_id: TenantId
    tenant_display_name: NonBlank
    tenant_admin_display_name: NonBlank
    connection_id: str | None = None
    principal: JiraMcpPrincipalV1 | None = None
    sites: tuple[JiraMcpSiteV1, ...] = ()
    selected_cloud_id: str | None = None
    projects: tuple[JiraMcpProjectV1, ...] = ()
    selected_project_ids: tuple[str, ...] = ()
    project_mode: Literal["selected", "all_visible"] = "selected"
    enabled_modules: tuple[str, ...] = JIRA_MCP_MODULES
    raw_captures: int = Field(default=0, ge=0)
    normalized_observations: int = Field(default=0, ge=0)
    canonical_candidates: int = Field(default=0, ge=0)
    rejected: int = Field(default=0, ge=0)
    recent: tuple[JiraMcpObservationV1, ...] = ()
    failure: str | None = None


@dataclass(frozen=True)
class _RegisteredClient:
    client_id: str
    client_secret: SecretStr | None


@dataclass(frozen=True)
class _PendingAuthorization:
    expires_at: datetime
    metadata: McpOAuthMetadataV1
    client: _RegisteredClient
    code_verifier: SecretStr


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class JiraMcpOnboardingService:
    """Loopback tenant UX backed by the real Atlassian OAuth and MCP contracts."""

    def __init__(
        self,
        settings: JiraMcpOnboardingSettingsV1,
        vault: JiraMcpSecretStore,
        *,
        clock: Clock | None = None,
        state_factory: Callable[[], str] | None = None,
        verifier_factory: Callable[[], str] | None = None,
        metadata_discoverer: Callable[[str], McpOAuthMetadataV1] | None = None,
        register_client: Callable[[str, dict[str, object]], dict[str, object]] | None = None,
        token_exchange: Callable[[str, bytes], dict[str, object]] | None = None,
        runner_factory: Callable[
            [McpInstallationAuthorityV1, McpRuntimeCredentialV1],
            Awaitable[JiraMcpIngestionRunner],
        ]
        | None = None,
    ) -> None:
        self._settings = settings
        self._vault = vault
        self._clock = clock or SystemClock()
        self._state_factory = state_factory or (lambda: secrets.token_urlsafe(32))
        self._verifier_factory = verifier_factory or (lambda: secrets.token_urlsafe(64))
        self._metadata_discoverer = metadata_discoverer or discover_mcp_oauth_metadata_v1
        self._register_client = register_client or self._post_json
        self._token_exchange = token_exchange or self._post_form
        self._runner_factory = runner_factory or self._live_runner
        self._states: dict[str, _PendingAuthorization] = {}
        self._issued_states: set[str] = set()
        self._lock = threading.RLock()
        self._objects = InMemoryRawObjectStore()
        self._broker = InMemoryRawBroker()
        self._worker: threading.Thread | None = None
        self._csrf_token = secrets.token_urlsafe(32)
        self._snapshot = JiraMcpOnboardingSnapshotV1(
            tenant_id=settings.tenant_id,
            tenant_display_name=settings.tenant_display_name,
            tenant_admin_display_name=settings.tenant_admin_display_name,
        )

    @property
    def csrf_token(self) -> str:
        return self._csrf_token

    def begin(self) -> str:
        metadata = self._metadata_discoverer(self._settings.mcp_server_url)
        authorization = metadata.authorization_server
        supported = set(metadata.protected_resource.scopes_supported)
        if authorization.scopes_supported:
            supported &= set(authorization.scopes_supported)
        if not set(self._settings.requested_scopes) <= supported:
            raise JiraMcpOnboardingError("Atlassian MCP metadata omitted required Jira read scopes")
        if "S256" not in authorization.code_challenge_methods_supported:
            raise JiraMcpOnboardingError("Atlassian MCP did not advertise PKCE S256")
        endpoint = authorization.registration_endpoint
        if endpoint is None:
            raise JiraMcpOnboardingError("Atlassian MCP did not advertise client registration")
        registered = self._parse_registration(
            self._register_client(
                endpoint,
                {
                    "client_name": "Fyralis Jira ingestion",
                    "redirect_uris": [self._redirect_uri],
                    "grant_types": ["authorization_code", "refresh_token"],
                    "response_types": ["code"],
                    "token_endpoint_auth_method": "none",
                    "scope": " ".join(self._settings.requested_scopes),
                },
            )
        )
        state = self._unique_state()
        verifier = self._verifier_factory()
        if len(verifier) < 43 or len(verifier) > 128:
            raise JiraMcpOnboardingError("OAuth PKCE verifier length is invalid")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode()
        challenge = challenge.rstrip("=")
        with self._lock:
            self._states[state] = _PendingAuthorization(
                expires_at=self._clock.now() + timedelta(seconds=self._settings.state_ttl_seconds),
                metadata=metadata,
                client=registered,
                code_verifier=SecretStr(verifier),
            )
            self._snapshot = self._snapshot.model_copy(
                update={"phase": "authorizing", "failure": None}
            )
        return f"{authorization.authorization_endpoint}?{
            urlencode(
                {
                    'audience': metadata.protected_resource.resource,
                    'client_id': registered.client_id,
                    'code_challenge': challenge,
                    'code_challenge_method': 'S256',
                    'redirect_uri': self._redirect_uri,
                    'resource': metadata.protected_resource.resource,
                    'response_type': 'code',
                    'scope': ' '.join(self._settings.requested_scopes),
                    'state': state,
                }
            )
        }"

    async def complete(self, *, state: str, code: str) -> JiraMcpOnboardingSnapshotV1:
        pending = self._consume_state(state)
        if not code.strip():
            raise JiraMcpOnboardingError("Atlassian returned an empty authorization code")
        body: dict[str, str] = {
            "client_id": pending.client.client_id,
            "code": code,
            "code_verifier": pending.code_verifier.get_secret_value(),
            "grant_type": "authorization_code",
            "redirect_uri": self._redirect_uri,
            "resource": pending.metadata.protected_resource.resource,
        }
        if pending.client.client_secret is not None:
            body["client_secret"] = pending.client.client_secret.get_secret_value()
        token_payload = self._token_exchange(
            pending.metadata.authorization_server.token_endpoint,
            urlencode(body).encode(),
        )
        access_token, refresh_token, granted = self._parse_token(token_payload)
        if not set(self._settings.requested_scopes) <= granted:
            raise JiraMcpOnboardingError("Atlassian did not grant all required Jira read scopes")
        credential = McpRuntimeCredentialV1(bearer_token=access_token)
        authority = self._authority()
        try:
            runner = await self._runner_factory(authority, credential)
            principal, sites = await runner.identity_and_sites()
            projects = await runner.projects(sites[0].cloud_id)
        except McpIngestionError as error:
            _LOGGER.exception(
                "Jira MCP verification failed after OAuth (%s: %s)",
                type(error).__name__,
                error,
            )
            raise JiraMcpOnboardingError(
                "Atlassian authorized the connection, but Jira MCP verification failed; "
                "start a new connection to retry"
            ) from error
        if not projects:
            raise JiraMcpOnboardingError("The Atlassian account has no visible Jira Projects")
        try:
            self._store_credentials(
                access_token=access_token,
                refresh_token=refresh_token,
                client=pending.client,
                token_endpoint=pending.metadata.authorization_server.token_endpoint,
                resource=pending.metadata.protected_resource.resource,
            )
        except TrialOAuthError as error:
            _LOGGER.exception("Jira OAuth credential storage failed")
            raise JiraMcpOnboardingError(
                "Atlassian authorized the connection, but encrypted credential storage failed"
            ) from error
        snapshot = self._scope_snapshot(principal, sites, projects)
        with self._lock:
            self._snapshot = snapshot
        return snapshot

    async def resume_stored_connection(self) -> JiraMcpOnboardingSnapshotV1:
        try:
            runner = await self._runner_from_vault()
        except JiraMcpOnboardingError:
            return self.snapshot()
        try:
            principal, sites = await runner.identity_and_sites()
            projects = await runner.projects(sites[0].cloud_id)
        except McpIngestionError:
            _LOGGER.exception("Stored Jira MCP connection verification failed")
            self.fail("Stored Jira connection requires authorization again")
            return self.snapshot()
        if not projects:
            self.fail("The stored Atlassian account has no visible Jira Projects")
            return self.snapshot()
        snapshot = self._scope_snapshot(principal, sites, projects)
        with self._lock:
            self._snapshot = snapshot
        return snapshot

    async def select_site(self, *, cloud_id: str, csrf_token: str) -> JiraMcpOnboardingSnapshotV1:
        self._require_csrf(csrf_token)
        snapshot = self.snapshot()
        if snapshot.phase != "selecting_scope" or not any(
            site.cloud_id == cloud_id for site in snapshot.sites
        ):
            raise JiraMcpOnboardingError("Selected Jira site is outside this connection")
        runner = await self._runner_from_vault()
        projects = await runner.projects(cloud_id)
        if not projects:
            raise JiraMcpOnboardingError("The selected Jira site has no visible Projects")
        with self._lock:
            self._snapshot = snapshot.model_copy(
                update={"selected_cloud_id": cloud_id, "projects": projects}
            )
            return self._snapshot

    def activate(
        self,
        *,
        cloud_id: str,
        project_mode: Literal["selected", "all_visible"],
        project_ids: tuple[str, ...],
        modules: tuple[str, ...],
        audience_confirmed: bool,
        csrf_token: str,
    ) -> JiraMcpOnboardingSnapshotV1:
        self._require_csrf(csrf_token)
        snapshot = self.snapshot()
        if snapshot.phase != "selecting_scope" or cloud_id != snapshot.selected_cloud_id:
            raise JiraMcpOnboardingError("Jira setup session is not ready for activation")
        if not audience_confirmed:
            raise JiraMcpOnboardingError("Tenant data audience confirmation is required")
        if not set(modules) <= set(JIRA_MCP_MODULES) or "issues" not in modules:
            raise JiraMcpOnboardingError("Jira data module selection is invalid")
        visible = {project.project_id for project in snapshot.projects}
        selected = visible if project_mode == "all_visible" else set(project_ids)
        if not selected or not selected <= visible:
            raise JiraMcpOnboardingError("Select at least one visible Jira Project")
        queued = snapshot.model_copy(
            update={
                "phase": "queued",
                "project_mode": project_mode,
                "selected_project_ids": tuple(sorted(selected)),
                "enabled_modules": tuple(sorted(set(modules))),
                "raw_captures": 0,
                "normalized_observations": 0,
                "canonical_candidates": 0,
                "rejected": 0,
                "recent": (),
                "failure": None,
            }
        )
        with self._lock:
            self._snapshot = queued
            if self._worker is not None and self._worker.is_alive():
                raise JiraMcpOnboardingError("Jira ingestion is already running")
            self._worker = threading.Thread(
                target=self._run_ingestion_thread,
                name=f"jira-mcp-{queued.connection_id}",
                daemon=True,
            )
            self._worker.start()
        return queued

    def snapshot(self) -> JiraMcpOnboardingSnapshotV1:
        with self._lock:
            return self._snapshot

    def wait_for_ingestion(self, timeout: float = 30) -> JiraMcpOnboardingSnapshotV1:
        worker = self._worker
        if worker is not None:
            worker.join(timeout)
        return self.snapshot()

    def fail(self, message: str) -> None:
        with self._lock:
            phase = self._snapshot.phase
            self._snapshot = self._snapshot.model_copy(
                update={
                    "phase": "selecting_scope" if phase == "selecting_scope" else "degraded",
                    "failure": message,
                }
            )

    def _run_ingestion_thread(self) -> None:
        try:
            asyncio.run(self._run_ingestion())
        except Exception:
            _LOGGER.exception("Jira MCP background ingestion failed")
            self.fail("Jira MCP ingestion failed safely; review connection and tool access")

    async def _run_ingestion(self) -> None:
        with self._lock:
            snapshot = self._snapshot
            self._snapshot = snapshot.model_copy(update={"phase": "syncing"})
        runner = await self._runner_from_vault()
        selected = tuple(
            project
            for project in snapshot.projects
            if project.project_id in snapshot.selected_project_ids
        )
        await runner.ingest(
            cloud_id=snapshot.selected_cloud_id or "",
            projects=selected,
            include_comments="comments" in snapshot.enabled_modules,
            include_changelogs="changelogs" in snapshot.enabled_modules,
            observe=self._observe,
        )
        with self._lock:
            self._snapshot = self._snapshot.model_copy(update={"phase": "connected"})

    def _observe(self, observation: JiraMcpObservationV1) -> None:
        with self._lock:
            snapshot = self._snapshot
            updates: dict[str, object] = {"recent": (observation, *snapshot.recent[:29])}
            if observation.stage == "raw":
                updates["raw_captures"] = snapshot.raw_captures + 1
            elif observation.stage == "normalized":
                updates["normalized_observations"] = snapshot.normalized_observations + 1
            elif observation.stage == "canonical_candidate":
                updates["canonical_candidates"] = snapshot.canonical_candidates + 1
            else:
                updates["rejected"] = snapshot.rejected + 1
            self._snapshot = snapshot.model_copy(update=updates)

    async def _runner_from_vault(self) -> JiraMcpIngestionRunner:
        try:
            token = self._vault.resolve(
                jira_mcp_vault_key_v1(str(self._settings.tenant_id))
            ).get_secret_value()
        except (KeyError, TrialOAuthError) as error:
            raise JiraMcpOnboardingError("Jira OAuth credential is unavailable") from error
        if not token:
            raise JiraMcpOnboardingError("Jira OAuth credential is unavailable")
        return await self._runner_factory(
            self._authority(), McpRuntimeCredentialV1(bearer_token=SecretStr(token))
        )

    def _store_credentials(
        self,
        *,
        access_token: SecretStr,
        refresh_token: SecretStr | None,
        client: _RegisteredClient,
        token_endpoint: str,
        resource: str,
    ) -> None:
        base = jira_mcp_vault_key_v1(str(self._settings.tenant_id))
        values = {
            base: access_token,
            f"{base}_CLIENT_ID": SecretStr(client.client_id),
            f"{base}_TOKEN_ENDPOINT": SecretStr(token_endpoint),
            f"{base}_RESOURCE": SecretStr(resource),
        }
        if refresh_token is not None:
            values[f"{base}_REFRESH"] = refresh_token
        if client.client_secret is not None:
            values[f"{base}_CLIENT_SECRET"] = client.client_secret
        for key, value in values.items():
            self._vault.put(key, value)

    def _scope_snapshot(
        self,
        principal: JiraMcpPrincipalV1,
        sites: tuple[JiraMcpSiteV1, ...],
        projects: tuple[JiraMcpProjectV1, ...],
    ) -> JiraMcpOnboardingSnapshotV1:
        connection_id = hashlib.sha256(
            f"{self._settings.tenant_id}:{principal.account_id}:{sites[0].cloud_id}".encode()
        ).hexdigest()[:20]
        return JiraMcpOnboardingSnapshotV1(
            phase="selecting_scope",
            tenant_id=self._settings.tenant_id,
            tenant_display_name=self._settings.tenant_display_name,
            tenant_admin_display_name=self._settings.tenant_admin_display_name,
            connection_id=connection_id,
            principal=principal,
            sites=sites,
            selected_cloud_id=sites[0].cloud_id,
            projects=projects,
        )

    async def _live_runner(
        self,
        authority: McpInstallationAuthorityV1,
        credential: McpRuntimeCredentialV1,
    ) -> JiraMcpIngestionRunner:
        client = StreamableHttpMcpClientV1(authority, credential)
        return JiraMcpIngestionRunner(
            authority,
            client,
            objects=self._objects,
            broker=self._broker,
            clock=self._clock,
        )

    def _authority(self) -> McpInstallationAuthorityV1:
        return McpInstallationAuthorityV1(
            enabled=True,
            tenant_id=self._settings.tenant_id,
            source_instance_id=SourceInstanceId(f"jira-mcp:{self._settings.tenant_id}"),
            connector_installation_id=f"jira-mcp:{self._settings.tenant_id}",
            installation_generation=1,
            source_type="jira",
            protocol_mode="legacy",
            server_url=self._settings.mcp_server_url,
            credential_reference=(
                f"secret://trial-vault/{jira_mcp_vault_key_v1(str(self._settings.tenant_id))}"
            ),
            allowed_tool_names=JIRA_MCP_REQUIRED_TOOLS,
        )

    def _unique_state(self) -> str:
        with self._lock:
            for _ in range(4):
                state = self._state_factory()
                if state and state not in self._issued_states:
                    self._issued_states.add(state)
                    return state
        raise JiraMcpOnboardingError("Could not issue a unique OAuth state")

    def _consume_state(self, state: str) -> _PendingAuthorization:
        with self._lock:
            pending = self._states.pop(state, None)
        if pending is None:
            raise JiraMcpOnboardingError("OAuth state is invalid or already used")
        if self._clock.now() >= pending.expires_at:
            raise JiraMcpOnboardingError("OAuth state expired")
        return pending

    def _require_csrf(self, value: str) -> None:
        if not secrets.compare_digest(value, self._csrf_token):
            raise JiraMcpOnboardingError("Jira setup request is invalid")

    def _parse_registration(self, payload: dict[str, object]) -> _RegisteredClient:
        client_id = _required_string(payload, "client_id", "registered client ID")
        raw_secret = payload.get("client_secret")
        secret = (
            SecretStr(_required_string(payload, "client_secret", "registered client secret"))
            if raw_secret is not None
            else None
        )
        return _RegisteredClient(client_id, secret)

    def _parse_token(
        self, payload: dict[str, object]
    ) -> tuple[SecretStr, SecretStr | None, frozenset[str]]:
        token = SecretStr(_required_string(payload, "access_token", "access token"))
        token_type = payload.get("token_type")
        if type(token_type) is not str or token_type.casefold() != "bearer":
            raise JiraMcpOnboardingError("Atlassian returned an unsupported token type")
        raw_refresh = payload.get("refresh_token")
        refresh = (
            SecretStr(_required_string(payload, "refresh_token", "refresh token"))
            if raw_refresh is not None
            else None
        )
        raw_scopes = payload.get("scope")
        if type(raw_scopes) is not str:
            raise JiraMcpOnboardingError("Atlassian omitted granted scopes")
        return token, refresh, frozenset(raw_scopes.replace(",", " ").split())

    def _post_json(self, url: str, body: dict[str, object]) -> dict[str, object]:
        return self._request_json(
            Request(
                url,
                data=json.dumps(body, sort_keys=True, separators=(",", ":")).encode(),
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                method="POST",
            ),
            "Atlassian client registration failed",
        )

    def _post_form(self, url: str, body: bytes) -> dict[str, object]:
        return self._request_json(
            Request(
                url,
                data=body,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                method="POST",
            ),
            "Atlassian token exchange failed",
        )

    @staticmethod
    def _request_json(request: Request, failure: str) -> dict[str, object]:
        try:
            with build_opener(ProxyHandler({}), _NoRedirects()).open(
                request, timeout=30
            ) as response:
                raw = response.read(1_048_577)
        except (HTTPError, URLError, TimeoutError) as error:
            raise JiraMcpOnboardingError(failure) from error
        if len(raw) > 1_048_576:
            raise JiraMcpOnboardingError("Atlassian OAuth response exceeded the byte bound")
        try:
            payload = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise JiraMcpOnboardingError("Atlassian OAuth response was not valid JSON") from error
        if type(payload) is not dict or any(type(key) is not str for key in payload):
            raise JiraMcpOnboardingError("Atlassian OAuth response was malformed")
        return payload

    @property
    def _redirect_uri(self) -> str:
        return f"{self._settings.public_base_url}/oauth/atlassian/callback"


def jira_mcp_vault_key_v1(tenant_id: str) -> str:
    digest = hashlib.sha256(tenant_id.encode()).hexdigest()[:24].upper()
    return f"FYRALIS_JIRA_MCP_OAUTH_{digest}"


def build_local_jira_mcp_onboarding_service(
    settings: JiraMcpOnboardingSettingsV1,
) -> JiraMcpOnboardingService:
    vault = TrialSecretStore.from_environment(
        settings.vault_path,
        passphrase_reference=settings.vault_passphrase_environment_variable,
    )
    service = JiraMcpOnboardingService(settings, vault)
    asyncio.run(service.resume_stored_connection())
    return service


def _required_string(value: dict[str, object], field: str, label: str) -> str:
    raw = value.get(field)
    if type(raw) is not str or not raw.strip() or len(raw) > 16_384:
        raise JiraMcpOnboardingError(f"Atlassian omitted {label}")
    return raw


__all__ = [
    "JIRA_MCP_CORE_SCOPES",
    "JIRA_MCP_MODULES",
    "JiraMcpOnboardingError",
    "JiraMcpOnboardingService",
    "JiraMcpOnboardingSettingsV1",
    "JiraMcpOnboardingSnapshotV1",
    "build_local_jira_mcp_onboarding_service",
    "jira_mcp_vault_key_v1",
]
