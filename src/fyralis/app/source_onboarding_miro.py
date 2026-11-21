"""Miro machine-credential onboarding through the native REST/custody contract."""

from __future__ import annotations

import hashlib
import tempfile
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path

from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
from fyralis.app.source_oauth_credential_manager import SourceOAuthCredentialManagerV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_machine import (
    MachineCredentialFieldV1,
    MachineCredentialProviderResultV1,
    MachineCredentialScopeV1,
)
from fyralis.app.source_onboarding_miro_canary import (
    MiroPreviewCanaryReceiptV1,
    capture_miro_onboarding_canary_v1,
    verify_miro_preview_canary_v1,
)
from fyralis.app.source_onboarding_miro_oauth import miro_access_token_from_bundle
from fyralis.connectors import (
    MiroCheckpointV1,
    MiroInstallationV1,
    MiroReadOnlyClientV1,
    RawBroker,
    RawObjectReader,
    RawObjectStore,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors import (
    miro_authority_digest as authority_digest,
)
from fyralis.connectors import (
    replay_miro_control as replay_control,
)
from fyralis.connectors.miro import MiroRejected
from fyralis.connectors.miro.native import _json
from fyralis.connectors.runtime import TrialCustodyError
from fyralis.foundation import SourceInstanceId, TenantId

ResolveSecret = Callable[[SourceSecretReferenceV1], SecretStr]
RevokeCredential = Callable[[SecretStr], None]
WriteInstallation = Callable[[MiroInstallationV1], None]
LoadInstallation = Callable[[], MiroInstallationV1]
LoadCanary = Callable[[], MiroPreviewCanaryReceiptV1]
PersistCanary = Callable[[MiroPreviewCanaryReceiptV1], None]

MIRO_ONBOARDING_FIELDS_V1 = (
    MachineCredentialFieldV1("team_id", "Miro team ID"),
    MachineCredentialFieldV1("user_id", "Miro user ID"),
)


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
        objects: RawObjectStore | None = None,
        reader: RawObjectReader | None = None,
        broker: RawBroker | None = None,
        canary_directory: Path | None = None,
        run_id: str,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        credential_manager: SourceOAuthCredentialManagerV1 | None = None,
        revoke_credential: RevokeCredential | None = None,
        validate_current: Callable[[], None] = lambda: None,
    ) -> None:
        self._validate_current = validate_current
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
        # Legacy constructor transport arguments remain accepted; previews never use them.
        self._canary_directory = canary_directory
        self._canary_error: str | None = None
        self._run_id = run_id
        self._now = now
        self._credential_manager = credential_manager
        self._revoke_credential = revoke_credential
        self._reference: SourceSecretReferenceV1 | None = None
        self._installation: MiroInstallationV1 | None = None
        self._canary: MiroPreviewCanaryReceiptV1 | None = None

    def recover(
        self,
        _reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
        canary_item_count: int | None,
    ) -> None:
        base = self._installation_from(values, selected_board_ids=())
        if authority_reference != f"team:{base.team_id}:user:{base.user_id}":
            raise MiroRejected(
                "Miro verified namespace differs from its persisted recovery context"
            )
        self._installation = base
        if not scope_ids:
            return
        selected = self._selected(authority_reference, scope_ids)
        if self._load_disabled is None or self._load_disabled() != selected:
            raise ValueError("Miro reviewed disabled installation is unavailable")
        self._installation = selected
        if canary_item_count is not None:
            if self._load_canary is None:
                raise ValueError("Miro reviewed canary receipt is unavailable")
            try:
                self._canary = self._load_canary()
                if self._canary_directory is None:
                    raise MiroRejected("Miro protected preview directory is unavailable")
                # Read-only restoration must remain available after disconnect;
                # action methods independently enforce the current native fence.
                verify_miro_preview_canary_v1(
                    configuration=selected,
                    receipt=self._canary,
                    directory=self._canary_directory,
                    current_configuration=self._load_disabled,
                )
                if self._canary.item_count != canary_item_count:
                    raise MiroRejected("Miro preview count differs from lifecycle")
            except (ValueError, TrialCustodyError, OSError):
                self._canary = None
                self._canary_error = (
                    "The previous Miro canary is not a verified sealed preview. "
                    "Reconnect and review a fresh sample."
                )

    def verify(
        self, reference: SourceSecretReferenceV1, values: Mapping[str, str]
    ) -> MachineCredentialProviderResultV1:
        self._validate_current()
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
        boards: dict[str, str] = {}
        while checkpoint.kind != "done":
            if checkpoint.kind not in {"context", "discovery"}:
                raise ValueError("Miro discovery escaped the inventory phase")
            raw = client.read(checkpoint)
            result = replay_control(
                installation, checkpoint, raw, expected_digest=hashlib.sha256(raw).hexdigest()
            )
            if checkpoint.kind == "discovery":
                payload = _json(raw)
                records = payload.get("data")
                if not isinstance(records, list):
                    raise MiroRejected("Miro board discovery is malformed; retry verification")
                for record in records:
                    if not isinstance(record, dict):
                        raise MiroRejected("Miro board discovery is malformed; retry verification")
                    board_id = record.get("id")
                    name = record.get("name")
                    if (
                        not isinstance(board_id, str)
                        or board_id not in result.control.resource_ids
                        or not isinstance(name, str)
                        or not name.strip()
                        or len(name) > 4096
                    ):
                        raise MiroRejected(
                            "Miro board names are missing or oversized; "
                            "correct discovery and retry verification"
                        )
                    boards[board_id] = name.strip()
            checkpoint = result.checkpoint
        if not boards:
            raise ValueError("Miro returned no selectable boards")
        self._reference = reference
        self._installation = installation
        return MachineCredentialProviderResultV1(
            authority_reference=f"team:{installation.team_id}:user:{installation.user_id}",
            scopes=tuple(
                MachineCredentialScopeV1(f"board:{item}", boards[item]) for item in sorted(boards)
            ),
        )

    def verify_same_scope(
        self,
        reference: SourceSecretReferenceV1,
        values: Mapping[str, str],
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> MachineCredentialProviderResultV1:
        self._validate_current()
        if self._load_disabled is None or self._load_canary is None:
            raise MiroRejected("Miro reviewed recovery artifacts are unavailable")
        reviewed = self._load_disabled()
        if reviewed != self._selected(authority_reference, scope_ids):
            raise MiroRejected("Miro recovery differs from the reviewed board scope")
        result = self.verify(reference, values)
        self._validate_current()
        if (
            result.authority_reference != authority_reference
            or not set(scope_ids) <= {scope.scope_id for scope in result.scopes}
            or self._selected(authority_reference, scope_ids) != reviewed
        ):
            raise MiroRejected("Miro identity or selected boards changed; reconnect and review")
        # Preserve the old receipt before the next successful preview replaces its current
        # pointer. Its sealed review directory remains immutable and independently verifiable.
        previous = self._load_canary()
        if self._canary_directory is None:
            raise MiroRejected("Miro protected preview history is unavailable")
        digest = hashlib.sha256(previous.model_dump_json().encode()).hexdigest()
        write_private_contract(
            self._canary_directory.parent / "canary-history" / f"{digest}.json", previous
        )
        self._installation = reviewed
        self._canary = None
        self._canary_error = None
        return result

    def bind_scope(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
        _values: Mapping[str, str],
    ) -> None:
        self._validate_current()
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
        if type(item_limit) is not int or not 10 <= item_limit <= 100:
            raise MiroRejected(
                "Miro item preview needs a reviewed limit of 10 to 100. "
                "Correct the configuration before initialization; "
                "the bound will not be raised automatically."
            )
        self._validate_current()
        installation = self._selected(authority_reference, scope_ids)
        if self._canary_directory is None or self._load_disabled is None:
            raise MiroRejected("Miro protected preview custody is unavailable")
        self._canary_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self._canary_directory.is_symlink():
            raise MiroRejected("Miro preview directory cannot be a symlink")
        root = Path(
            tempfile.mkdtemp(prefix=f"review-{self._generation}-", dir=self._canary_directory)
        )

        load_disabled = self._load_disabled

        def current() -> MiroInstallationV1:
            self._validate_current()
            return load_disabled()

        try:
            self._canary = capture_miro_onboarding_canary_v1(
                configuration=installation,
                credential=SourceRuntimeCredentialV1(secret=self._access_token(reference)),
                root=root,
                current_configuration=current,
                item_limit=item_limit,
                credential_refresh=self._refresh_credential
                if self._credential_manager is not None
                else None,
            )
        except (TrialCustodyError, OSError) as error:
            raise MiroRejected(
                "Miro preview custody failed verification; retry a fresh review"
            ) from error
        self._canary_error = None
        if self._persist_canary is None:
            raise MiroRejected("Miro preview receipt persistence is required")
        self._persist_canary(self._canary)
        return self._canary.item_count

    def validate_canary(self) -> None:
        self._validate_current()
        if self._canary_error is not None:
            raise MiroRejected(self._canary_error)
        if self._canary is None or self._canary_directory is None or self._load_disabled is None:
            raise MiroRejected(
                "Miro needs a sealed disabled item preview. Reconnect and review again."
            )
        configuration = self._load_disabled()
        if configuration != self._installation:
            raise MiroRejected("Miro reviewed disabled scope changed; reconnect and review again")
        try:
            receipt = self._load_canary() if self._load_canary is not None else self._canary
            load_disabled = self._load_disabled

            def current() -> MiroInstallationV1:
                self._validate_current()
                return load_disabled()

            verify_miro_preview_canary_v1(
                configuration=configuration,
                receipt=receipt,
                directory=self._canary_directory,
                current_configuration=current,
            )
            if receipt != self._canary:
                raise MiroRejected(
                    "Miro sealed preview receipt changed; reconnect and review again"
                )
        except (TrialCustodyError, OSError, ValueError) as error:
            raise MiroRejected(
                "Miro sealed preview is invalid. Reconnect and review a fresh sample."
            ) from error

    def preview_receipt(self) -> MiroPreviewCanaryReceiptV1 | None:
        return self._canary

    def preview_failure(self) -> str | None:
        return self._canary_error

    def activate(
        self,
        _reference: SourceSecretReferenceV1,
        authority_reference: str,
        scope_ids: tuple[str, ...],
    ) -> None:
        self._validate_current()
        installation = self._selected(authority_reference, scope_ids)
        self.validate_canary()
        # This is the explicit reviewed activation path. No preview ever enabled
        # or registered a native authority; production starts behind the lifecycle fence.
        self._write_enabled(installation.model_copy(update={"enabled": True}))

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
        self._validate_current()
        if self._credential_manager is not None:
            return self._credential_manager.credential().secret
        return miro_access_token_from_bundle(self._resolve_secret(reference))

    def _refresh_credential(self) -> SourceRuntimeCredentialV1:
        self._validate_current()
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
        if not 1 <= len(scope_ids) <= 100 or any(
            not scope_id.startswith("board:") for scope_id in scope_ids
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
