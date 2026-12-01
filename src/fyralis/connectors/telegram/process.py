from __future__ import annotations

import hashlib
import json
import os
import selectors
import subprocess
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from fyralis.foundation import Contract

from .errors import TelegramProcessRuntimeError


class ProviderFreeTelegramProcessPinV1(Contract):
    executable_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    network_sandbox_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    account_user_id: Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]
    startup_timeout_milliseconds: Annotated[int, Field(ge=1, le=60_000)] = 10_000
    exchange_timeout_milliseconds: Annotated[int, Field(ge=1, le=60_000)] = 10_000
    max_response_bytes: Annotated[int, Field(ge=1_024, le=67_108_864)] = 8_388_608


class ProviderFreeTelegramProcessHandshakeV1(Contract):
    schema_version: Literal["fyralis-telegram-process-handshake-v1"]
    protocol_version: Literal[1]
    runtime_kind: Literal["provider_free_mock"]
    runtime_version: Literal["telegram-mock-v1"]
    account_user_id: Annotated[int, Field(ge=1, le=9_007_199_254_740_991)]
    network_isolated: Literal[True]


class ProviderFreeTelegramProcessTransportV1:
    """Digest-pinned, networkless process transport; not an official TDLib qualification."""

    def __init__(
        self,
        executable: Path,
        network_sandbox: Path,
        pin: ProviderFreeTelegramProcessPinV1,
        *,
        synthetic_environment: Mapping[str, str],
    ) -> None:
        raw_path = Path(executable)
        if raw_path.is_symlink() or not raw_path.is_file():
            raise ValueError("Telegram provider-free process executable is invalid")
        path = raw_path.resolve()
        pinned = ProviderFreeTelegramProcessPinV1.model_validate(
            pin.model_dump(mode="python"), strict=True
        )
        if hashlib.sha256(path.read_bytes()).hexdigest() != pinned.executable_sha256:
            raise ValueError("Telegram provider-free process executable digest does not match")
        raw_sandbox = Path(network_sandbox)
        if raw_sandbox.is_symlink() or not raw_sandbox.is_file():
            raise ValueError("Telegram provider-free network sandbox is invalid")
        sandbox = raw_sandbox.resolve()
        if hashlib.sha256(sandbox.read_bytes()).hexdigest() != pinned.network_sandbox_sha256:
            raise ValueError("Telegram provider-free network sandbox digest does not match")
        environment = dict(synthetic_environment)
        if not environment or any(
            not key.startswith("FYRALIS_TELEGRAM_MOCK_")
            or type(value) is not str
            or "\x00" in value
            for key, value in environment.items()
        ):
            raise ValueError("Telegram provider-free process environment is not synthetic")
        self._pin = pinned
        self._lock = threading.Lock()
        self._buffer = bytearray()
        self._request_count = 0
        self._response_bytes = 0
        try:
            self._process = subprocess.Popen(
                [
                    str(sandbox),
                    "--unshare-net",
                    "--die-with-parent",
                    "--ro-bind",
                    "/",
                    "/",
                    "--dev",
                    "/dev",
                    "--proc",
                    "/proc",
                    "--",
                    str(path),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={"PATH": os.defpath, "PYTHONUNBUFFERED": "1", **environment},
                start_new_session=True,
            )
        except OSError as error:
            raise TelegramProcessRuntimeError(
                "Telegram provider-free process could not start"
            ) from error
        assert self._process.stdout is not None
        os.set_blocking(self._process.stdout.fileno(), False)
        try:
            raw_handshake = self._read_line(
                timeout_milliseconds=pinned.startup_timeout_milliseconds,
                maximum_bytes=pinned.max_response_bytes,
            )
            handshake = ProviderFreeTelegramProcessHandshakeV1.model_validate(
                _closed_json_object(raw_handshake), strict=True
            )
            if handshake.account_user_id != pinned.account_user_id:
                raise ValueError("Telegram provider-free process account identity changed")
            self._handshake = handshake
        except (json.JSONDecodeError, UnicodeDecodeError, ValidationError, ValueError) as error:
            self.close()
            raise TelegramProcessRuntimeError(
                "Telegram provider-free process handshake is invalid"
            ) from error
        except Exception:
            self.close()
            raise

    def __repr__(self) -> str:
        return "ProviderFreeTelegramProcessTransportV1(runtime=provider_free_mock)"

    @property
    def handshake(self) -> ProviderFreeTelegramProcessHandshakeV1:
        return self._handshake

    @property
    def process_id(self) -> int:
        return self._process.pid

    @property
    def request_count(self) -> int:
        return self._request_count

    @property
    def response_bytes(self) -> int:
        return self._response_bytes

    @property
    def running(self) -> bool:
        return self._process.poll() is None

    def exchange(self, request: bytes) -> bytes:
        if type(request) is not bytes or not request or b"\n" in request or b"\x00" in request:
            raise ValueError("Telegram provider-free process request framing is invalid")
        with self._lock:
            if self._process.poll() is not None:
                raise TelegramProcessRuntimeError("Telegram provider-free process exited")
            assert self._process.stdin is not None
            try:
                self._process.stdin.write(request + b"\n")
                self._process.stdin.flush()
            except (BrokenPipeError, OSError) as error:
                raise TelegramProcessRuntimeError(
                    "Telegram provider-free process exited"
                ) from error
            response = self._read_line(
                timeout_milliseconds=self._pin.exchange_timeout_milliseconds,
                maximum_bytes=self._pin.max_response_bytes,
            )
            self._request_count += 1
            self._response_bytes += len(response)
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

    def __enter__(self) -> ProviderFreeTelegramProcessTransportV1:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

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
                            "Telegram provider-free process response exceeded configured limit"
                        )
                    line = bytes(self._buffer[:separator])
                    del self._buffer[: separator + 1]
                    if not line:
                        raise TelegramProcessRuntimeError(
                            "Telegram provider-free process returned an empty response"
                        )
                    return line
                if len(self._buffer) > maximum_bytes:
                    raise TelegramProcessRuntimeError(
                        "Telegram provider-free process response exceeded configured limit"
                    )
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TelegramProcessRuntimeError(
                        "Telegram provider-free process response timed out"
                    )
                if not selector.select(remaining):
                    raise TelegramProcessRuntimeError(
                        "Telegram provider-free process response timed out"
                    )
                chunk = os.read(self._process.stdout.fileno(), 65_536)
                if not chunk:
                    raise TelegramProcessRuntimeError("Telegram provider-free process exited")
                self._buffer.extend(chunk)
        finally:
            selector.close()


def _closed_json_object(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate process handshake field")
            value[key] = item
        return value

    value = json.loads(raw, object_pairs_hook=reject_duplicates)
    if type(value) is not dict:
        raise ValueError("process handshake must be an object")
    return value
