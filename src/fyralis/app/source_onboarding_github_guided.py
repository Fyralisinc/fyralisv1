"""Guided GitHub App registration before the existing reviewed-authority lifecycle."""

from __future__ import annotations

from collections.abc import Callable

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.source_onboarding_github import (
    GitHubOnboardingInventoryV1,
    GitHubSourceOnboardingBridgeV1,
)
from fyralis.app.source_onboarding_github_manifest import (
    GitHubAppManifestCoordinatorV1,
    GitHubAppManifestCustodyV1,
    GitHubAppManifestGrantV1,
    GitHubAppManifestStartV1,
    GitHubAppRegistrationContextV1,
)
from fyralis.connectors import GitHubDiscoveryResultV1, GitHubInstallationAuthorityV1

BuildRegistrationContext = Callable[[GitHubAppManifestGrantV1], GitHubAppRegistrationContextV1]
LoadRegistrationContext = Callable[[], GitHubAppRegistrationContextV1 | None]
DiscoverCandidateAuthority = Callable[
    [GitHubAppRegistrationContextV1],
    tuple[GitHubInstallationAuthorityV1, GitHubDiscoveryResultV1],
]
PersistCandidateAuthority = Callable[[GitHubInstallationAuthorityV1], None]
LoadCandidateAuthority = Callable[[], GitHubInstallationAuthorityV1]
BuildReviewedBridge = Callable[
    [GitHubInstallationAuthorityV1, GitHubDiscoveryResultV1 | None],
    GitHubSourceOnboardingBridgeV1,
]


class GitHubGuidedSourceOnboardingV1:
    """Add Manifest/install discovery while retaining the reviewed bridge state machine."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        manifest: GitHubAppManifestCoordinatorV1,
        custody: GitHubAppManifestCustodyV1,
        build_context: BuildRegistrationContext,
        load_context: LoadRegistrationContext,
        discover_candidate: DiscoverCandidateAuthority,
        persist_candidate: PersistCandidateAuthority,
        load_candidate: LoadCandidateAuthority,
        build_bridge: BuildReviewedBridge,
    ) -> None:
        self.lifecycle = lifecycle
        self._manifest = manifest
        self._custody = custody
        self._build_context = build_context
        self._load_context = load_context
        self._discover_candidate = discover_candidate
        self._persist_candidate = persist_candidate
        self._load_candidate = load_candidate
        self._build_bridge = build_bridge
        self._context: GitHubAppRegistrationContextV1 | None = None
        self._bridge: GitHubSourceOnboardingBridgeV1 | None = None
        if lifecycle.snapshot.state not in {SourceConnectionStateV1.SETUP}:
            self._bridge = build_bridge(load_candidate(), None)

    @property
    def manifest_setup(self) -> GitHubGuidedSourceOnboardingV1:
        return self

    @property
    def registration_context(self) -> GitHubAppRegistrationContextV1 | None:
        if self._context is None:
            context = self._load_context()
            if context is not None:
                self._validate_context(context)
            self._context = context
        return self._context

    @property
    def inventory(self) -> GitHubOnboardingInventoryV1 | None:
        return None if self._bridge is None else self._bridge.inventory

    @property
    def can_disconnect(self) -> bool:
        return self._bridge is not None and self._bridge.can_disconnect

    @property
    def can_recover(self) -> bool:
        return self._bridge is not None and self._bridge.can_recover

    def begin_manifest(self, *, organization_login: str | None) -> GitHubAppManifestStartV1:
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP:
            raise TrialOnboardingError("GitHub App registration is no longer available")
        if self.registration_context is not None:
            raise TrialOnboardingError("GitHub App registration already completed")
        return self._manifest.begin(organization_login=organization_login)

    def complete_manifest(self, *, state: str, code: str) -> None:
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP:
            raise TrialOnboardingError("GitHub App registration is no longer available")
        if self.registration_context is not None:
            raise TrialOnboardingError("GitHub App registration already completed")
        grant = self._manifest.complete(state=state, code=code)
        context = self._build_context(grant)
        self._validate_context(context)
        self._custody.put(grant=grant, context=context)
        self._context = context

    def deny_manifest(self, *, state: str) -> None:
        self._manifest.deny(state=state)

    def connect(self, *, installation_generation: int) -> tuple[int, ...]:
        if (
            type(installation_generation) is not int
            or installation_generation != self.lifecycle.snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError("GitHub installation generation differs")
        if self._bridge is None:
            context = self.registration_context
            if context is None:
                raise TrialOnboardingError("Create the GitHub App before verifying installation")
            candidate, discovery = self._discover_candidate(context)
            if (
                candidate.enabled
                or candidate.connector_installation_id != context.connector_installation_id
                or candidate.installation_generation != context.installation_generation
                or candidate.github_app_id != context.github_app_id
                or candidate.provider_account_id != context.owner_id
                or candidate.provider_account_type is not context.owner_type
                or candidate.credential_private_key_reference != context.private_key_reference
                or candidate.webhook_secret_reference != context.webhook_secret_reference
                or discovery.installation_generation != context.installation_generation
                or tuple(item.repository_id for item in discovery.repositories)
                != candidate.allowed_repository_ids
                or any(
                    item.owner_id != context.owner_id or item.owner_type is not context.owner_type
                    for item in discovery.repositories
                )
            ):
                raise TrialOnboardingError("GitHub discovery differs from registration authority")
            self._persist_candidate(candidate)
            self._bridge = self._build_bridge(candidate, discovery)
        return self._bridge.connect(installation_generation=installation_generation)

    def recover(self, *, installation_generation: int) -> None:
        if self._bridge is None:
            raise TrialOnboardingError("GitHub reviewed installation is unavailable")
        self._bridge.recover(installation_generation=installation_generation)

    def _validate_context(self, context: GitHubAppRegistrationContextV1) -> None:
        snapshot = self.lifecycle.snapshot
        if (
            context.connector_installation_id != snapshot.connector_installation_id
            or context.installation_generation != snapshot.installation_generation
        ):
            raise TrialOnboardingError("GitHub registration differs from the current generation")

    def select_repositories(
        self, *, installation_generation: int, repository_ids: tuple[int, ...]
    ) -> tuple[int, ...]:
        return self._required().select_repositories(
            installation_generation=installation_generation,
            repository_ids=repository_ids,
        )

    def run_canary(self, *, installation_generation: int) -> int:
        return self._required().run_canary(installation_generation=installation_generation)

    def mark_ready(self, *, installation_generation: int) -> None:
        self._required().mark_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> GitHubInstallationAuthorityV1:
        return self._required().activate(installation_generation=installation_generation)

    def disconnect(self, *, installation_generation: int) -> None:
        self._required().disconnect(installation_generation=installation_generation)

    def _required(self) -> GitHubSourceOnboardingBridgeV1:
        if self._bridge is None:
            raise TrialOnboardingError("GitHub App installation is not verified")
        return self._bridge


__all__ = ["GitHubGuidedSourceOnboardingV1"]
