from __future__ import annotations

import json
from pathlib import Path

import pytest

from fyralis.connectors.telegram import (
    TelegramAuthorizationStateKindV1,
    TelegramDialogAudienceV1,
    TelegramInstallationConfigV1,
    TelegramProcessMethodV1,
)
from fyralis.foundation import PrincipalId
from scripts import run_telegram_live_qualification
from tests.connectors.test_telegram_governed import _process_response
from tests.connectors.test_telegram_normalization import _configuration


def _config(path: Path) -> TelegramInstallationConfigV1:
    configuration = _configuration(
        dialog_audiences=(
            TelegramDialogAudienceV1(
                chat_id=-100103,
                allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
            ),
        )
    )
    path.write_text(configuration.model_dump_json(), encoding="utf-8")
    path.chmod(0o600)
    return configuration


def _arguments(configuration: Path, output: Path, session: Path) -> list[str]:
    return [
        "--configuration",
        str(configuration),
        "--output-root",
        str(output),
        "--session-root",
        str(session),
        "--library",
        "/synthetic/libtdjson.so",
        "--native-pin",
        str(Path("deploy/telegram/tdlib/native-pin-linux-amd64.json").resolve()),
        "--application-version",
        "fyralis-test",
        "--acknowledge-telegram-terms",
        "--acknowledge-live-read",
    ]


class _OfficialTransport:
    starts = 0

    def __init__(self, configuration: TelegramInstallationConfigV1, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
        type(self).starts += 1
        self.configuration = configuration
        self.running = True

    def authorization_state(self) -> TelegramAuthorizationStateKindV1:
        return TelegramAuthorizationStateKindV1.READY

    def verify_account(self) -> int:
        return self.configuration.expected_account_user_id

    def exchange(self, request: bytes) -> bytes:
        method = json.loads(request)["method"]
        if method == TelegramProcessMethodV1.UPDATE_BATCH:
            return _process_response(self.configuration, method="update_batch")
        if method == TelegramProcessMethodV1.HISTORY_PAGE:
            return _process_response(self.configuration, method="history_page")
        raise AssertionError(f"unexpected method {method}")

    def close(self) -> None:
        self.running = False


def test_runner_captures_normalizes_and_replays_without_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configuration_path = tmp_path / "telegram.json"
    configuration = _config(configuration_path)
    output = tmp_path / "qualification"
    session = tmp_path / "session"
    monkeypatch.setattr(run_telegram_live_qualification, "_live_transport", _OfficialTransport)
    _OfficialTransport.starts = 0

    assert (
        run_telegram_live_qualification.main(_arguments(configuration_path, output, session)) == 0
    )
    receipt_bytes = (output / "qualification-receipt.json").read_bytes()
    receipt = json.loads(receipt_bytes)
    assert receipt["capture"] == {
        "history_resources": 1,
        "pages": 2,
        "raw_objects": 2,
        "update_resources": 1,
    }
    assert receipt["normalized"]["pages"] == 2
    assert receipt["normalized"]["message_occurrences"] == 6
    assert receipt["claims"] == {
        "database_write": False,
        "model_egress": False,
        "production_qualified": False,
        "telegram_write": False,
        "think_activation": False,
    }
    assert _OfficialTransport.starts == 1
    assert "credential_logged=false" in capsys.readouterr().out

    class _ForbiddenTransport:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("owner constructed during replay")

    monkeypatch.setattr(run_telegram_live_qualification, "_live_transport", _ForbiddenTransport)
    for reference in (
        configuration.api_id_reference,
        configuration.api_hash_reference,
        configuration.session_encryption_key_reference,
    ):
        monkeypatch.delenv(reference.variable_name, raising=False)

    def forbidden_secret_lookup(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("credential lookup during replay")

    monkeypatch.setattr(
        run_telegram_live_qualification, "_secret_environment", forbidden_secret_lookup
    )
    replay = _arguments(configuration_path, output, session)
    replay = [
        item
        for item in replay
        if item not in {"--acknowledge-telegram-terms", "--acknowledge-live-read"}
    ]
    replay.append("--replay-only")
    assert run_telegram_live_qualification.main(replay) == 0
    assert (output / "qualification-receipt.json").read_bytes() == receipt_bytes


def test_runner_requires_both_external_acknowledgements_before_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configuration = tmp_path / "telegram.json"
    _config(configuration)

    class _ForbiddenTransport:
        def __init__(self, *args, **kwargs) -> None:  # type: ignore[no-untyped-def]
            raise AssertionError("owner must not be constructed")

    monkeypatch.setattr(run_telegram_live_qualification, "_live_transport", _ForbiddenTransport)
    command = _arguments(configuration, tmp_path / "output", tmp_path / "session")
    command.remove("--acknowledge-telegram-terms")
    assert run_telegram_live_qualification.main(command) == 1
    assert "terms" in capsys.readouterr().err
