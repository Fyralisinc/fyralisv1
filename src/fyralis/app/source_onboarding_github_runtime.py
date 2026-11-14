"""Concrete GitHub App composition for the authenticated Sources runtime."""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self
from urllib.request import OpenerDirector

from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_admin import SourceOnboardingBinding
from fyralis.app.source_onboarding_admin_http import (
    SourceOnboardingAdminHttpResponse,
    SourceOnboardingMountedApp,
)
from fyralis.app.source_onboarding_credential_custody import (
    InClusterKubernetesSecretPatchV1,
    KubernetesSecretPatch,
    KubernetesSecretTargetV1,
    KubernetesSourceCredentialStoreV1,
    MountedKubernetesSourceCredentialResolverV1,
    SourceCredentialProjectionPendingError,
)
from fyralis.app.source_onboarding_github import GitHubSourceOnboardingBridgeV1
from fyralis.app.source_onboarding_github_canary import capture_github_onboarding_canary_v1
from fyralis.app.source_onboarding_github_guided import GitHubGuidedSourceOnboardingV1
from fyralis.app.source_onboarding_github_http import GitHubSourceOnboardingHttpApp
from fyralis.app.source_onboarding_github_manifest import (
    GitHubAppManifestCoordinatorV1,
    GitHubAppManifestCustodyV1,
    GitHubAppManifestGrantV1,
    GitHubAppRegistrationContextV1,
)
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
from fyralis.connectors.github import (
    GitHubAppInstallationDiscoveryConfigV1,
    GitHubCapabilityV1,
    GitHubRepositoryDiscoveryTokenConfigV1,
    GitHubSecretReferenceV1,
    discover_github_app_installation_v1,
    discover_github_installation_repositories_v1,
    mint_github_repository_discovery_token_v1,
)
from fyralis.foundation import Clock, Contract


class GitHubOnboardingPolicyV1(Contract):
    tenant_id: str = Field(min_length=1)
    source_instance_id: str = Field(min_length=1)
    connector_installation_id: str = Field(min_length=1)
    installation_generation: int = Field(ge=1)
    approved_closed_history_days: int = Field(ge=0, le=3650)
    enabled_capabilities: tuple[GitHubCapabilityV1, ...]
    normalizer_policy_version: str = Field(min_length=1)
    adapter_policy_version: str = Field(min_length=1)
    graph_policy_version: str = Field(min_length=1)


class GitHubSourceOnboardingRuntimeConfigV1(Contract):
    """Secret-free deployment input for one GitHub App installation generation."""

    authority: GitHubInstallationAuthorityV1 | None = None
    policy: GitHubOnboardingPolicyV1 | None = None
    registration_secret_key: str = "registration.json"
    app_name: str = "Fyralis"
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
        if self.authority is None:
            if self.policy is None:
                raise ValueError("GitHub guided setup requires policy")
            if (
                private_target.namespace != webhook_target.namespace
                or private_target.secret_name != webhook_target.secret_name
                or len(
                    {
                        private_target.secret_key,
                        webhook_target.secret_key,
                        self.registration_secret_key,
                    }
                )
                != 3
                or GitHubCapabilityV1.METADATA not in self.policy.enabled_capabilities
                or not self.policy.enabled_capabilities
            ):
                raise ValueError("GitHub guided setup requires one distinct-key Secret")
            if self.disabled_authority_path.resolve() == enabled_path.resolve():
                raise ValueError("GitHub onboarding authority or deployment boundary differs")
            return self
        if self.policy is not None:
            raise ValueError("GitHub authority and guided policy are mutually exclusive")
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

    def candidate_authority(self) -> GitHubInstallationAuthorityV1:
        if self.authority is not None:
            return self.authority
        path = self.disabled_authority_path.with_name("github-candidate.json")
        if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_size > 1_048_576:
            raise TrialOnboardingError("GitHub candidate authority is unprotected")
        value = GitHubInstallationAuthorityV1.model_validate_json(path.read_bytes(), strict=True)
        assert self.policy is not None
        if value.enabled or any(
            getattr(value, key) != item for key, item in self.policy.model_dump().items()
        ):
            raise TrialOnboardingError("GitHub candidate policy differs")
        if value.credential_private_key_reference.secret_id != self._reference(
            self.private_key_target()
        ) or value.webhook_secret_reference.secret_id != self._reference(self.webhook_target()):
            raise TrialOnboardingError("GitHub candidate credential targets differ")
        return value

    def for_generation(self, generation: int) -> GitHubSourceOnboardingRuntimeConfigV1:
        if self.policy is None or generation == self.policy.installation_generation:
            return self
        if generation < self.policy.installation_generation:
            raise ValueError("GitHub successor generation cannot go backwards")
        return self.model_copy(
            update={
                "policy": self.policy.model_copy(update={"installation_generation": generation}),
                "disabled_authority_path": self.disabled_authority_path.parent
                / f"generation-{generation}"
                / self.disabled_authority_path.name,
                "activation_directory": self.activation_directory / f"generation-{generation}",
            }
        )

    def webhook_target(self) -> KubernetesSecretTargetV1:
        return KubernetesSecretTargetV1(
            namespace=self.webhook_namespace,
            secret_name=self.webhook_secret_name,
            secret_key=self.webhook_secret_key,
        )

    @staticmethod
    def _reference(target: KubernetesSecretTargetV1) -> str:
        return f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"


class _MountedGitHubActions:
    def available_actions(self, snapshot: SourceConnectionSnapshotV1) -> tuple[str, ...]:
        return ()

    def apply_action(self, *, action: str, lifecycle: SourceConnectionLifecycleV1) -> None:
        raise ValueError("use the mounted GitHub setup route")


@dataclass(frozen=True, slots=True)
class GitHubSourceOnboardingRuntimeV1:
    binding: SourceOnboardingBinding
    mounted_app: SourceOnboardingMountedApp
    finish_disconnect: Callable[[], None] | None = None


def _compose_github_generation_v1(
    config: GitHubSourceOnboardingRuntimeConfigV1,
    *,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    opener: OpenerDirector | Any | None = None,
    clock: Clock | None = None,
    sleep: Callable[[float], None] = time.sleep,
    patch_secret: KubernetesSecretPatch | None = None,
    reconnect: Callable[[], None] | None = None,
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
    identity = config.authority or config.policy
    assert identity is not None
    lifecycle = store.load(
        connector_installation_id=identity.connector_installation_id,
        installation_generation=identity.installation_generation,
    )
    if lifecycle is None:
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=identity.connector_installation_id,
            installation_generation=identity.installation_generation,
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
                GitHubAppTokenExchangeConfigV1(authority=transient, http_limits=config.http_limits),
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

    def verify_recovery(authority: GitHubInstallationAuthorityV1) -> GitHubDiscoveryResultV1:
        if (
            store.latest_generation(
                connector_installation_id=authority.connector_installation_id,
                minimum_generation=authority.installation_generation,
            )
            != authority.installation_generation
        ):
            raise TrialOnboardingError("Recover only the current GitHub generation")
        key = GitHubAppPrivateKeyV1(
            private_key=resolver.resolve(
                SourceSecretReferenceV1(
                    secret_id=authority.credential_private_key_reference.secret_id
                )
            )
        )
        installed = discover_github_app_installation_v1(
            GitHubAppInstallationDiscoveryConfigV1(
                app_id=authority.github_app_id,
                owner_id=authority.provider_account_id,
                owner_type=authority.provider_account_type,
                enabled_capabilities=authority.enabled_capabilities,
                http_limits=config.http_limits,
            ),
            key,
            opener=opener,
            clock=clock,
            sleep=sleep,
        )
        if installed.installation_id != authority.provider_installation_id:
            raise TrialOnboardingError("GitHub installation changed; use successor reconnect")
        return discover(authority)

    def uninstall(authority: GitHubInstallationAuthorityV1) -> None:
        try:
            private_key = resolver.resolve(
                SourceSecretReferenceV1(
                    secret_id=authority.credential_private_key_reference.secret_id
                )
            )
            uninstall_github_app_v1(
                GitHubAppTokenExchangeConfigV1(authority=authority, http_limits=config.http_limits),
                GitHubAppPrivateKeyV1(private_key=private_key),
                current_authority=lambda: load_authority(True),
                clock=clock,
                opener=opener,
                sleep=sleep,
            )
        except Exception as error:
            raise TrialOnboardingError("GitHub App uninstall failed safely") from error

    def retire_credentials() -> None:
        if (
            config.policy is not None
            and store.latest_generation(
                connector_installation_id=identity.connector_installation_id,
                minimum_generation=identity.installation_generation,
            )
            != identity.installation_generation
        ):
            raise TrialOnboardingError(
                "GitHub predecessor credentials cannot retire successor keys"
            )
        for source_key in ("github_private_key", "github_webhook"):
            credential_store.put(
                source_key=source_key,
                connector_installation_id=identity.connector_installation_id,
                installation_generation=identity.installation_generation,
                credential=SecretStr("revoked-" + secrets.token_urlsafe(48)),
            )

    def run_canary(authority: GitHubInstallationAuthorityV1, limit: int) -> int:
        transient = authority.model_copy(update={"enabled": True})
        recovery = next(
            (
                r.sequence
                for r in reversed(lifecycle.receipts)
                if r.from_state is SourceConnectionStateV1.ACTION_REQUIRED
                and r.to_state is SourceConnectionStateV1.SCOPE_SELECTED
            ),
            None,
        )
        canary_name = f"github-canary-{authority.installation_generation}"
        if recovery is not None:
            canary_name += f"-recovery-{recovery}"

        def current() -> GitHubInstallationAuthorityV1:
            reviewed = load_authority(False)
            return reviewed.model_copy(update={"enabled": True})

        private_key = resolver.resolve(
            SourceSecretReferenceV1(secret_id=authority.credential_private_key_reference.secret_id)
        )
        token = mint_github_installation_token_v1(
            GitHubAppTokenExchangeConfigV1(authority=transient, http_limits=config.http_limits),
            GitHubAppPrivateKeyV1(private_key=private_key),
            current_authority=current,
            clock=clock,
            opener=opener,
            sleep=sleep,
        )
        return capture_github_onboarding_canary_v1(
            configuration=GitHubCloudAcquisitionConfigV1(
                authority=transient,
                http_limits=config.http_limits,
                page_size=limit,
                max_pages=1,
                max_resources=limit,
                max_requests=config.max_requests,
            ),
            credential=token.credential,
            root=disabled_path.parent / canary_name,
            current_authority=current,
            opener=opener,
            sleep=sleep,
        )

    def build_bridge(
        template: GitHubInstallationAuthorityV1, first: GitHubDiscoveryResultV1 | None = None
    ) -> GitHubSourceOnboardingBridgeV1:
        return GitHubSourceOnboardingBridgeV1(
            lifecycle=lifecycle,
            authority_template=template,
            verify_installation=lambda authority: first or discover(authority),
            run_bounded_canary=run_canary,
            persist_authority=persist_authority,
            load_authority=load_authority,
            uninstall_installation=uninstall,
            retire_credentials=retire_credentials,
            verify_recovery=verify_recovery,
        )

    guided: GitHubGuidedSourceOnboardingV1 | None = None
    if config.authority is not None:
        bridge = build_bridge(config.authority)
    else:
        policy = config.policy
        assert policy is not None
        context_target = KubernetesSecretTargetV1(
            namespace=private_target.namespace,
            secret_name=private_target.secret_name,
            secret_key=config.registration_secret_key,
        )
        context_resolver = MountedKubernetesSourceCredentialResolverV1(
            targets={"github_context": context_target},
            mount_roots={"github_context": config.private_key_mount_root},
        )

        def load_context() -> GitHubAppRegistrationContextV1 | None:
            path = config.private_key_mount_root / config.registration_secret_key
            if not path.exists():
                return None
            context = GitHubAppRegistrationContextV1.model_validate_json(
                context_resolver.resolve(
                    SourceSecretReferenceV1(secret_id=config._reference(context_target))
                ).get_secret_value(),
                strict=True,
            )
            if context.installation_generation < policy.installation_generation:
                previous = store.load(
                    connector_installation_id=policy.connector_installation_id,
                    installation_generation=context.installation_generation,
                )
                if (
                    previous is not None
                    and previous.snapshot.state is SourceConnectionStateV1.DISCONNECTED
                ):
                    return None
            if context.private_key_reference.secret_id != config._reference(
                private_target
            ) or context.webhook_secret_reference.secret_id != config._reference(webhook_target):
                raise TrialOnboardingError("GitHub registration credential targets differ")
            return context

        def make_context(grant: GitHubAppManifestGrantV1) -> GitHubAppRegistrationContextV1:
            return GitHubAppRegistrationContextV1(
                connector_installation_id=policy.connector_installation_id,
                installation_generation=policy.installation_generation,
                github_app_id=grant.github_app_id,
                app_slug=grant.app_slug,
                app_html_url=grant.app_html_url,
                owner_id=grant.owner_id,
                owner_login=grant.owner_login,
                owner_type=grant.owner_type,
                private_key_reference=GitHubSecretReferenceV1(
                    secret_id=config._reference(private_target)
                ),
                webhook_secret_reference=GitHubSecretReferenceV1(
                    secret_id=config._reference(webhook_target)
                ),
            )

        candidate_path = config.disabled_authority_path.with_name("github-candidate.json")

        def load_candidate() -> GitHubInstallationAuthorityV1:
            return config.candidate_authority()

        def discover_candidate(
            context: GitHubAppRegistrationContextV1,
        ) -> tuple[GitHubInstallationAuthorityV1, GitHubDiscoveryResultV1]:
            if load_context() != context:
                raise SourceCredentialProjectionPendingError(
                    "GitHub App credentials are still updating in Kubernetes. "
                    "Wait a moment, then click 'I installed the App — verify' again. "
                    "You do not need to recreate the App."
                )
            key = GitHubAppPrivateKeyV1(
                private_key=resolver.resolve(
                    SourceSecretReferenceV1(secret_id=context.private_key_reference.secret_id)
                )
            )
            resolver.resolve(
                SourceSecretReferenceV1(secret_id=context.webhook_secret_reference.secret_id)
            )
            installed = discover_github_app_installation_v1(
                GitHubAppInstallationDiscoveryConfigV1(
                    app_id=context.github_app_id,
                    owner_id=context.owner_id,
                    owner_type=context.owner_type,
                    enabled_capabilities=policy.enabled_capabilities,
                    http_limits=config.http_limits,
                ),
                key,
                opener=opener,
                clock=clock,
                sleep=sleep,
            )
            transient = GitHubInstallationAuthorityV1(
                **policy.model_dump(),
                github_app_id=context.github_app_id,
                provider_installation_id=installed.installation_id,
                provider_account_id=installed.account_id,
                provider_account_type=installed.account_type,
                allowed_repository_ids=(1,),
                enabled=True,
                credential_private_key_reference=context.private_key_reference,
                webhook_secret_reference=context.webhook_secret_reference,
                github_api_version="2022-11-28",
            )
            token = mint_github_repository_discovery_token_v1(
                GitHubRepositoryDiscoveryTokenConfigV1(
                    app_id=context.github_app_id,
                    installation_id=installed.installation_id,
                    enabled_capabilities=policy.enabled_capabilities,
                    http_limits=config.http_limits,
                ),
                key,
                opener=opener,
                clock=clock,
                sleep=sleep,
            )
            inventory = discover_github_installation_repositories_v1(
                GitHubCloudAcquisitionConfigV1(
                    authority=transient,
                    http_limits=config.http_limits,
                    page_size=config.page_size,
                    max_pages=config.max_pages,
                    max_resources=500,
                    max_requests=config.max_requests,
                ),
                token,
                opener=opener,
                sleep=sleep,
            )
            candidate = GitHubInstallationAuthorityV1.model_validate(
                transient.model_copy(
                    update={
                        "enabled": False,
                        "allowed_repository_ids": tuple(
                            item.repository_id for item in inventory.repositories
                        ),
                    }
                ).model_dump(),
                strict=True,
            )
            return candidate, inventory

        guided = GitHubGuidedSourceOnboardingV1(
            lifecycle=lifecycle,
            manifest=GitHubAppManifestCoordinatorV1(
                public_base_url=origin,
                app_name=config.app_name,
                enabled_capabilities=policy.enabled_capabilities,
                states=store.oauth_state_store(
                    source_key="github",
                    connector_installation_id=policy.connector_installation_id,
                    installation_generation=policy.installation_generation,
                ),
                clock=clock,
                opener=opener,
            ),
            custody=GitHubAppManifestCustodyV1(
                private_key_target=private_target,
                webhook_secret_target=webhook_target,
                context_target=context_target,
                patch_secret=patch_secret or InClusterKubernetesSecretPatchV1(),
            ),
            build_context=make_context,
            load_context=load_context,
            discover_candidate=discover_candidate,
            persist_candidate=lambda value: write_private_contract(candidate_path, value),
            load_candidate=load_candidate,
            build_bridge=build_bridge,
        )
    return GitHubSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(lifecycle, _MountedGitHubActions()),
        mounted_app=GitHubSourceOnboardingHttpApp(
            guided if guided is not None else bridge,
            installation_generation=identity.installation_generation,
            origin=origin,
            manifest_setup=guided,
            reconnect=reconnect,
        ),
        finish_disconnect=lambda: (guided if guided is not None else bridge).disconnect(
            installation_generation=identity.installation_generation
        ),
    )


class _GitHubCurrentGenerationApp:
    def __init__(self, current: Callable[[], GitHubSourceOnboardingRuntimeV1]) -> None:
        self._current = current

    def allows_unauthenticated(self, method: str, path: str) -> bool:
        return False

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes, *, csrf_token: str
    ) -> SourceOnboardingAdminHttpResponse:
        return self._current().mounted_app.handle(
            method, path, headers, body, csrf_token=csrf_token
        )


def compose_github_source_onboarding_runtime_v1(
    config: GitHubSourceOnboardingRuntimeConfigV1,
    *,
    origin: str,
    store: PostgresSourceConnectionStoreV1,
    opener: Any = None,
    clock: Clock | None = None,
    sleep: Callable[[float], None] = time.sleep,
    patch_secret: KubernetesSecretPatch | None = None,
) -> GitHubSourceOnboardingRuntimeV1:
    if config.policy is None:
        return _compose_github_generation_v1(
            config,
            origin=origin,
            store=store,
            opener=opener,
            clock=clock,
            sleep=sleep,
            patch_secret=patch_secret,
        )
    policy = config.policy
    cached: GitHubSourceOnboardingRuntimeV1 | None = None
    generation = 0

    def reconnect() -> None:
        runtime = current()
        snapshot = runtime.binding.lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.DISCONNECTED:
            raise TrialOnboardingError("Disconnect GitHub before reconnecting")
        # Finish retirement before another generation may overwrite the shared mounted keys.
        assert runtime.finish_disconnect is not None
        runtime.finish_disconnect()
        store.start_successor(
            connector_installation_id=policy.connector_installation_id,
            predecessor_generation=snapshot.installation_generation,
        )

    def current() -> GitHubSourceOnboardingRuntimeV1:
        nonlocal cached, generation
        latest = store.latest_generation(
            connector_installation_id=policy.connector_installation_id,
            minimum_generation=policy.installation_generation,
        )
        persisted = store.load(
            connector_installation_id=policy.connector_installation_id,
            installation_generation=latest,
        )
        changed = (
            cached is not None
            and persisted is not None
            and (cached.binding.lifecycle.snapshot != persisted.snapshot)
        )
        if cached is None or latest != generation or changed:
            cached = _compose_github_generation_v1(
                config.for_generation(latest),
                origin=origin,
                store=store,
                opener=opener,
                clock=clock,
                sleep=sleep,
                patch_secret=patch_secret,
                reconnect=reconnect,
            )
            generation = latest
        return cached

    initial = current()

    return GitHubSourceOnboardingRuntimeV1(
        binding=SourceOnboardingBinding(
            initial.binding.lifecycle,
            _MountedGitHubActions(),
            lifecycle_provider=lambda: current().binding.lifecycle,
        ),
        mounted_app=_GitHubCurrentGenerationApp(current),
    )


__all__ = [
    "GitHubSourceOnboardingRuntimeConfigV1",
    "GitHubSourceOnboardingRuntimeV1",
    "compose_github_source_onboarding_runtime_v1",
]
