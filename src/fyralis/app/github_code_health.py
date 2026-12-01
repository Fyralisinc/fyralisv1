"""Private probes of the running native code process, without loading a second model."""

import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def start_github_code_health(
    ready: Callable[[], bool],
    *,
    alive: Callable[[], bool],
    address: tuple[str, int] = ("0.0.0.0", 8799),
) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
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

    server = ThreadingHTTPServer(address, Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
