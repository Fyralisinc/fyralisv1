import ipaddress
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from types import MappingProxyType

from fyralis.app.bounded_ingestion_http import (
    BoundedIngestionHttpServer,
    CompleteHeadersRequestHandler,
)


@dataclass(frozen=True)
class WebhookIngressRequestV1:
    path: str
    headers: Mapping[str, str]
    body: bytes


WebhookHandlerV1 = Callable[[WebhookIngressRequestV1], "WebhookIngressResponseV1 | None"]


@dataclass(frozen=True)
class WebhookRouteBindingV1:
    path: str
    handler: WebhookHandlerV1
    nonce_suffix: bool = False

    def __post_init__(self) -> None:
        if (
            not self.path.startswith("/")
            or self.path == "/"
            or "?" in self.path
            or "#" in self.path
            or not callable(self.handler)
            or type(self.nonce_suffix) is not bool
            or (self.nonce_suffix and not self.path.endswith("/"))
        ):
            raise ValueError("Webhook binding requires an absolute path and bounded handler route")


@dataclass(frozen=True)
class WebhookIngressLimitsV1:
    max_body_bytes: int = 1_048_576
    max_header_count: int = 64
    max_header_bytes: int = 16_384

    def __post_init__(self) -> None:
        if self.max_body_bytes < 1 or self.max_header_count < 1 or self.max_header_bytes < 1:
            raise ValueError("Webhook request bounds must be positive")


@dataclass(frozen=True)
class WebhookIngressResponseV1:
    status: int
    headers: Mapping[str, str]
    body: bytes = b""


_EMPTY_HEADERS: Mapping[str, str] = MappingProxyType(
    {"Cache-Control": "no-store", "Content-Length": "0"}
)


class WebhookIngressV1:
    """Exact routes by default, with explicit one-segment setup nonces when requested."""

    def __init__(
        self,
        bindings: Sequence[WebhookRouteBindingV1],
        *,
        limits: WebhookIngressLimitsV1 | None = None,
    ) -> None:
        routes: dict[str, WebhookHandlerV1] = {}
        nonce_routes: dict[str, WebhookHandlerV1] = {}
        for binding in bindings:
            if type(binding) is not WebhookRouteBindingV1:
                raise TypeError("Webhook bindings must be WebhookRouteBindingV1 values")
            if binding.path in routes or binding.path in nonce_routes:
                raise ValueError("Webhook paths must be unique")
            if binding.nonce_suffix:
                nonce_routes[binding.path] = binding.handler
            else:
                routes[binding.path] = binding.handler
        if not routes and not nonce_routes:
            raise ValueError("At least one webhook binding is required")
        self._routes = MappingProxyType(routes)
        self._nonce_routes = MappingProxyType(nonce_routes)
        self._limits = limits or WebhookIngressLimitsV1()

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
    ) -> WebhookIngressResponseV1:
        if type(method) is not str or type(path) is not str or type(body) is not bytes:
            return self._response(400)
        if len(body) > self._limits.max_body_bytes:
            return self._response(413)
        try:
            bounded_headers = self._bounded_headers(headers)
        except (AttributeError, TypeError, UnicodeEncodeError, ValueError):
            return self._response(431)
        if method != "POST":
            return self._response(405, allow_post=True)
        handler = self._routes.get(path)
        if handler is None:
            for prefix, candidate in self._nonce_routes.items():
                if path.startswith(prefix) and re.fullmatch(
                    r"[A-Za-z0-9_-]{1,1024}", path[len(prefix) :]
                ):
                    handler = candidate
                    break
        if handler is None:
            return self._response(404)
        request = WebhookIngressRequestV1(
            path=path,
            headers=bounded_headers,
            body=body,
        )
        try:
            response = handler(request)
        except Exception:
            return self._response(503)
        if response is not None:
            try:
                return self._handler_response(response)
            except (AttributeError, TypeError, UnicodeEncodeError, ValueError):
                return self._response(503)
        return self._response(204)

    def _handler_response(self, response: WebhookIngressResponseV1) -> WebhookIngressResponseV1:
        if type(response) is not WebhookIngressResponseV1 or not 200 <= response.status <= 299:
            raise ValueError("webhook handler response is invalid")
        if type(response.body) is not bytes or len(response.body) > self._limits.max_body_bytes:
            raise ValueError("webhook handler response body is invalid")
        headers = dict(self._bounded_headers(response.headers))
        folded = {name.casefold() for name in headers}
        if "content-length" in folded or "transfer-encoding" in folded:
            raise ValueError("webhook handler cannot control response framing")
        headers["Content-Length"] = str(len(response.body))
        headers.setdefault("Cache-Control", "no-store")
        return WebhookIngressResponseV1(
            status=response.status,
            headers=MappingProxyType(headers),
            body=response.body,
        )

    def _bounded_headers(self, headers: Mapping[str, str]) -> Mapping[str, str]:
        items = tuple(headers.items())
        if len(items) > self._limits.max_header_count:
            raise ValueError("too many headers")
        total_bytes = 0
        seen: set[str] = set()
        copied: dict[str, str] = {}
        for name, value in items:
            if type(name) is not str or type(value) is not str or not name:
                raise TypeError("malformed header")
            folded = name.casefold()
            if folded in seen:
                raise ValueError("duplicate header")
            seen.add(folded)
            total_bytes += len(name.encode("utf-8")) + len(value.encode("utf-8"))
            if total_bytes > self._limits.max_header_bytes:
                raise ValueError("headers too large")
            copied[name] = value
        return MappingProxyType(copied)

    @staticmethod
    def _response(status: int, *, allow_post: bool = False) -> WebhookIngressResponseV1:
        if allow_post:
            return WebhookIngressResponseV1(
                status=status,
                headers=MappingProxyType({**_EMPTY_HEADERS, "Allow": "POST"}),
            )
        return WebhookIngressResponseV1(status=status, headers=_EMPTY_HEADERS)


def build_webhook_ingress_server_v1(
    application: WebhookIngressV1,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    allow_non_loopback: bool = False,
) -> ThreadingHTTPServer:
    """Serve the bounded dispatcher on loopback or an explicitly approved wildcard listener."""

    try:
        address = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError("webhook ingress must bind to a literal loopback IP") from error
    if not address.is_loopback and (not allow_non_loopback or not address.is_unspecified):
        raise ValueError("webhook ingress requires loopback or an approved wildcard listener")
    if not 0 <= port <= 65_535:
        raise ValueError("webhook ingress port is invalid")

    class Handler(CompleteHeadersRequestHandler):
        def do_POST(self) -> None:
            headers = self._headers()
            if headers is None:
                self._send(application._response(431))
                return
            raw_length = headers.get("Content-Length", "")
            if not raw_length.isascii() or not raw_length.isdigit():
                self._send(application._response(400))
                return
            length = int(raw_length)
            if length > application._limits.max_body_bytes:
                self._send(application._response(413))
                return
            body = self.rfile.read(length)
            if len(body) != length:
                feedback = b"incomplete request body; resend the complete request\n"
                self._send(
                    WebhookIngressResponseV1(
                        status=400,
                        headers={
                            "Cache-Control": "no-store",
                            "Content-Type": "text/plain; charset=utf-8",
                            "Content-Length": str(len(feedback)),
                        },
                        body=feedback,
                    )
                )
                return
            self._dispatch(body, headers)

        def do_GET(self) -> None:
            self._dispatch(b"", self._headers())

        def do_DELETE(self) -> None:
            self._dispatch(b"", self._headers())

        def do_PATCH(self) -> None:
            self._dispatch(b"", self._headers())

        def do_PUT(self) -> None:
            self._dispatch(b"", self._headers())

        def _headers(self) -> dict[str, str] | None:
            values: dict[str, str] = {}
            seen: set[str] = set()
            for name, value in self.headers.items():
                folded = name.casefold()
                if folded in seen:
                    return None
                seen.add(folded)
                values[name] = value
            return values

        def _dispatch(self, body: bytes, headers: dict[str, str] | None) -> None:
            if headers is None:
                self._send(application._response(431))
                return
            server.finish_admission()
            self._send(application.handle(self.command, self.path, headers, body))

        def _send(self, response: WebhookIngressResponseV1) -> None:
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.end_headers()
            if response.body:
                self.wfile.write(response.body)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = BoundedIngestionHttpServer((host, port), Handler, None)
    return server


__all__ = [
    "WebhookIngressLimitsV1",
    "WebhookIngressRequestV1",
    "WebhookIngressResponseV1",
    "WebhookIngressV1",
    "WebhookRouteBindingV1",
    "build_webhook_ingress_server_v1",
]
