from __future__ import annotations

import json
from collections.abc import Callable
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import ValidationError

from fyralis.foundation import Contract

from .errors import TelegramMalformedResponse
from .types import (
    TelegramAccountIdentityV1,
    TelegramAccountResponseV1,
    TelegramAuthorizationResponseV1,
    TelegramAuthorizationStateV1,
    TelegramDialogPageResponseV1,
    TelegramDialogPageV1,
    TelegramOnboardingAuthorityV1,
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    telegram_process_command_bytes_v1,
)

ResponseT = TypeVar("ResponseT", bound=Contract)


def _closed_json_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    value = json.loads(raw, object_pairs_hook=reject_duplicates)
    if type(value) is not dict:
        raise ValueError("Telegram process response must be a JSON object")
    return value


@runtime_checkable
class TelegramProcessTransportV1(Protocol):
    """Library-neutral process seam; the native TDLib adapter is a later boundary."""

    def exchange(self, request: bytes) -> bytes: ...


class TelegramOnboardingClientV1:
    """Strict provider-free onboarding boundary without a TDLib runtime dependency."""

    def __init__(
        self,
        authority: TelegramOnboardingAuthorityV1,
        transport: TelegramProcessTransportV1,
        *,
        current_authority: Callable[[], TelegramOnboardingAuthorityV1] | None = None,
    ) -> None:
        self._authority = authority
        self._transport = transport
        self._current_authority = current_authority or (lambda: authority)
        self._verified_account_user_id: int | None = None

    def __repr__(self) -> str:
        return (
            "TelegramOnboardingClientV1("
            f"connector_installation_id={self._authority.connector_installation_id!r}, "
            "credentials=**********)"
        )

    @property
    def authority(self) -> TelegramOnboardingAuthorityV1:
        return self._authority

    def authorization_state(self) -> TelegramAuthorizationStateV1:
        response = self._request(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.AUTHORIZATION_STATE),
            TelegramAuthorizationResponseV1,
        )
        return response.authorization

    def verify_account_identity(self) -> TelegramAccountIdentityV1:
        response = self._request(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.ACCOUNT_IDENTITY),
            TelegramAccountResponseV1,
        )
        if response.account.is_bot:
            raise TelegramMalformedResponse("Telegram account must be a human user account")
        if (
            self._verified_account_user_id is not None
            and self._verified_account_user_id != response.account.user_id
        ):
            raise TelegramMalformedResponse("Telegram verified account identity changed")
        self._verified_account_user_id = response.account.user_id
        return response.account

    def list_dialogs_page(self, *, cursor: str | None = None) -> TelegramDialogPageV1:
        if self._verified_account_user_id is None:
            raise TelegramMalformedResponse(
                "Telegram dialog inventory requires a verified account identity"
            )
        response = self._request(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.DIALOG_PAGE,
                cursor=cursor,
            ),
            TelegramDialogPageResponseV1,
        )
        page = response.to_page()
        if page.account_user_id != self._verified_account_user_id:
            raise TelegramMalformedResponse("Telegram account identity changed during inventory")
        if page.request_cursor != cursor:
            raise TelegramMalformedResponse("Telegram dialog cursor substitution detected")
        if len(page.dialogs) > self._authority.limits.max_dialogs_per_page:
            raise TelegramMalformedResponse("Telegram dialog page exceeded configured limit")
        return page

    def _request(
        self,
        command: TelegramProcessCommandV1,
        response_type: type[ResponseT],
    ) -> ResponseT:
        self._assert_current_authority()
        raw = self._transport.exchange(telegram_process_command_bytes_v1(command))
        self._assert_current_authority()
        if len(raw) > self._authority.limits.max_process_response_bytes:
            raise TelegramMalformedResponse("Telegram process response exceeded configured limit")
        try:
            _closed_json_object(raw)
            return response_type.model_validate_json(raw, strict=True)
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError, ValueError) as error:
            raise TelegramMalformedResponse(
                f"Telegram returned malformed {command.method.value} response"
            ) from error

    def _assert_current_authority(self) -> None:
        if self._current_authority() != self._authority:
            raise TelegramMalformedResponse("Telegram onboarding authority changed")
