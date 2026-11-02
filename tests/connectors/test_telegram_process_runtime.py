from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from fyralis.connectors.telegram import (
    ProviderFreeTelegramProcessPinV1,
    ProviderFreeTelegramProcessTransportV1,
    TelegramDialogAudienceV1,
    TelegramInstallationConfigV1,
    TelegramSelectedDialogV1,
    qualify_provider_free_telegram_owner_v1,
)
from fyralis.foundation import PrincipalId
from tests.connectors.test_telegram_normalization import _configuration

PROCESS = (
    Path(__file__).parent / "fixtures" / "telegram" / "process_v1" / "mock_telegram_process.py"
)
NETWORK_SANDBOX = Path("/usr/bin/bwrap")

pytestmark = pytest.mark.skipif(
    not NETWORK_SANDBOX.is_file(), reason="bubblewrap network sandbox is unavailable"
)


def _pin(*, digest: str | None = None) -> ProviderFreeTelegramProcessPinV1:
    return ProviderFreeTelegramProcessPinV1(
        executable_sha256=digest or hashlib.sha256(PROCESS.read_bytes()).hexdigest(),
        network_sandbox_sha256=hashlib.sha256(NETWORK_SANDBOX.read_bytes()).hexdigest(),
        account_user_id=900000001,
        startup_timeout_milliseconds=2_000,
        exchange_timeout_milliseconds=2_000,
        max_response_bytes=1_000_000,
    )


def _transport(*, mode: str = "normal") -> ProviderFreeTelegramProcessTransportV1:
    return ProviderFreeTelegramProcessTransportV1(
        PROCESS,
        NETWORK_SANDBOX,
        _pin(),
        synthetic_environment={
            "FYRALIS_TELEGRAM_MOCK_ACCOUNT_USER_ID": "900000001",
            "FYRALIS_TELEGRAM_MOCK_MODE": mode,
        },
    )


def test_provider_free_process_is_digest_pinned_long_lived_and_secret_safe() -> None:
    with pytest.raises(ValueError, match="digest"):
        ProviderFreeTelegramProcessTransportV1(
            PROCESS,
            NETWORK_SANDBOX,
            _pin(digest="0" * 64),
            synthetic_environment={"FYRALIS_TELEGRAM_MOCK_ACCOUNT_USER_ID": "900000001"},
        )

    transport = _transport()
    try:
        assert transport.handshake.runtime_kind == "provider_free_mock"
        assert transport.handshake.account_user_id == 900000001
        assert transport.handshake.network_isolated is True
        assert "900000001" not in repr(transport)
        first_pid = transport.process_id
        first = transport.exchange(b'{"method":"update_batch","protocol_version":1}')
        second = transport.exchange(
            b'{"chat_id":-1000001,"method":"history_page","protocol_version":1}'
        )
        assert b'"next_cursor":"updates:1"' in first
        assert json.loads(second)["item_count"] == 25
        assert transport.process_id == first_pid
        assert transport.request_count == 2
        assert transport.response_bytes == len(first) + len(second)
    finally:
        transport.close()
    assert not transport.running


def test_provider_free_process_timeout_and_crash_fail_closed() -> None:
    timed = ProviderFreeTelegramProcessTransportV1(
        PROCESS,
        NETWORK_SANDBOX,
        _pin().model_copy(update={"exchange_timeout_milliseconds": 50}),
        synthetic_environment={
            "FYRALIS_TELEGRAM_MOCK_ACCOUNT_USER_ID": "900000001",
            "FYRALIS_TELEGRAM_MOCK_MODE": "timeout",
        },
    )
    try:
        with pytest.raises(RuntimeError, match="timed out"):
            timed.exchange(b'{"method":"update_batch","protocol_version":1}')
    finally:
        timed.close()

    crashed = _transport(mode="crash")
    try:
        with pytest.raises(RuntimeError, match="exited"):
            crashed.exchange(b'{"method":"update_batch","protocol_version":1}')
    finally:
        crashed.close()


def test_one_account_restart_and_fair_hundred_dialog_load_are_content_free() -> None:
    selected = tuple(
        TelegramSelectedDialogV1(chat_id=-(1_000_001 + index), kind="supergroup")
        for index in range(100)
    )
    audience = tuple(
        TelegramDialogAudienceV1(
            chat_id=item.chat_id,
            allowed_principal_ids=(PrincipalId("principal:telegram-reader"),),
        )
        for item in selected
    )
    base = _configuration()
    configuration = TelegramInstallationConfigV1.model_validate(
        {
            **base.model_dump(mode="python"),
            "selected_dialogs": selected,
            "dialog_audiences": audience,
        },
        strict=True,
    )

    receipt = qualify_provider_free_telegram_owner_v1(
        configuration,
        _transport,
        restart_after_dialogs=50,
    )

    assert receipt.dialogs == 100
    assert receipt.history_requests == 100
    assert receipt.history_items == 2_500
    assert receipt.update_requests == 2
    assert receipt.update_items == 1
    assert receipt.process_starts == 2
    assert receipt.maximum_live_processes == 1
    assert receipt.retries == 0
    assert receipt.flood_waits == 0
    assert receipt.model_calls == 0
    assert receipt.ready_routes == 0
    assert receipt.provider_access is False
    assert receipt.official_tdlib_qualified is False
    assert receipt.request_order_sha256 != "0" * 64
