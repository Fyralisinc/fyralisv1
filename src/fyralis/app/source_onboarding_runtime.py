"""Concrete single-tenant Sources hub; deployment supplies existing dependencies."""

from __future__ import annotations

import ipaddress
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal, Protocol, Self
from urllib.parse import urlsplit

import psycopg
from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.jira_byoc_client import JiraBrokerOAuthCoordinatorV1
from fyralis.app.jira_byoc_types import JiraByocBrokerConfigV1
from fyralis.app.jira_publisher_app import JiraPublisherAppConfigV1, JiraPublisherAppStoreV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_projection import (
    VersionedSourceCredentialResolverV1,
    VersionedSourceCredentialStoreV1,
)
from fyralis.app.source_credential_versions import SourceCredentialVersionError
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_admin import (
    SourceOnboardingAdminService,
    SourceOnboardingBinding,
)
from fyralis.app.source_onboarding_admin_http import (
    SourceOnboardingAdminHttpApp,
    SourceOnboardingAdminHttpResponse,
    SourceOnboardingMountedApp,
)
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_discord_runtime import (
    DiscordSourceOnboardingRuntimeConfigV1,
    compose_discord_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_github_runtime import (
    GitHubSourceOnboardingRuntimeConfigV1,
    compose_github_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_google_workspace_runtime import (
    GoogleWorkspaceCurrentLifecyclesV1,
    GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    compose_google_workspace_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_jira import (
    JiraCredentialHandoffBusyError,
    JiraSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
from fyralis.app.source_onboarding_jira_oauth import (
    JiraOAuthCoordinatorV1,
    jira_token_bundle_expiration,
)
from fyralis.app.source_onboarding_jira_refresh import JiraOAuthCredentialManagerV1
from fyralis.app.source_onboarding_machine_runtime import (
    FirefliesSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
    MachineOnboardingRawCustodyV1,
    MachineSourceOnboardingRuntimeConfigV1,
    MiroSourceOnboardingRuntimeConfigV1,
    compose_machine_onboarding_raw_custody_v1,
    compose_machine_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_signal_runtime import (
    SignalSourceOnboardingRuntimeConfigV1,
    compose_signal_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_slack_notion_runtime import (
    SlackNotionSourceOnboardingRuntimeConfigV1,
    SlackNotionSourceOnboardingRuntimeV1,
)
from fyralis.app.source_onboarding_telegram_managed import (
    compose_telegram_source_onboarding_runtime_v2,
)
from fyralis.app.source_onboarding_telegram_runtime import (
    TelegramSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_sync_progress import PostgresSourceSyncProgress
from fyralis.connectors import (
    EnvironmentSecretReferenceV1,
    JiraCloudTrialInstallationConfigV1,
    KafkaRuntimeConfig,
    S3RawObjectStoreConfig,
    TelegramProcessTransportV1,
)
from fyralis.foundation import Contract

_Identifier = Annotated[
    str, Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
]


class JiraSourceOnboardingRuntimeConfigV1(Contract):
    connector_installation_id: _Identifier
    installation_generation: int = Field(ge=1)
    source_instance_id: _Identifier
    canary_item_limit: int = Field(ge=1, le=100)
    credential_variable_name: str = Field(pattern=r"^[A-Z][A-Z0-9_]*$")
    oauth_client_id: str = Field(default="unconfigured", min_length=1, max_length=512)
    oauth_client_secret_reference: EnvironmentSecretReferenceV1 = EnvironmentSecretReferenceV1(
        variable_name="JIRA_OAUTH_CLIENT_SECRET"
    )
    publisher_app: JiraPublisherAppConfigV1 | None = None
    byoc_broker: JiraByocBrokerConfigV1 | None = None
    secret_namespace: str
    secret_name: str
    secret_key: str = "credential"
    secret_mount_root: Path
    disabled_configuration_path: Path
    activation_directory: Path

    @model_validator(mode="after")
    def configured_publisher_or_explicit_legacy_app(self) -> Self:
        if self.byoc_broker is not None:
            if (
                self.publisher_app is not None
                or {"oauth_client_id", "oauth_client_secret_reference"} & self.model_fields_set
            ):
                raise ValueError("Jira BYOC broker cannot contain publisher credentials")
            return self
        if self.publisher_app is None and (
            self.oauth_client_id == "unconfigured"
            or not self.oauth_client_id.strip()
            or not {"oauth_client_id", "oauth_client_secret_reference"} <= self.model_fields_set
        ):
            raise ValueError("Jira requires a publisher app or an explicit legacy test app pair")
        return self

    @field_validator("secret_mount_root", "disabled_configuration_path", "activation_directory")
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("source onboarding paths must be absolute")
        return value


def jira_runtime_generation_v1(
    config: JiraSourceOnboardingRuntimeConfigV1, generation: int
) -> JiraSourceOnboardingRuntimeConfigV1:
    if generation < config.installation_generation:
        raise ValueError("Jira successor generation cannot go backwards")
    if generation == config.installation_generation:
        return config
    return config.model_copy(
        update={
            "installation_generation": generation,
            "disabled_configuration_path": config.disabled_configuration_path.parent
            / f"generation-{generation}"
            / config.disabled_configuration_path.name,
            "activation_directory": config.activation_directory / f"generation-{generation}",
        }
    )


class MachineOnboardingRawCustodyRuntimeConfigV1(Contract):
    """Existing raw-custody dependencies needed by governed machine sources."""

    s3: S3RawObjectStoreConfig
    kafka: KafkaRuntimeConfig
    kafka_sasl_password_variable_name: str | None = Field(
        default=None, pattern=r"^[A-Z][A-Z0-9_]*$"
    )

    @model_validator(mode="after")
    def sasl_secret_reference_matches_transport(self) -> Self:
        uses_sasl = self.kafka.security_protocol.startswith("SASL")
        if uses_sasl != (self.kafka_sasl_password_variable_name is not None):
            raise ValueError(
                "Kafka SASL transport and password reference must be configured together"
            )
        return self


class SourceOnboardingRuntimeConfigV1(Contract):
    tenant_id: _Identifier
    origin: str
    admin_authentication: Literal["local_bootstrap", "password"] = "local_bootstrap"
    jira: JiraSourceOnboardingRuntimeConfigV1 | None = None
    google_workspace: GoogleWorkspaceSourceOnboardingRuntimeConfigV1 | None = None
    github: GitHubSourceOnboardingRuntimeConfigV1 | None = None
    discord: DiscordSourceOnboardingRuntimeConfigV1 | None = None
    slack_notion: SlackNotionSourceOnboardingRuntimeConfigV1 | None = None
    telegram: TelegramSourceOnboardingRuntimeConfigV1 | None = None
    signal: SignalSourceOnboardingRuntimeConfigV1 | None = None
    machine_sources: tuple[MachineSourceOnboardingRuntimeConfigV1, ...] = ()
    machine_raw_custody: MachineOnboardingRawCustodyRuntimeConfigV1 | None = None

    @field_validator("origin")
    @classmethod
    def https_origin(cls, value: str) -> str:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or any(character.isspace() for character in value)
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("source onboarding requires an exact HTTPS origin")
        _ = parsed.port
        return value.rstrip("/")

    @model_validator(mode="after")
    def configured_sources_are_disjoint(self) -> Self:
        if (
            self.jira is None
            and self.google_workspace is None
            and self.slack_notion is None
            and self.telegram is None
            and self.github is None
            and self.discord is None
            and self.signal is None
            and not self.machine_sources
        ):
            raise ValueError("source onboarding requires at least one configured source")
        targets: list[tuple[str, str, str]] = []
        mounts: list[Path] = []
        app_metadata_directories: list[Path] = []
        governed_machine_sources = {item.source_key for item in self.machine_sources} - {
            "fireflies",
            "grafana",
            "miro",
            "figma",
            "ashby",
            "hibob",
        }
        if governed_machine_sources and self.machine_raw_custody is None:
            raise ValueError("governed machine sources require raw custody")
        if not self.machine_sources and self.machine_raw_custody is not None:
            raise ValueError("machine raw custody requires at least one machine source")
        source_keys = [item.source_key for item in self.machine_sources]
        if len(source_keys) != len(set(source_keys)):
            raise ValueError("machine source keys must be unique")
        if self.jira is not None:
            targets.append(
                (self.jira.secret_namespace, self.jira.secret_name, self.jira.secret_key)
            )
            mounts.append((self.jira.secret_mount_root / self.jira.secret_key).resolve())
            if self.jira.publisher_app is not None:
                jira_app = self.jira.publisher_app
                targets.append(
                    (
                        jira_app.secret_target.namespace,
                        jira_app.secret_target.secret_name,
                        jira_app.secret_target.secret_key,
                    )
                )
                mounts.append(
                    (jira_app.secret_mount_root / jira_app.secret_target.secret_key).resolve()
                )
                app_metadata_directories.append(jira_app.state_directory.resolve())
        if self.google_workspace is not None:
            google_target = self.google_workspace.gmail.target()
            targets.append(
                (google_target.namespace, google_target.secret_name, google_target.secret_key)
            )
            mounts.append(
                (self.google_workspace.gmail.secret_mount_root / google_target.secret_key).resolve()
            )
        if self.slack_notion is not None:
            for token in (
                self.slack_notion.slack_token,
                self.slack_notion.slack_signing_secret,
                self.slack_notion.notion_token,
            ):
                target = token.target()
                targets.append((target.namespace, target.secret_name, target.secret_key))
                mounts.append((token.secret_mount_root / target.secret_key).resolve())
            for app in (self.slack_notion.slack_app, self.slack_notion.notion_app):
                if app is not None:
                    target = app.secret_target
                    targets.append((target.namespace, target.secret_name, target.secret_key))
                    mounts.append((app.secret_mount_root / target.secret_key).resolve())
                    app_metadata_directories.append(app.state_directory.resolve())
        if self.github is not None:
            github_identity = self.github.authority or self.github.policy
            if github_identity is None or github_identity.tenant_id != self.tenant_id:
                raise ValueError("GitHub onboarding tenant differs from runtime")
            if self.github.policy is not None:
                targets.append(
                    (
                        self.github.private_key_namespace,
                        self.github.private_key_secret_name,
                        self.github.registration_secret_key,
                    )
                )
                mounts.append(
                    (
                        self.github.private_key_mount_root / self.github.registration_secret_key
                    ).resolve()
                )
            for target, root in (
                (self.github.private_key_target(), self.github.private_key_mount_root),
                (self.github.webhook_target(), self.github.webhook_mount_root),
            ):
                targets.append((target.namespace, target.secret_name, target.secret_key))
                mounts.append((root / target.secret_key).resolve())
        if self.discord is not None:
            target = self.discord.target()
            targets.append((target.namespace, target.secret_name, target.secret_key))
            mounts.append((self.discord.secret_mount_root / target.secret_key).resolve())
        for machine in self.machine_sources:
            target = machine.target()
            targets.append((target.namespace, target.secret_name, target.secret_key))
            mounts.append((machine.secret_mount_root / target.secret_key).resolve())
            if isinstance(machine, MiroSourceOnboardingRuntimeConfigV1):
                miro_app = machine.oauth_app
                if miro_app is not None:
                    target = miro_app.secret_target
                    targets.append((target.namespace, target.secret_name, target.secret_key))
                    mounts.append((miro_app.secret_mount_root / target.secret_key).resolve())
                    app_metadata_directories.append(miro_app.state_directory.resolve())
            if isinstance(
                machine,
                (
                    FirefliesSourceOnboardingRuntimeConfigV1,
                    GrafanaSourceOnboardingRuntimeConfigV1,
                ),
            ):
                webhook_target = machine.webhook_target()
                targets.append(
                    (
                        webhook_target.namespace,
                        webhook_target.secret_name,
                        webhook_target.secret_key,
                    )
                )
                mounts.append(
                    (machine.webhook_secret_mount_root / webhook_target.secret_key).resolve()
                )
        if len(targets) != len(set(targets)):
            raise ValueError("configured sources must not share a Kubernetes Secret key")
        if len(mounts) != len(set(mounts)):
            raise ValueError("configured sources must not share a credential mount file")
        if len(app_metadata_directories) != len(set(app_metadata_directories)):
            raise ValueError("configured apps must not share metadata directories")
        return self


def load_source_onboarding_runtime_config_v1(path: Path) -> SourceOnboardingRuntimeConfigV1:
    if not path.is_absolute():
        raise ValueError("source onboarding config path must be absolute")
    raw = path.read_bytes()
    if len(raw) > 65_536:
        raise ValueError("source onboarding config exceeded byte bound")
    return SourceOnboardingRuntimeConfigV1.model_validate_json(raw, strict=True)


def validate_source_onboarding_listen_v1(
    host: str, port: int, *, tls_enabled: bool = False
) -> None:
    address = ipaddress.ip_address(host)
    if not 1 <= port <= 65_535:
        raise ValueError("source onboarding requires a valid port")
    if address.is_loopback:
        return
    if not tls_enabled or not address.is_unspecified:
        raise ValueError("source onboarding requires loopback or an explicit TLS wildcard listener")


class _MountedJiraActions:
    """All actions are owned by the mounted Jira forms, never generic hub buttons."""

    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Jira setup route")


class _Closeable(Protocol):
    def close(self) -> None: ...


@dataclass(slots=True)
class SourceOnboardingExecutableRuntimeV1:
    """The HTTP application plus source-owned resources that require shutdown."""

    application: SourceOnboardingAdminHttpApp
    _close_callbacks: tuple[_Closeable, ...] = ()
    telegram_acquisition_transport: TelegramProcessTransportV1 | None = None
    _closed: bool = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for closeable in reversed(self._close_callbacks):
            closeable.close()


def _compose_jira_generation(
    config: SourceOnboardingRuntimeConfigV1,
    jira: JiraSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    environment: Mapping[str, str],
    patch_secret: KubernetesSecretPatch | None = None,
    previous_configuration: JiraCloudTrialInstallationConfigV1 | None = None,
    reconnect: Callable[[], None] | None = None,
    review_current_grant: Callable[[], None] | None = None,
) -> tuple[SourceOnboardingBinding, JiraSourceOnboardingHttpApp, JiraSourceOnboardingBridgeV1]:
    if not jira.secret_mount_root.is_dir():
        raise ValueError("source onboarding credential mount directory is unavailable")
    target = KubernetesSecretTargetV1(
        namespace=jira.secret_namespace, secret_name=jira.secret_name, secret_key=jira.secret_key
    )
    mounted_resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"jira": target}, mount_roots={"jira": jira.secret_mount_root}
    )
    lifecycle = store.load(
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
    )
    if lifecycle is None:
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=jira.connector_installation_id,
            installation_generation=jira.installation_generation,
            canary_item_limit=jira.canary_item_limit,
            commit_transition=store.commit_transition,
        )
    elif lifecycle.snapshot.canary_item_limit != jira.canary_item_limit:
        raise ValueError("source onboarding canary bound changed for the saved generation")
    versions = store.credential_version_store(
        source_key="jira",
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
    )
    custody = VersionedSourceCredentialStoreV1(
        KubernetesSourceCredentialStoreV1(
            targets={"jira": target},
            patch_secret=patch_secret or InClusterKubernetesSecretPatchV1(),
        ),
        versions,
        source_key="jira",
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
        credential_expiration=jira_token_bundle_expiration,
    )
    resolver = VersionedSourceCredentialResolverV1(
        mounted_resolver.resolve,
        versions,
    )
    publisher = (
        None
        if jira.publisher_app is None
        else JiraPublisherAppStoreV1(
            jira.publisher_app,
            tenant_id=config.tenant_id,
            connector_installation_id=jira.connector_installation_id,
            installation_generation=jira.installation_generation,
            origin=config.origin,
            store=store,
            patch_secret=patch_secret or InClusterKubernetesSecretPatchV1(),
        )
    )
    oauth = (
        JiraBrokerOAuthCoordinatorV1(
            configuration=jira.byoc_broker,
            credential=lambda: (
                environment.get(jira.byoc_broker.credential_reference.variable_name, "")
                if jira.byoc_broker
                else ""
            ),
            tenant_id=config.tenant_id,
            connector_id=jira.connector_installation_id,
            generation=jira.installation_generation,
            origin=config.origin,
            states=store.oauth_state_store(
                source_key="jira",
                connector_installation_id=jira.connector_installation_id,
                installation_generation=jira.installation_generation,
            ),
        )
        if jira.byoc_broker is not None
        else JiraOAuthCoordinatorV1(
            public_base_url=config.origin,
            client_id=jira.oauth_client_id,
            resolve_client_secret=lambda: environment.get(
                jira.oauth_client_secret_reference.variable_name, ""
            ),
            states=store.oauth_state_store(
                source_key="jira",
                connector_installation_id=jira.connector_installation_id,
                installation_generation=jira.installation_generation,
            ),
            app_credentials=publisher.load if publisher is not None else None,
        )
    )
    credential_manager = JiraOAuthCredentialManagerV1(
        oauth=oauth,
        versions=versions,
        custody=custody,
        resolve_bundle=resolver.resolve,
        secret_reference=SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        ),
        source_key="jira",
        connector_installation_id=jira.connector_installation_id,
        installation_generation=jira.installation_generation,
    )

    def require_current_generation() -> None:
        latest = store.latest_generation(
            connector_installation_id=jira.connector_installation_id,
            minimum_generation=jira.installation_generation,
        )
        saved = store.load(
            connector_installation_id=jira.connector_installation_id,
            installation_generation=jira.installation_generation,
        )
        if latest != jira.installation_generation or (
            saved is not None and saved.snapshot.state is SourceConnectionStateV1.DISCONNECTED
        ):
            raise TrialOnboardingError("Jira credential generation is no longer current")

    bridge = JiraSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        credential_entry=SourceOnboardingCredentialEntryV1(
            source_key="jira",
            lifecycle=lifecycle,
            store=custody,
        ),
        resolve_secret=resolver.resolve,
        tenant_id=config.tenant_id,
        source_instance_id=jira.source_instance_id,
        credential_variable_name=jira.credential_variable_name,
        disabled_configuration_path=jira.disabled_configuration_path,
        activation_directory=jira.activation_directory,
        oauth=oauth,
        credential_manager=credential_manager,
        persist_setup_context=store.save_jira_setup_context,
        load_setup_context=store.load_jira_setup_context,
        previous_configuration=previous_configuration,
        require_current_generation=require_current_generation,
    )
    return (
        SourceOnboardingBinding(lifecycle, _MountedJiraActions()),
        JiraSourceOnboardingHttpApp(
            bridge,
            installation_generation=jira.installation_generation,
            origin=config.origin,
            reconnect=reconnect,
            review_current_grant=review_current_grant,
            publisher_app=publisher,
            byoc_authorization=jira.byoc_broker is not None,
        ),
        bridge,
    )


class _JiraCurrentGenerationApp:
    def __init__(
        self,
        current: Callable[
            [],
            tuple[
                SourceOnboardingBinding, JiraSourceOnboardingHttpApp, JiraSourceOnboardingBridgeV1
            ],
        ],
    ) -> None:
        self._current = current

    def allows_unauthenticated(self, method: str, path: str) -> bool:
        return JiraSourceOnboardingHttpApp.allows_unauthenticated(method, path)

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        return self._current()[1].handle(method, path, headers, body, csrf_token=csrf_token)


def _compose_jira(
    config: SourceOnboardingRuntimeConfigV1,
    jira: JiraSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
    environment: Mapping[str, str],
    patch_secret: KubernetesSecretPatch | None = None,
) -> tuple[SourceOnboardingBinding, SourceOnboardingMountedApp]:
    cached: (
        tuple[SourceOnboardingBinding, JiraSourceOnboardingHttpApp, JiraSourceOnboardingBridgeV1]
        | None
    ) = None
    generation = 0

    target = KubernetesSecretTargetV1(
        namespace=jira.secret_namespace, secret_name=jira.secret_name, secret_key=jira.secret_key
    )
    mounted = MountedKubernetesSourceCredentialResolverV1(
        targets={"jira": target}, mount_roots={"jira": jira.secret_mount_root}
    )
    reference = SourceSecretReferenceV1(
        secret_id=(
            f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )
    )

    def handoff(predecessor_generation: int, *, start_successor: bool) -> None:
        versions = store.credential_version_store(
            source_key="jira",
            connector_installation_id=jira.connector_installation_id,
            installation_generation=predecessor_generation,
        )
        active = versions.active()
        if active is None:
            raise JiraCredentialHandoffBusyError("Jira predecessor credential is unavailable")
        owner = f"jira-handoff-{secrets.token_urlsafe(18)}"
        now = datetime.now(UTC)
        if not versions.claim_refresh(
            active.credential_version,
            owner=owner,
            now=now,
            lease_expires_at=now + timedelta(minutes=2),
        ):
            raise JiraCredentialHandoffBusyError("Jira credential refresh is in progress")
        fenced = not start_successor
        retired = False
        try:
            # Resolve again under the claimed version lease: an earlier refresh may have
            # staged another pair between the initial credential read and this claim.
            bundle = VersionedSourceCredentialResolverV1(mounted.resolve, versions).resolve(
                reference
            )
            pinned = versions.active()
            if (
                pinned is None
                or pinned.credential_version != active.credential_version
                or pinned.refresh_lease_owner != owner
                or pinned.refresh_lease_expires_at is None
                or pinned.refresh_lease_expires_at <= datetime.now(UTC)
            ):
                raise JiraCredentialHandoffBusyError(
                    "Jira credential version changed before handoff"
                )
            if start_successor:
                binding = current()[0]
                snapshot = binding.lifecycle.snapshot
                if snapshot.installation_generation != predecessor_generation:
                    raise JiraCredentialHandoffBusyError("Jira generation changed before handoff")
                if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
                    binding.lifecycle.disconnect(installation_generation=predecessor_generation)
                fenced = True
                store.start_successor(
                    connector_installation_id=jira.connector_installation_id,
                    predecessor_generation=predecessor_generation,
                )
            # No provider request runs inside this lease. Pending projection remains durable
            # if the new lifecycle or mounted confirmation needs an explicit retry.
            current()[2].stage_current_grant(token_bundle=bundle)
        finally:
            if fenced:
                try:
                    versions.require_reconnect(
                        active.credential_version,
                        now=datetime.now(UTC),
                        expected_refresh_owner=owner,
                    )
                    retired = True
                except SourceCredentialVersionError as error:
                    raise JiraCredentialHandoffBusyError(
                        "Jira credential lease expired during handoff"
                    ) from error
            if not retired:
                current_version = versions.active()
                if (
                    current_version is not None
                    and current_version.credential_version == active.credential_version
                    and current_version.refresh_lease_owner == owner
                ):
                    versions.release_refresh(active.credential_version, owner=owner)

    def review() -> None:
        binding, _, bridge = current()
        snapshot = binding.lifecycle.snapshot
        if (
            snapshot.state
            not in {
                SourceConnectionStateV1.SETUP,
                SourceConnectionStateV1.AUTHORIZATION_READY,
            }
            or snapshot.installation_generation <= jira.installation_generation
        ):
            raise TrialOnboardingError("Jira current grant review requires a disabled successor")
        versions = store.credential_version_store(
            source_key="jira",
            connector_installation_id=jira.connector_installation_id,
            installation_generation=snapshot.installation_generation,
        )
        # Always recover the successor's own pending/active digest, even when a crash left
        # its lifecycle in SETUP. Never fall back to a retired predecessor's credential.
        bundle = VersionedSourceCredentialResolverV1(mounted.resolve, versions).resolve(reference)
        predecessor = store.credential_version_store(
            source_key="jira",
            connector_installation_id=jira.connector_installation_id,
            installation_generation=snapshot.installation_generation - 1,
        )
        if predecessor.active() is not None:
            handoff(snapshot.installation_generation - 1, start_successor=False)
        bridge.review_current_grant(token_bundle=bundle)

    def reconnect() -> None:
        binding, _, bridge = current()
        snapshot = binding.lifecycle.snapshot
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            raise TrialOnboardingError("Jira reconnect requires an existing reviewed installation")
        if jira.byoc_broker is not None:
            broker = JiraBrokerOAuthCoordinatorV1(
                configuration=jira.byoc_broker,
                credential=lambda: (
                    environment.get(jira.byoc_broker.credential_reference.variable_name, "")
                    if jira.byoc_broker
                    else ""
                ),
                tenant_id=config.tenant_id,
                connector_id=jira.connector_installation_id,
                generation=snapshot.installation_generation,
                origin=config.origin,
                states=store.oauth_state_store(
                    source_key="jira",
                    connector_installation_id=jira.connector_installation_id,
                    installation_generation=snapshot.installation_generation,
                ),
            )
            if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
                binding.lifecycle.disconnect(
                    installation_generation=snapshot.installation_generation
                )
            broker.retire()
            store.start_successor(
                connector_installation_id=jira.connector_installation_id,
                predecessor_generation=snapshot.installation_generation,
            )
            return  # Broker successors require fresh provider consent, never old grant copying.
        if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
            # Any needed refresh finishes before pinning; none may run while the handoff owns
            # the old version lease. A busy old refresh leaves the lifecycle unchanged.
            bridge.reusable_token_bundle()
        handoff(snapshot.installation_generation, start_successor=True)
        review()

    def current() -> tuple[
        SourceOnboardingBinding, JiraSourceOnboardingHttpApp, JiraSourceOnboardingBridgeV1
    ]:
        nonlocal cached, generation
        latest = store.latest_generation(
            connector_installation_id=jira.connector_installation_id,
            minimum_generation=jira.installation_generation,
        )
        persisted = store.load(
            connector_installation_id=jira.connector_installation_id, installation_generation=latest
        )
        changed = (
            cached is not None
            and persisted is not None
            and cached[0].lifecycle.snapshot != persisted.snapshot
        )
        if cached is None or generation != latest or changed:
            previous = None
            if latest > jira.installation_generation:
                predecessor = jira_runtime_generation_v1(jira, latest - 1)
                path = predecessor.activation_directory / "jira-installation.json"
                for artifact in (path, predecessor.disabled_configuration_path):
                    if (
                        artifact.is_symlink()
                        or not artifact.is_file()
                        or artifact.stat().st_mode & 0o077
                        or artifact.stat().st_size > 1_048_576
                    ):
                        raise TrialOnboardingError("Jira predecessor artifact is not protected")
                previous = JiraCloudTrialInstallationConfigV1.model_validate_json(
                    path.read_bytes(), strict=True
                )
                approved = JiraCloudTrialInstallationConfigV1.model_validate_json(
                    predecessor.disabled_configuration_path.read_bytes(), strict=True
                )
                if (
                    not previous.enabled
                    or previous.tenant_id != config.tenant_id
                    or previous.source_instance_id != jira.source_instance_id
                    or previous.connector_installation_id != jira.connector_installation_id
                    or previous.installation_generation != latest - 1
                    or previous.model_copy(update={"enabled": False}) != approved
                ):
                    raise TrialOnboardingError(
                        "Jira predecessor artifact differs from reviewed authority"
                    )
                predecessor_lifecycle = store.load(
                    connector_installation_id=jira.connector_installation_id,
                    installation_generation=latest - 1,
                )
                if (
                    predecessor_lifecycle is None
                    or predecessor_lifecycle.snapshot.state
                    is not SourceConnectionStateV1.DISCONNECTED
                    or previous.expected_account_id
                    != predecessor_lifecycle.snapshot.authority_reference
                    or previous.allowed_project_ids
                    != frozenset(predecessor_lifecycle.snapshot.selected_scope_ids)
                ):
                    raise TrialOnboardingError(
                        "Jira predecessor lifecycle differs from reviewed authority"
                    )
            cached = _compose_jira_generation(
                config,
                jira_runtime_generation_v1(jira, latest),
                store=store,
                environment=environment,
                patch_secret=patch_secret,
                previous_configuration=previous,
                reconnect=reconnect,
                review_current_grant=review
                if previous is not None and jira.byoc_broker is None
                else None,
            )
            generation = latest
        return cached

    initial = current()
    return (
        SourceOnboardingBinding(
            initial[0].lifecycle,
            _MountedJiraActions(),
            lifecycle_provider=lambda: current()[0].lifecycle,
        ),
        _JiraCurrentGenerationApp(current),
    )


def compose_source_onboarding_runtime_v1(
    config: SourceOnboardingRuntimeConfigV1,
    *,
    environment: Mapping[str, str],
    patch_secret: KubernetesSecretPatch | None = None,
    machine_raw_custody: MachineOnboardingRawCustodyV1 | None = None,
) -> SourceOnboardingExecutableRuntimeV1:
    database_url = environment.get("FYRALIS_DATABASE_URL", "")
    bootstrap = environment.get("FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN", "")
    password_hash = environment.get("FYRALIS_SOURCE_ADMIN_PASSWORD_HASH", "")
    password_mode = config.admin_authentication == "password"
    if not database_url.strip() or (not password_mode and not bootstrap.strip()):
        raise ValueError("source onboarding database and bootstrap credentials are required")
    if password_mode and (not password_hash or bootstrap):
        raise ValueError("password authentication requires a password hash and no bootstrap token")
    if not password_mode and password_hash:
        raise ValueError("operator password hash requires password authentication mode")
    # Validate before composing any database/provider-facing dependency.
    if password_mode:
        from fyralis.app.source_admin_password import SourceAdminPasswordVerifier

        SourceAdminPasswordVerifier(SecretStr(password_hash))

    def connect() -> psycopg.Connection[tuple[object, ...]]:
        connection = psycopg.connect(database_url, connect_timeout=10)
        try:
            bind_tenant_session(connection, config.tenant_id)
        except BaseException:
            connection.close()
            raise
        return connection

    store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
    bindings: dict[str, SourceOnboardingBinding] = {}
    mounted_apps: dict[str, SourceOnboardingMountedApp] = {}
    closeables: list[_Closeable] = []
    telegram_acquisition_transport: TelegramProcessTransportV1 | None = None
    try:
        if config.jira is not None:
            binding, mounted = _compose_jira(
                config,
                config.jira,
                store=store,
                environment=environment,
                patch_secret=patch_secret,
            )
            bindings["jira"] = binding
            mounted_apps["jira"] = mounted
        if config.google_workspace is not None:
            google_workspace_runtime = compose_google_workspace_source_onboarding_runtime_v1(
                config.google_workspace,
                origin=config.origin,
                store=store,
                patch_secret=patch_secret,
            )
            google_services = google_workspace_runtime.service_bindings
            bindings["google_workspace"] = SourceOnboardingBinding(
                lifecycle=google_services["gmail"].lifecycle,
                adapter=google_services["gmail"].adapter,
                components=GoogleWorkspaceCurrentLifecyclesV1(google_services),
                lifecycle_provider=google_services["gmail"].current_lifecycle,
            )
            mounted_apps["google_workspace"] = google_workspace_runtime.mounted_app
        if config.github is not None:
            github_runtime = compose_github_source_onboarding_runtime_v1(
                config.github,
                origin=config.origin,
                store=store,
                patch_secret=patch_secret,
            )
            bindings["github"] = github_runtime.binding
            mounted_apps["github"] = github_runtime.mounted_app
        if config.discord is not None:
            discord_runtime = compose_discord_source_onboarding_runtime_v1(
                config.discord,
                tenant_id=config.tenant_id,
                origin=config.origin,
                store=store,
                patch_secret=patch_secret,
            )
            bindings["discord"] = discord_runtime.binding
            mounted_apps["discord"] = discord_runtime.mounted_app
        if config.slack_notion is not None:
            oauth_runtime = SlackNotionSourceOnboardingRuntimeV1(
                config.slack_notion,
                tenant_id=config.tenant_id,
                origin=config.origin,
                environment=environment,
                store=store,
                patch_secret=patch_secret,
            )
            for provider, binding in oauth_runtime.bindings.items():
                bindings[provider] = binding
            for mounted_provider, mounted_app in oauth_runtime.mounted_apps.items():
                mounted_apps[mounted_provider] = mounted_app
        if config.telegram is not None:
            telegram_runtime = compose_telegram_source_onboarding_runtime_v2(
                config.telegram,
                tenant_id=config.tenant_id,
                origin=config.origin,
                store=store,
                environment=environment,
                patch_secret=patch_secret,
            )
            bindings["telegram"] = telegram_runtime.binding
            mounted_apps["telegram"] = telegram_runtime.mounted_app
            closeables.append(telegram_runtime)
            telegram_acquisition_transport = getattr(
                telegram_runtime, "acquisition_transport", None
            )
        if config.signal is not None:
            signal_runtime = compose_signal_source_onboarding_runtime_v1(
                config.signal,
                tenant_id=config.tenant_id,
                origin=config.origin,
                store=store,
                environment=environment,
            )
            bindings["signal"] = signal_runtime.binding
            mounted_apps["signal"] = signal_runtime.mounted_app
            closeables.append(signal_runtime)
        if machine_raw_custody is not None:
            raw_custody = machine_raw_custody
        elif config.machine_raw_custody is not None and any(
            machine.source_key not in {"miro", "fireflies", "grafana", "figma", "ashby", "hibob"}
            for machine in config.machine_sources
        ):
            password_name = config.machine_raw_custody.kafka_sasl_password_variable_name
            sasl_password = environment.get(password_name, "") if password_name else None
            if password_name and not sasl_password:
                raise ValueError("machine onboarding Kafka SASL credential is unavailable")
            raw_custody = compose_machine_onboarding_raw_custody_v1(
                s3=config.machine_raw_custody.s3,
                kafka=config.machine_raw_custody.kafka,
                kafka_sasl_password=sasl_password,
            )
            closeables.append(raw_custody)
        else:
            raw_custody = None
        if config.machine_sources:
            for machine in config.machine_sources:
                runtime = compose_machine_source_onboarding_runtime_v1(
                    machine,
                    tenant_id=config.tenant_id,
                    origin=config.origin,
                    store=store,
                    raw_custody=raw_custody,
                    patch_secret=patch_secret,
                    environment=environment,
                )
                bindings[machine.source_key] = runtime.binding
                mounted_apps[machine.source_key] = runtime.mounted_app
        identities = [
            (
                binding.lifecycle.snapshot.connector_installation_id,
                binding.lifecycle.snapshot.installation_generation,
            )
            for binding in bindings.values()
        ]
        if config.google_workspace is not None:
            identities.extend(
                (
                    binding.lifecycle.snapshot.connector_installation_id,
                    binding.lifecycle.snapshot.installation_generation,
                )
                for name, binding in google_services.items()
                if name != "gmail"
            )
        if len(identities) != len(set(identities)):
            raise ValueError("configured sources must not share an installation generation")
        application = SourceOnboardingAdminHttpApp(
            SourceOnboardingAdminService(
                bindings=bindings,
                sync_progress=PostgresSourceSyncProgress(
                    connect,
                    tenant_id=config.tenant_id,
                    code_connector_installation_id=(
                        config.github.policy.connector_installation_id
                        if config.github is not None and config.github.policy is not None
                        else None
                    ),
                ),
            ),
            bootstrap_token=None if password_mode else SecretStr(bootstrap),
            password_hash=SecretStr(password_hash) if password_mode else None,
            origin=config.origin,
            secure_cookie=True,
            mounted_apps=mounted_apps,
        )
    except Exception:
        for closeable in reversed(closeables):
            closeable.close()
        raise
    return SourceOnboardingExecutableRuntimeV1(
        application,
        tuple(closeables),
        telegram_acquisition_transport=telegram_acquisition_transport,
    )
