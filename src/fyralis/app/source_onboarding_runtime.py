"""Concrete single-tenant Jira Sources hub; deployment supplies existing dependencies."""

from __future__ import annotations

import ipaddress
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

import psycopg
from pydantic import Field, SecretStr, field_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_admin import (
    SourceOnboardingAdminService,
    SourceOnboardingBinding,
)
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpApp
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_jira import JiraSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_jira_http import JiraSourceOnboardingHttpApp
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
    jira: JiraSourceOnboardingRuntimeConfigV1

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


def compose_source_onboarding_runtime_v1(
    config: SourceOnboardingRuntimeConfigV1,
    *,
    environment: Mapping[str, str],
) -> SourceOnboardingAdminHttpApp:
    database_url = environment.get("FYRALIS_DATABASE_URL", "")
    bootstrap = environment.get("FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN", "")
    if not database_url.strip() or not bootstrap.strip():
        raise ValueError("source onboarding database and bootstrap credentials are required")
    jira = config.jira
    if not jira.secret_mount_root.is_dir():
        raise ValueError("source onboarding credential mount directory is unavailable")
    target = KubernetesSecretTargetV1(
        namespace=jira.secret_namespace, secret_name=jira.secret_name, secret_key=jira.secret_key
    )
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"jira": target}, mount_roots={"jira": jira.secret_mount_root}
    )
    store = PostgresSourceConnectionStoreV1(
        lambda: psycopg.connect(database_url, connect_timeout=10), tenant_id=config.tenant_id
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
    return SourceOnboardingAdminHttpApp(
        SourceOnboardingAdminService(
            bindings={"jira": SourceOnboardingBinding(lifecycle, _MountedJiraActions())}
        ),
        bootstrap_token=SecretStr(bootstrap),
        origin=config.origin,
        secure_cookie=True,
        mounted_apps={
            "jira": JiraSourceOnboardingHttpApp(
                bridge, installation_generation=jira.installation_generation, origin=config.origin
            )
        },
    )
