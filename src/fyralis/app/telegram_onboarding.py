from __future__ import annotations

import json
import os
import secrets
import stat
import tempfile
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr

from fyralis.connectors import (
    TelegramAccountIdentityV1,
    TelegramAuthorizationStateKindV1,
    TelegramAuthorizationStateV1,
    TelegramChatKindV1,
    TelegramCodeDeliveryKindV1,
    TelegramDialogAudienceV1,
    TelegramDialogSelectionPolicyV1,
    TelegramDialogV1,
    TelegramInstallationConfigV1,
    TelegramOnboardingAuthorityV1,
    TelegramOnboardingClientV1,
    TelegramSelectedDialogV1,
    finalize_telegram_installation_v1,
    select_telegram_dialogs_v1,
)
from fyralis.foundation import Contract, PrincipalId, TenantId


class TelegramOnboardingError(ValueError):
    """An operator-safe Telegram connection lifecycle failure."""


class TelegramOnboardingSnapshotV1(Contract):
    phase: Literal[
        "disconnected",
        "authenticating",
        "selecting_scope",
        "connected",
        "degraded",
    ] = "disconnected"
    tenant_id: TenantId
    authorization_state: TelegramAuthorizationStateKindV1 | None = None
    code_delivery_kind: TelegramCodeDeliveryKindV1 | None = None
    code_timeout_seconds: Annotated[int, Field(ge=0, le=86_400)] | None = None
    password_hint: Annotated[str, Field(max_length=256)] | None = None
    account: TelegramAccountIdentityV1 | None = None
    dialogs: Annotated[tuple[TelegramDialogV1, ...], Field(max_length=100_000)] = ()
    selected_dialogs: Annotated[
        tuple[TelegramSelectedDialogV1, ...], Field(max_length=100_000)
    ] = ()
    unsupported_secret_chat_ids: Annotated[tuple[int, ...], Field(max_length=100_000)] = ()
    failure: str | None = None


class TelegramOnboardingService:
    """Joins the existing TDLib contracts into one fail-closed operator lifecycle."""

    def __init__(
        self,
        authority: TelegramOnboardingAuthorityV1,
        client: TelegramOnboardingClientV1,
    ) -> None:
        if client.authority != authority:
            raise ValueError("Telegram onboarding client authority does not match")
        self._authority = authority
        self._client = client
        self._authorization: TelegramAuthorizationStateV1 | None = None
        self._account: TelegramAccountIdentityV1 | None = None
        self._dialogs: tuple[TelegramDialogV1, ...] = ()
        self._installation: TelegramInstallationConfigV1 | None = None
        self._csrf_token = secrets.token_urlsafe(32)
        self._snapshot = TelegramOnboardingSnapshotV1(tenant_id=authority.tenant_id)

    def __repr__(self) -> str:
        return (
            "TelegramOnboardingService("
            f"connector_installation_id={self._authority.connector_installation_id!r}, "
            "credentials=**********)"
        )

    @property
    def csrf_token(self) -> str:
        return self._csrf_token

    @property
    def account_owner_principal_id(self) -> PrincipalId:
        return self._authority.account_owner_principal_id

    def connect_with_qr(self) -> TelegramOnboardingSnapshotV1:
        return self._record_authorization(self._client.request_qr_authorization())

    def connect_with_phone(self, phone_number: SecretStr) -> TelegramOnboardingSnapshotV1:
        return self._record_authorization(self._client.set_phone_number(phone_number))

    def submit_code(self, code: SecretStr) -> TelegramOnboardingSnapshotV1:
        self._require_state(TelegramAuthorizationStateKindV1.WAIT_CODE, "authentication code")
        return self._record_authorization(self._client.submit_authentication_code(code))

    def submit_password(self, password: SecretStr) -> TelegramOnboardingSnapshotV1:
        self._require_state(TelegramAuthorizationStateKindV1.WAIT_PASSWORD, "password")
        return self._record_authorization(self._client.submit_authentication_password(password))

    def qr_login_link(self) -> SecretStr:
        if self._authorization is None or self._authorization.qr_link is None:
            raise TelegramOnboardingError("Telegram is not waiting for QR authorization")
        return self._authorization.qr_link

    def refresh(self) -> TelegramOnboardingSnapshotV1:
        authorization = self._client.authorization_state()
        self._record_authorization(authorization)
        if authorization.state is not TelegramAuthorizationStateKindV1.READY:
            return self._snapshot
        self._account = self._client.verify_account_identity()
        self._dialogs = self._inventory_dialogs()
        selection = select_telegram_dialogs_v1(
            self._dialogs,
            TelegramDialogSelectionPolicyV1(),
        )
        self._snapshot = self._build_snapshot(
            phase="selecting_scope",
            selected_dialogs=selection.selected_dialogs,
            unsupported_secret_chat_ids=selection.unsupported_secret_chat_ids,
        )
        return self._snapshot

    def preview_selection(
        self,
        policy: TelegramDialogSelectionPolicyV1,
    ) -> TelegramOnboardingSnapshotV1:
        self._require_inventory()
        selection = select_telegram_dialogs_v1(self._dialogs, policy)
        self._snapshot = self._build_snapshot(
            phase="selecting_scope",
            selected_dialogs=selection.selected_dialogs,
            unsupported_secret_chat_ids=selection.unsupported_secret_chat_ids,
        )
        return self._snapshot

    def activate(
        self,
        *,
        policy: TelegramDialogSelectionPolicyV1,
        direct_message_consent: bool,
        non_private_allowed_principal_ids: tuple[PrincipalId, ...],
        telegram_terms_acknowledged: bool,
    ) -> TelegramInstallationConfigV1:
        self._require_inventory()
        if not telegram_terms_acknowledged:
            raise TelegramOnboardingError("Telegram terms acknowledgement is required")
        selection = select_telegram_dialogs_v1(self._dialogs, policy)
        if not selection.selected_dialogs:
            raise TelegramOnboardingError("At least one Telegram dialog must be selected")
        non_private = tuple(
            item
            for item in selection.selected_dialogs
            if item.kind is not TelegramChatKindV1.PRIVATE
        )
        if non_private and not non_private_allowed_principal_ids:
            raise TelegramOnboardingError(
                "Selected non-private Telegram dialogs require an explicit audience"
            )
        assert self._account is not None
        base = finalize_telegram_installation_v1(
            self._authority,
            self._account,
            selection,
            direct_message_consent=direct_message_consent,
        )
        audiences = tuple(
            TelegramDialogAudienceV1(
                chat_id=item.chat_id,
                allowed_principal_ids=non_private_allowed_principal_ids,
            )
            for item in non_private
        )
        self._installation = TelegramInstallationConfigV1.model_validate(
            {
                **base.model_dump(mode="python"),
                "enabled": True,
                "dialog_audiences": audiences,
            },
            strict=True,
        )
        self._snapshot = self._build_snapshot(
            phase="connected",
            selected_dialogs=selection.selected_dialogs,
            unsupported_secret_chat_ids=selection.unsupported_secret_chat_ids,
        )
        return self._installation

    def snapshot(self) -> TelegramOnboardingSnapshotV1:
        return self._snapshot

    def installation(self) -> TelegramInstallationConfigV1:
        if self._installation is None:
            raise TelegramOnboardingError("Telegram installation is not activated")
        return self._installation

    def _record_authorization(
        self,
        authorization: TelegramAuthorizationStateV1,
    ) -> TelegramOnboardingSnapshotV1:
        self._authorization = authorization
        phase: Literal["authenticating", "degraded"] = (
            "degraded"
            if authorization.state is TelegramAuthorizationStateKindV1.CLOSED
            else "authenticating"
        )
        self._snapshot = self._build_snapshot(phase=phase)
        return self._snapshot

    def _inventory_dialogs(self) -> tuple[TelegramDialogV1, ...]:
        dialogs: list[TelegramDialogV1] = []
        dialog_ids: set[int] = set()
        cursors: set[str] = set()
        cursor: str | None = None
        page_count = 0
        while True:
            page_count += 1
            if page_count > 10_000:
                raise TelegramOnboardingError("Telegram dialog inventory exceeded page limit")
            page = self._client.list_dialogs_page(cursor=cursor)
            for dialog in page.dialogs:
                if dialog.chat_id in dialog_ids:
                    raise TelegramOnboardingError(
                        "Telegram dialog inventory contains a duplicate dialog"
                    )
                dialog_ids.add(dialog.chat_id)
                dialogs.append(dialog)
                if len(dialogs) > 100_000:
                    raise TelegramOnboardingError("Telegram dialog inventory exceeded dialog limit")
            if page.complete:
                break
            assert page.next_cursor is not None
            if page.next_cursor in cursors:
                raise TelegramOnboardingError("Telegram dialog inventory cursor repeated")
            cursors.add(page.next_cursor)
            cursor = page.next_cursor
        return tuple(sorted(dialogs, key=lambda item: item.chat_id))

    def _require_state(
        self,
        expected: TelegramAuthorizationStateKindV1,
        action: str,
    ) -> None:
        if self._authorization is None or self._authorization.state is not expected:
            raise TelegramOnboardingError(f"Telegram does not expect an {action}")

    def _require_inventory(self) -> None:
        if self._account is None or not self._dialogs:
            raise TelegramOnboardingError(
                "Telegram account and dialog inventory must be verified before activation"
            )

    def _build_snapshot(
        self,
        *,
        phase: Literal[
            "disconnected",
            "authenticating",
            "selecting_scope",
            "connected",
            "degraded",
        ],
        selected_dialogs: tuple[TelegramSelectedDialogV1, ...] = (),
        unsupported_secret_chat_ids: tuple[int, ...] = (),
    ) -> TelegramOnboardingSnapshotV1:
        authorization = self._authorization
        return TelegramOnboardingSnapshotV1(
            phase=phase,
            tenant_id=self._authority.tenant_id,
            authorization_state=None if authorization is None else authorization.state,
            code_delivery_kind=(
                None if authorization is None else authorization.code_delivery_kind
            ),
            code_timeout_seconds=(
                None if authorization is None else authorization.code_timeout_seconds
            ),
            password_hint=None if authorization is None else authorization.password_hint,
            account=self._account,
            dialogs=self._dialogs,
            selected_dialogs=selected_dialogs,
            unsupported_secret_chat_ids=unsupported_secret_chat_ids,
        )


def write_telegram_installation_v1(
    path: Path,
    installation: TelegramInstallationConfigV1,
) -> None:
    target = Path(path)
    if target.is_symlink():
        raise TelegramOnboardingError("Telegram installation output cannot be a symlink")
    if not target.parent.exists():
        target.parent.mkdir(parents=True, mode=0o700)
    if (
        target.parent.is_symlink()
        or not target.parent.is_dir()
        or stat.S_IMODE(target.parent.stat().st_mode) & 0o077
    ):
        raise TelegramOnboardingError("Telegram installation output directory is not private")
    content = (
        json.dumps(
            installation.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    if target.exists():
        if not target.is_file() or target.read_bytes() != content:
            raise TelegramOnboardingError(
                "Telegram installation output already contains different bytes"
            )
        target.chmod(0o600)
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        target.chmod(0o600)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


__all__ = [
    "TelegramOnboardingError",
    "TelegramOnboardingService",
    "TelegramOnboardingSnapshotV1",
    "write_telegram_installation_v1",
]
