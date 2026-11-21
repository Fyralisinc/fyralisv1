"""Slack and Notion OAuth bridge for the common source lifecycle."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError
from fyralis.app.trial_onboarding import (
    TrialOnboardingSaveResultV1,
    TrialOnboardingService,
    TrialOnboardingSnapshotV1,
)
from fyralis.app.trial_onboarding_oauth import TrialOAuthProvider

RunSlackNotionBoundedCanary = Callable[[TrialOAuthProvider, Path, int], int]
ActivateSlackNotionInstallation = Callable[[TrialOAuthProvider, Path, int, str], None]
ValidateSlackNotionActiveInstallation = Callable[[TrialOAuthProvider, Path, int, str], None]
DisconnectSlackNotionInstallation = Callable[[TrialOAuthProvider], None]
RetireSlackNotionCredential = Callable[[TrialOAuthProvider], None]


class SlackNotionSourceOnboardingBridgeV1:
    """Create the disabled lifecycle only after OAuth proves the provider workspace.

    The workspace identity is unknowable before the provider callback. OAuth state protects the
    pre-installation exchange; after discovery, this bridge creates one exact generation using the
    same connector installation ID that ``TrialOnboardingService`` writes into its disabled config.
    It exposes no canary or activation operation.
    """

    def __init__(
        self,
        service: TrialOnboardingService,
        *,
        installation_generation: int,
        canary_item_limit: int,
        slack_secret_reference: SourceSecretReferenceV1,
        notion_secret_reference: SourceSecretReferenceV1,
        run_bounded_canary: RunSlackNotionBoundedCanary | None = None,
        activate_installation: ActivateSlackNotionInstallation | None = None,
        validate_active_installation: ValidateSlackNotionActiveInstallation | None = None,
        validate_canary_review: Callable[[TrialOAuthProvider, Path, int, str, int], None]
        | None = None,
        create_lifecycle: Callable[[str], SourceConnectionLifecycleV1] | None = None,
        disconnect_installation: DisconnectSlackNotionInstallation | None = None,
        retire_credential: RetireSlackNotionCredential | None = None,
        validate_generation: Callable[[TrialOAuthProvider, int], None] | None = None,
    ) -> None:
        if type(installation_generation) is not int or installation_generation < 1:
            raise ValueError("source onboarding installation generation is invalid")
        if type(canary_item_limit) is not int or canary_item_limit < 1:
            raise ValueError("source onboarding canary limit is invalid")
        self._validate_generation = validate_generation
        self._service = service
        self._generation = installation_generation
        self._canary_item_limit = canary_item_limit
        self._secret_references = {
            "slack": slack_secret_reference,
            "notion": notion_secret_reference,
        }
        self._lifecycles: dict[TrialOAuthProvider, SourceConnectionLifecycleV1] = {}
        self._selected_configurations: dict[TrialOAuthProvider, Path] = {}
        self._run_bounded_canary = run_bounded_canary
        self._activate_installation = activate_installation
        self._validate_active_installation = validate_active_installation
        self._validate_canary_review = validate_canary_review
        self._create_lifecycle = create_lifecycle
        self._disconnect_installation = disconnect_installation
        self._retire_credential = retire_credential

    @property
    def lifecycle_callbacks_bound(self) -> bool:
        return self._run_bounded_canary is not None and self._activate_installation is not None

    def begin_oauth(self, provider: TrialOAuthProvider, *, installation_generation: int) -> str:
        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        if provider in self._lifecycles:
            raise TrialOnboardingError("source OAuth installation already exists")
        return self._service.begin(provider)

    def complete_oauth(
        self,
        provider: TrialOAuthProvider,
        *,
        installation_generation: int,
        state: str,
        code: str,
    ) -> TrialOnboardingSnapshotV1:
        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        if provider in self._lifecycles:
            raise TrialOnboardingError("source OAuth installation already exists")
        connection = self._service.complete_authorization(provider, state=state, code=code)
        workspace_identity = connection.external_installation_id
        installation_id = f"trial-{provider}-{workspace_identity}"
        lifecycle = (
            self._create_lifecycle(installation_id)
            if self._create_lifecycle is not None
            else SourceConnectionLifecycleV1(
                connector_installation_id=installation_id,
                installation_generation=self._generation,
                canary_item_limit=self._canary_item_limit,
            )
        )
        current = lifecycle.snapshot
        if (
            current.connector_installation_id != installation_id
            or current.installation_generation != self._generation
            or current.canary_item_limit != self._canary_item_limit
            or current.state
            not in {
                SourceConnectionStateV1.SETUP,
                SourceConnectionStateV1.AUTHORIZATION_READY,
            }
            or (
                current.state is SourceConnectionStateV1.AUTHORIZATION_READY
                and current.secret_reference != self._secret_references[provider]
            )
        ):
            raise TrialOnboardingError("source OAuth lifecycle does not match configured authority")
        if current.state is SourceConnectionStateV1.SETUP:
            lifecycle.record_authorization_ready(
                installation_generation=self._generation,
                secret_reference=self._secret_references[provider],
            )
        self._lifecycles[provider] = lifecycle
        return self._service.snapshot()

    def verify_authority(
        self,
        provider: TrialOAuthProvider,
        *,
        installation_generation: int,
    ) -> TrialOnboardingSnapshotV1:
        """Verify the mounted grant without replaying the one-use provider authorization."""

        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        lifecycle = self.lifecycle(provider)
        current = lifecycle.snapshot
        if current.state is not SourceConnectionStateV1.AUTHORIZATION_READY:
            raise TrialOnboardingError("source authorization is not awaiting verification")
        prefix = f"trial-{provider}-"
        if not current.connector_installation_id.startswith(prefix):
            raise TrialOnboardingError("source OAuth installation identity is invalid")
        workspace_identity = current.connector_installation_id.removeprefix(prefix)
        if not workspace_identity:
            raise TrialOnboardingError("source OAuth workspace identity is unavailable")
        snapshot = self._service.verify_authority(provider, workspace_identity)
        if self._workspace_identity(provider, snapshot) != workspace_identity:
            raise TrialOnboardingError("source discovery authority changed")
        lifecycle.record_authority_verified(
            installation_generation=self._generation,
            authority_reference=workspace_identity,
        )
        return snapshot

    def validate_current_generation(
        self, provider: TrialOAuthProvider, *, installation_generation: int
    ) -> None:
        """Fence auxiliary operator actions with the same native generation as source setup."""
        self._require_provider(provider)
        self._require_generation(installation_generation, provider)

    def refresh_notion_discovery(
        self, *, installation_generation: int
    ) -> TrialOnboardingSnapshotV1:
        self._require_generation(installation_generation, "notion")
        lifecycle = self.lifecycle("notion")
        if lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise TrialOnboardingError(
                "Notion discovery refresh requires an unselected verified grant"
            )
        return self._service.verify_authority(
            "notion", lifecycle.snapshot.authority_reference or ""
        )

    def attach_authorization_pending(
        self,
        provider: TrialOAuthProvider,
        *,
        lifecycle: SourceConnectionLifecycleV1,
    ) -> None:
        """Restore an exchanged grant whose projected credential is not verified yet."""

        self._require_provider(provider)
        snapshot = lifecycle.snapshot
        self._require_generation(snapshot.installation_generation, provider)
        if (
            snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY
            or snapshot.secret_reference != self._secret_references[provider]
            or not snapshot.connector_installation_id.startswith(f"trial-{provider}-")
            or snapshot.canary_item_limit != self._canary_item_limit
        ):
            raise TrialOnboardingError("pending source authorization does not match authority")
        if provider in self._lifecycles:
            raise TrialOnboardingError("source OAuth installation already exists")
        self._lifecycles[provider] = lifecycle

    def deny_oauth(
        self,
        provider: TrialOAuthProvider,
        *,
        installation_generation: int,
        state: str,
        error: str,
    ) -> None:
        """Consume a denied callback through the same provider-owned one-use state."""

        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        if provider in self._lifecycles:
            raise TrialOnboardingError("source OAuth installation already exists")
        self._service.deny(provider, state=state, error=error)

    def lifecycle(self, provider: TrialOAuthProvider) -> SourceConnectionLifecycleV1:
        self._require_provider(provider)
        try:
            return self._lifecycles[provider]
        except KeyError as error:
            raise TrialOnboardingError("source OAuth installation is not verified") from error

    def recompose(
        self,
        provider: TrialOAuthProvider,
        *,
        lifecycle: SourceConnectionLifecycleV1,
    ) -> None:
        """Attach one durable lifecycle only after provider-owned authority is rebuilt."""

        self._require_provider(provider)
        if provider in self._lifecycles:
            raise TrialOnboardingError("source OAuth installation already exists")
        snapshot = lifecycle.snapshot
        self._require_generation(snapshot.installation_generation, provider)
        self._validate_recomposition_authority(provider, snapshot)
        if snapshot.state in {
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }:
            self._lifecycles[provider] = lifecycle
            return
        selected_scope_ids = frozenset(snapshot.selected_scope_ids)
        result = self._service.recompose_existing(
            provider,
            expected_workspace_identity=snapshot.authority_reference or "",
            selected_scope_ids=selected_scope_ids,
        )
        selected_path = (
            result.slack_configuration_path
            if provider == "slack"
            else result.notion_configuration_path
        )
        if selected_scope_ids and selected_path is None:
            raise TrialOnboardingError("source restart did not restore the disabled configuration")
        if (
            provider == "notion"
            and selected_path is not None
            and snapshot.canary_item_count is not None
            and self._validate_canary_review is not None
        ):
            self._validate_canary_review(
                provider,
                selected_path,
                snapshot.installation_generation,
                snapshot.authority_reference or "",
                snapshot.canary_item_count,
            )
        if snapshot.state in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
        }:
            validator = self._validate_active_installation
            if validator is None or selected_path is None:
                raise TrialOnboardingError("source active installation validator is not installed")
            validator(
                provider,
                selected_path,
                snapshot.installation_generation,
                snapshot.authority_reference or "",
            )
        self._lifecycles[provider] = lifecycle
        if selected_path is not None:
            self._selected_configurations[provider] = selected_path

    @property
    def snapshot(self) -> TrialOnboardingSnapshotV1:
        """Return the provider-owned discovery snapshot for safe setup rendering."""

        return self._service.snapshot()

    def save_slack_selection(
        self,
        *,
        installation_generation: int,
        conversation_ids: frozenset[str],
        restricted_compartments: Mapping[str, frozenset[str]] | None = None,
    ) -> TrialOnboardingSaveResultV1:
        lifecycle = self._selection_lifecycle("slack", installation_generation)
        if not restricted_compartments:
            result = self._service.save_selection(
                slack_conversation_ids=conversation_ids,
                notion_page_ids=frozenset(),
            )
        else:
            result = self._service.save_selection(
                slack_conversation_ids=conversation_ids,
                notion_page_ids=frozenset(),
                slack_restricted_compartments=restricted_compartments,
            )
        if result.slack_configuration_path is None:
            raise TrialOnboardingError("Slack selection returned no disabled configuration")
        lifecycle.record_scope_selected(
            installation_generation=installation_generation,
            scope_ids=tuple(sorted(conversation_ids)),
        )
        self._selected_configurations["slack"] = result.slack_configuration_path
        return result

    def save_notion_selection(
        self,
        *,
        installation_generation: int,
        page_ids: frozenset[str],
        page_compartments: Mapping[str, frozenset[str]] | None = None,
    ) -> TrialOnboardingSaveResultV1:
        lifecycle = self._selection_lifecycle("notion", installation_generation)
        if page_compartments is None:
            result = self._service.save_selection(
                slack_conversation_ids=frozenset(),
                notion_page_ids=page_ids,
            )
        else:
            result = self._service.save_selection(
                slack_conversation_ids=frozenset(),
                notion_page_ids=page_ids,
                notion_page_compartments=page_compartments,
            )
        if result.notion_configuration_path is None:
            raise TrialOnboardingError("Notion selection returned no disabled configuration")
        lifecycle.record_scope_selected(
            installation_generation=installation_generation,
            scope_ids=tuple(sorted(page_ids)),
        )
        self._selected_configurations["notion"] = result.notion_configuration_path
        return result

    def save_notion_resources(
        self,
        *,
        installation_generation: int,
        resource_ids: frozenset[str],
        resource_compartments: Mapping[str, frozenset[str]],
    ) -> TrialOnboardingSaveResultV1:
        lifecycle = self._selection_lifecycle("notion", installation_generation)
        result = self._service.save_managed_notion_selection(
            resource_ids=resource_ids,
            resource_compartments=resource_compartments,
        )
        if result.notion_configuration_path is None:
            raise TrialOnboardingError(
                "Notion managed selection returned no disabled configuration"
            )
        lifecycle.record_scope_selected(
            installation_generation=installation_generation, scope_ids=tuple(sorted(resource_ids))
        )
        self._selected_configurations["notion"] = result.notion_configuration_path
        return result

    def run_canary(
        self,
        provider: TrialOAuthProvider,
        *,
        installation_generation: int,
    ) -> int:
        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        callback = self._run_bounded_canary
        if callback is None:
            raise TrialOnboardingError("source bounded canary is not installed")
        lifecycle = self.lifecycle(provider)
        if lifecycle.snapshot.state is not SourceConnectionStateV1.SCOPE_SELECTED:
            raise TrialOnboardingError("source scope must be selected before the canary")
        path = self._selected_configuration(provider)
        item_count = callback(provider, path, lifecycle.snapshot.canary_item_limit)
        lifecycle.record_bounded_canary_passed(
            installation_generation=installation_generation,
            item_count=item_count,
        )
        return item_count

    def mark_ready(
        self,
        provider: TrialOAuthProvider,
        *,
        installation_generation: int,
    ) -> None:
        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        if not self.lifecycle_callbacks_bound:
            raise TrialOnboardingError("source activation callback is not installed")
        lifecycle = self.lifecycle(provider)
        if self._validate_canary_review is not None:
            self._validate_canary_review(
                provider,
                self._selected_configuration(provider),
                installation_generation,
                lifecycle.snapshot.authority_reference or "",
                lifecycle.snapshot.canary_item_count
                if lifecycle.snapshot.canary_item_count is not None
                else -1,
            )
        lifecycle.record_ready(installation_generation=installation_generation)

    def activate(
        self,
        provider: TrialOAuthProvider,
        *,
        installation_generation: int,
    ) -> None:
        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        callback = self._activate_installation
        if callback is None:
            raise TrialOnboardingError("source activation callback is not installed")
        lifecycle = self.lifecycle(provider)
        snapshot = lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.READY:
            raise TrialOnboardingError("source canary must be reviewed before activation")
        authority_reference = snapshot.authority_reference
        if authority_reference is None:
            raise TrialOnboardingError("source activation is missing verified authority")
        if self._validate_canary_review is not None:
            self._validate_canary_review(
                provider,
                self._selected_configuration(provider),
                installation_generation,
                lifecycle.snapshot.authority_reference or "",
                lifecycle.snapshot.canary_item_count
                if lifecycle.snapshot.canary_item_count is not None
                else -1,
            )
        callback(
            provider,
            self._selected_configuration(provider),
            installation_generation,
            authority_reference,
        )
        lifecycle.activate(installation_generation=installation_generation)

    @property
    def can_disconnect(self) -> bool:
        return self._disconnect_installation is not None and self._retire_credential is not None

    def disconnect(
        self,
        provider: TrialOAuthProvider,
        *,
        installation_generation: int,
    ) -> None:
        self._require_provider(provider)
        self._require_generation(installation_generation, provider)
        lifecycle = self.lifecycle(provider)
        snapshot = lifecycle.snapshot
        if snapshot.state is SourceConnectionStateV1.DISCONNECTED:
            self._retire(provider)
            return
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.PAUSED,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            raise TrialOnboardingError("source OAuth installation is not disconnectable")
        cleanup = self._disconnect_installation
        if cleanup is None:
            raise TrialOnboardingError("source provider disconnect is unavailable")
        try:
            cleanup(provider)
        except Exception:
            if snapshot.state is not SourceConnectionStateV1.ACTION_REQUIRED:
                lifecycle.require_action(installation_generation=installation_generation)
            raise
        lifecycle.disconnect(installation_generation=installation_generation)
        self._retire(provider)

    def _retire(self, provider: TrialOAuthProvider) -> None:
        retire = self._retire_credential
        if retire is None:
            raise TrialOnboardingError("source credential retirement is unavailable")
        try:
            retire(provider)
        except Exception as error:
            raise TrialOnboardingError("source credential retirement failed safely") from error

    def _selected_configuration(self, provider: TrialOAuthProvider) -> Path:
        try:
            return self._selected_configurations[provider]
        except KeyError as error:
            raise TrialOnboardingError("source disabled configuration is unavailable") from error

    def _selection_lifecycle(
        self, provider: TrialOAuthProvider, installation_generation: int
    ) -> SourceConnectionLifecycleV1:
        self._require_generation(installation_generation, provider)
        lifecycle = self.lifecycle(provider)
        if lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise TrialOnboardingError(
                "source authority must be verified before selecting resources"
            )
        snapshot = self._service.snapshot()
        workspace_identity = self._workspace_identity(provider, snapshot)
        if (
            lifecycle.snapshot.authority_reference != workspace_identity
            or lifecycle.snapshot.connector_installation_id
            != f"trial-{provider}-{workspace_identity}"
        ):
            raise TrialOnboardingError(
                "source lifecycle authority does not match current provider discovery"
            )
        return lifecycle

    def _require_generation(
        self, installation_generation: int, provider: TrialOAuthProvider
    ) -> None:
        if type(installation_generation) is not int or installation_generation != self._generation:
            raise SourceConnectionGenerationError(
                "source connection installation generation does not match"
            )

        if self._validate_generation is not None:
            self._validate_generation(provider, installation_generation)

    def _validate_recomposition_authority(
        self,
        provider: TrialOAuthProvider,
        snapshot: SourceConnectionSnapshotV1,
    ) -> None:
        resumable_states = {
            SourceConnectionStateV1.AUTHORITY_VERIFIED,
            SourceConnectionStateV1.SCOPE_SELECTED,
            SourceConnectionStateV1.CANARY_PASSED,
            SourceConnectionStateV1.READY,
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.ACTION_REQUIRED,
            SourceConnectionStateV1.DISCONNECTED,
        }
        if snapshot.state not in resumable_states:
            raise TrialOnboardingError(
                "source OAuth must restart before authority verification completes"
            )
        authority = snapshot.authority_reference
        if (
            authority is None
            or snapshot.connector_installation_id != f"trial-{provider}-{authority}"
            or snapshot.secret_reference != self._secret_references[provider]
            or snapshot.canary_item_limit != self._canary_item_limit
        ):
            raise TrialOnboardingError(
                "source restart lifecycle does not match configured authority"
            )

    @staticmethod
    def _require_provider(provider: TrialOAuthProvider) -> None:
        if provider not in {"slack", "notion"}:
            raise PermissionError("source onboarding provider does not match this bridge")

    @staticmethod
    def _workspace_identity(
        provider: TrialOAuthProvider, snapshot: TrialOnboardingSnapshotV1
    ) -> str:
        if provider == "slack":
            if snapshot.slack is None:
                raise TrialOnboardingError("Slack discovery evidence is unavailable")
            return snapshot.slack.workspace_id
        if provider == "notion":
            if snapshot.notion is None:
                raise TrialOnboardingError("Notion discovery evidence is unavailable")
            return snapshot.notion.workspace_identity
        raise PermissionError("source onboarding provider does not match this bridge")


__all__ = [
    "ActivateSlackNotionInstallation",
    "DisconnectSlackNotionInstallation",
    "RetireSlackNotionCredential",
    "RunSlackNotionBoundedCanary",
    "SlackNotionSourceOnboardingBridgeV1",
    "ValidateSlackNotionActiveInstallation",
]
