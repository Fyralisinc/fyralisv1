"""Private probes of the running native code process, without loading a second model."""

import threading
from collections.abc import Callable
from http.server import ThreadingHTTPServer

from fyralis.app.bounded_ingestion_http import (
    BoundedIngestionHttpServer,
    CompleteHeadersRequestHandler,
)


def start_github_code_health(
    ready: Callable[[], bool],
    *,
    alive: Callable[[], bool],
    address: tuple[str, int] = ("0.0.0.0", 8799),
) -> ThreadingHTTPServer:
    class Handler(CompleteHeadersRequestHandler):
        def do_GET(self) -> None:
            server.finish_admission()
            if self.path not in {"/live", "/ready"}:
                self.send_error(404)
                return
            try:
                healthy = alive() and (self.path == "/live" or ready())
            except Exception:
                healthy = False
            body = b"ready\n" if healthy else b"not ready\n"
            self.send_response(200 if healthy else 503)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = BoundedIngestionHttpServer(address, Handler, None)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
