"""Miro machine-credential onboarding through the native REST/custody contract."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialManagerV1
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.app.source_onboarding_miro_oauth import miro_access_token_from_bundle
from fyralis.connectors import (
    MiroCanaryReceiptV1,
    MiroCheckpointV1,
    MiroInstallationV1,
    MiroReadOnlyClientV1,
    RawBroker,
    RawObjectReader,
    RawObjectStore,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors import (
    activate_miro as activate,
)
from fyralis.connectors import (
    miro_authority_digest as authority_digest,
)
from fyralis.connectors import (
    replay_miro_control as replay_control,
)
from fyralis.connectors import (
    run_miro_canary as run_canary,
)
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
RevokeCredential = Callable[[SecretStr], None]
WriteInstallation = Callable[[MiroInstallationV1], None]
LoadInstallation = Callable[[], MiroInstallationV1]
LoadCanary = Callable[[], MiroCanaryReceiptV1]
PersistCanary = Callable[[MiroCanaryReceiptV1], None]

MIRO_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("team_id", "Miro team ID"),
    MachineCredentialFieldV1("user_id", "Miro user ID"),
)


class _CanaryCheckpointStore:
    def __init__(self) -> None:
        self.current: MiroCheckpointV1 | None = None

    def advance(self, previous: MiroCheckpointV1, successor: MiroCheckpointV1) -> None:
        if self.current is not None and self.current != previous:
            raise ValueError("Miro canary checkpoint changed concurrently")
        self.current = successor


class MiroMachineCredentialOperationsV1:
    """Exact token team/user verification, board discovery and custodied canary."""

    def __init__(
        self,
        *,
        tenant_id: str,
        source_instance_id: str,
        connector_installation_id: str,
        installation_generation: int,
        native_credential_reference: str,
        required_compartments: frozenset[str],
        resolve_secret: ResolveSecret,
        write_disabled: WriteInstallation,
        write_enabled: WriteInstallation,
        load_disabled: LoadInstallation | None = None,
        load_canary: LoadCanary | None = None,
        persist_canary: PersistCanary | None = None,
        objects: RawObjectStore,
        reader: RawObjectReader,
        broker: RawBroker,
        run_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        credential_manager: SourceOAuthCredentialManagerV1 | None = None,
        revoke_credential: RevokeCredential | None = None,
    ) -> None:
        self._tenant_id = tenant_id
        self._source_instance_id = source_instance_id
        self._connector_installation_id = connector_installation_id
        self._generation = installation_generation
        self._native_credential_reference = native_credential_reference
        self._required_compartments = required_compartments
        self._resolve_secret = resolve_secret
        self._write_disabled = write_disabled
        self._write_enabled = write_enabled
        self._load_disabled = load_disabled
        self._load_canary = load_canary
        self._persist_canary = persist_canary
        self._objects = objects
        self._reader = reader
        self._broker = broker
        self._run_id = run_id
        self._now = now
        self._credential_manager = credential_manager
        self._revoke_credential = revoke_credential
        self._reference: SourceSecretReferenceV1 | None = None
        self._installation: MiroInstallationV1 | None = None
        self._canary: MiroCanaryReceiptV1 | None = None

    def recover(
        self,
        _reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        canary_item_count: int | None,
    ) -> None:
        if not scope_ids:
            return
        base = self._installation_from(values, selected_board_ids=())
        self._installation = base
        selected = self._selected(authority_reference, scope_ids)
        if self._load_disabled is None or self._load_disabled() != selected:
            raise ValueError("Miro reviewed disabled installation is unavailable")
        self._installation = selected
        if canary_item_count is not None:
            if self._load_canary is None:
                raise ValueError("Miro reviewed canary receipt is unavailable")
            self._canary = self._load_canary()
            if len(self._canary.raw_digests) < canary_item_count:
                raise ValueError("Miro recovered canary differs from lifecycle")

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        installation = self._installation_from(values, selected_board_ids=())
        client = MiroReadOnlyClientV1(
            installation,
            self._access_token(reference),
            credential_refresh=(
                self._refresh_credential if self._credential_manager is not None else None
            ),
        )
        checkpoint = MiroCheckpointV1(
            authority_digest=authority_digest(installation),
            run_id=self._run_id,
            captured_at=self._now(),
        )
        boards: set[str] = set()
        while checkpoint.kind != "done":
            if checkpoint.kind not in {"context", "discovery"}:
                raise ValueError("Miro discovery escaped the inventory phase")
            raw = client.read(checkpoint)
            result = replay_control(
                installation, checkpoint, raw, expected_digest=hashlib.sha256(raw).hexdigest()
            )
            boards.update(result.control.resource_ids)
            checkpoint = result.checkpoint
        if not boards:
            raise ValueError("Miro returned no selectable boards")
        self._reference = reference
        self._installation = installation
        return MachineCredentialProviderResultV1(
            authority_reference=f"team:{installation.team_id}:user:{installation.user_id}",
            scopes=tuple(
                MachineCredentialScopeV1(f"board:{item}", f"Board {item}")
                for item in sorted(boards)
            ),
        )

    def bind_scope(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        _values: Mapping[str, str],
    ) -> None:
        installation = self._selected(authority_reference, scope_ids)
        self._installation = installation
        self._write_disabled(installation)

    def run_canary(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        item_limit: int,
    ) -> int:
        installation = self._selected(authority_reference, scope_ids)
        client = MiroReadOnlyClientV1(
            installation,
            self._access_token(reference),
            credential_refresh=(
                self._refresh_credential if self._credential_manager is not None else None
            ),
        )
        checkpoint = MiroCheckpointV1(
            authority_digest=authority_digest(installation),
            run_id=self._run_id,
            captured_at=self._now(),
        )
        self._canary = run_canary(
            installation,
            checkpoint,
            client=client,
            objects=self._objects,
            reader=self._reader,
            broker=self._broker,
            checkpoints=_CanaryCheckpointStore(),
            current_authority=lambda: installation,
        )
        if self._persist_canary is None:
            raise ValueError("Miro canary receipt persistence is required")
        self._persist_canary(self._canary)
        return min(len(self._canary.raw_digests), item_limit)

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        installation = self._selected(authority_reference, scope_ids)
        if self._canary is None:
            raise ValueError("Miro activation requires its reviewed canary")
        self._write_enabled(activate(installation, self._canary, explicitly_approved=True))

    def disconnect(
        self,
        reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        self._selected(authority_reference, scope_ids)
        if self._revoke_credential is None:
            raise ValueError("Miro OAuth revocation is unavailable")
        self._revoke_credential(self._resolve_secret(reference))

    def _installation_from(
        self, values: Mapping[str, str], *, selected_board_ids: tuple[str, ...]
    ) -> MiroInstallationV1:
        return MiroInstallationV1(
            tenant_id=TenantId(self._tenant_id),
            source_instance_id=SourceInstanceId(self._source_instance_id),
            connector_installation_id=self._connector_installation_id,
            installation_generation=self._generation,
            team_id=values["team_id"],
            user_id=values["user_id"],
            credential_reference=self._native_credential_reference,
            selected_board_ids=selected_board_ids,
            required_compartments=self._required_compartments,
            maximum_pages=10,
        )

    def _access_token(self, reference: SourceSecretReferenceV1) -> SecretStr:
        if self._credential_manager is not None:
            return self._credential_manager.credential().secret
        return miro_access_token_from_bundle(self._resolve_secret(reference))

    def _refresh_credential(self) -> SourceRuntimeCredentialV1:
        if self._credential_manager is None:
            raise ValueError("Miro OAuth credential refresh is unavailable")
        return self._credential_manager.credential(force_refresh=True)

    def _selected(self, authority_reference: str, scope_ids: tuple[str, ...]) -> MiroInstallationV1:
        installation = self._installation
        if (
            installation is None
            or authority_reference != f"team:{installation.team_id}:user:{installation.user_id}"
        ):
            raise ValueError("Miro token authority changed")
        if (
            not 1 <= len(scope_ids) <= 100
            or any(not scope_id.startswith("board:") for scope_id in scope_ids)
        ):
            raise ValueError("Miro onboarding requires one to 100 explicit boards")
        board_ids = tuple(sorted(scope_id[6:] for scope_id in scope_ids))
        # Context + inventory + board metadata and item pagination remain explicitly bounded.
        canary_pages = min(1000, 10 + 10 * len(board_ids))
        return installation.model_copy(
            update={
                "selected_board_ids": board_ids,
                "maximum_pages": canary_pages,
            }
        )


__all__ = ["MIRO_ONBOARDING_FIELDS_V1", "MiroMachineCredentialOperationsV1"]
