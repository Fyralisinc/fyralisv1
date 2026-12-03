"""Credential-only Jira service HTTP boundary; no content proxy or browser bearer transport."""

from __future__ import annotations

import ipaddress
import json
import ssl
from collections.abc import Mapping
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from fyralis.app.bounded_ingestion_http import (
    BoundedIngestionHttpServer,
    CompleteHeadersRequestHandler,
)
from fyralis.app.jira_byoc_broker import JiraBrokerError, JiraByocBroker


def _unique(pairs):  # type: ignore[no-untyped-def]
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


class JiraBrokerHttpApp:
    def __init__(self, broker: JiraByocBroker) -> None:
        self._broker = broker

    def handle(
        self, method: str, path: str, headers: Mapping[str, str], body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        response_headers = {
            "Cache-Control": "no-store",
            "Content-Type": "application/json",
            "Referrer-Policy": "no-referrer",
        }
        try:
            parsed = urlsplit(path)
            if method == "GET" and parsed.path == "/readyz" and not parsed.query:
                ready = self._broker.ready()
                return (
                    (200 if ready else 503),
                    response_headers,
                    json.dumps({"ready": ready}).encode(),
                )
            if method == "GET" and parsed.path == "/healthz" and not parsed.query:
                return 200, response_headers, b'{"status":"available"}'
            if method == "GET" and parsed.path == "/oauth/jira/callback":
                query = parse_qs(parsed.query, strict_parsing=True)
                if set(query) not in [{"state", "code"}, {"state", "error"}] or any(
                    len(v) != 1 for v in query.values()
                ):
                    raise JiraBrokerError("invalid_state")
                location = self._broker.callback(
                    state_token=query["state"][0],
                    code=query.get("code", [""])[0],
                    denied="error" in query,
                )
                return 303, {**response_headers, "Location": location}, b""
            if method != "POST" or parsed.query or len(body) > 16384 or headers.get("origin"):
                raise JiraBrokerError("invalid_request")
            if headers.get("content-type") != "application/json":
                raise JiraBrokerError("invalid_request")
            bearer = headers.get("authorization", "")
            if not bearer.startswith("Bearer ") or len(bearer) > 4096:
                raise JiraBrokerError("unauthorized")
            enrollment = self._broker.authenticate(
                headers.get("x-fyralis-deployment", ""), bearer[7:]
            )
            payload = json.loads(body, object_pairs_hook=_unique)
            if not isinstance(payload, dict):
                raise JiraBrokerError("invalid_request")
            fields = {
                "/v1/jira/begin": {"generation", "return_state", "challenge"},
                "/v1/jira/redeem": {"generation", "code", "verifier"},
                "/v1/jira/token": {"generation", "grant_id", "known_revision", "force_refresh"},
                "/v1/jira/retire": {"generation"},
            }
            if parsed.path not in fields or set(payload) != fields[parsed.path]:
                raise JiraBrokerError("invalid_request")
            action = getattr(self._broker, parsed.path.rsplit("/", 1)[1])
            result = action(enrollment, **payload)
            return 200, response_headers, json.dumps(result or {}).encode()
        except JiraBrokerError as error:
            status = (
                401
                if error.code == "unauthorized"
                else 409
                if error.code == "refresh_pending"
                else 400
            )
            return status, response_headers, json.dumps({"error": error.code}).encode()
        except (ValueError, TypeError, KeyError, AttributeError):
            return 400, response_headers, b'{"error":"invalid_request"}'
        except Exception:
            # Provider/network/store exceptions may contain credentials; never echo or log them.
            return 503, response_headers, b'{"error":"temporarily_unavailable"}'


def jira_broker_http_server(
    app: JiraBrokerHttpApp, address: tuple[str, int], *, tls_context: ssl.SSLContext | None = None
) -> ThreadingHTTPServer:
    if not ipaddress.ip_address(address[0]).is_loopback and tls_context is None:
        raise ValueError("Nonloopback authorization service requires TLS")

    class Handler(CompleteHeadersRequestHandler):
        def do_GET(self) -> None:
            self._handle()

        def do_POST(self) -> None:
            self._handle()

        def _handle(self) -> None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 0 or length > 16384:
                    self.send_error(413)
                    return
                body = self.rfile.read(length)
                if len(body) != length:
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Cache-Control", "no-store")
                    feedback = b'{"error":"incomplete_body","action":"resend the complete request"}'
                    self.send_header("Content-Length", str(len(feedback)))
                    self.end_headers()
                    self.wfile.write(feedback)
                    return
                server.finish_admission()
                self.connection.settimeout(30)
                status, headers, body = app.handle(
                    self.command,
                    self.path,
                    {k.lower(): v for k, v in self.headers.items()},
                    body,
                )
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (ValueError, ConnectionError):
                self.close_connection = True

        def log_message(self, format: str, *args: object) -> None:
            pass  # No callback codes, enrollment bearer or request bodies in access logs.

    server = BoundedIngestionHttpServer(address, Handler, tls_context)
    return server
