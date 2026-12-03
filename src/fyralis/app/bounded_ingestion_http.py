"""Bounded connection and input admission for native ingestion control listeners."""

from __future__ import annotations

import socket
import ssl
import threading
from contextlib import suppress
from http.server import ThreadingHTTPServer

_MAX_CONNECTIONS = 8
_ADMISSION_SECONDS = 10.0


class BoundedIngestionHttpServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, tls_context: ssl.SSLContext | None):
        self._tls_context = tls_context
        self._slots = threading.BoundedSemaphore(_MAX_CONNECTIONS)
        self._admission = threading.local()
        super().__init__(address, handler)

    def process_request(self, request, client_address) -> None:
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address) -> None:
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
