from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Protocol

from pydantic import Field, SecretStr

from fyralis.foundation import Contract

from .errors import TelegramProcessRuntimeError
from .tdlib import TDLibExactResponseV1


class TelegramTDLibSessionError(TelegramProcessRuntimeError):
    """The local TDLib session boundary failed before provider acquisition."""


class TDLibSessionBootstrapConfigV1(Contract):
    api_id: Annotated[int, Field(ge=1, le=2_147_483_647)]
    api_hash: SecretStr
    database_encryption_key: SecretStr
    application_version: Annotated[str, Field(min_length=1, max_length=128, pattern=r"\S")]
    request_timeout_seconds: Annotated[float, Field(gt=0, le=60)] = 10


@dataclass(frozen=True, slots=True)
class TDLibSessionPathsV1:
    root: Path
    database_directory: Path
    files_directory: Path


class TDLibExactRequestPortV1(Protocol):
    def request_exact(
        self,
        payload: Mapping[str, object],
        *,
        timeout_seconds: float,
    ) -> TDLibExactResponseV1: ...


def prepare_tdlib_session_root_v1(root: Path) -> TDLibSessionPathsV1:
    raw_root = Path(root)
    if raw_root.is_symlink():
        raise TelegramTDLibSessionError("TDLib session root is invalid")
    try:
        if not raw_root.exists():
            parent = raw_root.parent
            if parent.is_symlink() or not parent.is_dir():
                raise TelegramTDLibSessionError("TDLib session root parent is invalid")
            raw_root.mkdir(mode=0o700)
        _assert_private_directory(raw_root)
        database = raw_root / "database"
        files = raw_root / "files"
        for directory in (database, files):
            if directory.is_symlink():
                raise TelegramTDLibSessionError("TDLib session directory is invalid")
            if not directory.exists():
                directory.mkdir(mode=0o700)
            _assert_private_directory(directory)
    except OSError as error:
        raise TelegramTDLibSessionError(
            "TDLib session directories could not be prepared"
        ) from error
    return TDLibSessionPathsV1(
        root=raw_root.resolve(),
        database_directory=database.resolve(),
        files_directory=files.resolve(),
    )


def bootstrap_tdlib_session_v1(
    client: TDLibExactRequestPortV1,
    configuration: TDLibSessionBootstrapConfigV1,
    paths: TDLibSessionPathsV1,
) -> TDLibExactResponseV1:
    current = TDLibSessionBootstrapConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    state = _request(client, {"@type": "getAuthorizationState"}, current)
    if state.value.get("@type") == "authorizationStateWaitTdlibParameters":
        response = _request(
            client,
            {
                "@type": "setTdlibParameters",
                "api_hash": current.api_hash.get_secret_value(),
                "api_id": current.api_id,
                "application_version": current.application_version,
                "database_directory": str(paths.database_directory),
                "database_encryption_key": current.database_encryption_key.get_secret_value(),
                "device_model": "Fyralis BYOC",
                "files_directory": str(paths.files_directory),
                "system_language_code": "en",
                "system_version": "Linux",
                "use_chat_info_database": True,
                "use_file_database": True,
                "use_message_database": True,
                "use_secret_chats": False,
                "use_test_dc": False,
            },
            current,
        )
        if response.value.get("@type") != "ok":
            raise TelegramTDLibSessionError("TDLib rejected session parameters")
        state = _request(client, {"@type": "getAuthorizationState"}, current)
    state_kind = state.value.get("@type")
    if state_kind not in {
        "authorizationStateWaitPhoneNumber",
        "authorizationStateWaitOtherDeviceConfirmation",
        "authorizationStateWaitCode",
        "authorizationStateWaitPassword",
        "authorizationStateReady",
        "authorizationStateClosed",
    }:
        raise TelegramTDLibSessionError("TDLib returned an unsupported authorization state")
    return state


def _request(
    client: TDLibExactRequestPortV1,
    payload: Mapping[str, object],
    configuration: TDLibSessionBootstrapConfigV1,
) -> TDLibExactResponseV1:
    try:
        return client.request_exact(
            payload,
            timeout_seconds=configuration.request_timeout_seconds,
        )
    except TelegramProcessRuntimeError:
        raise
    except Exception as error:
        raise TelegramTDLibSessionError("TDLib session request failed") from error


def _assert_private_directory(path: Path) -> None:
    details = path.stat(follow_symlinks=False)
    if not stat.S_ISDIR(details.st_mode):
        raise TelegramTDLibSessionError("TDLib session path is not a directory")
    if stat.S_IMODE(details.st_mode) != 0o700:
        raise TelegramTDLibSessionError("TDLib session directory must use mode 0700")
    if details.st_uid != os.getuid():
        raise TelegramTDLibSessionError("TDLib session directory owner does not match")
