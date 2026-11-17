from __future__ import annotations

import io
import json
from typing import Annotated, BinaryIO, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.foundation import Contract

from .errors import (
    TelegramOwnerFailureCodeV1,
    TelegramOwnerPhaseV1,
    TelegramProcessRuntimeError,
    TelegramUpdateCategoryV1,
)
from .types import TelegramProcessCommandV1


class TelegramTDLibOwnerDiagnosticV2(Contract):
    schema_version: Literal["fyralis-telegram-owner-error-v2"] = "fyralis-telegram-owner-error-v2"
    protocol_version: Literal[1] = 1
    phase: TelegramOwnerPhaseV1
    failure_code: TelegramOwnerFailureCodeV1
    native_error_code: Annotated[int, Field(ge=0, le=999)] | None = None
    buffer_counts: (
        dict[TelegramUpdateCategoryV1, Annotated[int, Field(ge=1, le=100_001)]] | None
    ) = None

    @model_validator(mode="after")
    def bounded_buffer_counts(self) -> TelegramTDLibOwnerDiagnosticV2:
        if self.buffer_counts is not None and (
            self.failure_code is not TelegramOwnerFailureCodeV1.BUFFER_LIMIT
            or not 1 <= sum(self.buffer_counts.values()) <= 100_001
        ):
            raise ValueError("Telegram buffer diagnostic counters are invalid")
        return self


def write_owner_diagnostic_v2(
    output: BinaryIO, error: Exception, *, phase: TelegramOwnerPhaseV1
) -> None:
    code, native, counts = TelegramOwnerFailureCodeV1.INTERNAL, None, None
    if isinstance(error, TelegramProcessRuntimeError):
        if isinstance(error.failure_code, TelegramOwnerFailureCodeV1):
            code = error.failure_code
        native = error.native_error_code
        if code is TelegramOwnerFailureCodeV1.BUFFER_LIMIT:
            counts = error.buffer_counts
    frame = TelegramTDLibOwnerDiagnosticV2(
        phase=phase,
        failure_code=code,
        native_error_code=native,
        buffer_counts=counts,
    )
    # Never serialize the exception, traceback, request or native response.
    raw = _canonical_bytes(frame.model_dump(mode="json"))
    assert len(raw) <= 1024
    output.write(raw + b"\n")
    output.flush()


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
        try:
            response = adapter.exchange(request)
        except Exception as error:
            try:
                command = TelegramProcessCommandV1.model_validate_json(request, strict=True)
                phase = TelegramOwnerPhaseV1(command.method.value)
            except ValueError:
                phase = TelegramOwnerPhaseV1.REQUEST
            write_owner_diagnostic_v2(output_stream, error, phase=phase)
            return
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
