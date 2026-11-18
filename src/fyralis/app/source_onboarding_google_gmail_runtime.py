"""Concrete Google Workspace Gmail DWD onboarding composition."""

from __future__ import annotations

import ipaddress
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_credential_custody import (
    KubernetesSecretTargetV1,
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.source_onboarding_google_gmail import GoogleGmailSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_google_gmail_http import GoogleGmailSourceOnboardingHttpApp
from fyralis.connectors.gmail.types import GmailInstallationConfigV1
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdAuthorityV1
from fyralis.foundation import Contract


def _directory_origin(value: str) -> str:
    parsed = urlsplit(value)
    if (
        parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("Google Directory API URL must be an unambiguous origin")
    normalized = value.rstrip("/")
    if normalized == "https://admin.googleapis.com":
        return normalized
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError(
            "provider-free Google Directory URL must use literal loopback HTTP"
        ) from error
    if parsed.scheme != "http" or not address.is_loopback or parsed.port is None:
        raise ValueError("provider-free Google Directory URL must use literal loopback HTTP")
    return normalized


class GoogleGmailSourceOnboardingRuntimeConfigV1(Contract):
    """Secret-free deployment input for one Gmail-through-DWD generation."""

    authority: GoogleWorkspaceDwdAuthorityV1
    gmail: GmailInstallationConfigV1
    directory_base_url: str = "https://admin.googleapis.com"
    directory_customer_id: str = Field(min_length=1, max_length=256, pattern=r"^\S+$")
    administrator_subject: str
    canary_item_limit: int = Field(ge=1, le=100)
    secret_namespace: str
    secret_name: str
    secret_key: str = "service-account.json"
    secret_mount_root: Path
    disabled_configuration_path: Path
    activation_directory: Path
    directory_max_pages: int = Field(default=10, ge=1, le=1_000)

    @field_validator("directory_base_url")
    @classmethod
    def validate_directory_origin(cls, value: str) -> str:
        return _directory_origin(value)

    @field_validator("secret_mount_root", "disabled_configuration_path", "activation_directory")
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("Google Workspace onboarding paths must be absolute")
        return value

    @model_validator(mode="after")
    def authority_and_installation_match(self) -> Self:
        target = KubernetesSecretTargetV1(
            namespace=self.secret_namespace,
            secret_name=self.secret_name,
            secret_key=self.secret_key,
        )
        expected_reference = (
            f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
        )
        if (
            not self.authority.enabled
            or self.gmail.enabled
            or self.gmail.tenant_id != self.authority.tenant_id
            or self.administrator_subject.casefold() not in self.authority.allowed_subjects
            or self.authority.key_reference.secret_id != expected_reference
        ):
            raise ValueError("Google Workspace authority and Gmail installation differ")
        return self

    def target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.secret_namespace,
            secret_name=self.secret_name,
            secret_key=self.secret_key,
        )


class _MountedGoogleActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted Google Workspace setup route")


@dataclass(frozen=True, slots=True)
class GoogleGmailSourceOnboardingRuntimeV1:
    binding: SourceOnboardingBinding
    mounted_app: GoogleGmailSourceOnboardingHttpApp


def compose_google_gmail_source_onboarding_runtime_v1(
    config: GoogleGmailSourceOnboardingRuntimeConfigV1,
    *,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    route_prefix: str = "/sources/google_workspace/setup",
    credential_ready: Callable[[], None] | None = None,
) -> GoogleGmailSourceOnboardingRuntimeV1:
    """Bind the exact projected DWD key to the durable Gmail onboarding lifecycle."""
    if not config.secret_mount_root.is_dir():
        raise ValueError("Google Workspace credential mount directory is unavailable")
    target = config.target()
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"google_workspace": target},
        mount_roots={"google_workspace": config.secret_mount_root},
    )
    # Import locally: the current-authority helper also owns this configuration contract.
    from fyralis.app.google_gmail_current_authority import google_gmail_runtime_generation_v1

    cached: GoogleGmailSourceOnboardingHttpApp | None = None

    def current_lifecycle() -> SourceConnectionLifecycleV1:
        generation = store.latest_generation(
            connector_installation_id=config.gmail.connector_installation_id,
            minimum_generation=config.gmail.installation_generation,
        )
        lifecycle = store.load(
            connector_installation_id=config.gmail.connector_installation_id,
            installation_generation=generation,
        )
        if lifecycle is None:
            lifecycle = SourceConnectionLifecycleV1(
                connector_installation_id=config.gmail.connector_installation_id,
                installation_generation=generation,
                canary_item_limit=config.canary_item_limit,
                commit_transition=store.commit_transition,
            )
        if lifecycle.snapshot.canary_item_limit != config.canary_item_limit:
            raise ValueError("Google Workspace canary bound changed for the saved generation")
        return lifecycle

    def current_app() -> GoogleGmailSourceOnboardingHttpApp:
        nonlocal cached
        lifecycle = current_lifecycle()
        if cached is not None and cached.lifecycle.snapshot == lifecycle.snapshot:
            return cached
        generation = lifecycle.snapshot.installation_generation
        effective = google_gmail_runtime_generation_v1(config, generation)

        def validate_current() -> None:
            latest = current_lifecycle()
            if latest.snapshot != lifecycle.snapshot or latest.snapshot.state in {
                SourceConnectionStateV1.DISCONNECTED,
                SourceConnectionStateV1.ACTION_REQUIRED,
            }:
                raise ValueError("Gmail setup generation is no longer current")

        def reconnect() -> None:
            latest = current_lifecycle()
            if latest.snapshot != lifecycle.snapshot:
                raise ValueError("Gmail reconnect generation is stale")
            if latest.snapshot.state is SourceConnectionStateV1.SETUP:
                raise ValueError("Gmail setup is already awaiting verification")
            if latest.snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
                latest.disconnect(installation_generation=generation)
            store.start_successor(
                connector_installation_id=config.gmail.connector_installation_id,
                predecessor_generation=generation,
            )

        bridge = GoogleGmailSourceOnboardingBridgeV1(
            lifecycle=lifecycle,
            authority=effective.authority,
            current_authority=lambda: config.authority,
            resolve_secret=resolver.resolve,
            configuration=effective.gmail,
            directory_base_url=effective.directory_base_url,
            directory_customer_id=effective.directory_customer_id,
            administrator_subject=effective.administrator_subject.casefold(),
            disabled_configuration_path=effective.disabled_configuration_path,
            activation_directory=effective.activation_directory,
            directory_max_pages=effective.directory_max_pages,
            validate_current=validate_current,
        )
        cached = GoogleGmailSourceOnboardingHttpApp(
            bridge,
            installation_generation=generation,
            origin=origin,
            route_prefix=route_prefix,
            reconnect=reconnect,
            credential_ready=credential_ready,
        )
        return cached

    lifecycle = current_lifecycle()
    return GoogleGmailSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(
            lifecycle,
            _MountedGoogleActions(),
            lifecycle_provider=current_lifecycle,
        ),
        mounted_app=_CurrentGmailHttpApp(current_app, current_lifecycle),
    )


class _CurrentGmailHttpApp(GoogleGmailSourceOnboardingHttpApp):
    """Resolve current native generation for each authenticated request, including restarts."""

    def __init__(
        self,
        current: Callable[[], GoogleGmailSourceOnboardingHttpApp],
        lifecycle: Callable[[], SourceConnectionLifecycleV1],
    ) -> None:
        self._current = current
        self._lifecycle = lifecycle

    @property
    def lifecycle(self) -> SourceConnectionLifecycleV1:
        return self._lifecycle()

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        return self._current().handle(method, path, headers, body, csrf_token=csrf_token)


__all__ = [
    "GoogleGmailSourceOnboardingRuntimeConfigV1",
    "GoogleGmailSourceOnboardingRuntimeV1",
    "compose_google_gmail_source_onboarding_runtime_v1",
]
