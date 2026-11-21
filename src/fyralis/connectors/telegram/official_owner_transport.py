from __future__ import annotations

import json
import os
import selectors
import subprocess
import threading
import time
from collections.abc import Mapping, Sequence

from pydantic import ValidationError

from .errors import TelegramOwnerDiagnosticError, TelegramProcessRuntimeError
from .tdlib_owner import TelegramTDLibOwnerDiagnosticV2, TelegramTDLibOwnerHandshakeV1


def _raise_owner_diagnostic(raw: bytes) -> None:
    if len(raw) > 1024:
        return
    try:
        frame = TelegramTDLibOwnerDiagnosticV2.model_validate_json(raw, strict=True)
    except ValidationError:
        return
    raise TelegramOwnerDiagnosticError(
        phase=frame.phase,
        failure_code=frame.failure_code,
        native_error_code=frame.native_error_code,
        buffer_counts=frame.buffer_counts,
    ) from None


class TelegramOfficialOwnerProcessTransportV1:
    """Bounded parent-side transport for the official line-framed TDLib owner."""

    def __init__(
        self,
        command: Sequence[str],
        *,
        expected_source_commit: str,
        expected_tdlib_version: str,
        environment: Mapping[str, str],
        startup_timeout_milliseconds: int,
        exchange_timeout_milliseconds: int,
        max_response_bytes: int,
    ) -> None:
        if (
            not command
            or any(type(item) is not str or not item or "\x00" in item for item in command)
            or not 1 <= startup_timeout_milliseconds <= 60_000
            or not 1 <= exchange_timeout_milliseconds <= 60_000
            or not 1_024 <= max_response_bytes <= 67_108_864
        ):
            raise ValueError("Telegram official owner process configuration is invalid")
        process_environment = dict(environment)
        if any(
            type(key) is not str
            or type(value) is not str
            or not key
            or "\x00" in key
            or "\x00" in value
            for key, value in process_environment.items()
        ) or any(
            key != "PYTHONPATH" and not key.startswith("FYRALIS_TELEGRAM_")
            for key in process_environment
        ):
            raise ValueError("Telegram official owner environment is invalid")
        self._exchange_timeout_milliseconds = exchange_timeout_milliseconds
        self._max_response_bytes = max_response_bytes
        self._lock = threading.Lock()
        self._buffer = bytearray()
        self._request_count = 0
        try:
            self._process = subprocess.Popen(
                tuple(command),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={**process_environment, "PATH": os.defpath},
                start_new_session=True,
            )
        except OSError as error:
            raise TelegramProcessRuntimeError(
                "Telegram official owner process could not start"
            ) from error
        assert self._process.stdout is not None
        os.set_blocking(self._process.stdout.fileno(), False)
        try:
            raw = self._read_line(
                timeout_milliseconds=startup_timeout_milliseconds,
                maximum_bytes=max_response_bytes,
            )
            _raise_owner_diagnostic(raw)
            handshake = TelegramTDLibOwnerHandshakeV1.model_validate_json(raw, strict=True)
            if (
                handshake.source_commit != expected_source_commit
                or handshake.tdlib_version != expected_tdlib_version
            ):
                raise ValueError("Telegram official owner native identity changed")
            self._handshake = handshake
        except (json.JSONDecodeError, UnicodeDecodeError, ValidationError, ValueError) as error:
            self.close()
            raise TelegramProcessRuntimeError(
                "Telegram official owner handshake is invalid"
            ) from error
        except Exception:
            self.close()
            raise

    def __repr__(self) -> str:
        return "TelegramOfficialOwnerProcessTransportV1(runtime=official_tdlib)"

    @property
    def handshake(self) -> TelegramTDLibOwnerHandshakeV1:
        return self._handshake

    @property
    def request_count(self) -> int:
        return self._request_count

    @property
    def running(self) -> bool:
        return self._process.poll() is None

    def exchange(self, request: bytes) -> bytes:
        if type(request) is not bytes or not request or b"\n" in request or b"\x00" in request:
            raise ValueError("Telegram official owner request framing is invalid")
        with self._lock:
            if self._process.poll() is not None:
                raise TelegramProcessRuntimeError("Telegram official owner process exited")
            assert self._process.stdin is not None
            try:
                self._process.stdin.write(request + b"\n")
                self._process.stdin.flush()
            except (BrokenPipeError, OSError) as error:
                raise TelegramProcessRuntimeError(
                    "Telegram official owner process exited"
                ) from error
            response = self._read_line(
                timeout_milliseconds=self._exchange_timeout_milliseconds,
                maximum_bytes=self._max_response_bytes,
            )
            self._request_count += 1
            _raise_owner_diagnostic(response)
            return response

    def close(self) -> None:
        process = getattr(self, "_process", None)
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)

    def _read_line(self, *, timeout_milliseconds: int, maximum_bytes: int) -> bytes:
        assert self._process.stdout is not None
        deadline = time.monotonic() + timeout_milliseconds / 1_000
        selector = selectors.DefaultSelector()
        selector.register(self._process.stdout.fileno(), selectors.EVENT_READ)
        try:
            while True:
                separator = self._buffer.find(b"\n")
                if separator >= 0:
                    if separator > maximum_bytes:
                        raise TelegramProcessRuntimeError(
                            "Telegram official owner response exceeded configured limit"
                        )
                    line = bytes(self._buffer[:separator])
                    del self._buffer[: separator + 1]
                    if not line:
                        raise TelegramProcessRuntimeError(
                            "Telegram official owner returned an empty response"
                        )
                    return line
                if len(self._buffer) > maximum_bytes:
                    raise TelegramProcessRuntimeError(
                        "Telegram official owner response exceeded configured limit"
                    )
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise TelegramProcessRuntimeError("Telegram official owner response timed out")
                chunk = os.read(self._process.stdout.fileno(), 65_536)
                if not chunk:
                    raise TelegramProcessRuntimeError("Telegram official owner process exited")
                self._buffer.extend(chunk)
        finally:
            selector.close()
