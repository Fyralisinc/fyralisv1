"""Generation-fenced bridge from Telegram onboarding to the common source lifecycle.

The existing Telegram service and TDLib client remain the authority for device authorization,
account identity, dialog inventory, and selection.  This bridge reflects only evidence already
present in their snapshots. The source service prepares one disabled installation; an injected
source-owned callback runs the bounded canary before a separate explicit activation.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionSnapshotV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.telegram_onboarding import (
    TelegramOnboardingService,
    TelegramOnboardingSnapshotV1,
    read_telegram_installation_v1,
    write_telegram_installation_v1,
)
from fyralis.connectors import (
    TelegramAuthorizationStateKindV1,
    TelegramDialogSelectionPolicyV1,
    TelegramInstallationConfigV1,
    TelegramOnboardingAuthorityV1,
)
from fyralis.foundation import PrincipalId

TelegramBoundedCanary = Callable[[TelegramInstallationConfigV1, int], int]


class TelegramSourceOnboardingBridgeError(ValueError):
    """Safe failure while reflecting Telegram onboarding evidence."""


class TelegramPendingQrCancellationUnavailable(TelegramSourceOnboardingBridgeError):
    """The pending login changed; check it instead of resetting authorization."""


class TelegramSourceOnboardingBridgeV1:
    """Reflect existing TDLib onboarding evidence into one exact generic generation."""

    def __init__(
        self,
        *,
        authority: TelegramOnboardingAuthorityV1,
        service: TelegramOnboardingService,
        lifecycle: SourceConnectionLifecycleV1,
        session_secret_reference: SourceSecretReferenceV1,
        run_bounded_canary: TelegramBoundedCanary,
        prepared_installation_path: Path,
        active_installation_path: Path,
        validate_current: Callable[[], None] | None = None,
        restore_existing_artifacts: bool = True,
    ) -> None:
        generic = lifecycle.snapshot
        telegram = service.snapshot()
        if generic.connector_installation_id != authority.connector_installation_id:
            raise ValueError("Telegram and source lifecycle installation identities do not match")
        if generic.installation_generation != authority.installation_generation:
            raise ValueError("Telegram and source lifecycle generations do not match")
        if telegram.tenant_id != authority.tenant_id:
            raise ValueError("Telegram onboarding service tenant does not match authority")
        if service.account_owner_principal_id != authority.account_owner_principal_id:
            raise ValueError("Telegram onboarding service owner does not match authority")
        if not isinstance(session_secret_reference, SourceSecretReferenceV1):
            raise TypeError("Telegram onboarding requires an opaque session secret reference")
        self._authority = authority
        self._validate_current = validate_current or (lambda: None)
        self._service = service
        self._lifecycle = lifecycle
        self._session_secret_reference = session_secret_reference
        self._run_bounded_canary = run_bounded_canary
        self._prepared_installation_path = Path(prepared_installation_path)
        self._active_installation_path = Path(active_installation_path)
        self._prepared_installation: TelegramInstallationConfigV1 | None = None
        self._prepared_authority_refreshed = False
        self._activation_artifact_pending = False
        self._previewed_scope_ids: tuple[str, ...] | None = None
        if restore_existing_artifacts:
            self._restore_prepared_installation()

    @property
    def snapshot(self) -> TelegramOnboardingSnapshotV1:
        return self._service.snapshot()

    @property
    def lifecycle_snapshot(self) -> SourceConnectionSnapshotV1:
        return self._lifecycle.snapshot

    @property
    def requires_authority_refresh(self) -> bool:
        return self._prepared_installation is not None and not self._prepared_authority_refreshed

    def connect_with_qr(self, *, installation_generation: int) -> TelegramOnboardingSnapshotV1:
        self._require_generation(installation_generation)
        return self._service.connect_with_qr()

    def qr_login_link(self, *, installation_generation: int) -> SecretStr:
        self._require_generation(installation_generation)
        return self._service.qr_login_link()

    def connect_with_phone(
        self,
        *,
        installation_generation: int,
        phone_number: SecretStr,
    ) -> TelegramOnboardingSnapshotV1:
        self._require_generation(installation_generation)
        return self._service.connect_with_phone(phone_number)

    def cancel_pending_qr(self, *, installation_generation: int) -> TelegramOnboardingSnapshotV1:
        self._require_generation(installation_generation)
        if (
            self._lifecycle.snapshot.state is not SourceConnectionStateV1.SETUP
            or self._lifecycle.snapshot.authority_reference is not None
            or self._lifecycle.snapshot.selected_scope_ids
            or self._prepared_installation_path.exists()
            or self._active_installation_path.exists()
            or any(
                receipt.to_state is SourceConnectionStateV1.AUTHORITY_VERIFIED
                for receipt in self._lifecycle.receipts
            )
            or self._service.snapshot().authorization_state
            is not TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION
        ):
            raise TelegramPendingQrCancellationUnavailable("Check the current Telegram connection")
        cancelled = self._service.cancel_pending_qr()
        self._require_generation(installation_generation)
        if cancelled.authorization_state is not TelegramAuthorizationStateKindV1.CLOSED:
            raise TelegramPendingQrCancellationUnavailable("Check the current Telegram connection")
        return self._service.refresh()

    def submit_code(
        self,
        *,
        installation_generation: int,
        code: SecretStr,
    ) -> TelegramOnboardingSnapshotV1:
        self._require_generation(installation_generation)
        return self._service.submit_code(code)

    def submit_password(
        self,
        *,
        installation_generation: int,
        password: SecretStr,
    ) -> TelegramOnboardingSnapshotV1:
        self._require_generation(installation_generation)
        return self._service.submit_password(password)

    def refresh(self, *, installation_generation: int) -> TelegramOnboardingSnapshotV1:
        self._require_generation(installation_generation)
        snapshot = self._service.refresh()
        self._reflect_verified_authority(snapshot, installation_generation=installation_generation)
        if self._prepared_installation is not None:
            self._reconcile_restored_scope(installation_generation=installation_generation)
            if self._activation_artifact_pending:
                self._lifecycle.activate(installation_generation=installation_generation)
                self._activation_artifact_pending = False
            self._prepared_authority_refreshed = True
        return snapshot

    def preview_selection(
        self,
        *,
        installation_generation: int,
        policy: TelegramDialogSelectionPolicyV1,
    ) -> TelegramOnboardingSnapshotV1:
        self._require_generation(installation_generation)
        if self._lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram account authority must be verified before selecting scope"
            )
        snapshot = self._service.preview_selection(policy)
        if (
            snapshot.phase != "selecting_scope"
            or snapshot.authorization_state is not TelegramAuthorizationStateKindV1.READY
            or snapshot.account is None
        ):
            raise TelegramSourceOnboardingBridgeError(
                "Telegram selection lacks current authorization and verified account evidence"
            )
        if not snapshot.selected_dialogs:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram selection must contain at least one supported dialog"
            )
        selected_ids = {item.chat_id for item in snapshot.selected_dialogs}
        inventoried_ids = {item.chat_id for item in snapshot.dialogs}
        if not selected_ids <= inventoried_ids:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram selection is not backed by the verified dialog inventory"
            )
        self._previewed_scope_ids = tuple(
            sorted(f"telegram-dialog://{chat_id}" for chat_id in selected_ids)
        )
        return snapshot

    def prepare_disabled_installation(
        self,
        *,
        installation_generation: int,
        policy: TelegramDialogSelectionPolicyV1,
        direct_message_consent: bool,
        non_private_allowed_principal_ids: tuple[PrincipalId, ...],
        telegram_terms_acknowledged: bool,
    ) -> TelegramInstallationConfigV1:
        """Prepare the exact selected installation without enabling acquisition."""

        self._require_generation(installation_generation)
        snapshot = self._lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.AUTHORITY_VERIFIED:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram scope must be selected before preparing its installation"
            )
        installation = self._service.prepare_disabled_installation(
            policy=policy,
            direct_message_consent=direct_message_consent,
            non_private_allowed_principal_ids=non_private_allowed_principal_ids,
            telegram_terms_acknowledged=telegram_terms_acknowledged,
        )
        selected_scope_ids = tuple(
            sorted(f"telegram-dialog://{item.chat_id}" for item in installation.selected_dialogs)
        )
        if installation.enabled or selected_scope_ids != self._previewed_scope_ids:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram prepared installation does not match selected disabled scope"
            )
        write_telegram_installation_v1(self._prepared_installation_path, installation)
        self._prepared_installation = installation
        self._prepared_authority_refreshed = True
        self._lifecycle.record_scope_selected(
            installation_generation=installation_generation,
            scope_ids=selected_scope_ids,
        )
        return installation

    def run_canary(self, *, installation_generation: int) -> int:
        """Run one source-owned bounded read against the prepared disabled installation."""

        self._require_generation(installation_generation)
        snapshot = self._lifecycle.snapshot
        installation = self._prepared_installation
        if (
            snapshot.state is not SourceConnectionStateV1.SCOPE_SELECTED
            or installation is None
            or not self._prepared_authority_refreshed
        ):
            raise TelegramSourceOnboardingBridgeError(
                "Telegram disabled installation and current authority must be restored "
                "before its canary"
            )
        item_count = self._run_bounded_canary(installation, snapshot.canary_item_limit)
        if type(item_count) is not int or item_count < 0:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram bounded canary returned an invalid item count"
            )
        self._lifecycle.record_bounded_canary_passed(
            installation_generation=installation_generation,
            item_count=item_count,
        )
        return item_count

    def mark_ready(self, *, installation_generation: int) -> None:
        """Record the operator review of the content-free canary result."""

        self._require_generation(installation_generation)
        self._require_current_prepared_authority()
        self._lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> TelegramInstallationConfigV1:
        """Enable only the prepared generation whose bounded canary was reviewed."""

        self._require_generation(installation_generation)
        self._require_current_prepared_authority()
        if self._lifecycle.snapshot.state is not SourceConnectionStateV1.READY:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram bounded canary must be reviewed before activation"
            )
        if self._active_installation_path.exists():
            active = self._load_active_installation()
        else:
            active = self._service.enable_prepared_installation()
            write_telegram_installation_v1(self._active_installation_path, active)
        if not active.enabled or self._prepared_installation is None:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram source service did not activate the prepared installation"
            )
        if active.model_copy(update={"enabled": False}) != self._prepared_installation:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram active installation changed after its bounded canary"
            )
        self._lifecycle.activate(installation_generation=installation_generation)
        return active

    def _reflect_verified_authority(
        self,
        snapshot: TelegramOnboardingSnapshotV1,
        *,
        installation_generation: int,
    ) -> None:
        if (
            snapshot.phase != "selecting_scope"
            or snapshot.authorization_state is not TelegramAuthorizationStateKindV1.READY
            or snapshot.account is None
        ):
            return
        if self._lifecycle.snapshot.state is SourceConnectionStateV1.SETUP:
            self._lifecycle.record_authorization_ready(
                installation_generation=installation_generation,
                secret_reference=self._session_secret_reference,
            )
        if self._lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY:
            self._lifecycle.record_authority_verified(
                installation_generation=installation_generation,
                authority_reference=f"telegram-user://{snapshot.account.user_id}",
            )

    def _restore_prepared_installation(self) -> None:
        state = self._lifecycle.snapshot.state
        path_exists = self._prepared_installation_path.exists()
        states_requiring_prepared = {
            SourceConnectionStateV1.SCOPE_SELECTED,
            SourceConnectionStateV1.CANARY_PASSED,
            SourceConnectionStateV1.READY,
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.PAUSED,
        }
        if not path_exists:
            if state in states_requiring_prepared:
                raise TelegramSourceOnboardingBridgeError(
                    "Telegram lifecycle scope has no persisted disabled installation"
                )
            return
        if state not in states_requiring_prepared | {SourceConnectionStateV1.AUTHORITY_VERIFIED}:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram persisted installation has no verified lifecycle authority"
            )
        installation = read_telegram_installation_v1(self._prepared_installation_path)
        self._prepared_installation = installation
        if state in states_requiring_prepared:
            self._assert_lifecycle_scope(installation)
        active_states = {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.PAUSED,
        }
        if self._active_installation_path.exists():
            if state not in active_states | {SourceConnectionStateV1.READY}:
                raise TelegramSourceOnboardingBridgeError(
                    "Telegram enabled installation has no activatable lifecycle state"
                )
            active = self._load_active_installation()
            self._service.restore_enabled_installation(active)
            self._activation_artifact_pending = state is SourceConnectionStateV1.READY
        else:
            if state in active_states:
                raise TelegramSourceOnboardingBridgeError(
                    "Telegram active lifecycle has no persisted enabled installation"
                )
            self._service.restore_disabled_installation(installation)

    def _reconcile_restored_scope(self, *, installation_generation: int) -> None:
        installation = self._prepared_installation
        if installation is None:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram disabled installation was not restored"
            )
        state = self._lifecycle.snapshot.state
        if state is SourceConnectionStateV1.AUTHORITY_VERIFIED:
            self._lifecycle.record_scope_selected(
                installation_generation=installation_generation,
                scope_ids=self._scope_ids(installation),
            )
            return
        self._assert_lifecycle_scope(installation)

    def _assert_lifecycle_scope(self, installation: TelegramInstallationConfigV1) -> None:
        if (
            self._lifecycle.snapshot.authority_reference
            != f"telegram-user://{installation.expected_account_user_id}"
        ):
            raise TelegramSourceOnboardingBridgeError(
                "Telegram restored installation identity does not match lifecycle authority"
            )
        if self._lifecycle.snapshot.selected_scope_ids != self._scope_ids(installation):
            raise TelegramSourceOnboardingBridgeError(
                "Telegram restored installation scope does not match lifecycle scope"
            )

    @staticmethod
    def _scope_ids(installation: TelegramInstallationConfigV1) -> tuple[str, ...]:
        return tuple(
            sorted(f"telegram-dialog://{item.chat_id}" for item in installation.selected_dialogs)
        )

    def _require_current_prepared_authority(self) -> None:
        if self.requires_authority_refresh:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram current authority must be restored before continuing"
            )

    def _load_active_installation(self) -> TelegramInstallationConfigV1:
        prepared = self._prepared_installation
        if prepared is None:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram enabled installation has no disabled preparation"
            )
        active = read_telegram_installation_v1(self._active_installation_path)
        if not active.enabled or active.model_copy(update={"enabled": False}) != prepared:
            raise TelegramSourceOnboardingBridgeError(
                "Telegram enabled installation does not match disabled preparation"
            )
        return active

    def _require_generation(self, installation_generation: int) -> None:
        self._validate_current()
        if (
            type(installation_generation) is not int
            or installation_generation != self._authority.installation_generation
            or installation_generation != self._lifecycle.snapshot.installation_generation
        ):
            raise SourceConnectionGenerationError(
                "Telegram source onboarding installation generation does not match"
            )


__all__ = [
    "TelegramBoundedCanary",
    "TelegramPendingQrCancellationUnavailable",
    "TelegramSourceOnboardingBridgeError",
    "TelegramSourceOnboardingBridgeV1",
]
