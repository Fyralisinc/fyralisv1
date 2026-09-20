from __future__ import annotations

import json
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from scripts.run_er_scenario import list_runs, run_scenario


class Handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors_headers()
        self.end_headers()

    def do_GET(self) -> None:
        if self.path != "/api/runs":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        self._json(HTTPStatus.OK, {"runs": list_runs()})

    def do_POST(self) -> None:
        if self.path != "/api/runs":
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 100_000:
                raise ValueError("Scenario payload is too large")
            payload = json.loads(self.rfile.read(length))
            text = payload.get("scenario_text", "")
            mode = payload.get("state_mode", "clean")
            enable_ai = payload.get("enable_ai", True)
            if (
                not isinstance(text, str)
                or mode not in {"clean", "existing"}
                or not isinstance(enable_ai, bool)
            ):
                raise ValueError("scenario_text and a valid state_mode are required")
            receipt = run_scenario(_database_url(), text, mode, enable_ai=enable_ai)
            self._json(HTTPStatus.CREATED, receipt)
        except (ValueError, json.JSONDecodeError) as error:
            self._json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
        except Exception as error:  # keep the local workbench usable while surfacing the failure
            self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(error)})

    def log_message(self, format: str, *args: Any) -> None:
        print(f"ER API: {format % args}")

    def _json(self, status: HTTPStatus, payload: Any) -> None:
        encoded = json.dumps(payload, default=str).encode()
        self.send_response(status)
        self._cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "http://localhost:3000")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")


def _database_url() -> str:
    value = os.environ.get("FYRALIS_REPORT_DATABASE_URL")
    if not value:
        raise RuntimeError("FYRALIS_REPORT_DATABASE_URL is not configured")
    return value


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    print("ER API: http://127.0.0.1:8765", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
