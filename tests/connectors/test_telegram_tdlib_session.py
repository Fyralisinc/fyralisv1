from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors.telegram.tdlib import TDLibExactResponseV1
from fyralis.connectors.telegram.tdlib_session import (
    TDLibSessionBootstrapConfigV1,
    TelegramTDLibSessionError,
    bootstrap_tdlib_session_v1,
    prepare_tdlib_session_root_v1,
)


def _response(value: dict[str, object]) -> TDLibExactResponseV1:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return TDLibExactResponseV1(value=value, raw=raw)


class ScriptedTDLib:
    def __init__(self, *responses: TDLibExactResponseV1) -> None:
        self.responses = list(responses)
        self.requests: list[dict[str, object]] = []

    def request_exact(
        self, payload: Mapping[str, object], *, timeout_seconds: float
    ) -> TDLibExactResponseV1:
        assert timeout_seconds == 2
        self.requests.append(dict(payload))
        return self.responses.pop(0)


def _configuration() -> TDLibSessionBootstrapConfigV1:
    return TDLibSessionBootstrapConfigV1(
        api_id=123456,
        api_hash=SecretStr("synthetic-api-hash"),
        database_encryption_key=SecretStr("synthetic-session-key"),
        application_version="fyralis-test-v1",
        request_timeout_seconds=2,
    )


def test_session_bootstrap_uses_private_directories_and_in_memory_secrets(tmp_path: Path) -> None:
    paths = prepare_tdlib_session_root_v1(tmp_path / "session")
    client = ScriptedTDLib(
        _response({"@type": "authorizationStateWaitTdlibParameters"}),
        _response({"@type": "ok"}),
        _response(
            {
                "@type": "authorizationStateWaitOtherDeviceConfirmation",
                "link": "tg://login?token=synthetic-secret-link",
            }
        ),
    )

    state = bootstrap_tdlib_session_v1(client, _configuration(), paths)

    assert state.value["@type"] == "authorizationStateWaitOtherDeviceConfirmation"
    assert client.requests == [
        {"@type": "getAuthorizationState"},
        {
            "@type": "setTdlibParameters",
            "api_hash": "synthetic-api-hash",
            "api_id": 123456,
            "application_version": "fyralis-test-v1",
            "database_directory": str(paths.database_directory),
            "database_encryption_key": "synthetic-session-key",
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
        {"@type": "getAuthorizationState"},
    ]
    assert oct(paths.root.stat().st_mode & 0o777) == "0o700"
    assert oct(paths.database_directory.stat().st_mode & 0o777) == "0o700"
    assert oct(paths.files_directory.stat().st_mode & 0o777) == "0o700"
    assert "synthetic-api-hash" not in repr(_configuration())
    assert "synthetic-session-key" not in repr(_configuration())


def test_session_root_and_unexpected_authorization_state_fail_closed(tmp_path: Path) -> None:
    insecure = tmp_path / "insecure"
    insecure.mkdir(mode=0o755)
    os.chmod(insecure, 0o755)
    with pytest.raises(TelegramTDLibSessionError, match="mode 0700"):
        prepare_tdlib_session_root_v1(insecure)

    target = tmp_path / "target"
    target.mkdir(mode=0o700)
    symlink = tmp_path / "session-link"
    symlink.symlink_to(target, target_is_directory=True)
    with pytest.raises(TelegramTDLibSessionError, match="invalid"):
        prepare_tdlib_session_root_v1(symlink)

    paths = prepare_tdlib_session_root_v1(tmp_path / "session")
    client = ScriptedTDLib(_response({"@type": "authorizationStateClosing"}))
    with pytest.raises(TelegramTDLibSessionError, match="unsupported authorization state"):
        bootstrap_tdlib_session_v1(client, _configuration(), paths)


def test_session_restart_reuses_private_paths_without_resupplying_parameters(
    tmp_path: Path,
) -> None:
    first = prepare_tdlib_session_root_v1(tmp_path / "session")
    restarted = prepare_tdlib_session_root_v1(tmp_path / "session")
    client = ScriptedTDLib(_response({"@type": "authorizationStateReady"}))

    state = bootstrap_tdlib_session_v1(client, _configuration(), restarted)

    assert restarted == first
    assert state.value == {"@type": "authorizationStateReady"}
    assert client.requests == [{"@type": "getAuthorizationState"}]
