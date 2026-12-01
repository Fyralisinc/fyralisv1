from __future__ import annotations

import base64

import pytest

from fyralis.connectors.telegram.errors import TelegramOwnerFailureCodeV1
from fyralis.connectors.telegram.tdlib_adapter import (
    TelegramTDLibAdapterError,
    TelegramTDLibProcessAdapterV1,
)
from fyralis.connectors.telegram.types import (
    TelegramDialogPageResponseV1,
    TelegramProcessCommandV1,
    TelegramProcessMethodV1,
    telegram_process_command_bytes_v1,
)
from tests.connectors.test_telegram_normalization import _configuration
from tests.connectors.test_telegram_tdlib_adapter import ScriptedTDLib, _exact


def dialog_page(
    adapter: TelegramTDLibProcessAdapterV1, cursor: str | None = None
) -> TelegramDialogPageResponseV1:
    return TelegramDialogPageResponseV1.model_validate_json(
        adapter.exchange(
            telegram_process_command_bytes_v1(
                TelegramProcessCommandV1(method=TelegramProcessMethodV1.DIALOG_PAGE, cursor=cursor)
            )
        ),
        strict=True,
    )


@pytest.mark.parametrize("case", ["cached", "empty", "end"])
def test_load_chats_404_continues_from_cache_and_retains_exact_native_response(case: str) -> None:
    exhausted = _exact({"@type": "error", "code": 404, "message": "All chats have been loaded"})
    responses = [
        exhausted,
        _exact(
            {
                "@type": "chats",
                "chat_ids": [] if case == "empty" else [-100103],
                "total_count": 0 if case == "empty" else 1,
            }
        ),
    ]
    if case == "cached":
        responses.append(
            _exact(
                {
                    "@type": "chat",
                    "id": -100103,
                    "title": "Cached chat",
                    "type": {"@type": "chatTypeBasicGroup"},
                }
            )
        )
    client = ScriptedTDLib(*responses)
    result = dialog_page(
        TelegramTDLibProcessAdapterV1(client, _configuration()),
        "dialogs:1" if case == "end" else None,
    )
    assert result.complete and result.next_cursor is None
    assert len(result.dialogs) == (1 if case == "cached" else 0)
    assert [r["@type"] for r in client.requests] == ["loadChats", "getChats"] + (
        ["getChat"] if case == "cached" else []
    )
    assert result.native_responses[0].operation == "loadChats"
    assert base64.b64decode(result.native_responses[0].raw_base64) == exhausted.raw


@pytest.mark.parametrize("code", [400, 401, 403, 406, 429, 500, "404", True])
def test_other_load_chats_errors_remain_rejected(code: object) -> None:
    client = ScriptedTDLib(
        _exact({"@type": "error", "code": code, "message": "private-error-sentinel"})
    )
    with pytest.raises(TelegramTDLibAdapterError) as raised:
        dialog_page(TelegramTDLibProcessAdapterV1(client, _configuration()))
    assert raised.value.failure_code is TelegramOwnerFailureCodeV1.NATIVE_REJECTED
    assert "private-error-sentinel" not in str(raised.value)
    assert len(client.requests) == 1


@pytest.mark.parametrize(
    "operation", ["getChats", "getChat", "getMe", "getChatHistory", "getMessage"]
)
def test_every_other_operation_404_remains_rejected(operation: str) -> None:
    client = ScriptedTDLib(
        _exact({"@type": "error", "code": 404, "message": "private-error-sentinel"})
    )
    adapter = TelegramTDLibProcessAdapterV1(client, _configuration())
    with pytest.raises(TelegramTDLibAdapterError) as raised:
        adapter._request(operation, {"@type": operation})
    assert raised.value.native_error_code == 404
    assert "private-error-sentinel" not in str(raised.value)


def test_explicit_discovery_retry_after_error_accepts_documented_exhaustion() -> None:
    client = ScriptedTDLib(
        _exact({"@type": "error", "code": 500, "message": "private-error-sentinel"}),
        _exact({"@type": "error", "code": 404, "message": "All chats have been loaded"}),
        _exact({"@type": "chats", "chat_ids": [], "total_count": 0}),
    )
    adapter = TelegramTDLibProcessAdapterV1(client, _configuration())
    with pytest.raises(TelegramTDLibAdapterError) as raised:
        dialog_page(adapter)
    assert raised.value.native_error_code == 500
    assert "private-error-sentinel" not in str(raised.value)
    result = dialog_page(adapter)
    assert result.complete and result.dialogs == ()
    assert [r["@type"] for r in client.requests] == ["loadChats", "loadChats", "getChats"]
