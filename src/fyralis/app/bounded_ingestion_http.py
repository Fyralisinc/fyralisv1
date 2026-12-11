"""Bounded connection and input admission for native ingestion control listeners."""

from __future__ import annotations

import socket
import ssl
import threading
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

_MAX_CONNECTIONS = 8
_ADMISSION_SECONDS = 10.0


class CompleteHeadersRequestHandler(BaseHTTPRequestHandler):
    def parse_request(self) -> bool:
        terminated = False
        readline = self.rfile.readline

        def header_line(size: int | None = -1) -> bytes:
            nonlocal terminated
            line = readline(size)
            if line in {b"\r\n", b"\n"}:
                terminated = True
            return line

        # Observe only the standard parser's header reads, then restore the reader.
        # Its EOF acceptance must not turn a disconnect/expiry into controller input.
        setattr(self.rfile, "readline", header_line)  # noqa: B010 - temporary method observation
        try:
            valid = super().parse_request()
        finally:
            delattr(self.rfile, "readline")
        if valid and not terminated:
            self.send_error(400, "incomplete request headers; resend the complete request")
            return False
        return valid


class BoundedIngestionHttpServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        handler: type[BaseHTTPRequestHandler],
        tls_context: ssl.SSLContext | None,
    ) -> None:
        self._tls_context = tls_context
        self._slots = threading.BoundedSemaphore(_MAX_CONNECTIONS)
        self._admission = threading.local()
        super().__init__(address, handler)

    def process_request(self, request: Any, client_address: tuple[str, int]) -> None:
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request: Any, client_address: tuple[str, int]) -> None:
        timer = None
        try:
            if self._tls_context is not None:
                request = self._tls_context.wrap_socket(
                    request, server_side=True, do_handshake_on_connect=False
                )

            def expire() -> None:
                with suppress(OSError):
                    request.shutdown(socket.SHUT_RDWR)

            # Absolute deadline also bounds clients that trickle bytes.
            timer = threading.Timer(_ADMISSION_SECONDS, expire)
            timer.daemon = True
            self._admission.timer = timer
            timer.start()
            if self._tls_context is not None:
                request.do_handshake()
            self.finish_request(request, client_address)
        except OSError:
            pass  # Disconnection, admission expiry or failed TLS handshake.
        except Exception:
            self.handle_error(request, client_address)
        finally:
            if timer is not None:
                timer.cancel()
            self.shutdown_request(request)
            self._slots.release()

    def finish_admission(self) -> None:
        # Controller/provider operations retain their own budgets after admission.
        self._admission.timer.cancel()
