from __future__ import annotations

import io
import json
from typing import Annotated, BinaryIO, Literal, Protocol

from pydantic import Field

from fyralis.foundation import Contract

from .errors import TelegramProcessRuntimeError


class TelegramTDLibOwnerHandshakeV1(Contract):
    schema_version: Literal["fyralis-telegram-tdlib-owner-handshake-v1"]
    protocol_version: Literal[1]
    runtime_kind: Literal["official_tdlib"]
    tdlib_version: Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]+\.[0-9]+$")]
    source_commit: Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]


class TelegramOwnerAdapterPortV1(Protocol):
    def exchange(self, request: bytes) -> bytes: ...


def serve_tdlib_owner_v1(
    adapter: TelegramOwnerAdapterPortV1,
    input_stream: BinaryIO,
    output_stream: BinaryIO,
    handshake: TelegramTDLibOwnerHandshakeV1,
    *,
    max_request_bytes: int,
) -> None:
    if not 1_024 <= max_request_bytes <= 67_108_864:
        raise ValueError("Telegram owner request limit is invalid")
    output_stream.write(_canonical_bytes(handshake.model_dump(mode="json")) + b"\n")
    output_stream.flush()
    while True:
        framed = input_stream.readline(max_request_bytes + 2)
        if not framed:
            break
        if len(framed) > max_request_bytes + 1:
            raise TelegramProcessRuntimeError("Telegram owner request exceeded configured limit")
        if not framed.endswith(b"\n") or framed == b"\n" or b"\x00" in framed:
            raise TelegramProcessRuntimeError("Telegram owner request framing is invalid")
        request = framed[:-1]
        if b"\n" in request:
            raise TelegramProcessRuntimeError("Telegram owner request framing is invalid")
        response = adapter.exchange(request)
        output_stream.write(response + b"\n")
        output_stream.flush()


def owner_process_bytes_v1(
    adapter: TelegramOwnerAdapterPortV1,
    requests: bytes,
    handshake: TelegramTDLibOwnerHandshakeV1,
    *,
    max_request_bytes: int,
) -> bytes:
    """Provider-free process-loop probe; production callers use real binary streams."""
    input_stream = io.BytesIO(requests)
    output_stream = io.BytesIO()
    serve_tdlib_owner_v1(
        adapter,
        input_stream,
        output_stream,
        handshake,
        max_request_bytes=max_request_bytes,
    )
    return output_stream.getvalue()


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
