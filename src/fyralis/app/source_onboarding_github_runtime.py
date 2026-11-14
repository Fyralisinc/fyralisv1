"""Concrete GitHub App composition for the authenticated Sources runtime."""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self
from urllib.request import OpenerDirector

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
)
from fyralis.app.source_onboarding_github import GitHubSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_github_http import GitHubSourceOnboardingHttpApp
from fyralis.connectors import (
    GitHubAppPrivateKeyV1,
    GitHubAppTokenExchangeConfigV1,
    GitHubCloudAcquisitionConfigV1,
    GitHubDiscoveryResultV1,
    GitHubInstallationAuthorityV1,
    SourceHttpLimitsV1,
    discover_github_repositories_v1,
    mint_github_installation_token_v1,
    uninstall_github_app_v1,
)
from fyralis.foundation import Clock, Contract


class GitHubSourceOnboardingRuntimeConfigV1(Contract):
    """Secret-free deployment input for one GitHub App installation generation."""

    authority: GitHubInstallationAuthorityV1
    http_limits: SourceHttpLimitsV1
    canary_item_limit: int = Field(ge=1, le=100)
    page_size: int = Field(default=100, ge=1, le=100)
    max_pages: int = Field(default=10, ge=1, le=100)
    max_requests: int = Field(default=20, ge=1, le=1_000)
    production_page_size: int = Field(default=100, ge=1, le=100)
    production_max_pages: int = Field(default=100, ge=1, le=1_000)
    production_max_requests: int = Field(default=1_000, ge=1, le=10_000)
    private_key_namespace: str
    private_key_secret_name: str
    private_key_secret_key: str = "private-key.pem"
    private_key_mount_root: Path
    webhook_namespace: str
    webhook_secret_name: str
    webhook_secret_key: str = "webhook-secret"
    webhook_mount_root: Path
    disabled_authority_path: Path
    activation_directory: Path

    @field_validator(
        "private_key_mount_root",
        "webhook_mount_root",
        "disabled_authority_path",
        "activation_directory",
    )
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        if not value.is_absolute():
            raise ValueError("GitHub onboarding paths must be absolute")
        return value

    @model_validator(mode="after")
    def exact_secret_projection_and_artifacts(self) -> Self:
        private_target = self.private_key_target()
        webhook_target = self.webhook_target()
        private_reference = self._reference(private_target)
        webhook_reference = self._reference(webhook_target)
        enabled_path = self.activation_directory / "github-installation.json"
        if (
            self.authority.enabled
            or len(self.authority.allowed_repository_ids) > 500
            or self.authority.credential_private_key_reference.secret_id != private_reference
            or self.authority.webhook_secret_reference.secret_id != webhook_reference
            or self.disabled_authority_path.resolve() == enabled_path.resolve()
        ):
            raise ValueError("GitHub onboarding authority or deployment boundary differs")
        return self

    def private_key_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.private_key_namespace,
            secret_name=self.private_key_secret_name,
            secret_key=self.private_key_secret_key,
        )

    def webhook_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.webhook_namespace,
            secret_name=self.webhook_secret_name,
            secret_key=self.webhook_secret_key,
        )

    @staticmethod
    def _reference(target: KubernetesSecretTargetV1) -> str:
        return (
            "secret://kubernetes/"
            f"{target.namespace}/{target.secret_name}/{target.secret_key}"
        )


class _MountedGitHubActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted GitHub setup route")


@dataclass(frozen=True, slots=True)
class GitHubSourceOnboardingRuntimeV1:
    binding: SourceOnboardingBinding
    mounted_app: GitHubSourceOnboardingHttpApp


def compose_github_source_onboarding_runtime_v1(
    config: GitHubSourceOnboardingRuntimeConfigV1,
    *,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    opener: OpenerDirector | Any | None = None,
    clock: Clock | None = None,
    sleep: Callable[[float], None] = time.sleep,
    patch_secret: KubernetesSecretPatch | None = None,
) -> GitHubSourceOnboardingRuntimeV1:
    """Bind mounted App secrets and native GitHub reads to one durable lifecycle."""
    if not config.private_key_mount_root.is_dir() or not config.webhook_mount_root.is_dir():
        raise ValueError("GitHub credential mount directory is unavailable")
    private_target = config.private_key_target()
    webhook_target = config.webhook_target()
    resolver = MountedKubernetesSourceCredentialResolverV1(
        targets={"github_private_key": private_target, "github_webhook": webhook_target},
        mount_roots={
            "github_private_key": config.private_key_mount_root,
            "github_webhook": config.webhook_mount_root,
        },
    )
    credential_store = KubernetesSourceCredentialStoreV1(
        targets={
            "github_private_key": private_target,
            "github_webhook": webhook_target,
        },
        patch_secret=patch_secret or InClusterKubernetesSecretPatchV1(),
    )
    lifecycle = store.load(
        connector_installation_id=config.authority.connector_installation_id,
        installation_generation=config.authority.installation_generation,
    )
    if lifecycle is None:
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=config.authority.connector_installation_id,
            installation_generation=config.authority.installation_generation,
            canary_item_limit=config.canary_item_limit,
            commit_transition=store.commit_transition,
        )
    elif lifecycle.snapshot.canary_item_limit != config.canary_item_limit:
        raise ValueError("GitHub canary bound changed for the saved generation")

    disabled_path = config.disabled_authority_path
    enabled_path = config.activation_directory / "github-installation.json"

    def persist_authority(authority: GitHubInstallationAuthorityV1) -> None:
        write_private_contract(enabled_path if authority.enabled else disabled_path, authority)

    def load_authority(enabled: bool) -> GitHubInstallationAuthorityV1:
        path = enabled_path if enabled else disabled_path
        try:
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_mode & 0o077
                or path.stat().st_size > 1_048_576
            ):
                raise ValueError("unprotected authority")
            authority = GitHubInstallationAuthorityV1.model_validate_json(
                path.read_bytes(), strict=True
            )
        except Exception as error:
            raise TrialOnboardingError(
                "GitHub reviewed authority is unavailable or invalid"
            ) from error
        if authority.enabled is not enabled:
            raise TrialOnboardingError("GitHub authority enablement differs from its path")
        return authority

    def discover(authority: GitHubInstallationAuthorityV1) -> GitHubDiscoveryResultV1:
        try:
            private_key = resolver.resolve(
                SourceSecretReferenceV1(
                    secret_id=authority.credential_private_key_reference.secret_id
                )
            )
            # Confirm the webhook projection before an authority can become reviewable. Its bytes
            # remain in custody and are not used by this read-only setup flow.
            resolver.resolve(
                SourceSecretReferenceV1(secret_id=authority.webhook_secret_reference.secret_id)
            )
            transient = authority.model_copy(update={"enabled": True})
            token = mint_github_installation_token_v1(
                GitHubAppTokenExchangeConfigV1(
                    authority=transient, http_limits=config.http_limits
                ),
                GitHubAppPrivateKeyV1(private_key=private_key),
                current_authority=lambda: transient,
                clock=clock,
                opener=opener,
                sleep=sleep,
            )
            return discover_github_repositories_v1(
                GitHubCloudAcquisitionConfigV1(
                    authority=transient,
                    http_limits=config.http_limits,
                    page_size=config.page_size,
                    max_pages=config.max_pages,
                    max_resources=len(transient.allowed_repository_ids),
                    max_requests=config.max_requests,
                ),
                token.credential,
                opener=opener,
                sleep=sleep,
            )
        except Exception as error:
            raise TrialOnboardingError("GitHub App verification failed safely") from error

    def uninstall(authority: GitHubInstallationAuthorityV1) -> None:
        try:
            private_key = resolver.resolve(
                SourceSecretReferenceV1(
                    secret_id=authority.credential_private_key_reference.secret_id
                )
            )
            uninstall_github_app_v1(
                GitHubAppTokenExchangeConfigV1(
                    authority=authority, http_limits=config.http_limits
                ),
                GitHubAppPrivateKeyV1(private_key=private_key),
                current_authority=lambda: load_authority(True),
                clock=clock,
                opener=opener,
                sleep=sleep,
            )
        except Exception as error:
            raise TrialOnboardingError("GitHub App uninstall failed safely") from error

    def retire_credentials() -> None:
        for source_key in ("github_private_key", "github_webhook"):
            credential_store.put(
                source_key=source_key,
                connector_installation_id=config.authority.connector_installation_id,
                installation_generation=config.authority.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )

    bridge = GitHubSourceOnboardingBridgeV1(
        lifecycle=lifecycle,
        authority_template=config.authority,
        verify_installation=discover,
        run_bounded_canary=lambda authority, limit: min(
            len(discover(authority).repositories), limit
        ),
        persist_authority=persist_authority,
        load_authority=load_authority,
        uninstall_installation=uninstall,
        retire_credentials=retire_credentials,
    )
    return GitHubSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(lifecycle, _MountedGitHubActions()),
        mounted_app=GitHubSourceOnboardingHttpApp(
            bridge,
            installation_generation=config.authority.installation_generation,
            origin=origin,
        ),
    )


__all__ = [
    "GitHubSourceOnboardingRuntimeConfigV1",
    "GitHubSourceOnboardingRuntimeV1",
    "compose_github_source_onboarding_runtime_v1",
]
