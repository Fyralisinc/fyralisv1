"""Concrete single-tenant Sources hub; deployment supplies existing dependencies."""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Protocol, Self
from urllib.parse import urlsplit

import psycopg
from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_admin import (
    SourceOnboardingAdminService,
    SourceOnboardingBinding,
)
from fyralis.app.source_onboarding_admin_http import (
    SourceOnboardingAdminHttpApp,
    SourceOnboardingMountedApp,
)
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
    compose_google_gmail_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_jira import JiraSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
from fyralis.app.source_onboarding_slack_notion_runtime import (
    SlackNotionSourceOnboardingRuntimeConfigV1,
    SlackNotionSourceOnboardingRuntimeV1,
)
from fyralis.app.source_onboarding_telegram_runtime import (
    TelegramSourceOnboardingRuntimeConfigV1,
    compose_telegram_source_onboarding_runtime_v1,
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
    secret_namespace: str
    secret_name: str
    secret_key: str = "credential"
    secret_mount_root: Path
    disabled_configuration_path: Path
    activation_directory: Path

    @field_validator("secret_mount_root", "disabled_configuration_path", "activation_directory")
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("source onboarding paths must be absolute")
        return value


class SourceOnboardingRuntimeConfigV1(Contract):
    tenant_id: _Identifier
    origin: str
    jira: JiraSourceOnboardingRuntimeConfigV1 | None = None
    google_workspace_gmail: GoogleGmailSourceOnboardingRuntimeConfigV1 | None = None
    slack_notion: SlackNotionSourceOnboardingRuntimeConfigV1 | None = None
    telegram: TelegramSourceOnboardingRuntimeConfigV1 | None = None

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
            and self.google_workspace_gmail is None
            and self.slack_notion is None
            and self.telegram is None
        ):
            raise ValueError("source onboarding requires at least one configured source")
        targets: list[tuple[str, str, str]] = []
        mounts: list[Path] = []
        if self.jira is not None:
            targets.append(
                (self.jira.secret_namespace, self.jira.secret_name, self.jira.secret_key)
            )
            mounts.append((self.jira.secret_mount_root / self.jira.secret_key).resolve())
        if self.google_workspace_gmail is not None:
            google_target = self.google_workspace_gmail.target()
            targets.append(
                (google_target.namespace, google_target.secret_name, google_target.secret_key)
            )
            mounts.append(
                (
                    self.google_workspace_gmail.secret_mount_root / google_target.secret_key
                ).resolve()
            )
        if self.slack_notion is not None:
            for token in (self.slack_notion.slack_token, self.slack_notion.notion_token):
                target = token.target()
                targets.append((target.namespace, target.secret_name, target.secret_key))
                mounts.append((token.secret_mount_root / target.secret_key).resolve())
        if len(targets) != len(set(targets)):
            raise ValueError("configured sources must not share a Kubernetes Secret key")
        if len(mounts) != len(set(mounts)):
            raise ValueError("configured sources must not share a credential mount file")
        return self


def load_source_onboarding_runtime_config_v1(path: Path) -> SourceOnboardingRuntimeConfigV1:
    if not path.is_absolute():
        raise ValueError("source onboarding config path must be absolute")
    raw = path.read_bytes()
    if len(raw) > 65_536:
        raise ValueError("source onboarding config exceeded byte bound")
    return SourceOnboardingRuntimeConfigV1.model_validate_json(raw, strict=True)


def validate_source_onboarding_listen_v1(host: str, port: int) -> None:
    if not ipaddress.ip_address(host).is_loopback or not 1 <= port <= 65_535:
        raise ValueError("source onboarding requires a literal loopback IP and valid port")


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
    _closed: bool = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for closeable in reversed(self._close_callbacks):
            closeable.close()


def _compose_jira(
    config: SourceOnboardingRuntimeConfigV1,
    jira: JiraSourceOnboardingRuntimeConfigV1,
    *,
    store: PostgresSourceConnectionStoreV1,
) -> tuple[SourceOnboardingBinding, JiraSourceOnboardingHttpApp]:
    if not jira.secret_mount_root.is_dir():
        raise ValueError("source onboarding credential mount directory is unavailable")
    target = KubernetesSecretTargetV1(
        namespace=jira.secret_namespace, secret_name=jira.secret_name, secret_key=jira.secret_key
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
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
    custody = KubernetesSourceCredentialStoreV1(
        targets={"jira": target}, patch_secret=InClusterKubernetesSecretPatchV1()
    )
    bridge = JiraSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        credential_entry=SourceOnboardingCredentialEntryV1(
            source_key="jira",
            lifecycle=lifecycle,
            store=custody,
            resolve_credential=resolver.resolve,
        ),
        resolve_secret=resolver.resolve,
        tenant_id=config.tenant_id,
        source_instance_id=jira.source_instance_id,
        credential_variable_name=jira.credential_variable_name,
        disabled_configuration_path=jira.disabled_configuration_path,
        activation_directory=jira.activation_directory,
        persist_setup_context=store.save_jira_setup_context,
        load_setup_context=store.load_jira_setup_context,
    )
    return (
        SourceOnboardingBinding(lifecycle, _MountedJiraActions()),
        JiraSourceOnboardingHttpApp(
            bridge, installation_generation=jira.installation_generation, origin=config.origin
        ),
    )


def compose_source_onboarding_runtime_v1(
    config: SourceOnboardingRuntimeConfigV1,
    *,
    environment: Mapping[str, str],
) -> SourceOnboardingExecutableRuntimeV1:
    database_url = environment.get("FYRALIS_DATABASE_URL", "")
    bootstrap = environment.get("FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN", "")
    if not database_url.strip() or not bootstrap.strip():
        raise ValueError("source onboarding database and bootstrap credentials are required")
    store = PostgresSourceConnectionStoreV1(
        lambda: psycopg.connect(database_url, connect_timeout=10), tenant_id=config.tenant_id
    )
    bindings: dict[str, SourceOnboardingBinding] = {}
    mounted_apps: dict[str, SourceOnboardingMountedApp] = {}
    closeables: list[_Closeable] = []
    if config.jira is not None:
        binding, mounted = _compose_jira(config, config.jira, store=store)
        bindings["jira"] = binding
        mounted_apps["jira"] = mounted
    if config.google_workspace_gmail is not None:
        google_runtime = compose_google_gmail_source_onboarding_runtime_v1(
            config.google_workspace_gmail,
            origin=config.origin,
            store=store,
        )
        bindings["google_workspace"] = google_runtime.binding
        mounted_apps["google_workspace"] = google_runtime.mounted_app
    if config.slack_notion is not None:
        oauth_runtime = SlackNotionSourceOnboardingRuntimeV1(
            config.slack_notion,
            tenant_id=config.tenant_id,
            origin=config.origin,
            environment=environment,
            store=store,
        )
        for source_key, binding in oauth_runtime.bindings.items():
            bindings[source_key] = binding
        for source_key, oauth_mounted in oauth_runtime.mounted_apps.items():
            mounted_apps[source_key] = oauth_mounted
    if config.telegram is not None:
        telegram_runtime = compose_telegram_source_onboarding_runtime_v1(
            config.telegram,
            tenant_id=config.tenant_id,
            origin=config.origin,
            store=store,
            environment=environment,
        )
        bindings["telegram"] = telegram_runtime.binding
        mounted_apps["telegram"] = telegram_runtime.mounted_app
        closeables.append(telegram_runtime)
    try:
        identities = [
            (
                binding.lifecycle.snapshot.connector_installation_id,
                binding.lifecycle.snapshot.installation_generation,
            )
            for binding in bindings.values()
        ]
        if len(identities) != len(set(identities)):
            raise ValueError("configured sources must not share an installation generation")
        application = SourceOnboardingAdminHttpApp(
            SourceOnboardingAdminService(bindings=bindings),
            bootstrap_token=SecretStr(bootstrap),
            origin=config.origin,
            secure_cookie=True,
            mounted_apps=mounted_apps,
        )
    except Exception:
        for closeable in reversed(closeables):
            closeable.close()
        raise
    return SourceOnboardingExecutableRuntimeV1(application, tuple(closeables))
