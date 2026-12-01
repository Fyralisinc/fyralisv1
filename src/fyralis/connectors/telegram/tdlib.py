from __future__ import annotations

import ctypes
import hashlib
import json
import platform
import threading
import time
from collections import Counter, deque
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from fyralis.foundation import Contract

from .errors import (
    TelegramOwnerFailureCodeV1,
    TelegramProcessRuntimeError,
    TelegramUpdateCategoryV1,
)

# Pinned td_api.tl: connection-display, notification preferences and client UI
# presentation/catalog settings only, including the pinned authenticated-startup
# catalogs: folder ordering, aggregate download/unread badges, story stealth
# settings and paid-story message level tiers (not actual messages). No consumer
# uses these as chat scope, credentials, source authority or captured work.
# Entity, membership, read, permission, message, authorization
# and all unknown updates deliberately remain bounded work.
TDLIB_NON_WORK_UPDATE_TYPES_V1 = frozenset(
    {
        "updateOption",
        "updateConnectionState",
        "updateChatNotificationSettings",
        "updateScopeNotificationSettings",
        "updateReactionNotificationSettings",
        "updateDefaultBackground",
        "updateLanguagePackStrings",
        "updateDefaultReactionType",
        "updateAccentColors",
        "updateActiveEmojiReactions",
        "updateAllowedBotUsernamePremiumSuffixes",
        "updateAnimationSearchParameters",
        "updateAttachmentMenuBots",
        "updateAvailableMessageEffects",
        "updateChatFolders",
        "updateDefaultPaidReactionType",
        "updateDiceEmojis",
        "updateEmojiChatThemes",
        "updateFileDownloads",
        "updateGroupCallMessageLevels",
        "updateProfileAccentColors",
        "updateSpeechRecognitionTrial",
        "updateTextCompositionStyles",
        "updateTrustedMiniAppBots",
        "updateUnreadChatCount",
        "updateWebBrowserSettings",
        "updateStoryStealthMode",
    }
)

_UPDATE_CATEGORIES = {
    "updateOption": TelegramUpdateCategoryV1.OPTION,
    "updateConnectionState": TelegramUpdateCategoryV1.CONNECTION,
    **dict.fromkeys(
        (
            "updateChatNotificationSettings",
            "updateScopeNotificationSettings",
            "updateReactionNotificationSettings",
        ),
        TelegramUpdateCategoryV1.NOTIFICATION,
    ),
    **dict.fromkeys(
        ("updateDefaultBackground", "updateLanguagePackStrings", "updateDefaultReactionType"),
        TelegramUpdateCategoryV1.PRESENTATION,
    ),
    "updateAuthorizationState": TelegramUpdateCategoryV1.AUTH,
    **dict.fromkeys(
        ("updateUser", "updateUserFullInfo", "updateUserStatus"), TelegramUpdateCategoryV1.USER
    ),
    "updateNewChat": TelegramUpdateCategoryV1.CHAT,
    **dict.fromkeys(
        (
            "updateBasicGroup",
            "updateBasicGroupFullInfo",
            "updateSupergroup",
            "updateSupergroupFullInfo",
        ),
        TelegramUpdateCategoryV1.GROUP,
    ),
    **dict.fromkeys(("updateChatReadInbox", "updateChatReadOutbox"), TelegramUpdateCategoryV1.READ),
    **dict.fromkeys(
        ("updateChatPermissions", "updateChatHasProtectedContent", "updateUserPrivacySettingRules"),
        TelegramUpdateCategoryV1.ACCESS,
    ),
    **dict.fromkeys(
        ("updateNewMessage", "updateMessageContent", "updateMessageEdited"),
        TelegramUpdateCategoryV1.MESSAGE,
    ),
    "updateDeleteMessages": TelegramUpdateCategoryV1.DELETE,
}


def _update_category(value: dict[str, object]) -> TelegramUpdateCategoryV1:
    kind = value.get("@type")
    return (
        _UPDATE_CATEGORIES.get(kind, TelegramUpdateCategoryV1.OTHER)
        if type(kind) is str
        else TelegramUpdateCategoryV1.OTHER
    )


class TelegramTDLibRuntimeError(TelegramProcessRuntimeError):
    """A pinned native TDLib artifact failed before provider access."""


class TDLibSourceLockV1(Contract):
    schema_version: Literal["fyralis-tdlib-source-lock-v1"]
    source_repository: Literal["https://github.com/tdlib/td"]
    source_commit: Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
    source_archive_url: Annotated[str, Field(min_length=1)]
    source_archive_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    source_archive_size_bytes: Annotated[int, Field(ge=1)]
    license_spdx: Literal["BSL-1.0"]
    build_image: Annotated[str, Field(pattern=r"^debian@sha256:[a-f0-9]{64}$")]
    target_platform: Literal["linux/amd64"]
    cmake_target: Literal["tdjson"]


class TDLibNativePinV1(Contract):
    library_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    source_commit: Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
    expected_version: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
    target_platform: Literal["linux/amd64"]


@dataclass(frozen=True, slots=True)
class TDLibExactResponseV1:
    value: dict[str, object]
    raw: bytes


def load_tdlib_source_lock_v1(path: Path) -> TDLibSourceLockV1:
    raw_path = Path(path)
    if raw_path.is_symlink() or not raw_path.is_file():
        raise TelegramTDLibRuntimeError("TDLib source lock path is invalid")
    try:
        return TDLibSourceLockV1.model_validate_json(raw_path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise TelegramTDLibRuntimeError("TDLib source lock is invalid") from error


def load_tdlib_native_pin_v1(path: Path) -> TDLibNativePinV1:
    raw_path = Path(path)
    if raw_path.is_symlink() or not raw_path.is_file():
        raise TelegramTDLibRuntimeError("TDLib native pin path is invalid")
    try:
        return TDLibNativePinV1.model_validate_json(raw_path.read_bytes(), strict=True)
    except (OSError, ValidationError) as error:
        raise TelegramTDLibRuntimeError("TDLib native pin is invalid") from error


class TDLibJsonBindingV1:
    """Digest- and platform-pinned access to TDLib's official JSON C ABI."""

    def __init__(self, library_path: Path, pin: TDLibNativePinV1) -> None:
        current = TDLibNativePinV1.model_validate(pin.model_dump(mode="python"), strict=True)
        raw_path = Path(library_path)
        if raw_path.is_symlink() or not raw_path.is_file():
            raise TelegramTDLibRuntimeError("TDLib native library path is invalid")
        path = raw_path.resolve()
        try:
            library_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            raise TelegramTDLibRuntimeError("TDLib native library could not be read") from error
        if library_digest != current.library_sha256:
            raise TelegramTDLibRuntimeError("TDLib native library digest does not match")
        if platform.system() != "Linux" or platform.machine() not in {"x86_64", "amd64"}:
            raise TelegramTDLibRuntimeError("TDLib native target platform does not match")
        try:
            library = ctypes.CDLL(str(path))
            create_client_id = library.td_create_client_id
            create_client_id.argtypes = []
            create_client_id.restype = ctypes.c_int
            send = library.td_send
            send.argtypes = [ctypes.c_int, ctypes.c_char_p]
            send.restype = None
            receive = library.td_receive
            receive.argtypes = [ctypes.c_double]
            receive.restype = ctypes.c_char_p
            execute = library.td_execute
            execute.argtypes = [ctypes.c_char_p]
            execute.restype = ctypes.c_char_p
            raw_version = execute(b'{"@type":"getOption","name":"version"}')
            version = _tdlib_version(raw_version)
        except (AttributeError, OSError, TypeError, ValueError) as error:
            raise TelegramTDLibRuntimeError("TDLib JSON ABI probe failed") from error
        if version != current.expected_version:
            raise TelegramTDLibRuntimeError("TDLib native version does not match")
        self._library = library
        self._pin = current
        self._version = version
        self._create_client_id = create_client_id
        self._send = send
        self._receive = receive
        self._client_lock = threading.Lock()
        self._client_created = False

    def __repr__(self) -> str:
        return f"TDLibJsonBindingV1(version={self._version!r}, platform='linux/amd64')"

    @property
    def version(self) -> str:
        return self._version

    def create_client_id(self) -> int:
        with self._client_lock:
            if self._client_created:
                raise TelegramTDLibRuntimeError("TDLib binding already has an owner")
            client_id = self._create_client_id()
            self._client_created = True
        if type(client_id) is not int or client_id <= 0:
            raise TelegramTDLibRuntimeError("TDLib returned an invalid client identity")
        return client_id

    def send(self, client_id: int, request: bytes) -> None:
        try:
            self._send(client_id, request)
        except (OSError, TypeError, ValueError) as error:
            raise TelegramTDLibRuntimeError("TDLib send failed") from error

    def receive(self, timeout_seconds: float) -> bytes | None:
        try:
            raw: object = self._receive(timeout_seconds)
        except (OSError, TypeError, ValueError) as error:
            raise TelegramTDLibRuntimeError("TDLib receive failed") from error
        if raw is not None and type(raw) is not bytes:
            raise TelegramTDLibRuntimeError("TDLib receive returned invalid bytes")
        return raw


class TDLibJsonClientV1:
    """Single-owner correlated access to one official TDLib JSON client."""

    def __init__(
        self,
        binding: TDLibJsonBindingV1,
        *,
        max_response_bytes: int,
        max_buffered_updates: int,
        discard_non_work_updates: bool = False,
        inventory_only: bool = False,
    ) -> None:
        if not 1_024 <= max_response_bytes <= 67_108_864:
            raise ValueError("TDLib response-size limit is invalid")
        if not 1 <= max_buffered_updates <= 100_000:
            raise ValueError("TDLib update-buffer limit is invalid")
        self._binding = binding
        self._client_id = binding.create_client_id()
        self._max_response_bytes = max_response_bytes
        self._max_buffered_updates = max_buffered_updates
        self._discard_non_work_updates = discard_non_work_updates
        self._inventory_only = inventory_only
        self._updates: deque[TDLibExactResponseV1] = deque()
        self._request_sequence = 0
        self._pending_request: tuple[bytes, str] | None = None
        self._pending_response: TDLibExactResponseV1 | None = None
        self._lock = threading.Lock()

    @property
    def client_id(self) -> int:
        return self._client_id

    def request(
        self,
        payload: Mapping[str, object],
        *,
        timeout_seconds: float,
    ) -> dict[str, object]:
        return self.request_exact(payload, timeout_seconds=timeout_seconds).value

    def request_exact(
        self,
        payload: Mapping[str, object],
        *,
        timeout_seconds: float,
    ) -> TDLibExactResponseV1:
        if not 0 < timeout_seconds <= 60:
            raise ValueError("TDLib request timeout is invalid")
        value = dict(payload)
        if not value or "@type" not in value or "@extra" in value or "@client_id" in value:
            raise ValueError("TDLib request payload is invalid")
        identity = _tdlib_request_bytes(value)
        with self._lock:
            if self._pending_request is None:
                self._request_sequence += 1
                token = f"fyralis:{self._client_id}:{self._request_sequence}"
                value["@extra"] = token
                self._pending_request = (identity, token)
                self._binding.send(self._client_id, _tdlib_request_bytes(value))
            else:
                pending_identity, token = self._pending_request
                if identity != pending_identity:
                    raise TelegramTDLibRuntimeError(
                        "TDLib must complete the outstanding request before another command"
                    )
            if self._pending_response is not None:
                retained_response = self._pending_response
                self._pending_request = self._pending_response = None
                return retained_response
            deadline = time.monotonic() + timeout_seconds
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TelegramTDLibRuntimeError(
                        "TDLib request timed out", failure_code=TelegramOwnerFailureCodeV1.TIMEOUT
                    )
                response = self._receive_object(remaining)
                if response is None:
                    raise TelegramTDLibRuntimeError(
                        "TDLib request timed out", failure_code=TelegramOwnerFailureCodeV1.TIMEOUT
                    )
                extra = response.value.get("@extra")
                if extra == token:
                    self._pending_request = None
                    return response
                if "@extra" in response.value:
                    raise TelegramTDLibRuntimeError("TDLib response correlation changed")
                # TDLib sends option housekeeping bursts during bootstrap. These are
                # not message/lifecycle updates; preserve the content buffer's bound
                # and the existing per-request deadline while awaiting its response.
                kind = response.value.get("@type")
                if self._inventory_only and kind != "updateAuthorizationState":
                    # Authority-only owners never capture history/update work. Their
                    # explicit replies build the current picker; notifications are
                    # not an ingestion queue. Finalized clients never enter this mode.
                    if type(kind) is not str or not kind.startswith("update") or len(kind) <= 6:
                        raise TelegramTDLibRuntimeError(
                            "TDLib inventory received an unexpected uncorrelated response"
                        )
                    continue
                if kind == "updateOption" or (
                    self._discard_non_work_updates
                    and type(kind) is str
                    and kind in TDLIB_NON_WORK_UPDATE_TYPES_V1
                ):
                    continue
                if len(self._updates) >= self._max_buffered_updates:
                    raise TelegramTDLibRuntimeError(
                        "TDLib update buffer exceeded configured limit",
                        failure_code=TelegramOwnerFailureCodeV1.BUFFER_LIMIT,
                        buffer_counts=dict(
                            Counter(
                                [_update_category(item.value) for item in self._updates]
                                + [_update_category(response.value)]
                            )
                        ),
                    )
                self._updates.append(response)

    def poll_update(self, *, timeout_seconds: float) -> dict[str, object] | None:
        response = self.poll_update_exact(timeout_seconds=timeout_seconds)
        return None if response is None else response.value

    def poll_update_exact(self, *, timeout_seconds: float) -> TDLibExactResponseV1 | None:
        if not 0 <= timeout_seconds <= 60:
            raise ValueError("TDLib update timeout is invalid")
        with self._lock:
            if self._updates:
                return self._updates.popleft()
            response = self._receive_object(timeout_seconds)
            if response is not None and "@extra" in response.value:
                if (
                    self._pending_request is not None
                    and self._pending_response is None
                    and response.value["@extra"] == self._pending_request[1]
                ):
                    self._pending_response = response
                    return None
                raise TelegramTDLibRuntimeError("TDLib returned an unclaimed command response")
            return response

    def _receive_object(self, timeout_seconds: float) -> TDLibExactResponseV1 | None:
        raw = self._binding.receive(timeout_seconds)
        if raw is None:
            return None
        if len(raw) > self._max_response_bytes:
            raise TelegramTDLibRuntimeError("TDLib response size exceeded configured limit")
        try:
            response = _closed_tdlib_object(raw)
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as error:
            raise TelegramTDLibRuntimeError("TDLib returned malformed JSON") from error
        if response.get("@client_id") != self._client_id:
            raise TelegramTDLibRuntimeError("TDLib response client identity changed")
        return TDLibExactResponseV1(value=response, raw=raw)


def _tdlib_request_bytes(value: Mapping[str, object]) -> bytes:
    try:
        return json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    except (TypeError, ValueError) as error:
        raise ValueError("TDLib request payload is not JSON serializable") from error


def _closed_tdlib_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate TDLib response field")
            value[key] = item
        return value

    def reject_constant(_: str) -> object:
        raise ValueError("nonstandard JSON constant")

    value = json.loads(
        raw,
        object_pairs_hook=reject_duplicates,
        parse_constant=reject_constant,
    )
    if type(value) is not dict:
        raise ValueError("TDLib response must be an object")
    return value


def _tdlib_version(raw: bytes | None) -> str:
    if raw is None:
        raise ValueError("TDLib version response is empty")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate TDLib version field")
            value[key] = item
        return value

    value = json.loads(raw, object_pairs_hook=reject_duplicates)
    if type(value) is not dict or set(value) != {"@type", "value"}:
        raise ValueError("TDLib version response is not closed")
    if value.get("@type") != "optionValueString" or type(value.get("value")) is not str:
        raise ValueError("TDLib version response is invalid")
    return str(value["value"])
