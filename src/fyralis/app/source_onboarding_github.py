"""Source-owned GitHub App onboarding without starting acquisition."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fyralis.app.github_installation_authority import github_authority_digest_v1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.connectors import (
    GitHubDiscoveredRepositoryV1,
    GitHubDiscoveryResultV1,
    GitHubInstallationAuthorityV1,
)

VerifyGitHubInstallation = Callable[[GitHubInstallationAuthorityV1], GitHubDiscoveryResultV1]
RunGitHubCanary = Callable[[GitHubInstallationAuthorityV1, int], int]
PersistGitHubAuthority = Callable[[GitHubInstallationAuthorityV1], None]
LoadGitHubAuthority = Callable[[bool], GitHubInstallationAuthorityV1]
UninstallGitHubInstallation = Callable[[GitHubInstallationAuthorityV1], None]
RetireGitHubCredentials = Callable[[], None]


@dataclass(frozen=True, slots=True)
class GitHubOnboardingInventoryV1:
    authority_reference: str
    repositories: tuple[GitHubDiscoveredRepositoryV1, ...]


class GitHubSourceOnboardingBridgeV1:
    """Verify one installed GitHub App and activate only an explicit repository subset."""

    def __init__(
        self,
        *,
        lifecycle: SourceConnectionLifecycleV1,
        authority_template: GitHubInstallationAuthorityV1,
        verify_installation: VerifyGitHubInstallation,
        run_bounded_canary: RunGitHubCanary,
        persist_authority: PersistGitHubAuthority,
        load_authority: LoadGitHubAuthority | None = None,
        uninstall_installation: UninstallGitHubInstallation | None = None,
        retire_credentials: RetireGitHubCredentials | None = None,
        verify_recovery: VerifyGitHubInstallation | None = None,
    ) -> None:
        snapshot = lifecycle.snapshot
        if (
            authority_template.enabled
            or authority_template.connector_installation_id != snapshot.connector_installation_id
            or authority_template.installation_generation != snapshot.installation_generation
        ):
            raise TrialOnboardingError("GitHub onboarding authority does not match lifecycle")
        self.lifecycle = lifecycle
        self._template = authority_template
        self._verify_installation = verify_installation
        self._run_bounded_canary = run_bounded_canary
        self._persist_authority = persist_authority
        self._load_authority = load_authority
        self._uninstall_installation = uninstall_installation
        self._retire_credentials = retire_credentials
        self._verify_recovery = verify_recovery
        self._inventory: GitHubOnboardingInventoryV1 | None = None
        self._disabled: GitHubInstallationAuthorityV1 | None = None
        self._restore()

    @property
    def inventory(self) -> GitHubOnboardingInventoryV1 | None:
        return self._inventory

    def connect(self, *, installation_generation: int) -> tuple[int, ...]:
        self._check_generation(installation_generation)
        snapshot = self.lifecycle.snapshot
        if snapshot.state is SourceConnectionStateV1.SETUP:
            self.lifecycle.record_authorization_ready(
                installation_generation=installation_generation,
                secret_reference=SourceSecretReferenceV1(
                    secret_id=self._template.credential_private_key_reference.secret_id
                ),
            )
        elif snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY:
            raise TrialOnboardingError("GitHub App installation is not ready to verify")
        inventory = self._verify()
        self.lifecycle.record_authority_verified(
            installation_generation=installation_generation,
            authority_reference=inventory.authority_reference,
        )
        return tuple(item.repository_id for item in inventory.repositories)

    def select_repositories(
        self, *, installation_generation: int, repository_ids: tuple[int, ...]
    ) -> tuple[int, ...]:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise TrialOnboardingError("GitHub authority must be verified before selection")
        inventory = self._inventory
        if inventory is None:
            raise TrialOnboardingError("GitHub repository inventory is unavailable")
        selected = tuple(sorted(set(repository_ids)))
        discovered = {item.repository_id for item in inventory.repositories}
        if not selected or len(selected) != len(repository_ids) or not set(selected) <= discovered:
            raise TrialOnboardingError("GitHub repository selection is outside the installation")
        disabled = self._template.model_copy(update={"allowed_repository_ids": selected})
        disabled = GitHubInstallationAuthorityV1.model_validate(
            disabled.model_dump(mode="python"), strict=True
        )
        self._persist_authority(disabled)
        self._disabled = disabled
        scope_ids = tuple(str(item) for item in selected)
        self.lifecycle.record_scope_selected(
            installation_generation=installation_generation, scope_ids=scope_ids
        )
        return selected

    def run_canary(self, *, installation_generation: int) -> int:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.SCOPE_SELECTED:
            raise TrialOnboardingError("GitHub scope must be selected before canary")
        authority = self._exact_disabled()
        count = self._run_bounded_canary(authority, self.lifecycle.snapshot.canary_item_limit)
        if type(count) is not int or count < 0:
            raise TrialOnboardingError("GitHub canary returned an invalid count")
        self.lifecycle.record_bounded_canary_passed(
            installation_generation=installation_generation, item_count=count
        )
        return count

    def mark_ready(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        self._exact_disabled()
        self.lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> GitHubInstallationAuthorityV1:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("GitHub canary must be reviewed before activation")
        disabled = self._exact_disabled()
        enabled = disabled.model_copy(update={"enabled": True})
        enabled = GitHubInstallationAuthorityV1.model_validate(
            enabled.model_dump(mode="python"), strict=True
        )
        self._persist_authority(enabled)
        self.lifecycle.activate(installation_generation=installation_generation)
        return enabled

    @property
    def can_disconnect(self) -> bool:
        return self._uninstall_installation is not None and self._retire_credentials is not None

    @property
    def can_recover(self) -> bool:
        return bool(
            self._verify_recovery is not None
            and self.lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
            and self.lifecycle.receipts
            and self.lifecycle.receipts[-1].from_state
            in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        )

    def recover(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        if self.lifecycle.snapshot.state is not SourceConnectionStateV1.ACTION_REQUIRED:
            raise TrialOnboardingError("GitHub recovery requires action-required state")
        if self._verify_recovery is None:
            raise TrialOnboardingError("Fresh GitHub installation verification is unavailable")
        if not self.can_recover:
            raise TrialOnboardingError(
                "Recovery requires previously active scope; finish disconnect"
            )
        self._exact_active()
        result = self._verify_recovery(self._template)
        inventory = self._verified_inventory(result)
        self.lifecycle.record_reverified_scope(
            installation_generation=installation_generation,
            authority_reference=inventory.authority_reference,
        )

    def disconnect(self, *, installation_generation: int) -> None:
        self._check_generation(installation_generation)
        snapshot = self.lifecycle.snapshot
        if snapshot.state is SourceConnectionStateV1.DISCONNECTED:
            self._retire()
            return
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.PAUSED,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            raise TrialOnboardingError("GitHub installation is not disconnectable")
        uninstall = self._uninstall_installation
        if uninstall is None:
            raise TrialOnboardingError("GitHub installation uninstall is unavailable")
        active = self._exact_active()
        try:
            uninstall(active)
        except Exception:
            if snapshot.state is not SourceConnectionStateV1.ACTION_REQUIRED:
                self.lifecycle.require_action(installation_generation=installation_generation)
            raise
        self.lifecycle.disconnect(installation_generation=installation_generation)
        self._retire()

    def _retire(self) -> None:
        retire = self._retire_credentials
        if retire is None:
            raise TrialOnboardingError("GitHub credential retirement is unavailable")
        try:
            retire()
        except Exception as error:
            raise TrialOnboardingError("GitHub credential retirement failed safely") from error

    def _verify(self) -> GitHubOnboardingInventoryV1:
        result = self._verify_installation(self._template)
        return self._verified_inventory(result)

    def _verified_inventory(self, result: GitHubDiscoveryResultV1) -> GitHubOnboardingInventoryV1:
        expected = self._template.allowed_repository_ids
        actual = tuple(item.repository_id for item in result.repositories)
        if (
            result.installation_generation != self._template.installation_generation
            or actual != expected
            or any(
                item.owner_id != self._template.provider_account_id
                or item.owner_type != self._template.provider_account_type
                for item in result.repositories
            )
        ):
            raise TrialOnboardingError(
                "GitHub App installation authority differs from configuration"
            )
        inventory = GitHubOnboardingInventoryV1(
            authority_reference="github-app:" + github_authority_digest_v1(self._template),
            repositories=result.repositories,
        )
        self._inventory = inventory
        return inventory

    def _restore(self) -> None:
        state = self.lifecycle.snapshot.state
        if state in {SourceConnectionStateV1.SETUP, SourceConnectionStateV1.AUTHORIZATION_READY}:
            return
        if state in {
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            return
        inventory = self._verify()
        if self.lifecycle.snapshot.authority_reference != inventory.authority_reference:
            raise TrialOnboardingError("GitHub App installation authority changed")
        if state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            return
        self._disabled = self._load(enabled=False)
        self._validate_selected(self._disabled)
        if state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}:
            active = self._load(enabled=True)
            if active != self._disabled.model_copy(update={"enabled": True}):
                raise TrialOnboardingError("GitHub active authority differs from reviewed scope")

    def _exact_active(self) -> GitHubInstallationAuthorityV1:
        disabled = self._exact_disabled()
        active = self._load(enabled=True)
        if active != disabled.model_copy(update={"enabled": True}):
            raise TrialOnboardingError("GitHub active authority differs from reviewed scope")
        return active

    def _load(self, *, enabled: bool) -> GitHubInstallationAuthorityV1:
        if self._load_authority is None:
            raise TrialOnboardingError("GitHub reviewed authority is unavailable after restart")
        value = self._load_authority(enabled)
        if value.enabled is not enabled:
            raise TrialOnboardingError("GitHub authority enablement differs from lifecycle")
        return value

    def _exact_disabled(self) -> GitHubInstallationAuthorityV1:
        value = self._disabled or self._load(enabled=False)
        self._validate_selected(value)
        return value

    def _validate_selected(self, value: GitHubInstallationAuthorityV1) -> None:
        snapshot = self.lifecycle.snapshot
        if (
            value.enabled
            or value.connector_installation_id != snapshot.connector_installation_id
            or value.installation_generation != snapshot.installation_generation
            or tuple(str(item) for item in value.allowed_repository_ids)
            != snapshot.selected_scope_ids
            or value.model_copy(
                update={"allowed_repository_ids": self._template.allowed_repository_ids}
            )
            != self._template
        ):
            raise TrialOnboardingError("GitHub disabled authority differs from reviewed scope")

    def _check_generation(self, generation: int) -> None:
        if (
            type(generation) is not int
            or generation != self.lifecycle.snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError("GitHub installation generation differs")


__all__ = [
    "GitHubOnboardingInventoryV1",
    "GitHubSourceOnboardingBridgeV1",
    "LoadGitHubAuthority",
    "PersistGitHubAuthority",
    "RetireGitHubCredentials",
    "RunGitHubCanary",
    "UninstallGitHubInstallation",
    "VerifyGitHubInstallation",
]
