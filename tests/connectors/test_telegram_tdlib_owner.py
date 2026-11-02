from __future__ import annotations

import json

import pytest

from fyralis.connectors.telegram.errors import TelegramProcessRuntimeError
from fyralis.connectors.telegram.tdlib_owner import (
    TelegramTDLibOwnerHandshakeV1,
    owner_process_bytes_v1,
)


class RecordingAdapter:
    def __init__(self) -> None:
        self.requests: list[bytes] = []

    def exchange(self, request: bytes) -> bytes:
        self.requests.append(request)
        return json.dumps(
            {"accepted": len(self.requests)}, sort_keys=True, separators=(",", ":")
        ).encode()


def _handshake() -> TelegramTDLibOwnerHandshakeV1:
    return TelegramTDLibOwnerHandshakeV1(
        schema_version="fyralis-telegram-tdlib-owner-handshake-v1",
        protocol_version=1,
        runtime_kind="official_tdlib",
        tdlib_version="1.8.69",
        source_commit="4c6377aa7386c39217878a9a56d581922ad37ca4",
    )


def test_owner_loop_is_line_bounded_and_restartable() -> None:
    first = RecordingAdapter()
    second = RecordingAdapter()
    request = b'{"method":"authorization_state","protocol_version":1}\n'

    first_output = owner_process_bytes_v1(first, request, _handshake(), max_request_bytes=1024)
    second_output = owner_process_bytes_v1(second, request, _handshake(), max_request_bytes=1024)

    assert first_output == second_output
    assert first.requests == second.requests == [request[:-1]]
    handshake, response = first_output.splitlines()
    assert json.loads(handshake)["runtime_kind"] == "official_tdlib"
    assert json.loads(response) == {"accepted": 1}


def test_owner_loop_rejects_oversized_and_malformed_frames() -> None:
    with pytest.raises(TelegramProcessRuntimeError, match="exceeded"):
        owner_process_bytes_v1(
            RecordingAdapter(), b"x" * 1025 + b"\n", _handshake(), max_request_bytes=1024
        )
    with pytest.raises(TelegramProcessRuntimeError, match="framing"):
        owner_process_bytes_v1(
            RecordingAdapter(), b"unterminated", _handshake(), max_request_bytes=1024
        )
