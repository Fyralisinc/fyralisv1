from __future__ import annotations

import json
from collections.abc import Callable
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import SecretStr, ValidationError

from fyralis.foundation import Contract

from .errors import TelegramAcquisitionError, TelegramMalformedResponse
from .types import (
    TelegramAccountIdentityV1,
    TelegramAccountResponseV1,
    TelegramAuthorizationResponseV1,
    TelegramAuthorizationStateV1,
    TelegramDialogPageResponseV1,
    TelegramDialogPageV1,
    TelegramInstallationConfigV1,
    TelegramOnboardingAuthorityV1,
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    TelegramRawPageResponseV1,
    TelegramRawResourcePageV1,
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
        response, _ = self._request(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.AUTHORIZATION_STATE),
            TelegramAuthorizationResponseV1,
        )
        return response.authorization

    def request_qr_authorization(self) -> TelegramAuthorizationStateV1:
        return self._authorization_action(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.REQUEST_QR_AUTHORIZATION)
        )

    def set_phone_number(self, phone_number: SecretStr) -> TelegramAuthorizationStateV1:
        return self._authorization_action(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.SET_PHONE_NUMBER,
                phone_number=phone_number,
            )
        )

    def cancel_pending_qr(self) -> TelegramAuthorizationStateV1:
        return self._authorization_action(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.CANCEL_PENDING_QR)
        )

    def submit_authentication_code(self, code: SecretStr) -> TelegramAuthorizationStateV1:
        return self._authorization_action(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_CODE,
                authentication_code=code,
            )
        )

    def submit_authentication_password(self, password: SecretStr) -> TelegramAuthorizationStateV1:
        return self._authorization_action(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_PASSWORD,
                authentication_password=password,
            )
        )

    def _authorization_action(
        self, command: TelegramProcessCommandV1
    ) -> TelegramAuthorizationStateV1:
        response, _ = self._request(command, TelegramAuthorizationResponseV1)
        return response.authorization

    def verify_account_identity(self) -> TelegramAccountIdentityV1:
        response, _ = self._request(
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
        response, raw = self._request(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.DIALOG_PAGE,
                cursor=cursor,
            ),
            TelegramDialogPageResponseV1,
        )
        page = response.to_page(
            installation_generation=self._authority.installation_generation,
            raw_response=raw,
        )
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
    ) -> tuple[ResponseT, bytes]:
        self._assert_current_authority()
        raw = self._transport.exchange(telegram_process_command_bytes_v1(command))
        self._assert_current_authority()
        if len(raw) > self._authority.limits.max_process_response_bytes:
            raise TelegramMalformedResponse("Telegram process response exceeded configured limit")
        try:
            _closed_json_object(raw)
            return response_type.model_validate_json(raw, strict=True), raw
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError, ValueError) as error:
            raise TelegramMalformedResponse(
                f"Telegram returned malformed {command.method.value} response"
            ) from error

    def _assert_current_authority(self) -> None:
        if self._current_authority() != self._authority:
            raise TelegramMalformedResponse("Telegram onboarding authority changed")


class TelegramAcquisitionClientV1:
    """Provider-free exact-page port; a native TDLib owner is introduced only at TG8."""

    def __init__(
        self,
        configuration: TelegramInstallationConfigV1,
        transport: TelegramProcessTransportV1,
        *,
        current_configuration: Callable[[], TelegramInstallationConfigV1],
    ) -> None:
        self._configuration = configuration
        self._transport = transport
        self._current_configuration = current_configuration

    def __repr__(self) -> str:
        return (
            "TelegramAcquisitionClientV1("
            f"connector_installation_id={self._configuration.connector_installation_id!r}, "
            "credentials=**********)"
        )

    def authorization_state(self) -> TelegramAuthorizationStateV1:
        response, _ = self._request(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.AUTHORIZATION_STATE),
            TelegramAuthorizationResponseV1,
        )
        return response.authorization

    def verify_account_identity(self) -> TelegramAccountIdentityV1:
        response, _ = self._request(
            TelegramProcessCommandV1(method=TelegramProcessMethodV1.ACCOUNT_IDENTITY),
            TelegramAccountResponseV1,
        )
        if response.account.is_bot:
            raise TelegramAcquisitionError("Telegram account must be a human user account")
        if response.account.user_id != self._configuration.expected_account_user_id:
            raise TelegramAcquisitionError("Telegram acquisition account identity changed")
        return response.account

    def fetch_dialog_page(self, *, cursor: str | None = None) -> TelegramDialogPageV1:
        response, raw = self._request(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.DIALOG_PAGE,
                cursor=cursor,
            ),
            TelegramDialogPageResponseV1,
        )
        page = response.to_page(
            installation_generation=self._configuration.installation_generation,
            raw_response=raw,
        )
        self._assert_page_identity(
            account_user_id=page.account_user_id,
            request_cursor=page.request_cursor,
            expected_cursor=cursor,
        )
        if len(page.dialogs) > self._configuration.limits.max_dialogs_per_page:
            raise TelegramAcquisitionError("Telegram dialog page exceeded configured limit")
        return page

    def fetch_history_page(
        self,
        chat_id: int,
        *,
        cursor: str | None = None,
    ) -> TelegramRawResourcePageV1:
        selected = {item.chat_id for item in self._configuration.selected_dialogs}
        if chat_id not in selected:
            raise TelegramAcquisitionError("Telegram history dialog is not selected")
        response, raw = self._request(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.HISTORY_PAGE,
                chat_id=chat_id,
                cursor=cursor,
            ),
            TelegramRawPageResponseV1,
        )
        page = response.to_page(
            installation_generation=self._configuration.installation_generation,
            raw_response=raw,
        )
        self._assert_page_identity(
            account_user_id=page.account_user_id,
            request_cursor=page.request_cursor,
            expected_cursor=cursor,
        )
        if page.method is not TelegramProcessMethodV1.HISTORY_PAGE or page.chat_id != chat_id:
            raise TelegramAcquisitionError("Telegram history dialog identity changed")
        if page.item_count > self._configuration.limits.max_history_items_per_page:
            raise TelegramAcquisitionError("Telegram history page exceeded configured limit")
        return page

    def fetch_update_batch(self, *, cursor: str | None = None) -> TelegramRawResourcePageV1:
        response, raw = self._request(
            TelegramProcessCommandV1(
                method=TelegramProcessMethodV1.UPDATE_BATCH,
                cursor=cursor,
            ),
            TelegramRawPageResponseV1,
        )
        page = response.to_page(
            installation_generation=self._configuration.installation_generation,
            raw_response=raw,
        )
        self._assert_page_identity(
            account_user_id=page.account_user_id,
            request_cursor=page.request_cursor,
            expected_cursor=cursor,
        )
        if page.method is not TelegramProcessMethodV1.UPDATE_BATCH:
            raise TelegramAcquisitionError("Telegram update method changed")
        selected = {item.chat_id for item in self._configuration.selected_dialogs}
        if not set(page.chat_ids) <= selected:
            raise TelegramAcquisitionError("Telegram update batch contains an unselected dialog")
        if page.item_count > self._configuration.limits.max_updates_per_batch:
            raise TelegramAcquisitionError("Telegram update batch exceeded configured limit")
        return page

    def _request(
        self,
        command: TelegramProcessCommandV1,
        response_type: type[ResponseT],
    ) -> tuple[ResponseT, bytes]:
        self._assert_current_configuration()
        if not self._configuration.enabled:
            raise TelegramAcquisitionError("Telegram connector is disabled")
        raw = self._transport.exchange(telegram_process_command_bytes_v1(command))
        self._assert_current_configuration()
        if len(raw) > self._configuration.limits.max_process_response_bytes:
            raise TelegramAcquisitionError("Telegram process response exceeded configured limit")
        try:
            _closed_json_object(raw)
            return response_type.model_validate_json(raw, strict=True), raw
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError, ValueError) as error:
            raise TelegramAcquisitionError(
                f"Telegram returned malformed {command.method.value} response"
            ) from error

    def _assert_page_identity(
        self,
        *,
        account_user_id: int,
        request_cursor: str | None,
        expected_cursor: str | None,
    ) -> None:
        if account_user_id != self._configuration.expected_account_user_id:
            raise TelegramAcquisitionError("Telegram acquisition account identity changed")
        if request_cursor != expected_cursor:
            raise TelegramAcquisitionError("Telegram acquisition cursor substitution detected")

    def _assert_current_configuration(self) -> None:
        if self._current_configuration() != self._configuration:
            raise TelegramAcquisitionError("Telegram installation authority changed")
