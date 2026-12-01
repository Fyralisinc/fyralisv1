from __future__ import annotations

import base64
import hashlib
import json
import math
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from itertools import pairwise
from typing import Protocol

from pydantic import SecretStr, ValidationError

from .access_updates import (
    telegram_own_access_group_v1,
    telegram_selected_access_events_v1,
)
from .errors import TelegramOwnerFailureCodeV1, TelegramProcessRuntimeError
from .history_policy import TelegramHistoryPositionV1, validate_history_cap_v1
from .tdlib import TDLibExactResponseV1
from .tdlib_session import TDLibExactRequestPortV1
from .types import (
    TelegramAccountIdentityV1,
    TelegramAccountResponseV1,
    TelegramAuthorizationResponseV1,
    TelegramAuthorizationStateKindV1,
    TelegramAuthorizationStateV1,
    TelegramChatKindV1,
    TelegramCodeDeliveryKindV1,
    TelegramDialogPageResponseV1,
    TelegramDialogV1,
    TelegramInstallationConfigV1,
    TelegramOnboardingAuthorityV1,
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    TelegramRawPageResponseV1,
    TelegramTDLibNativeResponseV1,
)
from .update_slicing import (
    CURSOR_PREFIX,
    UPDATE_CURSOR_PREFIX,
    deletion_cursor_v1,
    deletion_event_v1,
    deletion_sequence_v1,
    update_cursor_v1,
    update_yield_sequence_v1,
)

type _UpdateUnitV1 = tuple[
    list[dict[str, object]],
    list[dict[str, object]],
    list[TelegramTDLibNativeResponseV1],
    int,
    int,
]


class TelegramTDLibAdapterError(TelegramProcessRuntimeError):
    """Official TDLib output could not satisfy the closed Fyralis process protocol."""


class _UpdateDeadlineReached(TelegramTDLibAdapterError):
    def __init__(self) -> None:
        super().__init__(
            "TDLib update exchange budget exhausted",
            failure_code=TelegramOwnerFailureCodeV1.TIMEOUT,
        )


class TDLibAdapterPortV1(TDLibExactRequestPortV1, Protocol):
    def poll_update_exact(self, *, timeout_seconds: float) -> TDLibExactResponseV1 | None: ...


class TelegramTDLibProcessAdapterV1:
    """Provider-free-qualified translation from official TDLib JSON to process protocol V1."""

    def __init__(
        self,
        client: TDLibAdapterPortV1,
        configuration: TelegramInstallationConfigV1 | TelegramOnboardingAuthorityV1,
        *,
        max_history_items_per_chat: int | None = None,
    ) -> None:
        self._client = client
        self._max_history_items_per_chat = (
            None
            if max_history_items_per_chat is None
            else validate_history_cap_v1(max_history_items_per_chat)
        )
        if (
            self._max_history_items_per_chat is not None
            and self._max_history_items_per_chat > 1
            and configuration.limits.max_history_items_per_page < 2
        ):
            raise ValueError(
                "Telegram managed history requires at least 2 items per page; "
                "review history setup before connecting"
            )
        self._expected_account_user_id: int | None
        self._selected_chat_ids: set[int]
        if isinstance(configuration, TelegramInstallationConfigV1):
            self._configuration: TelegramInstallationConfigV1 | TelegramOnboardingAuthorityV1 = (
                TelegramInstallationConfigV1.model_validate(
                    configuration.model_dump(mode="python"), strict=True
                )
            )
            self._expected_account_user_id = configuration.expected_account_user_id
            self._selected_chat_ids = {item.chat_id for item in configuration.selected_dialogs}
        else:
            self._configuration = TelegramOnboardingAuthorityV1.model_validate(
                configuration.model_dump(mode="python"), strict=True
            )
            self._expected_account_user_id = None
            self._selected_chat_ids = set()
        self._verified_account_user_id: int | None = None
        self._chats: dict[int, dict[str, object]] = {}
        self._users: dict[int, dict[str, object]] = {}
        self._pending_update: tuple[TDLibExactResponseV1, int, _UpdateUnitV1 | None] | None = None
        self._unit_replies: dict[bytes, tuple[str, TDLibExactResponseV1]] = {}
        self._update_deadline: float | None = None
        self._update_total_deadline: float | None = None
        self._update_terminal_error: TelegramProcessRuntimeError | None = None
        self._issued_update_cursor: str | None = None

    def __repr__(self) -> str:
        return (
            "TelegramTDLibProcessAdapterV1("
            f"account_user_id={self._expected_account_user_id}, "
            "credentials=**********)"
        )

    def exchange(self, request: bytes) -> bytes:
        command = _process_command(request)
        if command.method is TelegramProcessMethodV1.AUTHORIZATION_STATE:
            response = self._authorization_state()
        elif command.method is TelegramProcessMethodV1.CANCEL_PENDING_QR:
            response = self._cancel_pending_qr()
        elif command.method in {
            TelegramProcessMethodV1.REQUEST_QR_AUTHORIZATION,
            TelegramProcessMethodV1.SET_PHONE_NUMBER,
            TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_CODE,
            TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_PASSWORD,
        }:
            response = self._authorization_action(command)
        elif command.method is TelegramProcessMethodV1.ACCOUNT_IDENTITY:
            response = self._account_identity()
        elif command.method is TelegramProcessMethodV1.DIALOG_PAGE:
            response = self._dialog_page(command.cursor)
        elif command.method is TelegramProcessMethodV1.HISTORY_PAGE:
            assert command.chat_id is not None
            response = self._history_page(command.chat_id, command.cursor)
        else:
            # Both official parent transports use 60s. Reserve the final second
            # for bounded serialization; history/inventory/auth budgets are unchanged.
            started = time.monotonic()
            self._update_deadline = started + 59.0
            self._update_total_deadline = started + 60.0
            try:
                response = self._update_batch(command.cursor)
            finally:
                self._update_deadline = self._update_total_deadline = None
        if len(response) > self._configuration.limits.max_process_response_bytes:
            raise TelegramTDLibAdapterError("TDLib process response exceeded configured limit")
        return response

    def _cancel_pending_qr(self) -> bytes:
        if isinstance(self._configuration, TelegramInstallationConfigV1):
            raise TelegramTDLibAdapterError("QR cancellation requires unverified onboarding")
        current = self._authorization_state()
        state = TelegramAuthorizationResponseV1.model_validate_json(current, strict=True)
        if (
            state.authorization.state
            is not TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION
        ):
            # In particular, a QR login completed before this action must be checked,
            # never logged out by an obsolete browser form.
            return current
        result, _ = self._request("cancel_pending_qr", {"@type": "logOut"})
        if result.get("@type") != "ok":
            raise TelegramTDLibAdapterError("TDLib could not cancel the pending login")
        deadline = time.monotonic() + 10
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TelegramTDLibAdapterError("TDLib pending login did not close in time")
            update = self._client.poll_update_exact(timeout_seconds=remaining)
            if update is None:
                raise TelegramTDLibAdapterError("TDLib pending login did not close in time")
            authorization = update.value.get("authorization_state")
            if (
                update.value.get("@type") == "updateAuthorizationState"
                and isinstance(authorization, dict)
                and authorization.get("@type") == "authorizationStateClosed"
            ):
                return _canonical_bytes(
                    TelegramAuthorizationResponseV1(
                        protocol_version=1,
                        method=TelegramProcessMethodV1.AUTHORIZATION_STATE,
                        authorization=TelegramAuthorizationStateV1(
                            state=TelegramAuthorizationStateKindV1.CLOSED
                        ),
                    ).model_dump(mode="json")
                )

    def _authorization_action(self, command: TelegramProcessCommandV1) -> bytes:
        if command.method is TelegramProcessMethodV1.REQUEST_QR_AUTHORIZATION:
            payload: dict[str, object] = {
                "@type": "requestQrCodeAuthentication",
                "other_user_ids": [],
            }
        elif command.method is TelegramProcessMethodV1.SET_PHONE_NUMBER:
            current = self._authorization_state()
            state = TelegramAuthorizationResponseV1.model_validate_json(current, strict=True)
            if (
                state.authorization.state
                is TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION
            ):
                # A cold browser may not yet know this session is waiting for QR.
                # Show its explicit cancellation route; do not send TDLib an
                # unsupported phone action or silently cancel the pending login.
                return current
            assert command.phone_number is not None
            payload = {
                "@type": "setAuthenticationPhoneNumber",
                "phone_number": command.phone_number.get_secret_value(),
                "settings": None,
            }
        elif command.method is TelegramProcessMethodV1.SUBMIT_AUTHENTICATION_CODE:
            assert command.authentication_code is not None
            payload = {
                "@type": "checkAuthenticationCode",
                "code": command.authentication_code.get_secret_value(),
            }
        else:
            assert command.authentication_password is not None
            payload = {
                "@type": "checkAuthenticationPassword",
                "password": command.authentication_password.get_secret_value(),
            }
        result, _ = self._request(command.method.value, payload)
        if result.get("@type") != "ok":
            raise TelegramTDLibAdapterError("TDLib rejected an authorization action")
        return self._authorization_state()

    def _authorization_state(self) -> bytes:
        state, _ = self._request("getAuthorizationState", {"@type": "getAuthorizationState"})
        kind = _text(state.get("@type"), label="authorization state")
        if kind == "authorizationStateWaitPhoneNumber":
            authorization = TelegramAuthorizationStateV1(
                state=TelegramAuthorizationStateKindV1.WAIT_PHONE_NUMBER
            )
        elif kind == "authorizationStateWaitOtherDeviceConfirmation":
            authorization = TelegramAuthorizationStateV1(
                state=TelegramAuthorizationStateKindV1.WAIT_OTHER_DEVICE_CONFIRMATION,
                qr_link=SecretStr(_text(state.get("link"), label="authorization QR link")),
            )
        elif kind == "authorizationStateWaitCode":
            info = _object(state.get("code_info"), label="authorization code information")
            delivery = _object(info.get("type"), label="authorization code type")
            authorization = TelegramAuthorizationStateV1(
                state=TelegramAuthorizationStateKindV1.WAIT_CODE,
                code_delivery_kind=_code_delivery_kind(delivery.get("@type")),
                code_timeout_seconds=_nonnegative_integer(
                    info.get("timeout"), label="authorization code timeout"
                ),
            )
        elif kind == "authorizationStateWaitPassword":
            authorization = TelegramAuthorizationStateV1(
                state=TelegramAuthorizationStateKindV1.WAIT_PASSWORD,
                password_hint=_text(
                    state.get("password_hint", ""),
                    label="password hint",
                    allow_blank=True,
                ),
            )
        elif kind == "authorizationStateReady":
            authorization = TelegramAuthorizationStateV1(
                state=TelegramAuthorizationStateKindV1.READY
            )
        elif kind == "authorizationStateClosed":
            authorization = TelegramAuthorizationStateV1(
                state=TelegramAuthorizationStateKindV1.CLOSED
            )
        else:
            raise TelegramTDLibAdapterError("TDLib authorization state is unsupported")
        authorization_payload = authorization.model_dump(mode="json")
        if authorization.qr_link is not None:
            authorization_payload["qr_link"] = authorization.qr_link.get_secret_value()
        payload: dict[str, object] = {
            "authorization": authorization_payload,
            "method": TelegramProcessMethodV1.AUTHORIZATION_STATE,
            "protocol_version": 1,
        }
        return _canonical_bytes(payload)

    def _account_identity(self) -> bytes:
        user, _ = self._request("getMe", {"@type": "getMe"})
        account = _account(user)
        if (
            self._expected_account_user_id is not None
            and account.user_id != self._expected_account_user_id
        ):
            raise TelegramTDLibAdapterError("TDLib account identity changed")
        self._verified_account_user_id = account.user_id
        self._users[account.user_id] = user
        return _canonical_bytes(
            TelegramAccountResponseV1(
                protocol_version=1,
                method=TelegramProcessMethodV1.ACCOUNT_IDENTITY,
                account=account,
            ).model_dump(mode="json")
        )

    def _dialog_page(self, cursor: str | None) -> bytes:
        offset = _cursor_offset(cursor, prefix="dialogs")
        limit = min(self._configuration.limits.max_dialogs_per_page, 100)
        native: list[TelegramTDLibNativeResponseV1] = []
        _, loaded = self._request(
            "loadChats",
            {"@type": "loadChats", "chat_list": {"@type": "chatListMain"}, "limit": limit},
        )
        native.append(loaded)
        chats, exact_chats = self._request(
            "getChats",
            {
                "@type": "getChats",
                "chat_list": {"@type": "chatListMain"},
                "limit": offset + limit,
            },
        )
        native.append(exact_chats)
        chat_ids = _integer_array(
            chats.get("chat_ids"), label="chat identities", allow_negative=True
        )
        page_ids = chat_ids[offset : offset + limit]
        dialogs: list[TelegramDialogV1] = []
        for chat_id in page_ids:
            dialog, responses = self._dialog(chat_id)
            dialogs.append(dialog)
            native.extend(responses)
        total_count = _nonnegative_integer(chats.get("total_count"), label="dialog total")
        next_offset = offset + len(page_ids)
        complete = next_offset >= total_count and next_offset >= len(chat_ids)
        response = TelegramDialogPageResponseV1(
            protocol_version=1,
            method=TelegramProcessMethodV1.DIALOG_PAGE,
            account_user_id=self._account_user_id(),
            request_cursor=cursor,
            next_cursor=None if complete else f"dialogs:{next_offset}",
            complete=complete,
            dialogs=tuple(dialogs),
            native_responses=tuple(native),
        )
        return _canonical_bytes(response.model_dump(mode="json"))

    def _history_page(self, chat_id: int, cursor: str | None) -> bytes:
        if not isinstance(self._configuration, TelegramInstallationConfigV1):
            raise TelegramTDLibAdapterError("TDLib history requires a finalized installation")
        if chat_id not in self._selected_chat_ids:
            raise TelegramTDLibAdapterError("TDLib history dialog is not selected")
        position = (
            None
            if self._max_history_items_per_chat is None
            else TelegramHistoryPositionV1.restore(
                cursor, chat_id=chat_id, cap=self._max_history_items_per_chat
            )
        )
        from_message_id = (
            _cursor_offset(cursor, prefix="before")
            if position is None
            else position.from_message_id
        )
        page_limit = min(self._configuration.limits.max_history_items_per_page, 100)
        if position is not None:
            page_limit = min(page_limit, position.cap - position.count + bool(position.count))
        native = self._ensure_chat(chat_id)
        history, native_history = self._request(
            "getChatHistory",
            {
                "@type": "getChatHistory",
                "chat_id": chat_id,
                "from_message_id": from_message_id,
                "limit": page_limit,
                "offset": 0,
                "only_local": False,
            },
        )
        raw_messages = _object_array(history.get("messages"), label="history messages")
        native_extra_items = 0
        if position is not None:
            ids = [
                _integer(item.get("id"), label="history message identity") for item in raw_messages
            ]
            if (
                len(ids) > page_limit
                or any(a <= b for a, b in pairwise(ids))
                or (position.count and any(i > position.last_message_id for i in ids))
            ):
                raise TelegramTDLibAdapterError("TDLib managed history page exceeded its boundary")
            raw_messages = [item for item in raw_messages if item.get("id") != from_message_id]
            remaining = position.cap - position.count
            native_extra_items = max(0, len(raw_messages) - remaining)
            raw_messages = raw_messages[:remaining]
        elif from_message_id:
            raw_messages = [item for item in raw_messages if item.get("id") != from_message_id]
        native.append(native_history)
        messages: list[dict[str, object]] = []
        for raw_message in raw_messages:
            message, responses = self._message(raw_message, expected_chat_id=chat_id)
            messages.append(message)
            native.extend(responses)
        next_cursor = None if not messages else f"before:{messages[-1]['id']}"
        transport_sequence = cursor or "history:initial"
        if position is not None:
            position = TelegramHistoryPositionV1(
                chat_id,
                position.cap,
                position.count + len(messages),
                position.last_message_id
                if not messages
                else _integer(messages[-1]["id"], label="history message identity"),
            )
            completion = (
                "capped"
                if position.count == position.cap
                else "provider_exhausted"
                if not messages
                else "continuing"
            )
            next_cursor = position.cursor() if completion == "continuing" else None
            transport_sequence = position.coverage(
                completion, native_extra_items=native_extra_items
            )
        provider = {
            "events": [],
            "messages": messages,
            "native_responses": [item.model_dump(mode="json") for item in native],
            "schema_version": "telegram-selected-native-page-v2",
            "transport_sequence": transport_sequence,
        }
        provider_raw = _canonical_bytes(provider)
        response = TelegramRawPageResponseV1(
            protocol_version=1,
            method=TelegramProcessMethodV1.HISTORY_PAGE,
            account_user_id=self._account_user_id(),
            chat_id=chat_id,
            chat_ids=(),
            request_cursor=cursor,
            next_cursor=next_cursor,
            complete=next_cursor is None,
            item_count=len(messages),
            provider_payload_base64=base64.b64encode(provider_raw).decode(),
            provider_payload_sha256=hashlib.sha256(provider_raw).hexdigest(),
        )
        return _canonical_bytes(response.model_dump(mode="json"))

    def _update_batch(self, cursor: str | None) -> bytes:
        if not isinstance(self._configuration, TelegramInstallationConfigV1):
            raise TelegramTDLibAdapterError("TDLib updates require a finalized installation")
        if self._update_terminal_error is not None:
            raise self._update_terminal_error
        pending = self._pending_update
        if self._issued_update_cursor is not None and cursor != self._issued_update_cursor:
            raise TelegramTDLibAdapterError("TDLib issued update continuation cursor changed")
        if cursor and cursor.startswith(UPDATE_CURSOR_PREFIX):
            if cursor != self._issued_update_cursor:
                raise TelegramTDLibAdapterError("TDLib update continuation was not issued")
            if pending is None or cursor != update_cursor_v1(
                hashlib.sha256(pending[0].raw).hexdigest(), pending[1]
            ):
                raise TelegramTDLibAdapterError(
                    "TDLib update continuation unavailable; reviewed recovery required"
                )
        elif cursor and cursor.startswith(CURSOR_PREFIX):
            if pending is None or cursor != deletion_cursor_v1(
                hashlib.sha256(pending[0].raw).hexdigest(),
                pending[1],
                len(
                    _integer_array(pending[0].value.get("message_ids"), label="deleted identities")
                ),
            ):
                raise TelegramTDLibAdapterError(
                    "TDLib deletion continuation is unavailable; reviewed recovery required"
                )
        elif pending is not None and pending[1]:
            raise TelegramTDLibAdapterError("TDLib deletion continuation cursor changed")
        messages: list[dict[str, object]] = []
        events: list[dict[str, object]] = []
        native: list[TelegramTDLibNativeResponseV1] = []
        limit = self._configuration.limits.max_updates_per_batch
        maximum_bytes = self._configuration.limits.max_process_response_bytes
        polled = 0
        admitted: bytes | None = None
        while len(messages) + len(events) < limit and polled < limit:
            pending = self._pending_update
            if self._update_deadline is not None and time.monotonic() >= self._update_deadline:
                if pending is not None:
                    return self._yield_update(cursor, messages, events, native, "DEADLINE")
                break
            if pending is None:
                try:
                    exact = self._client.poll_update_exact(timeout_seconds=0)
                except TelegramProcessRuntimeError:
                    raise
                except Exception as error:
                    raise TelegramTDLibAdapterError("TDLib update receive failed") from error
                polled += 1
                if exact is None:
                    break
                self._pending_update = (exact, 0, None)
                self._unit_replies = {}
                pending = self._pending_update
            exact, offset, prepared = pending
            if prepared is None:
                try:
                    prepared = self._update_unit(exact, offset=offset)
                except TelegramProcessRuntimeError as error:
                    if error.failure_code != TelegramOwnerFailureCodeV1.TIMEOUT:
                        raise
                    reason = (
                        "DEADLINE"
                        if isinstance(error, _UpdateDeadlineReached)
                        or (
                            self._update_deadline is not None
                            and time.monotonic() >= self._update_deadline
                        )
                        else "TIMEOUT"
                    )
                    return self._yield_update(cursor, messages, events, native, reason)
                self._pending_update = (exact, offset, prepared)
            unit_messages, unit_events, unit_native, delete_stop, delete_total = prepared
            if not unit_messages and not unit_events:
                self._pending_update = None
                self._unit_replies = {}
                continue
            sliced = bool(offset or delete_stop < delete_total)
            # A split deletion page stands alone: its provenance names one original frame.
            if sliced and (messages or events):
                break
            candidate_messages = list(messages)
            for message in unit_messages:
                key = (message["chat_id"], message["id"])
                position = next(
                    (i for i, m in enumerate(candidate_messages) if (m["chat_id"], m["id"]) == key),
                    None,
                )
                if (
                    exact.value.get("@type") in {"updateMessageContent", "updateMessageEdited"}
                    and position is not None
                ):
                    candidate_messages[position] = message
                else:
                    candidate_messages.append(message)
            candidate_events = list(
                {
                    (e["chat_id"], e["resource_kind"], e["resource_id"], e["dimension"]): e
                    for e in events + unit_events
                }.values()
            )
            sequence = (
                deletion_sequence_v1(
                    hashlib.sha256(exact.raw).hexdigest(), offset, delete_stop, delete_total
                )
                if sliced
                else None
            )
            after = (
                deletion_cursor_v1(hashlib.sha256(exact.raw).hexdigest(), delete_stop, delete_total)
                if sliced and delete_stop < delete_total
                else None
            )
            candidate = self._update_response(
                cursor,
                candidate_messages,
                candidate_events,
                native + unit_native,
                sequence=sequence,
                next_cursor=after,
            )
            if (
                len(candidate_messages) + len(candidate_events) > limit
                or len(candidate) > maximum_bytes
            ):
                if messages or events:
                    break
                if delete_total and delete_stop - offset > 1:
                    # At most one native frame is held. Materialize only a bounded ID slice.
                    delete_stop = offset + max(1, (delete_stop - offset) // 2)
                    ids = _integer_array(exact.value.get("message_ids"), label="deleted identities")
                    chat = _integer(
                        exact.value.get("chat_id"), label="deleted chat", allow_negative=True
                    )
                    self._pending_update = (
                        exact,
                        offset,
                        (
                            [],
                            [
                                deletion_event_v1(chat, n)
                                for n in dict.fromkeys(ids[offset:delete_stop])
                            ],
                            unit_native,
                            delete_stop,
                            delete_total,
                        ),
                    )
                    continue
                raise TelegramTDLibAdapterError(
                    "TDLib selected update cannot fit configured response bytes; "
                    "reviewed recovery required"
                )
            # Leave room for a later timeout marker before consuming another frame.
            can_continue = (
                sliced
                or len(
                    self._update_response(
                        cursor,
                        candidate_messages,
                        candidate_events,
                        native + unit_native,
                        sequence=update_yield_sequence_v1("0" * 64, 0, "DEADLINE"),
                        next_cursor=update_cursor_v1("0" * 64),
                    )
                )
                <= maximum_bytes
            )
            messages, events, native = candidate_messages, candidate_events, native + unit_native
            admitted = candidate
            self._issued_update_cursor = None
            if delete_total and delete_stop < delete_total:
                self._pending_update = (exact, delete_stop, None)
            else:
                self._pending_update = None
                self._unit_replies = {}
            if sliced or not can_continue:
                return candidate
        return admitted or self._update_response(cursor, messages, events, native)

    def _yield_update(
        self,
        cursor: str | None,
        messages: list[dict[str, object]],
        events: list[dict[str, object]],
        native: list[TelegramTDLibNativeResponseV1],
        reason: str,
    ) -> bytes:
        pending = self._pending_update
        assert pending is not None
        digest = hashlib.sha256(pending[0].raw).hexdigest()
        self._issued_update_cursor = update_cursor_v1(digest, pending[1])
        return self._update_response(
            cursor,
            messages,
            events,
            native,
            sequence=update_yield_sequence_v1(digest, pending[1], reason),
            next_cursor=update_cursor_v1(digest, pending[1]),
        )

    def _update_unit(self, exact: TDLibExactResponseV1, *, offset: int) -> _UpdateUnitV1:
        update = exact.value
        kind = _text(update.get("@type"), label="update type")
        messages: list[dict[str, object]] = []
        events: list[dict[str, object]] = []
        native: list[TelegramTDLibNativeResponseV1] = []
        stop = total = 0
        if kind in {"updateSupergroup", "updateBasicGroup"}:
            try:
                group = telegram_own_access_group_v1(update)
            except ValueError as error:
                self._pending_update = None
                raise TelegramTDLibAdapterError(str(error)) from error
            if group is not None:
                metadata = {
                    chat: self._ensure_chat(chat) for chat in sorted(self._selected_chat_ids)
                }
                events = list(
                    telegram_selected_access_events_v1(
                        group, {chat: self._chats[chat] for chat in self._selected_chat_ids}
                    )
                )
                if events:
                    native.append(_native_response(kind, exact.raw))
                    for event in events:
                        chat = event["chat_id"]
                        assert isinstance(chat, int)
                        native.extend(metadata[chat])
        elif kind in {"updateNewMessage", "updateMessageContent", "updateMessageEdited"}:
            value = (
                _object(update.get("message"), label="new message")
                if kind == "updateNewMessage"
                else update
            )
            chat = _integer(value.get("chat_id"), label="message chat", allow_negative=True)
            if chat in self._selected_chat_ids:
                native.append(_native_response(kind, exact.raw))
                native.extend(self._ensure_chat(chat))
                if kind != "updateNewMessage":
                    identity = _integer(update.get("message_id"), label="edited message")
                    value, original = self._request(
                        "getMessage",
                        {"@type": "getMessage", "chat_id": chat, "message_id": identity},
                    )
                    native.append(original)
                message, enrichment = self._message(value, expected_chat_id=chat)
                messages.append(message)
                native.extend(enrichment)
        elif kind == "updateDeleteMessages":
            chat = _integer(
                update.get("chat_id"), label="deletion chat identity", allow_negative=True
            )
            if chat in self._selected_chat_ids and update.get("is_permanent") is True:
                ids = _integer_array(update.get("message_ids"), label="deleted message identities")
                total = len(ids)
                stop = min(total, offset + self._configuration.limits.max_updates_per_batch)
                events = [deletion_event_v1(chat, n) for n in dict.fromkeys(ids[offset:stop])]
                if events:
                    native.append(_native_response(kind, exact.raw))
        return messages, events, native, stop, total

    def _update_response(
        self,
        cursor: str | None,
        messages: list[dict[str, object]],
        events: list[dict[str, object]],
        native: list[TelegramTDLibNativeResponseV1],
        *,
        sequence: str | None = None,
        next_cursor: str | None = None,
    ) -> bytes:
        provider = {
            "events": events,
            "messages": messages,
            "native_responses": [item.model_dump(mode="json") for item in native],
            "schema_version": "telegram-selected-native-page-v2",
            "transport_sequence": sequence or cursor or "updates:initial",
        }
        provider_raw = _canonical_bytes(provider)
        chats = {
            _integer(item.get("chat_id"), label="update chat", allow_negative=True)
            for item in messages + events
        }
        response = TelegramRawPageResponseV1(
            protocol_version=1,
            method=TelegramProcessMethodV1.UPDATE_BATCH,
            account_user_id=self._account_user_id(),
            chat_id=None,
            chat_ids=tuple(sorted(chats)),
            request_cursor=cursor,
            next_cursor=next_cursor,
            complete=next_cursor is None,
            item_count=len(messages) + len(events),
            provider_payload_base64=base64.b64encode(provider_raw).decode(),
            provider_payload_sha256=hashlib.sha256(provider_raw).hexdigest(),
        )
        wire = _canonical_bytes(response.model_dump(mode="json"))
        if (
            self._update_total_deadline is not None
            and time.monotonic() >= self._update_total_deadline
        ):
            raise _UpdateDeadlineReached()
        return wire

    def _account_user_id(self) -> int:
        account_user_id = self._expected_account_user_id or self._verified_account_user_id
        if account_user_id is None:
            raise TelegramTDLibAdapterError("TDLib account identity is not verified")
        return account_user_id

    def _ensure_chat(self, chat_id: int) -> list[TelegramTDLibNativeResponseV1]:
        if chat_id in self._chats:
            retained = (
                self._unit_replies.get(_canonical_bytes({"@type": "getChat", "chat_id": chat_id}))
                if self._update_deadline is not None
                else None
            )
            return [] if retained is None else [_native_response("getChat", retained[1].raw)]
        chat, native = self._request("getChat", {"@type": "getChat", "chat_id": chat_id})
        if _integer(chat.get("id"), label="chat identity", allow_negative=True) != chat_id:
            raise TelegramTDLibAdapterError("TDLib chat identity changed")
        self._chats[chat_id] = chat
        return [native]

    def _dialog(self, chat_id: int) -> tuple[TelegramDialogV1, list[TelegramTDLibNativeResponseV1]]:
        chat, native_chat = self._request("getChat", {"@type": "getChat", "chat_id": chat_id})
        if _integer(chat.get("id"), label="chat identity", allow_negative=True) != chat_id:
            raise TelegramTDLibAdapterError("TDLib chat identity changed")
        self._chats[chat_id] = chat
        chat_type = _object(chat.get("type"), label="chat type")
        kind_type = _text(chat_type.get("@type"), label="chat type")
        username: str | None = None
        is_forum = False
        native = [native_chat]
        if kind_type == "chatTypePrivate":
            kind = TelegramChatKindV1.PRIVATE
            user_id = _integer(chat_type.get("user_id"), label="private user identity")
            user, exact_user = self._user(user_id)
            username = _first_username(user)
            native.extend(exact_user)
        elif kind_type == "chatTypeBasicGroup":
            kind = TelegramChatKindV1.BASIC_GROUP
        elif kind_type == "chatTypeSupergroup":
            kind = (
                TelegramChatKindV1.CHANNEL
                if chat_type.get("is_channel") is True
                else TelegramChatKindV1.SUPERGROUP
            )
            supergroup_id = _integer(chat_type.get("supergroup_id"), label="supergroup identity")
            supergroup, native_supergroup = self._request(
                "getSupergroup",
                {"@type": "getSupergroup", "supergroup_id": supergroup_id},
            )
            native.append(native_supergroup)
            username = _first_username(supergroup)
            is_forum = supergroup.get("is_forum") is True
        elif kind_type == "chatTypeSecret":
            kind = TelegramChatKindV1.SECRET
        else:
            raise TelegramTDLibAdapterError("TDLib chat type is unsupported")
        archived = any(
            _object(item, label="chat list").get("@type") == "chatListArchive"
            for item in _object_array(chat.get("chat_lists", []), label="chat lists")
        )
        return (
            TelegramDialogV1(
                chat_id=chat_id,
                kind=kind,
                title=_text(chat.get("title"), label="chat title"),
                username=username,
                archived=archived,
                is_forum=is_forum,
                has_protected_content=chat.get("has_protected_content") is True,
            ),
            native,
        )

    def _message(
        self, value: dict[str, object], *, expected_chat_id: int
    ) -> tuple[dict[str, object], list[TelegramTDLibNativeResponseV1]]:
        if value.get("@type") != "message":
            raise TelegramTDLibAdapterError("TDLib history item is not a message")
        chat_id = _integer(value.get("chat_id"), label="message chat identity", allow_negative=True)
        if chat_id != expected_chat_id:
            raise TelegramTDLibAdapterError("TDLib history message changed dialog")
        sender_value = _object(value.get("sender_id"), label="message sender")
        sender_type = sender_value.get("@type")
        native: list[TelegramTDLibNativeResponseV1] = []
        if sender_type == "messageSenderUser":
            sender_id = _integer(sender_value.get("user_id"), label="sender user identity")
            user, exact_user = self._user(sender_id)
            native.extend(exact_user)
            sender = {
                "display_name": _display_name(user),
                "id": sender_id,
                "is_bot": _object(user.get("type"), label="user type").get("@type")
                == "userTypeBot",
                "kind": "user",
                "username": _first_username(user),
            }
        elif sender_type == "messageSenderChat":
            sender_id = _integer(
                sender_value.get("chat_id"), label="sender chat identity", allow_negative=True
            )
            chat = self._chats.get(sender_id)
            if chat is None:
                chat, native_chat = self._request(
                    "getChat", {"@type": "getChat", "chat_id": sender_id}
                )
                native.append(native_chat)
                self._chats[sender_id] = chat
            sender = {
                "display_name": _text(chat.get("title"), label="sender chat title"),
                "id": sender_id,
                "is_bot": False,
                "kind": "chat",
                "username": None,
            }
        else:
            raise TelegramTDLibAdapterError("TDLib message sender is unsupported")
        content = _message_content(_object(value.get("content"), label="message content"))
        date = _nonnegative_integer(value.get("date"), label="message date")
        edit_date = _nonnegative_integer(value.get("edit_date", 0), label="message edit date")
        auto_delete = value.get("auto_delete_in", 0)
        if type(auto_delete) not in {int, float}:
            raise TelegramTDLibAdapterError("TDLib message auto-delete value is invalid")
        assert isinstance(auto_delete, (int, float))
        if auto_delete < 0:
            raise TelegramTDLibAdapterError("TDLib message auto-delete value is invalid")
        chat = self._chats.get(chat_id)
        raw_album_id = value.get("media_album_id")
        return (
            {
                "album_id": None
                if raw_album_id in (None, 0, "0")
                else _positive_decimal_identifier(
                    raw_album_id,
                    label="media album identity",
                ),
                "chat_id": chat_id,
                "edited_at": None if edit_date == 0 else _instant(edit_date),
                "entities": content["entities"],
                "forward": _forward(value.get("forward_info")),
                "has_protected_content": bool(
                    chat is not None and chat.get("has_protected_content") is True
                ),
                "id": _integer(value.get("id"), label="message identity"),
                "media": content["media"],
                "poll": content["poll"],
                "reactions": _reactions(value.get("interaction_info")),
                "reply": _reply(value.get("reply_to")),
                "reply_markup_present": value.get("reply_markup") is not None,
                "sender": sender,
                "sent_at": _instant(date),
                "service": content["service"],
                "text": content["text"],
                "topic_root_message_id": _topic_id(value.get("topic_id")),
                "ttl_seconds": None if auto_delete == 0 else math.ceil(auto_delete),
            },
            native,
        )

    def _user(self, user_id: int) -> tuple[dict[str, object], list[TelegramTDLibNativeResponseV1]]:
        cached = self._users.get(user_id)
        if cached is not None:
            retained = (
                self._unit_replies.get(_canonical_bytes({"@type": "getUser", "user_id": user_id}))
                if self._update_deadline is not None
                else None
            )
            return cached, [] if retained is None else [
                _native_response("getUser", retained[1].raw)
            ]
        user, exact = self._request("getUser", {"@type": "getUser", "user_id": user_id})
        if _integer(user.get("id"), label="user identity") != user_id:
            raise TelegramTDLibAdapterError("TDLib user identity changed")
        self._users[user_id] = user
        return user, [exact]

    def _request(
        self, operation: str, payload: Mapping[str, object]
    ) -> tuple[dict[str, object], TelegramTDLibNativeResponseV1]:
        key = _canonical_bytes(dict(payload))
        retained = self._unit_replies.get(key) if self._update_deadline is not None else None
        if retained is not None:
            return retained[1].value, _native_response(operation, retained[1].raw)
        remaining = (
            10.0
            if self._update_deadline is None
            else min(10.0, self._update_deadline - time.monotonic())
        )
        if remaining <= 0:
            raise _UpdateDeadlineReached()
        try:
            exact = self._client.request_exact(payload, timeout_seconds=remaining)
        except TelegramProcessRuntimeError as error:
            if (
                self._update_deadline is not None
                and error.failure_code != TelegramOwnerFailureCodeV1.TIMEOUT
            ):
                self._update_terminal_error = error
            raise
        except Exception as error:
            failure = TelegramTDLibAdapterError("TDLib request failed")
            if self._update_deadline is not None:
                self._update_terminal_error = failure
            raise failure from error
        code = exact.value.get("code")
        # Pinned TDLib loadChats returns 404 when its list is already fully loaded.
        # Keep that exact native response and read the cached list via getChats.
        exhausted_chats = (
            operation == "loadChats"
            and payload.get("@type") == "loadChats"
            and type(code) is int
            and code == 404
        )
        if exact.value.get("@type") == "error" and not exhausted_chats:
            failure = TelegramTDLibAdapterError(
                "TDLib rejected a request",
                failure_code=TelegramOwnerFailureCodeV1.NATIVE_REJECTED,
                native_error_code=code if type(code) is int else None,
            )
            if self._update_deadline is not None:
                self._update_terminal_error = failure
            raise failure
        if self._update_deadline is not None:
            self._unit_replies[key] = (operation, exact)
            if time.monotonic() >= self._update_deadline:
                raise _UpdateDeadlineReached()
        return exact.value, _native_response(operation, exact.raw)


def _native_response(operation: str, raw: bytes) -> TelegramTDLibNativeResponseV1:
    return TelegramTDLibNativeResponseV1(
        operation=operation,
        raw_base64=base64.b64encode(raw).decode(),
        raw_sha256=hashlib.sha256(raw).hexdigest(),
    )


def _process_command(raw: bytes) -> TelegramProcessCommandV1:
    if type(raw) is not bytes or not raw or b"\x00" in raw or b"\n" in raw:
        raise TelegramTDLibAdapterError("Telegram process request framing is invalid")
    try:
        value = json.loads(raw, object_pairs_hook=_reject_duplicate_fields)
        if type(value) is not dict:
            raise ValueError("Telegram process request must be an object")
        return TelegramProcessCommandV1.model_validate_json(raw, strict=True)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError, ValueError) as error:
        raise TelegramTDLibAdapterError("Telegram process request is malformed") from error


def _reject_duplicate_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value: dict[str, object] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate Telegram process request field")
        value[key] = item
    return value


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _object(value: object, *, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise TelegramTDLibAdapterError(f"TDLib {label} is malformed")
    return value


def _object_array(value: object, *, label: str) -> list[dict[str, object]]:
    if type(value) is not list or len(value) > 100_000:
        raise TelegramTDLibAdapterError(f"TDLib {label} exceeded bounds")
    return [_object(item, label=label) for item in value]


def _integer_array(value: object, *, label: str, allow_negative: bool = False) -> list[int]:
    if type(value) is not list or len(value) > 100_000:
        raise TelegramTDLibAdapterError(f"TDLib {label} exceeded bounds")
    return [_integer(item, label=label, allow_negative=allow_negative) for item in value]


def _text(value: object, *, label: str, allow_blank: bool = False) -> str:
    if type(value) is not str or len(value) > 10_000_000 or (not allow_blank and not value.strip()):
        raise TelegramTDLibAdapterError(f"TDLib {label} is malformed")
    return value


def _integer(value: object, *, label: str, allow_negative: bool = False) -> int:
    if type(value) is not int or (not allow_negative and value < 1) or value == 0:
        raise TelegramTDLibAdapterError(f"TDLib {label} is malformed")
    return value


def _positive_decimal_identifier(value: object, *, label: str) -> str:
    if type(value) is int:
        return str(_integer(value, label=label))
    if (
        type(value) is not str
        or not value.isascii()
        or not value.isdigit()
        or value.startswith("0")
        or int(value) > 2**63 - 1
    ):
        raise TelegramTDLibAdapterError(f"TDLib {label} is malformed")
    return value


def _nonnegative_integer(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise TelegramTDLibAdapterError(f"TDLib {label} is malformed")
    return value


def _cursor_offset(cursor: str | None, *, prefix: str) -> int:
    if cursor is None:
        return 0
    marker = f"{prefix}:"
    if not cursor.startswith(marker) or not cursor[len(marker) :].isdigit():
        raise TelegramTDLibAdapterError("TDLib cursor is malformed")
    return int(cursor[len(marker) :])


def _first_username(value: Mapping[str, object]) -> str | None:
    usernames = value.get("usernames")
    if usernames is None:
        return None
    active = _object(usernames, label="usernames").get("active_usernames")
    if type(active) is not list or len(active) > 100:
        raise TelegramTDLibAdapterError("TDLib usernames are malformed")
    return None if not active else _text(active[0], label="username")


def _display_name(user: Mapping[str, object]) -> str:
    first = _text(user.get("first_name", ""), label="first name", allow_blank=True)
    last = _text(user.get("last_name", ""), label="last name", allow_blank=True)
    display = " ".join(item for item in (first, last) if item.strip())
    return _text(display, label="user display name")


def _account(user: dict[str, object]) -> TelegramAccountIdentityV1:
    user_id = _integer(user.get("id"), label="account identity")
    user_type = _object(user.get("type"), label="account type").get("@type")
    usernames_value = user.get("usernames")
    usernames: tuple[str, ...] = ()
    if usernames_value is not None:
        active = _object(usernames_value, label="account usernames").get("active_usernames")
        if type(active) is not list or len(active) > 100:
            raise TelegramTDLibAdapterError("TDLib account usernames are malformed")
        usernames = tuple(_text(item, label="account username") for item in active)
    return TelegramAccountIdentityV1(
        user_id=user_id,
        is_bot=user_type == "userTypeBot",
        display_name=_display_name(user),
        usernames=usernames,
    )


def _code_delivery_kind(value: object) -> TelegramCodeDeliveryKindV1:
    mapping = {
        "authenticationCodeTypeTelegramMessage": TelegramCodeDeliveryKindV1.TELEGRAM_MESSAGE,
        "authenticationCodeTypeEmailAddress": TelegramCodeDeliveryKindV1.EMAIL,
        "authenticationCodeTypeSms": TelegramCodeDeliveryKindV1.SMS,
        "authenticationCodeTypeCall": TelegramCodeDeliveryKindV1.CALL,
        "authenticationCodeTypeFragment": TelegramCodeDeliveryKindV1.FRAGMENT,
    }
    if type(value) is not str:
        return TelegramCodeDeliveryKindV1.OTHER
    return mapping.get(value, TelegramCodeDeliveryKindV1.OTHER)


def _instant(epoch_seconds: int) -> str:
    try:
        return datetime.fromtimestamp(epoch_seconds, tz=UTC).isoformat().replace("+00:00", "Z")
    except (OSError, OverflowError, ValueError) as error:
        raise TelegramTDLibAdapterError("TDLib timestamp is malformed") from error


def _formatted_text(value: object) -> tuple[str, list[dict[str, object]]]:
    formatted = _object(value, label="formatted text")
    text = _text(formatted.get("text"), label="message text", allow_blank=True)
    result: list[dict[str, object]] = []
    kind_mapping = {
        "textEntityTypeMention": "mention",
        "textEntityTypeHashtag": "hashtag",
        "textEntityTypeCashtag": "hashtag",
        "textEntityTypeBotCommand": "bot_command",
        "textEntityTypeUrl": "url",
        "textEntityTypeEmailAddress": "email",
        "textEntityTypeBold": "bold",
        "textEntityTypeItalic": "italic",
        "textEntityTypeUnderline": "underline",
        "textEntityTypeStrikethrough": "strikethrough",
        "textEntityTypeSpoiler": "spoiler",
        "textEntityTypeCode": "code",
        "textEntityTypePre": "pre",
        "textEntityTypePreCode": "pre",
        "textEntityTypeTextUrl": "text_link",
        "textEntityTypeMentionName": "text_mention",
        "textEntityTypeCustomEmoji": "custom_emoji",
    }
    for entity in _object_array(formatted.get("entities", []), label="text entities"):
        entity_type = _object(entity.get("type"), label="text entity type")
        native_kind = _text(entity_type.get("@type"), label="text entity type")
        kind = kind_mapping.get(native_kind)
        if kind is None:
            continue
        result.append(
            {
                "kind": kind,
                "length_utf16": _integer(entity.get("length"), label="entity length"),
                "offset_utf16": _nonnegative_integer(entity.get("offset"), label="entity offset"),
                "url": (
                    _text(entity_type.get("url"), label="entity URL")
                    if kind == "text_link"
                    else None
                ),
                "user_id": (
                    _integer(entity_type.get("user_id"), label="entity user identity")
                    if kind == "text_mention"
                    else None
                ),
            }
        )
    return text, result


def _message_content(content: dict[str, object]) -> dict[str, object]:
    kind = _text(content.get("@type"), label="message content type")
    if kind == "messageText":
        text, entities = _formatted_text(content.get("text"))
        return _content_result(text=text, entities=entities)
    media_fields = {
        "messageAnimation": ("animation", "animation"),
        "messageAudio": ("audio", "audio"),
        "messageDocument": ("document", "document"),
        "messagePhoto": ("photo", "photo"),
        "messageSticker": ("sticker", "sticker"),
        "messageVideo": ("video", "video"),
        "messageVoiceNote": ("voice", "voice_note"),
    }
    if kind in media_fields:
        media_kind, field = media_fields[kind]
        text, entities = (
            _formatted_text(content.get("caption"))
            if content.get("caption") is not None
            else ("", [])
        )
        descriptor = _media_descriptor(
            _object(content.get(field), label="message media"), kind=media_kind
        )
        return _content_result(text=text, entities=entities, media=[descriptor])
    if kind == "messagePoll":
        poll = _object(content.get("poll"), label="message poll")
        question, _ = _formatted_text(poll.get("question"))
        options = []
        for option in _object_array(poll.get("options"), label="poll options"):
            option_text, _ = _formatted_text(option.get("text"))
            options.append(
                {
                    "is_chosen": option.get("is_chosen") is True,
                    "option_id": _text(option.get("id"), label="poll option identity"),
                    "text": option_text,
                    "voter_count": _nonnegative_integer(
                        option.get("voter_count"), label="poll option votes"
                    ),
                }
            )
        return _content_result(
            text=question,
            poll={
                "is_anonymous": poll.get("is_anonymous") is True,
                "is_closed": poll.get("is_closed") is True,
                "options": options,
                "poll_id": _positive_decimal_identifier(
                    poll.get("id"),
                    label="poll identity",
                ),
                "question": question,
                "total_voter_count": _nonnegative_integer(
                    poll.get("total_voter_count"), label="poll votes"
                ),
            },
        )
    service_mapping: dict[str, tuple[str, str | None]] = {
        "messageChatAddMembers": ("member_added", "member_user_ids"),
        "messageChatDeleteMember": ("member_removed", "user_id"),
        "messageChatChangeTitle": ("title_changed", None),
        "messageChatChangePhoto": ("photo_changed", None),
        "messagePinMessage": ("message_pinned", None),
        "messageForumTopicCreated": ("topic_created", None),
        "messageForumTopicEdited": ("topic_edited", None),
        "messageForumTopicIsClosedToggled": (
            "topic_closed" if content.get("is_closed") is True else "topic_reopened",
            None,
        ),
    }
    if kind in service_mapping:
        service_kind, subject_field = service_mapping[kind]
        subjects: list[int] = []
        if subject_field == "member_user_ids":
            subjects = _integer_array(content.get(subject_field), label="member identities")
        elif subject_field == "user_id":
            subjects = [_integer(content.get(subject_field), label="member identity")]
        title = content.get("title") or content.get("name")
        target = content.get("message_id") if kind == "messagePinMessage" else None
        return _content_result(
            text="",
            service={
                "kind": service_kind,
                "subject_user_ids": sorted(subjects),
                "target_message_id": (
                    None
                    if target is None or target == 0
                    else _integer(target, label="pinned message")
                ),
                "title": None
                if title is None or title == ""
                else _text(title, label="service title"),
            },
        )
    return _content_result(
        text="",
        service={
            "kind": "other",
            "subject_user_ids": [],
            "target_message_id": None,
            "title": kind,
        },
    )


def _content_result(
    *,
    text: str,
    entities: list[dict[str, object]] | None = None,
    media: list[dict[str, object]] | None = None,
    poll: dict[str, object] | None = None,
    service: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "entities": entities or [],
        "media": media or [],
        "poll": poll,
        "service": service,
        "text": text,
    }


def _media_descriptor(media: dict[str, object], *, kind: str) -> dict[str, object]:
    if kind == "photo":
        sizes = _object_array(media.get("sizes"), label="photo sizes")
        if not sizes:
            raise TelegramTDLibAdapterError("TDLib photo has no sizes")
        selected = max(
            sizes,
            key=lambda item: (
                _nonnegative_integer(item.get("width"), label="photo width")
                * _nonnegative_integer(item.get("height"), label="photo height")
            ),
        )
        file_value = _object(selected.get("photo"), label="photo file")
        file_name = None
        mime_type = None
    else:
        field = {
            "animation": "animation",
            "audio": "audio",
            "document": "document",
            "sticker": "sticker",
            "video": "video",
            "voice": "voice",
        }[kind]
        file_value = _object(media.get(field), label="media file")
        file_name = media.get("file_name")
        mime_type = media.get("mime_type")
    remote = _object(file_value.get("remote"), label="remote file")
    remote_id = remote.get("id")
    provider_file_id = (
        _text(remote_id, label="remote file identity")
        if type(remote_id) is str and remote_id
        else f"tdlib-file:{_integer(file_value.get('id'), label='file identity')}"
    )
    size = _nonnegative_integer(file_value.get("size", 0), label="media size")
    return {
        "file_name": None
        if file_name is None or file_name == ""
        else _text(file_name, label="media file name"),
        "kind": kind,
        "mime_type": None
        if mime_type is None or mime_type == ""
        else _text(mime_type, label="media MIME type"),
        "ordinal": 0,
        "provider_file_id": provider_file_id,
        "size_bytes": size,
    }


def _reply(value: object) -> dict[str, object] | None:
    if value is None:
        return None
    reply = _object(value, label="message reply")
    if reply.get("@type") != "messageReplyToMessage":
        return None
    message_id = reply.get("message_id")
    if message_id is None or message_id == 0:
        return None
    quote = reply.get("quote")
    quoted_text = None
    if quote is not None:
        quoted_text, _ = _formatted_text(_object(quote, label="reply quote").get("text"))
    return {
        "quoted_text": quoted_text,
        "target_message_id": _integer(message_id, label="reply message identity"),
    }


def _forward(value: object) -> dict[str, object] | None:
    if value is None:
        return None
    forward = _object(value, label="message forward")
    origin = _object(forward.get("origin"), label="forward origin")
    kind = origin.get("@type")
    if kind == "messageOriginUser":
        source_kind = "user"
        source_id = _integer(origin.get("sender_user_id"), label="forward user identity")
        source_name = None
        source_message_id = None
    elif kind == "messageOriginHiddenUser":
        source_kind = "hidden"
        source_id = None
        source_name = _text(origin.get("sender_name"), label="forward source name")
        source_message_id = None
    elif kind == "messageOriginChat":
        source_kind = "chat"
        source_id = _integer(
            origin.get("sender_chat_id"), label="forward chat identity", allow_negative=True
        )
        source_name = None
        source_message_id = None
    elif kind == "messageOriginChannel":
        source_kind = "chat"
        source_id = _integer(
            origin.get("chat_id"), label="forward channel identity", allow_negative=True
        )
        source_name = None
        source_message_id = _integer(origin.get("message_id"), label="forward message identity")
    else:
        source_kind = "imported"
        source_id = None
        source_name = None
        source_message_id = None
    sent_at = _nonnegative_integer(forward.get("date"), label="forward date")
    signature = origin.get("author_signature")
    return {
        "author_signature": None
        if signature is None or signature == ""
        else _text(signature, label="forward signature"),
        "kind": source_kind,
        "sent_at": _instant(sent_at),
        "source_id": source_id,
        "source_message_id": source_message_id,
        "source_name": source_name,
    }


def _reactions(value: object) -> list[dict[str, object]]:
    if value is None:
        return []
    interaction = _object(value, label="message interactions")
    reactions_value = interaction.get("reactions")
    if reactions_value is None:
        return []
    reactions = _object(reactions_value, label="message reactions")
    result: list[dict[str, object]] = []
    for reaction in _object_array(reactions.get("reactions"), label="message reactions"):
        reaction_type = _object(reaction.get("type"), label="reaction type")
        kind = reaction_type.get("@type")
        if kind == "reactionTypeEmoji":
            key = f"emoji:{_text(reaction_type.get('emoji'), label='reaction emoji')}"
        elif kind == "reactionTypeCustomEmoji":
            identity = _integer(reaction_type.get("custom_emoji_id"), label="reaction identity")
            key = f"custom:{identity}"
        elif kind == "reactionTypePaid":
            key = "paid"
        else:
            continue
        actors = []
        for sender in _object_array(
            reaction.get("recent_sender_ids", []), label="reaction senders"
        ):
            sender_kind = sender.get("@type")
            if sender_kind == "messageSenderUser":
                actors.append(
                    {
                        "id": _integer(sender.get("user_id"), label="reaction user identity"),
                        "kind": "user",
                    }
                )
            elif sender_kind == "messageSenderChat":
                actors.append(
                    {
                        "id": _integer(
                            sender.get("chat_id"),
                            label="reaction chat identity",
                            allow_negative=True,
                        ),
                        "kind": "chat",
                    }
                )
        total = _nonnegative_integer(reaction.get("total_count"), label="reaction total")
        actors = sorted(actors, key=_actor_sort_key)
        result.append(
            {
                "actor_senders": actors,
                "actors_complete": len(actors) == total,
                "key": key,
                "total_count": total,
            }
        )
    return result


def _actor_sort_key(item: dict[str, object]) -> tuple[str, int]:
    return (
        _text(item.get("kind"), label="reaction actor kind"),
        _integer(item.get("id"), label="reaction actor identity", allow_negative=True),
    )


def _topic_id(value: object) -> int | None:
    if value is None:
        return None
    topic = _object(value, label="message topic")
    if topic.get("@type") != "messageTopicForum":
        return None
    return _integer(topic.get("forum_topic_id"), label="forum topic identity")
