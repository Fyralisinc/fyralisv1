"""Shared orchestration for source-owned machine-credential onboarding."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from pydantic import SecretStr

from fyralis.app.source_connection_catalog import SourceSetupMode
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_onboarding_credential_bridge import (
    SourceOnboardingCredentialBridgeV1,
)
from fyralis.app.source_onboarding_credential_custody import (
    SourceOnboardingCredentialEntryV1,
)
from fyralis.app.source_onboarding_machine_recovery import (
    MachineCredentialRecoveryRecordV1,
    MachineCredentialRecoveryStoreV1,
)


@dataclass(frozen=True, slots=True)
class MachineCredentialScopeV1:
    scope_id: str
    label: str

    def __post_init__(self) -> None:
        if not self.scope_id.strip() or not self.label.strip():
            raise ValueError("machine-credential scope identity and label are required")


@dataclass(frozen=True, slots=True)
class MachineCredentialFieldV1:
    name: str
    label: str
    input_type: str = "text"
    placeholder: str = ""
    required: bool = True
    options: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.label.strip() or type(self.required) is not bool:
            raise ValueError("machine-credential field identity and label are required")
        if self.input_type not in {"checkbox", "date", "email", "number", "text", "url"}:
            raise ValueError("machine-credential field type is unsupported")
        option_values = tuple(value for value, _label in self.options)
        if any(not value.strip() or not label.strip() for value, label in self.options) or len(
            option_values
        ) != len(set(option_values)):
            raise ValueError("machine-credential field options are invalid")


@dataclass(frozen=True, slots=True)
class MachineCredentialProviderResultV1:
    authority_reference: str
    scopes: tuple[MachineCredentialScopeV1, ...]

    def __post_init__(self) -> None:
        if not self.authority_reference.strip() or not self.scopes:
            raise ValueError("machine-credential verification returned incomplete authority")
        identities = tuple(item.scope_id for item in self.scopes)
        if identities != tuple(sorted(set(identities))):
            raise ValueError("machine-credential scopes must be unique and sorted")


VerifyMachineCredential = Callable[
    [SourceSecretReferenceV1, Mapping[str, str]], MachineCredentialProviderResultV1
]
BindMachineScope = Callable[
    [SourceSecretReferenceV1, str, tuple[str, ...], Mapping[str, str]], None
]
RunMachineCanary = Callable[[SourceSecretReferenceV1, str, tuple[str, ...], int], int]
ActivateMachineSource = Callable[[SourceSecretReferenceV1, str, tuple[str, ...]], None]
DisconnectMachineSource = Callable[[SourceSecretReferenceV1, str, tuple[str, ...]], None]
RecoverMachineSource = Callable[
    [SourceSecretReferenceV1, Mapping[str, str], str, tuple[str, ...], int | None], None
]
VerifyMachineRecovery = Callable[
    [SourceSecretReferenceV1, Mapping[str, str], str, tuple[str, ...]],
    MachineCredentialProviderResultV1,
]
StoreAuxiliaryCredential = Callable[[SecretStr], None]
StoreCleanupCredential = Callable[[SecretStr], None]
RetireMachineCredentials = Callable[[], None]


class MachineCredentialSourceOnboardingBridgeV1:
    """Advance the common lifecycle while provider behavior remains source-owned."""

    def __init__(
        self,
        *,
        source_key: str,
        lifecycle: SourceConnectionLifecycleV1,
        credential_entry: SourceOnboardingCredentialEntryV1,
        verify: VerifyMachineCredential,
        bind_scope: BindMachineScope,
        run_canary: RunMachineCanary,
        activate: ActivateMachineSource,
        disconnect: DisconnectMachineSource | None = None,
        recovery_store: MachineCredentialRecoveryStoreV1 | None = None,
        recover: RecoverMachineSource | None = None,
        store_auxiliary_credential: StoreAuxiliaryCredential | None = None,
        store_cleanup_credential: StoreCleanupCredential | None = None,
        retire_credentials: RetireMachineCredentials | None = None,
        verify_recovery: VerifyMachineRecovery | None = None,
    ) -> None:
        if not source_key.strip():
            raise ValueError("machine-credential source key is required")
        self._source_key = source_key
        self._lifecycle = lifecycle
        self._credential_entry = credential_entry
        self._verify = verify
        self._bind_scope = bind_scope
        self._activate = activate
        self._run_private_canary = run_canary
        self._disconnect = disconnect
        self._recovery_store = recovery_store
        self._recover = recover
        self._store_auxiliary_credential = store_auxiliary_credential
        self._store_cleanup_credential = store_cleanup_credential
        self._retire_credentials = retire_credentials
        self._verify_recovery = verify_recovery
        self._setup_values: dict[str, str] = {}
        self._result: MachineCredentialProviderResultV1 | None = None
        self._bridge = SourceOnboardingCredentialBridgeV1(
            lifecycle=lifecycle,
            setup_mode=SourceSetupMode.MACHINE_CREDENTIAL,
            verify_authority=self._verify_authority,
            discover_scope=self._discover_scope,
            select_scope=self._select_scope,
            run_bounded_canary=run_canary,
        )
        self._restore()

    @property
    def lifecycle(self) -> SourceConnectionLifecycleV1:
        return self._lifecycle

    @property
    def discovered_scopes(self) -> tuple[MachineCredentialScopeV1, ...]:
        return self._result.scopes if self._result is not None else ()

    @property
    def can_disconnect(self) -> bool:
        return self._disconnect is not None

    @property
    def can_replace_cleanup_credential(self) -> bool:
        return self._store_cleanup_credential is not None

    @property
    def can_retire_credentials(self) -> bool:
        return self._retire_credentials is not None

    @property
    def can_recover(self) -> bool:
        return bool(
            self._verify_recovery is not None
            and self._lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
            and self._lifecycle.receipts
            and self._lifecycle.receipts[-1].from_state
            in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        )

    def reverify_selected_scope(self, *, installation_generation: int) -> None:
        snapshot = self._lifecycle.snapshot
        if installation_generation != snapshot.installation_generation or not self.can_recover:
            raise ValueError("recovery requires the current previously active source scope")
        if (
            self._verify_recovery is None
            or snapshot.secret_reference is None
            or snapshot.authority_reference is None
        ):
            raise ValueError("source recovery verification is unavailable")
        result = self._verify_recovery(
            snapshot.secret_reference,
            self._setup_values,
            snapshot.authority_reference,
            snapshot.selected_scope_ids,
        )
        if result.authority_reference != snapshot.authority_reference or not set(
            snapshot.selected_scope_ids
        ) <= {s.scope_id for s in result.scopes}:
            raise ValueError("recovery did not preserve the reviewed authority and scope")
        self._lifecycle.record_reverified_scope(
            installation_generation=installation_generation,
            authority_reference=result.authority_reference,
        )
        self._result = result
        self._bridge.restore_discovered_scope(tuple(s.scope_id for s in result.scopes))
        self._save_recovery()

    def submit(
        self,
        *,
        installation_generation: int,
        credential: SecretStr,
        setup_values: Mapping[str, str],
        auxiliary_credential: SecretStr | None = None,
    ) -> tuple[MachineCredentialScopeV1, ...]:
        values = dict(setup_values)
        if not values or any(not key.strip() for key in values):
            raise ValueError("machine-credential setup fields are incomplete")
        self._setup_values = values
        self._result = None
        if self._store_auxiliary_credential is None:
            if auxiliary_credential is not None:
                raise ValueError("machine source does not accept an auxiliary credential")
        elif auxiliary_credential is None:
            raise ValueError("machine source requires an auxiliary credential")
        else:
            self._store_auxiliary_credential(auxiliary_credential)
        self._credential_entry.submit(
            installation_generation=installation_generation,
            credential=credential,
        )
        self._bridge.verify_authority(installation_generation=installation_generation)
        self._bridge.discover(installation_generation=installation_generation)
        self._save_recovery()
        return self.discovered_scopes

    def submit_deferred(
        self,
        *,
        installation_generation: int,
        credential: SecretStr,
        setup_values: Mapping[str, str],
        auxiliary_credential: SecretStr | None = None,
    ) -> None:
        """Save credential custody intent without reading a potentially stale mount."""

        self._credential_entry.validate_submission(installation_generation=installation_generation)
        values = dict(setup_values)
        if not values or any(not key.strip() for key in values):
            raise ValueError("machine-credential setup fields are incomplete")
        self._setup_values = values
        self._result = None
        if self._source_key in {"fireflies", "grafana", "figma", "ashby", "hibob"}:
            self._save_pending_recovery()
            if self._store_auxiliary_credential is None:
                if auxiliary_credential is not None:
                    raise ValueError("machine source does not accept an auxiliary credential")
            elif auxiliary_credential is None:
                raise ValueError("machine source requires an auxiliary credential")
            else:
                self._store_auxiliary_credential(auxiliary_credential)
        self._credential_entry.submit(
            installation_generation=installation_generation,
            credential=credential,
        )
        self._save_pending_recovery()

    def verify_submitted(
        self, *, installation_generation: int
    ) -> tuple[MachineCredentialScopeV1, ...]:
        if self._lifecycle.snapshot.state is not SourceConnectionStateV1.AUTHORIZATION_READY:
            raise ValueError("machine credential is not awaiting projection verification")
        self._bridge.verify_authority(installation_generation=installation_generation)
        self._bridge.discover(installation_generation=installation_generation)
        self._save_recovery()
        return self.discovered_scopes

    def select(self, *, installation_generation: int, scope_ids: tuple[str, ...]) -> None:
        self._bridge.select(
            installation_generation=installation_generation,
            scope_ids=scope_ids,
        )
        self._save_recovery()

    def run_canary(self, *, installation_generation: int) -> int:
        count = self._bridge.run_canary(installation_generation=installation_generation)
        self._save_recovery()
        return int(count)

    def repeat_canary(self, *, installation_generation: int) -> int:
        snapshot = self._lifecycle.snapshot
        if (
            self._source_key not in {"fireflies", "grafana", "figma", "ashby", "hibob"}
            or installation_generation != snapshot.installation_generation
            or snapshot.state
            not in {SourceConnectionStateV1.CANARY_PASSED, SourceConnectionStateV1.READY}
            or snapshot.secret_reference is None
            or snapshot.authority_reference is None
        ):
            raise ValueError("fresh private preview requires the exact preactivation authority")
        # Revoke the previous READY review durably before provider work or replacing
        # its sealed proof; a crash after private publication must still require review.
        if snapshot.canary_item_count is None:
            raise ValueError("fresh private preview lacks a previous bounded result")
        self._lifecycle.record_repeated_canary_passed(
            installation_generation=installation_generation,
            item_count=snapshot.canary_item_count,
        )
        self._save_recovery()
        count = self._run_private_canary(
            snapshot.secret_reference,
            snapshot.authority_reference,
            snapshot.selected_scope_ids,
            snapshot.canary_item_limit,
        )
        self._lifecycle.record_repeated_canary_passed(
            installation_generation=installation_generation,
            item_count=count,
        )
        self._save_recovery()
        return count

    def mark_ready(self, *, installation_generation: int) -> None:
        self._lifecycle.record_ready(installation_generation=installation_generation)

    def activate(self, *, installation_generation: int) -> None:
        snapshot = self._lifecycle.snapshot
        if snapshot.state is not SourceConnectionStateV1.READY:
            raise ValueError("machine-credential source must be reviewed before activation")
        if snapshot.secret_reference is None or snapshot.authority_reference is None:
            raise ValueError("machine-credential source is missing reviewed authority")
        self._activate(
            snapshot.secret_reference,
            snapshot.authority_reference,
            snapshot.selected_scope_ids,
        )
        self._lifecycle.activate(installation_generation=installation_generation)

    def disconnect(self, *, installation_generation: int) -> None:
        snapshot = self._lifecycle.snapshot
        if snapshot.state is SourceConnectionStateV1.DISCONNECTED:
            if self._retire_credentials is None:
                raise ValueError("machine source has no credential retirement operation")
            self._retire_credentials()
            return
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.PAUSED,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            raise ValueError("machine-credential source is not disconnectable")
        if self._disconnect is None:
            raise ValueError("machine source has no safe disconnect operation")
        if snapshot.secret_reference is None or snapshot.authority_reference is None:
            raise ValueError("machine-credential source is missing reviewed authority")
        try:
            self._disconnect(
                snapshot.secret_reference,
                snapshot.authority_reference,
                snapshot.selected_scope_ids,
            )
        except SourceConnectionGenerationError:
            raise
        except Exception:
            if snapshot.state is not SourceConnectionStateV1.ACTION_REQUIRED:
                self._lifecycle.require_action(installation_generation=installation_generation)
            raise
        self._lifecycle.disconnect(installation_generation=installation_generation)
        if self._retire_credentials is not None:
            self._retire_credentials()

    def prepare_reviewed_successor(self, *, installation_generation: int) -> None:
        """Clean exact provider resources and fence the old grant without destroying its key."""
        if self._source_key not in {"fireflies", "grafana", "figma", "ashby", "hibob"}:
            raise ValueError("Reviewed API-key reconnect is unavailable for this source")
        snapshot = self._lifecycle.snapshot
        if snapshot.installation_generation != installation_generation:
            raise ValueError("Reconnect generation is stale")
        if snapshot.state is SourceConnectionStateV1.DISCONNECTED:
            return
        if snapshot.state not in {
            SourceConnectionStateV1.ACTIVE,
            SourceConnectionStateV1.HEALTHY,
            SourceConnectionStateV1.ACTION_REQUIRED,
        }:
            raise ValueError("Reconnect requires an active or fenced reviewed source")
        if (
            self._disconnect is None
            or snapshot.secret_reference is None
            or snapshot.authority_reference is None
        ):
            raise ValueError("Reconnect requires exact reviewed provider cleanup authority")
        try:
            self._disconnect(
                snapshot.secret_reference, snapshot.authority_reference, snapshot.selected_scope_ids
            )
        except SourceConnectionGenerationError:
            raise
        except Exception:
            if snapshot.state is not SourceConnectionStateV1.ACTION_REQUIRED:
                self._lifecycle.require_action(installation_generation=installation_generation)
            raise
        self._lifecycle.disconnect(installation_generation=installation_generation)

    def replace_cleanup_credential(
        self, *, installation_generation: int, credential: SecretStr
    ) -> None:
        if installation_generation != self._lifecycle.snapshot.installation_generation:
            raise ValueError("machine-credential generation changed")
        if self._lifecycle.snapshot.state is not SourceConnectionStateV1.ACTION_REQUIRED:
            raise ValueError("cleanup credential is only accepted for a fenced generation")
        if self._store_cleanup_credential is None:
            raise ValueError("machine source has no cleanup credential operation")
        self._store_cleanup_credential(credential)

    def _restore(self) -> None:
        snapshot = self._lifecycle.snapshot
        if snapshot.state is SourceConnectionStateV1.SETUP:
            return
        if self._recovery_store is None:
            raise ValueError("machine onboarding recovery store is required after restart")
        record = self._recovery_store.load()
        if (
            record.source_key != self._source_key
            or record.connector_installation_id != snapshot.connector_installation_id
            or record.installation_generation != snapshot.installation_generation
        ):
            raise ValueError("machine onboarding recovery authority does not match lifecycle")
        if snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY or (
            self._source_key == "miro"
            and record.authority_reference is None
            and snapshot.state
            in {SourceConnectionStateV1.ACTION_REQUIRED, SourceConnectionStateV1.DISCONNECTED}
        ):
            if (
                record.authority_reference is not None
                or record.discovered_scopes
                or record.selected_scope_ids
                or record.canary_item_count is not None
            ):
                raise ValueError("machine onboarding pending recovery state is invalid")
            self._setup_values = dict(record.setup_values)
            return
        if record.authority_reference != snapshot.authority_reference:
            raise ValueError("machine onboarding recovery authority does not match lifecycle")
        authority_reference = record.authority_reference
        if authority_reference is None:
            raise ValueError("machine onboarding recovery authority is unavailable")
        selected = snapshot.selected_scope_ids
        if record.selected_scope_ids != selected:
            raise ValueError("machine onboarding recovery scope does not match lifecycle")
        if record.canary_item_count != snapshot.canary_item_count:
            raise ValueError("machine onboarding recovery canary does not match lifecycle")
        self._setup_values = dict(record.setup_values)
        self._result = MachineCredentialProviderResultV1(
            authority_reference=authority_reference,
            scopes=tuple(
                MachineCredentialScopeV1(scope_id, label)
                for scope_id, label in record.discovered_scopes
            ),
        )
        self._bridge.restore_discovered_scope(tuple(item.scope_id for item in self._result.scopes))
        if snapshot.secret_reference is None:
            raise ValueError("machine onboarding recovery lacks credential reference")
        if self._recover is not None:
            self._recover(
                snapshot.secret_reference,
                self._setup_values,
                authority_reference,
                selected,
                record.canary_item_count,
            )
        elif selected:
            raise ValueError("machine provider recovery callback is required")

    def _save_recovery(self) -> None:
        if self._recovery_store is None or self._result is None:
            return
        snapshot = self._lifecycle.snapshot
        self._recovery_store.save(
            MachineCredentialRecoveryRecordV1(
                source_key=self._source_key,
                connector_installation_id=snapshot.connector_installation_id,
                installation_generation=snapshot.installation_generation,
                setup_values=tuple(sorted(self._setup_values.items())),
                authority_reference=self._result.authority_reference,
                discovered_scopes=tuple(
                    (item.scope_id, item.label) for item in self._result.scopes
                ),
                selected_scope_ids=snapshot.selected_scope_ids,
                canary_item_count=snapshot.canary_item_count,
            )
        )

    def _save_pending_recovery(self) -> None:
        if self._recovery_store is None:
            raise ValueError("machine onboarding recovery store is required before verification")
        snapshot = self._lifecycle.snapshot
        self._recovery_store.save(
            MachineCredentialRecoveryRecordV1(
                source_key=self._source_key,
                connector_installation_id=snapshot.connector_installation_id,
                installation_generation=snapshot.installation_generation,
                setup_values=tuple(sorted(self._setup_values.items())),
            )
        )

    def _verify_authority(self, reference: SourceSecretReferenceV1) -> str:
        result = self._verify(reference, self._setup_values)
        if not isinstance(result, MachineCredentialProviderResultV1):
            raise TypeError("machine-credential provider returned an invalid result")
        self._result = result
        return result.authority_reference

    def _discover_scope(
        self, reference: SourceSecretReferenceV1, authority_reference: str
    ) -> tuple[str, ...]:
        result = self._result
        if result is None or result.authority_reference != authority_reference:
            raise ValueError("machine-credential discovery lacks verified authority")
        return tuple(item.scope_id for item in result.scopes)

    def _select_scope(
        self, authority_reference: str, scope_ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        snapshot = self._lifecycle.snapshot
        if snapshot.secret_reference is None:
            raise ValueError("machine-credential selection lacks a secret reference")
        self._bind_scope(
            snapshot.secret_reference,
            authority_reference,
            scope_ids,
            self._setup_values,
        )
        return scope_ids


__all__ = [
    "ActivateMachineSource",
    "BindMachineScope",
    "MachineCredentialFieldV1",
    "MachineCredentialProviderResultV1",
    "MachineCredentialScopeV1",
    "MachineCredentialSourceOnboardingBridgeV1",
    "RecoverMachineSource",
    "RunMachineCanary",
    "StoreAuxiliaryCredential",
    "VerifyMachineCredential",
]
