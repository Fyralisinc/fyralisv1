"""Bounded synchronous Discord WebSocket I/O; protocol and recovery belong to the caller.

Pinned websockets owns RFC framing, TLS and its bounded receive queue. No token is
accepted here, no proxy discovery or redirects are allowed, and library wire logs
are disabled because the protocol owner's IDENTIFY payload contains a credential.
"""

from __future__ import annotations

import logging
import math
import re
import socket
import ssl
from collections.abc import Callable
from contextlib import suppress
from threading import Timer
from typing import Any, NoReturn
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from websockets.exceptions import (  # type: ignore[import-not-found]
    ConnectionClosed,
    InvalidHandshake,
    InvalidStatus,
    WebSocketException,
)
from websockets.sync.client import ClientConnection, connect  # type: ignore[import-not-found]

from fyralis.connectors.http import SourceHttpUnavailable


class DiscordGatewayTransportError(ValueError):
    """Terminal transport configuration, certificate or wire-policy failure."""


class DiscordGatewayTransportUnavailable(SourceHttpUnavailable):
    """Transient network failure; scheduling and retry budgets belong to the caller."""


class DiscordGatewayTransportClosed(Exception):
    """Peer closure without the provider-controlled reason or any raw frame."""

    def __init__(self, close_code: int) -> None:
        self.close_code = close_code
        super().__init__("Discord Gateway connection closed")


class _NoRedirectConnection(ClientConnection):  # type: ignore[misc]
    def handshake(self, *args: Any, **kwargs: Any) -> None:
        try:
            super().handshake(*args, **kwargs)
        except InvalidStatus as exc:
            # connect() otherwise follows 3xx before the caller can validate the target.
            if 300 <= exc.response.status_code < 400:
                raise DiscordGatewayTransportError("Gateway redirects are not permitted") from None
            raise


def _timeout(value: float, *, allow_zero: bool = False) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not (0 <= value <= 30 if allow_zero else 0 < value <= 30)
    ):
        raise DiscordGatewayTransportError("Gateway timeout exceeds the bounded transport policy")
    return float(value)


def _url(value: str) -> str:
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        query = parse_qsl(parsed.query, strict_parsing=True)
        allowed_query = not query or sorted(query) == [("encoding", "json"), ("v", "10")]
        valid = (
            len(value) <= 2048
            and not any(ord(c) <= 32 or ord(c) >= 127 for c in value)
            and parsed.scheme == "wss"
            and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+discord\.gg", host)
            and parsed.port in {None, 443}
            and parsed.username is None
            and parsed.password is None
            and parsed.path in {"", "/"}
            and not parsed.fragment
            and allowed_query
        )
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise DiscordGatewayTransportError("Gateway URL must be an official secure JSON endpoint")
    return urlunsplit(("wss", parsed.netloc, "/", "v=10&encoding=json", ""))


def _failure(exc: Exception) -> NoReturn:
    if isinstance(exc, ConnectionClosed):
        if exc.sent is not None and exc.sent.code in {1002, 1007, 1009}:
            raise DiscordGatewayTransportError("Gateway incoming wire policy rejected") from None
        code = exc.rcvd.code if exc.rcvd is not None else 1006
        raise DiscordGatewayTransportClosed(code) from None
    if isinstance(exc, ssl.SSLError):
        raise DiscordGatewayTransportError("Gateway TLS verification failed") from None
    if isinstance(exc, InvalidStatus):
        status = exc.response.status_code
        if status == 429 or 500 <= status < 600:
            raise DiscordGatewayTransportUnavailable(
                "Gateway service temporarily unavailable"
            ) from None
        raise DiscordGatewayTransportError("Gateway handshake rejected") from None
    if isinstance(exc, (OSError, TimeoutError)):
        raise DiscordGatewayTransportUnavailable(
            "Gateway network temporarily unavailable"
        ) from None
    if isinstance(exc, (InvalidHandshake, WebSocketException)):
        raise DiscordGatewayTransportError("Gateway WebSocket protocol rejected") from None
    if isinstance(exc, DiscordGatewayTransportError):
        raise exc from None
    raise DiscordGatewayTransportError("Gateway transport operation failed") from None


class DiscordGatewayTransportV1:
    def __init__(
        self, connection: ClientConnection, *, timeout_seconds: float, maximum_frame_bytes: int
    ) -> None:
        self._connection = connection
        self._timeout_seconds = timeout_seconds
        self._maximum_frame_bytes = maximum_frame_bytes

    def interrupt(self) -> None:
        """Abort socket I/O without a close frame; the owner decides whether to resume."""
        # close() alone needn't interrupt an in-flight sendall on another thread.
        # Shutdown first releases that syscall and the library's protocol lock.
        try:
            with suppress(OSError):
                self._connection.socket.shutdown(socket.SHUT_RDWR)
            self._connection.close_socket()
        except Exception as exc:
            _failure(exc)

    def recv(self, timeout_seconds: float) -> bytes | None:
        timeout = _timeout(timeout_seconds, allow_zero=True)
        try:
            message = self._connection.recv(timeout=timeout, decode=False)
        except TimeoutError:
            return None
        except Exception as exc:
            _failure(exc)
        if not isinstance(message, bytes) or not 0 < len(message) <= self._maximum_frame_bytes:
            self.close(1009)
            raise DiscordGatewayTransportError("Gateway incoming message exceeds its byte bound")
        return message

    def send(self, payload: bytes) -> None:
        if not isinstance(payload, bytes) or not 0 < len(payload) <= 4096:
            raise DiscordGatewayTransportError("Gateway outgoing payload exceeds its byte bound")
        try:
            payload.decode("utf-8", errors="strict")
        except UnicodeError:
            raise DiscordGatewayTransportError("Gateway outgoing payload must be UTF-8") from None
        # The sync API has no write timeout. Closing its socket interrupts a blocked sendall;
        # this timer exists only during this bounded call and never reconnects or sends data.
        timer = Timer(self._timeout_seconds, self.interrupt)
        timer.daemon = True
        timer.start()
        try:
            self._connection.send(payload, text=True)
        except Exception as exc:
            _failure(exc)
        finally:
            timer.cancel()
            timer.join()

    def close(self, code: int) -> None:
        if type(code) is not int or (
            code not in {1000, 1001, 1002, 1008, 1009} and not 4000 <= code <= 4999
        ):
            raise DiscordGatewayTransportError("Gateway close code is invalid")
        try:
            self._connection.close(code=code, reason="")
        except Exception as exc:
            _failure(exc)


def dial_discord_gateway_v1(
    url: str,
    *,
    timeout_seconds: float,
    maximum_frame_bytes: int,
    dialer: Callable[..., ClientConnection] | None = None,
) -> DiscordGatewayTransportV1:
    """Dial once. Injecting a dialer enables loopback proof without weakening URL/TLS policy."""
    url = _url(url)
    timeout_seconds = _timeout(timeout_seconds)
    if type(maximum_frame_bytes) is not int or not 1 <= maximum_frame_bytes <= 8_388_608:
        raise DiscordGatewayTransportError("Gateway message byte bound is invalid")
    logger = logging.Logger("fyralis.discord_gateway.private_wire")
    logger.disabled = True
    logger.propagate = False
    context = ssl.create_default_context()
    try:
        connection = (dialer or connect)(
            url,
            ssl=context,
            proxy=None,
            compression=None,
            open_timeout=timeout_seconds,
            close_timeout=timeout_seconds,
            ping_interval=None,
            max_size=maximum_frame_bytes,
            max_queue=1,
            logger=logger,
            create_connection=_NoRedirectConnection,
            legacy=True,
        )
    except Exception as exc:
        _failure(exc)
    return DiscordGatewayTransportV1(
        connection, timeout_seconds=timeout_seconds, maximum_frame_bytes=maximum_frame_bytes
    )
