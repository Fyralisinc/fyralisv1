"""Minimal authenticated operator UI for source onboarding.

The composition root supplies a controller whose views are safe for operator display. This
boundary deliberately knows nothing about provider credentials, persistence, OAuth or ingestion.
"""

from __future__ import annotations

import html
import ipaddress
import logging
import secrets
import threading
from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Protocol
from urllib.parse import parse_qs, quote, unquote, urlsplit

from pydantic import SecretStr

_MAX_BODY_BYTES = 65_536
_COOKIE_NAME = "fyralis_source_admin_session"
_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class SourceCardView:
    """Display-safe source summary supplied by the composition layer."""

    key: str
    name: str
    status: str
    summary: str = ""


@dataclass(frozen=True)
class SourceDetailView:
    """Display-safe source detail; values must never contain raw credentials."""

    key: str
    name: str
    status: str
    prerequisites: tuple[str, ...]
    current_step: str
    next_action: str
    generation: int
    actions: tuple[str, ...] = ()
    authorization_ownership: str | None = None
    official_documentation_url: str | None = None


class SourceOnboardingAdminController(Protocol):
    def list_sources(self) -> tuple[SourceCardView, ...]: ...

    def get_source(self, source_key: str) -> SourceDetailView | None: ...

    def apply_action(self, *, source_key: str, generation: int, action: str) -> None: ...


class SourceOnboardingMountedApp(Protocol):
    """Source-owned setup UI mounted behind the hub's authenticated session."""

    def allows_unauthenticated(self, method: str, path: str) -> bool: ...

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse: ...


@dataclass(frozen=True)
class SourceOnboardingAdminHttpResponse:
    status: int
    headers: dict[str, str] = field(repr=False)
    body: bytes = field(repr=False)


class SourceOnboardingAdminHttpApp:
    """Cookie-authenticated, CSRF-protected operator Sources hub."""

    def __init__(
        self,
        controller: SourceOnboardingAdminController,
        *,
        bootstrap_token: SecretStr,
        origin: str | None = None,
        secure_cookie: bool = True,
        token_factory: Callable[[], str] | None = None,
        mounted_apps: Mapping[str, SourceOnboardingMountedApp] | None = None,
    ) -> None:
        self._controller = controller
        self._bootstrap_token = bootstrap_token
        self._origin = origin.rstrip("/") if origin is not None else None
        self._secure_cookie = secure_cookie
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._mounted_apps = dict(mounted_apps or {})
        self._source_locks = {key: threading.Lock() for key in self._mounted_apps}
        self._sessions: dict[str, str] = {}
        self._bootstrap_token_available = True
        self._session_lock = threading.Lock()

    def handle(
        self,
        method: str,
        target: str,
        headers: Mapping[str, str],
        body: bytes,
    ) -> SourceOnboardingAdminHttpResponse:
        path = urlsplit(target).path
        mounted = self._mounted_route(path)
        source_key = (
            mounted[0]
            if mounted is not None
            else self._oauth_callback_alias(path) or self._detail_key(path)
        )
        if path == "/sources/action" and len(body) <= _MAX_BODY_BYTES:
            form = self._form(body)
            source_key = self._one(form, "source_key") if form is not None else None
        keys = sorted(self._source_locks) if path == "/sources" else [source_key]
        with ExitStack() as locks:
            for key in keys:
                if key is not None and key in self._source_locks:
                    locks.enter_context(self._source_locks[key])
            return self._handle(method, target, headers, body)

    def _handle(
        self,
        method: str,
        target: str,
        headers: Mapping[str, str],
        body: bytes,
    ) -> SourceOnboardingAdminHttpResponse:
        method = method.upper()
        request_headers = {name.lower(): value for name, value in headers.items()}
        parsed = urlsplit(target)

        if parsed.path == "/healthz":
            if method != "GET":
                return self._method_not_allowed("GET")
            return self._response(200, b"ok\n", content_type="text/plain; charset=utf-8")

        if parsed.path == "/session":
            if method != "POST":
                return self._method_not_allowed("POST")
            if parsed.query:
                return self._response(400, b"bootstrap query parameters are not accepted\n")
            return self._bootstrap(request_headers, body)

        oauth_alias = self._oauth_callback_alias(parsed.path)
        if oauth_alias is not None:
            if method != "GET":
                return self._method_not_allowed("GET")
            source_app = self._mounted_apps.get(oauth_alias)
            callback_target = "/oauth/callback"
            if parsed.query:
                callback_target = f"{callback_target}?{parsed.query}"
            if source_app is None or not source_app.allows_unauthenticated(method, callback_target):
                return self._response(404, b"source callback route not found\n")
            try:
                return self._secure_mounted_response(
                    source_app.handle(
                        method,
                        callback_target,
                        request_headers,
                        body,
                        csrf_token="",
                    )
                )
            except Exception:
                return self._response(400, b"source callback failed safely\n")

        mounted = self._mounted_route(parsed.path)
        mounted_target = None
        if mounted is not None:
            mounted_target = mounted[1]
            if parsed.query:
                mounted_target = f"{mounted_target}?{parsed.query}"

        session = self._session(request_headers)
        if parsed.path == "/" and method == "GET":
            if session is not None:
                return self._redirect("/sources")
            return self._html(200, self._login_page())
        if session is None:
            if method == "GET":
                return self._html(
                    401,
                    self._page(
                        "Sign in to source setup",
                        "<h1>Operator authentication required</h1>"
                        '<p><a href="/">Sign in to Fyralis source setup</a> with the '
                        "operator bootstrap token supplied by your deployment administrator.</p>",
                    ),
                )
            return self._response(401, b"operator authentication required\n")

        if parsed.path == "/sources":
            if method != "GET":
                return self._method_not_allowed("GET")
            try:
                return self._html(200, self._sources_page(self._controller.list_sources()))
            except Exception:
                return self._response(500, b"source catalog unavailable\n")

        if parsed.path == "/sources/action":
            if method != "POST":
                return self._method_not_allowed("POST")
            return self._action(request_headers, body, csrf_token=session)

        if mounted is not None and mounted_target is not None:
            source_key, _mounted_path = mounted
            source_app = self._mounted_apps.get(source_key)
            if source_app is None:
                return self._response(404, b"source setup route not found\n")
            try:
                source = self._controller.get_source(source_key)
                if source is None:
                    return self._response(404, b"source not found\n")
                return self._secure_mounted_response(
                    source_app.handle(
                        method,
                        mounted_target,
                        request_headers,
                        body,
                        csrf_token=session,
                    )
                )
            except Exception as error:
                _LOGGER.warning(
                    "mounted source setup failed source=%s path=%s error_type=%s",
                    source_key,
                    _mounted_path,
                    type(error).__name__,
                )
                return self._response(500, b"source setup unavailable\n")

        detail_key = self._detail_key(parsed.path)
        if detail_key is not None:
            if method != "GET":
                return self._method_not_allowed("GET")
            try:
                source = self._controller.get_source(detail_key)
            except Exception:
                return self._response(500, b"source detail unavailable\n")
            if source is None:
                return self._response(404, b"source not found\n")
            return self._html(
                200,
                self._source_page(
                    source,
                    session,
                    setup_mounted=source.key in self._mounted_apps,
                ),
            )

        return self._response(404, b"not found\n")

    def _bootstrap(
        self, headers: Mapping[str, str], body: bytes
    ) -> SourceOnboardingAdminHttpResponse:
        if not self._is_form(headers):
            return self._response(415, b"form content type required\n")
        if len(body) > _MAX_BODY_BYTES:
            return self._response(413, b"bootstrap request exceeded byte bound\n")
        form = self._form(body)
        if form is None or set(form) != {"token"}:
            return self._response(400, b"invalid bootstrap request\n")
        supplied = self._one(form, "token")
        expected = self._bootstrap_token.get_secret_value()
        with self._session_lock:
            if (
                not self._bootstrap_token_available
                or supplied is None
                or not secrets.compare_digest(supplied, expected)
            ):
                return self._response(401, b"operator authentication required\n")
            session_token, csrf_token = self._token_factory(), self._token_factory()
            if not session_token or not csrf_token:
                return self._response(500, b"could not create operator session\n")
            self._bootstrap_token_available = False
            self._bootstrap_token = SecretStr("")
            self._sessions[session_token] = csrf_token
        response = self._redirect("/sources")
        secure = "; Secure" if self._secure_cookie else ""
        response.headers["Set-Cookie"] = (
            f"{_COOKIE_NAME}={session_token}; Path=/; HttpOnly; SameSite=Lax{secure}"
        )
        return response

    def _action(
        self,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        if self._origin is not None and headers.get("origin") != self._origin:
            return self._response(403, b"request origin rejected\n")
        if not self._is_form(headers):
            return self._response(415, b"form content type required\n")
        if len(body) > _MAX_BODY_BYTES:
            return self._response(413, b"source action exceeded byte bound\n")
        form = self._form(body)
        if form is None or set(form) != {"csrf_token", "source_key", "generation", "action"}:
            return self._response(400, b"invalid source action\n")
        supplied_csrf = self._one(form, "csrf_token")
        if supplied_csrf is None or not secrets.compare_digest(supplied_csrf, csrf_token):
            return self._response(403, b"csrf token required\n")
        source_key = self._one(form, "source_key")
        action = self._one(form, "action")
        generation_text = self._one(form, "generation")
        if source_key is None or action is None or generation_text is None:
            return self._response(400, b"invalid source action\n")
        try:
            generation = int(generation_text)
        except ValueError:
            return self._response(400, b"invalid source action\n")
        if generation < 1:
            return self._response(400, b"invalid source action\n")
        try:
            self._controller.apply_action(
                source_key=source_key,
                generation=generation,
                action=action,
            )
        except (KeyError, PermissionError, ValueError):
            return self._response(409, b"source action rejected\n")
        except Exception:
            return self._response(500, b"source action unavailable\n")
        return self._redirect(f"/sources/{quote(source_key, safe='')}")

    def _session(self, headers: Mapping[str, str]) -> str | None:
        cookies: dict[str, str] = {}
        for item in headers.get("cookie", "").split(";"):
            name, separator, value = item.strip().partition("=")
            if separator:
                cookies[name] = value
        token = cookies.get(_COOKIE_NAME, "")
        if not token:
            return None
        with self._session_lock:
            return self._sessions.get(token)

    @staticmethod
    def _detail_key(path: str) -> str | None:
        prefix = "/sources/"
        if not path.startswith(prefix):
            return None
        encoded = path[len(prefix) :]
        if not encoded or "/" in encoded:
            return None
        key = unquote(encoded)
        return key if key and "/" not in key else None

    @staticmethod
    def _mounted_route(path: str) -> tuple[str, str] | None:
        prefix = "/sources/"
        if not path.startswith(prefix):
            return None
        remainder = path[len(prefix) :]
        encoded_key, separator, mounted_path = remainder.partition("/setup")
        if not separator or not encoded_key or "/" in encoded_key:
            return None
        if mounted_path and not mounted_path.startswith("/"):
            return None
        key = unquote(encoded_key)
        if not key or "/" in key:
            return None
        return key, mounted_path or "/"

    @staticmethod
    def _oauth_callback_alias(path: str) -> str | None:
        aliases = {
            "/oauth/jira/callback": "jira",
            "/oauth/miro/callback": "miro",
            "/oauth/slack/callback": "slack",
            "/oauth/notion/callback": "notion",
        }
        return aliases.get(path)

    @staticmethod
    def _is_form(headers: Mapping[str, str]) -> bool:
        content_type = headers.get("content-type", "").partition(";")[0].strip().lower()
        return content_type == _FORM_CONTENT_TYPE

    @staticmethod
    def _form(body: bytes) -> dict[str, list[str]] | None:
        if len(body) > _MAX_BODY_BYTES:
            return None
        try:
            return parse_qs(
                body.decode("utf-8"),
                keep_blank_values=False,
                strict_parsing=True,
                max_num_fields=16,
            )
        except (UnicodeDecodeError, ValueError):
            return None

    @staticmethod
    def _one(form: Mapping[str, list[str]], name: str) -> str | None:
        values = form.get(name, [])
        if len(values) != 1 or not values[0] or len(values[0]) > 4096:
            return None
        return values[0]

    def _sources_page(self, sources: tuple[SourceCardView, ...]) -> str:
        cards = []
        connected = 0
        available = 0
        for source in sources:
            key = html.escape(quote(source.key, safe=""), quote=True)
            name = html.escape(source.name, quote=True)
            detail = self._controller.get_source(source.key)
            prerequisites = ""
            if detail is not None:
                items = (
                    "".join(f"<li>{html.escape(item)}</li>" for item in detail.prerequisites)
                    or "<li>None</li>"
                )
                prerequisites = f"<h3>Prerequisites</h3><ul>{items}</ul>"
            if source.key in self._mounted_apps and detail is not None:
                available += 1
                status = source.status.casefold()
                if status == "needs setup":
                    action = "Connect"
                elif status in {"initial sync", "healthy"}:
                    action = "View connection"
                elif status in {"paused", "action required", "disconnected"}:
                    action = "Review connection"
                else:
                    action = "Continue setup"
                setup = (
                    f'<a class="button" href="/sources/{key}/setup" '
                    f'aria-label="{action}: {name}">{action}</a>'
                )
            else:
                setup = '<p class="availability">Setup is unavailable in this server.</p>'
            if source.status.casefold() in {"initial sync", "healthy"}:
                connected += 1
            cards.append(
                '<article class="card">'
                f'<h2><a href="/sources/{key}">{name}</a></h2>'
                f'<p class="status">Status: {html.escape(source.status)}</p>'
                f"<p>{html.escape(source.summary)}</p>"
                f"{prerequisites}{setup}"
                "</article>"
            )
        content = (
            '<div class="source-grid">' + "".join(cards) + "</div>"
            if cards
            else "<p>No sources are configured.</p>"
        )
        return self._page(
            "Sources",
            "<h1>Sources</h1>"
            "<p>Connect a source or continue its setup. Each connection requires verified "
            "authority, explicit scope, a bounded canary and explicit activation.</p>"
            f'<p class="inventory"><strong>{len(sources)} source families</strong> · '
            f"{available} available to configure · {connected} active or syncing</p>"
            f"{content}",
        )

    @staticmethod
    def _login_page() -> str:
        return SourceOnboardingAdminHttpApp._page(
            "Operator sign in",
            "<h1>Fyralis source setup</h1><p>Enter the one-time operator bootstrap token.</p>"
            '<form method="post" action="/session">'
            '<label>Bootstrap token <input type="password" name="token" '
            'autocomplete="one-time-code" required></label> '
            '<button type="submit">Open Sources</button></form>',
        )

    @staticmethod
    def _source_page(
        source: SourceDetailView,
        csrf_token: str,
        *,
        setup_mounted: bool = False,
    ) -> str:
        prerequisites = (
            "".join(f"<li>{html.escape(item)}</li>" for item in source.prerequisites)
            or "<li>None</li>"
        )
        provider_help = ""
        if source.official_documentation_url is not None:
            provider_help = (
                '<p><a href="'
                + html.escape(source.official_documentation_url, quote=True)
                + '" target="_blank" rel="noopener noreferrer">Open official provider '
                "documentation</a></p>"
            )
        ownership = (
            ""
            if source.authorization_ownership is None
            else "<p>Authorization ownership: <b>"
            + html.escape(source.authorization_ownership.replace("_", " "))
            + "</b>.</p>"
        )
        fields = (
            f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_token, quote=True)}">'
            f'<input type="hidden" name="source_key" value="{html.escape(source.key, quote=True)}">'
            f'<input type="hidden" name="generation" value="{source.generation}">'
        )
        actions = "".join(
            '<form method="post" action="/sources/action">'
            f"{fields}"
            f'<input type="hidden" name="action" value="{html.escape(action, quote=True)}">'
            f'<button type="submit">{html.escape(action)}</button></form>'
            for action in source.actions
        )
        encoded_key = html.escape(quote(source.key, safe=""), quote=True)
        setup = (
            f'<p><a class="button" href="/sources/{encoded_key}/setup">Continue setup</a></p>'
            if setup_mounted
            else ""
        )
        content = (
            '<p><a href="/sources">All sources</a></p>'
            f"<h1>{html.escape(source.name)}</h1>"
            f'<p class="status">{html.escape(source.status)}</p>'
            f"{ownership}<h2>Prerequisites</h2><ul>{prerequisites}</ul>{provider_help}"
            f"<h2>Current step</h2><p>{html.escape(source.current_step)}</p>"
            f"<h2>Next action</h2><p>{html.escape(source.next_action)}</p>"
            f"{setup}{actions}"
        )
        return SourceOnboardingAdminHttpApp._page(source.name, content)

    @staticmethod
    def _page(title: str, content: str) -> str:
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Fyralis · {html.escape(title)}</title>"
            "<style>body{font:16px/1.5 system-ui;max-width:1040px;margin:40px auto;"
            "padding:0 20px;color:#172333;background:#f8fafc;overflow-wrap:anywhere}"
            "a{color:#174ca0}h1,h2,h3{line-height:1.25}h3{font-size:1rem}"
            ".source-grid{display:grid;grid-template-columns:repeat(auto-fit,"
            "minmax(min(100%,300px),1fr));gap:20px}"
            ".card{border:1px solid #cbd5e1;border-radius:12px;padding:20px;background:#fff}"
            ".card h2{margin-top:0}.card ul{padding-left:20px}"
            ".inventory{padding:12px 16px;border-radius:8px;background:#e8f0fe}"
            ".status{font-weight:700}form{display:inline-block;margin:8px 8px 8px 0}"
            "button,.button{display:inline-block;padding:10px 16px;min-height:24px;"
            "border:1px solid #174ca0;border-radius:6px;font:inherit}"
            ".button{background:#174ca0;color:#fff;text-decoration:none}"
            ":focus-visible{outline:3px solid #a64b00;outline-offset:4px}"
            "input{max-width:100%;box-sizing:border-box;font:inherit}"
            "</style></head>"
            f"<body><main>{content}</main></body></html>"
        )

    @classmethod
    def _html(cls, status: int, value: str) -> SourceOnboardingAdminHttpResponse:
        return cls._response(status, value.encode(), content_type="text/html; charset=utf-8")

    @staticmethod
    def _redirect(location: str) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            303,
            SourceOnboardingAdminHttpApp._headers() | {"Location": location},
            b"",
        )

    @staticmethod
    def _method_not_allowed(allow: str) -> SourceOnboardingAdminHttpResponse:
        response = SourceOnboardingAdminHttpApp._response(405, b"method not allowed\n")
        response.headers["Allow"] = allow
        return response

    @staticmethod
    def _response(
        status: int,
        body: bytes,
        *,
        content_type: str = "text/plain; charset=utf-8",
    ) -> SourceOnboardingAdminHttpResponse:
        return SourceOnboardingAdminHttpResponse(
            status,
            SourceOnboardingAdminHttpApp._headers() | {"Content-Type": content_type},
            body,
        )

    @staticmethod
    def _headers() -> dict[str, str]:
        return {
            "Cache-Control": "no-store",
            "Content-Security-Policy": (
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                "frame-ancestors 'none'"
            ),
            "Referrer-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        }

    @classmethod
    def _secure_mounted_response(
        cls, response: SourceOnboardingAdminHttpResponse
    ) -> SourceOnboardingAdminHttpResponse:
        """Apply the hub's security and visual shell to every source-owned response."""

        mounted_headers = dict(response.headers)
        provider_form_origin = mounted_headers.pop("X-Fyralis-Form-Action", None)
        security_headers = cls._headers()
        if provider_form_origin == "https://github.com":
            security_headers["Content-Security-Policy"] = (
                "default-src 'none'; style-src 'unsafe-inline'; "
                "form-action 'self' https://github.com; frame-ancestors 'none'"
            )
        headers = mounted_headers | security_headers
        content_type = response.headers.get("Content-Type", "").partition(";")[0].strip().lower()
        body = response.body
        if content_type == "text/html" and b"</head>" in body:
            style = (
                b"<style>body{font:16px/1.5 system-ui;max-width:880px;margin:40px auto;"
                b"padding:0 20px;color:#172333;background:#f8fafc;overflow-wrap:anywhere}"
                b"main,article,.service{background:#fff;border:1px solid #cbd5e1;"
                b"border-radius:12px;padding:20px}h1,h2,h3{line-height:1.25}a{color:#174ca0}"
                b"form{display:grid;gap:14px;max-width:680px;margin:20px 0}label{display:grid;"
                b"gap:6px;font-weight:600}input,select,button{box-sizing:border-box;max-width:100%;"
                b"padding:10px 12px;font:inherit;border:1px solid #94a3b8;border-radius:6px}"
                b"button{width:max-content;background:#174ca0;color:#fff;border-color:#174ca0;"
                b"cursor:pointer}.resource{display:flex;align-items:center;gap:10px;font-weight:400}"
                b".resource input{width:auto}.grid{display:grid;grid-template-columns:"
                b"repeat(auto-fit,minmax(min(100%,240px),1fr));gap:16px}.status{font-weight:700}"
                b".error{padding:12px;border-left:4px solid #b42318;background:#fef3f2}"
                b":focus-visible{outline:3px solid #a64b00;outline-offset:3px}</style>"
            )
            body = body.replace(b"</head>", style + b"</head>", 1)
        return SourceOnboardingAdminHttpResponse(response.status, headers, body)


def build_source_onboarding_admin_server(
    application: SourceOnboardingAdminHttpApp,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    allow_non_loopback: bool = False,
) -> ThreadingHTTPServer:
    """Build the operator server; non-loopback binding requires explicit TLS composition."""

    try:
        address = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError("source onboarding admin must bind to a literal loopback IP") from error
    if not address.is_loopback and not allow_non_loopback:
        raise ValueError("source onboarding admin must bind to a literal loopback IP")
    if not 0 <= port <= 65_535:
        raise ValueError("source onboarding admin port is invalid")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._respond(b"")

        def do_POST(self) -> None:
            raw_length = self.headers.get("Content-Length", "")
            if not raw_length.isascii() or not raw_length.isdigit():
                self._send(application._response(400, b"invalid content length\n"))
                return
            length = int(raw_length)
            if length > _MAX_BODY_BYTES:
                self._send(application._response(413, b"request exceeded byte bound\n"))
                return
            self._respond(self.rfile.read(length))

        def do_DELETE(self) -> None:
            self._respond(b"")

        def do_PATCH(self) -> None:
            self._respond(b"")

        def do_PUT(self) -> None:
            self._respond(b"")

        def _respond(self, body: bytes) -> None:
            response = application.handle(self.command, self.path, dict(self.headers), body)
            self._send(response)

        def _send(self, response: SourceOnboardingAdminHttpResponse) -> None:
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


__all__ = [
    "SourceCardView",
    "SourceDetailView",
    "SourceOnboardingAdminController",
    "SourceOnboardingAdminHttpApp",
    "SourceOnboardingAdminHttpResponse",
    "build_source_onboarding_admin_server",
]
