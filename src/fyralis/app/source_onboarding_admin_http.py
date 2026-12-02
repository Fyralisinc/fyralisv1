"""Minimal authenticated operator UI for source onboarding.

The composition root supplies a controller whose views are safe for operator display. This
boundary deliberately knows nothing about provider credentials, persistence, OAuth or ingestion.
"""

from __future__ import annotations

import html
import ipaddress
import logging
import secrets
import socket
import ssl
import threading
import time
from collections.abc import Callable, Mapping
from contextlib import ExitStack, suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Protocol
from urllib.parse import parse_qs, quote, unquote, urlsplit

from pydantic import SecretStr

from fyralis.app.source_admin_password import SourceAdminPasswordVerifier
from fyralis.app.source_onboarding_styles import SOURCE_ONBOARDING_CSS
from fyralis.app.source_sync_progress import SourceSyncProgress

_MAX_BODY_BYTES = 65_536
_MAX_CONNECTIONS = 8
_ADMISSION_SECONDS = 10.0
_COOKIE_NAME = "fyralis_source_admin_session"
_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
_LOGGER = logging.getLogger(__name__)


@dataclass
class _OperatorSession:
    csrf_token: str = field(repr=False)
    created_at: float
    last_used_at: float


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
    sync_progress: tuple[tuple[str, SourceSyncProgress | None], ...] = ()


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
        bootstrap_token: SecretStr | None = None,
        password_hash: SecretStr | None = None,
        origin: str | None = None,
        secure_cookie: bool = True,
        token_factory: Callable[[], str] | None = None,
        mounted_apps: Mapping[str, SourceOnboardingMountedApp] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._controller = controller
        if (bootstrap_token is None) == (password_hash is None):
            raise ValueError("configure exactly one operator authentication method")
        if password_hash is not None and (
            origin is None or urlsplit(origin).scheme != "https" or not secure_cookie
        ):
            raise ValueError("operator password authentication requires origin and Secure cookies")
        self._password_verifier = (
            SourceAdminPasswordVerifier(password_hash) if password_hash is not None else None
        )
        self._bootstrap_token = bootstrap_token or SecretStr("")
        self._origin = origin.rstrip("/") if origin is not None else None
        self._secure_cookie = secure_cookie
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._mounted_apps = dict(mounted_apps or {})
        self._source_locks = {key: threading.Lock() for key in self._mounted_apps}
        self._sessions: dict[str, _OperatorSession] = {}
        self._bootstrap_token_available = True
        self._session_lock = threading.Lock()
        self._monotonic = monotonic
        self._login_window_started = monotonic()
        self._login_attempts = 0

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
                        + (
                            "operator password."
                            if self._password_verifier is not None
                            else "operator bootstrap token supplied by your deployment administrator."
                        )
                        + "</p>",
                    ),
                )
            return self._response(401, b"operator authentication required\n")

        if (
            self._password_verifier is not None
            and method not in {"GET", "HEAD"}
            and request_headers.get("origin") != self._origin
        ):
            return self._response(403, b"request origin rejected\n")

        if parsed.path == "/session/logout":
            if method != "POST":
                return self._method_not_allowed("POST")
            if parsed.query or not self._is_form(request_headers) or len(body) > _MAX_BODY_BYTES:
                return self._response(400, b"invalid logout request\n")
            if self._origin is not None and request_headers.get("origin") != self._origin:
                return self._response(403, b"request origin rejected\n")
            form = self._form(body)
            supplied = self._one(form, "csrf_token") if form is not None else None
            if (
                form is None
                or set(form) != {"csrf_token"}
                or supplied is None
                or not secrets.compare_digest(supplied, session)
            ):
                return self._response(403, b"csrf token required\n")
            with self._session_lock:
                self._sessions.clear()
            _LOGGER.info("source operator sessions revoked by logout")
            response = self._redirect("/")
            response.headers["Set-Cookie"] = (
                f"{_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0"
                + ("; Secure" if self._secure_cookie else "")
            )
            return response

        if parsed.path == "/session/settings" and method == "GET":
            return self._html(
                200,
                self._page(
                    "Operator session",
                    "<h1>Operator session</h1>"
                    '<form method="post" action="/session/logout">'
                    f'<input type="hidden" name="csrf_token" value="{html.escape(session, quote=True)}">'
                    '<button type="submit">Sign out and revoke operator sessions</button></form>',
                ),
            )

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
                if source.authorization_ownership == "externally_unsupported":
                    return self._html(
                        403,
                        self._page(
                            "Source not supported",
                            f"<h1>{html.escape(source.name)} is not supported</h1>"
                            "<p>This source is unavailable for design-partner connection. "
                            "No credential, device linking or activation is offered.</p>"
                            '<p><a href="/sources">Return to Sources</a></p>',
                        ),
                    )
                response = source_app.handle(
                    method, mounted_target, request_headers, body, csrf_token=session
                )
                if method == "POST" and response.headers.get("Content-Type", "").startswith(
                    "text/html"
                ):
                    try:
                        source = self._controller.get_source(source_key)
                    except Exception:
                        # Optional progress must not turn acknowledged custody into
                        # a failed save or display a stale pre-action lifecycle.
                        source = None
                return self._secure_mounted_response(response, source=source)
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
        field_name = "password" if self._password_verifier is not None else "token"
        if self._password_verifier is not None and headers.get("origin") != self._origin:
            return self._response(403, b"request origin rejected\n")
        form = self._form(body)
        if form is None or set(form) != {field_name}:
            return self._response(400, b"invalid bootstrap request\n")
        supplied = self._one(form, field_name)
        expected = self._bootstrap_token.get_secret_value()
        with self._session_lock:
            now = self._monotonic()
            if now - self._login_window_started >= 60:
                self._login_attempts = 0
                self._login_window_started = now
            if self._login_attempts >= 5:
                response = self._response(429, b"too many login attempts; retry shortly\n")
                response.headers["Retry-After"] = "60"
                return response
            self._login_attempts += 1
            authenticated = (
                self._password_verifier.verify(supplied)
                if self._password_verifier is not None and supplied is not None
                else self._bootstrap_token_available
                and supplied is not None
                and secrets.compare_digest(supplied, expected)
            )
            if not authenticated:
                _LOGGER.info("source operator login rejected")
                if self._password_verifier is not None:
                    return self._html(
                        401,
                        self._page(
                            "Sign in failed",
                            "<h1>Operator sign in failed</h1><p>Check the operator password and "
                            '<a href="/">try signing in again</a>. Contact your deployment '
                            "administrator if the credential was rotated.</p>",
                        ),
                    )
                return self._response(401, b"operator authentication required\n")
            session_token, csrf_token = self._token_factory(), self._token_factory()
            if not session_token or not csrf_token:
                return self._response(500, b"could not create operator session\n")
            self._bootstrap_token_available = False
            self._bootstrap_token = SecretStr("")
            self._sessions.clear()
            self._sessions[session_token] = _OperatorSession(csrf_token, now, now)
        _LOGGER.info("source operator login accepted; previous sessions revoked")
        response = self._redirect("/sources")
        secure = "; Secure" if self._secure_cookie else ""
        response.headers["Set-Cookie"] = (
            f"{_COOKIE_NAME}={session_token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=28800{secure}"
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
            session = self._sessions.get(token)
            if session is None:
                return None
            now = self._monotonic()
            if now - session.created_at >= 28_800 or now - session.last_used_at >= 1_800:
                del self._sessions[token]
                _LOGGER.info("source operator session expired")
                return None
            session.last_used_at = now
            return session.csrf_token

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
            if detail is not None and detail.authorization_ownership == "externally_unsupported":
                setup = '<p class="availability">This provider is not supported for connection.</p>'
            elif source.key in self._mounted_apps and detail is not None:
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

    def _login_page(self) -> str:
        password_login = self._password_verifier is not None
        field_name = "password" if password_login else "token"
        label = "Operator password" if password_login else "Bootstrap token"
        instruction = (
            "Enter your deployment operator password."
            if password_login
            else "Enter the one-time operator bootstrap token."
        )
        return SourceOnboardingAdminHttpApp._page(
            "Operator sign in",
            f"<h1>Fyralis source setup</h1><p>{instruction}</p>"
            '<form method="post" action="/session">'
            f'<label>{label} <input type="password" name="{field_name}" '
            f'autocomplete="{"current-password" if password_login else "one-time-code"}" required></label> '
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
            if setup_mounted and source.authorization_ownership != "externally_unsupported"
            else ""
        )
        content = (
            '<p><a href="/sources">All sources</a></p>'
            f"<h1>{html.escape(source.name)}</h1>"
            f'<p class="status">{html.escape(source.status)}</p>'
            f"{ownership}<h2>Prerequisites</h2><ul>{prerequisites}</ul>{provider_help}"
            f"<h2>Current step</h2><p>{html.escape(source.current_step)}</p>"
            f"<h2>Next action</h2><p>{html.escape(source.next_action)}</p>"
            f"{SourceOnboardingAdminHttpApp._sync_status(source)}{setup}{actions}"
        )
        return SourceOnboardingAdminHttpApp._page(source.name, content)

    @staticmethod
    def _page(title: str, content: str) -> str:
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>Fyralis · {html.escape(title)}</title>"
            f"<style>{SOURCE_ONBOARDING_CSS}</style></head>"
            '<body><header class="app-header"><a class="brand" href="/sources">'
            '<span class="brand-mark" aria-hidden="true">F</span>Fyralis</a>'
            '<span class="app-label">Source connections</span>'
            '<a href="/session/settings">Operator session</a></header>'
            f'<main class="app-main">{content}</main></body></html>'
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

    @staticmethod
    def _sync_status(source: SourceDetailView) -> str:
        if not source.sync_progress:
            return ""
        rows = []
        for name, progress in source.sync_progress:
            if progress is None:
                detail = "No checkpoint summary available yet. Refresh to check worker progress."
            else:
                updated = (
                    progress.last_checkpoint_at.isoformat()
                    if progress.last_checkpoint_at is not None
                    else "Not recorded yet"
                )
                detail = (
                    f"Bounded backfill: {progress.backfill_completed} of "
                    f"{progress.backfill_resources} resource cycles complete. "
                    f"Live resources registered: {progress.live_resources}. "
                    f"Checkpoint advances: {progress.checkpoint_advances}. "
                    f"Last checkpoint update: {html.escape(updated)}."
                )
            rows.append(f"<li><b>{html.escape(name)}</b>: {detail}</li>")
            if progress is not None and progress.code is not None:
                code = progress.code
                updated = (
                    code.last_job_update_at.isoformat()
                    if code.last_job_update_at is not None
                    else "Not recorded yet"
                )
                rows.append(
                    "<li><b>GitHub code indexing</b>: "
                    f"Current snapshots: {code.repositories} repositories, "
                    f"{code.snapshot_files} files ({code.analyzed_files} analyzed), "
                    f"{code.chunks} chunks and {code.symbols} symbols. "
                    f"Complete vector indexes: {code.vector_repositories}. "
                    f"Code jobs: {code.queued_jobs} queued, {code.running_jobs} running, "
                    f"{code.failed_jobs} failed. "
                    f"Captures: {code.acquiring_captures} in progress, "
                    f"{code.failed_captures} failed; "
                    f"{code.saved_capture_steps} of {code.discovered_capture_steps} "
                    "discovered API steps saved. The inventory can still expand. "
                    f"Last job update: {html.escape(updated)}. "
                    "A running embedding job keeps the completed lexical index available; "
                    "vectors become available after the full index completes.</li>"
                )
        key = html.escape(quote(source.key, safe=""), quote=True)
        return (
            '<section aria-label="Ingestion progress"><h2>Ingestion progress</h2>'
            "<p>Activation starts the managed worker automatically for the approved scope. "
            "Paused or action-required sources need review before acquisition can continue. "
            "These are acquisition checkpoints, not normalized document counts or proof of "
            "webhook delivery. Live event setup depends on the provider.</p><ul>"
            + "".join(rows)
            + '</ul><p><a href="/sources/'
            + key
            + '">Refresh progress</a></p></section>'
        )

    @staticmethod
    def _setup_progress(source: SourceDetailView) -> str:
        labels = (
            "Provider setup & authorization",
            "Verify account",
            "Choose resources",
            "Preview sample",
            "Review & activate",
            "Connected",
        )
        current = {
            "needs setup": 0,
            "authorization ready": 1,
            "authority verified": 2,
            "scope selected": 3,
            "canary passed": 4,
            "ready to activate": 4,
            "initial sync": 5,
            "healthy": 5,
        }.get(source.status.casefold())
        steps = "".join(
            "<li"
            + (' class="completed"' if current is not None and index < current else "")
            + (' aria-current="step"' if index == current else "")
            + ">"
            + html.escape(label)
            + "</li>"
            for index, label in enumerate(labels)
        )
        ownership = html.escape(
            (source.authorization_ownership or "provider authorization").replace("_", " ")
        )
        documentation = ""
        if (
            source.official_documentation_url
            and urlsplit(source.official_documentation_url).scheme == "https"
        ):
            documentation = (
                '<a href="'
                + html.escape(source.official_documentation_url, quote=True)
                + '" target="_blank" rel="noopener noreferrer">Official setup documentation</a>'
            )
        return (
            '<section class="setup-progress" aria-label="Connection setup">'
            '<a class="brand" href="/sources"><span class="brand-mark" '
            'aria-hidden="true">F</span>Fyralis</a>'
            '<a class="back-link" href="/sources">&#8592; All sources</a>'
            '<a href="/session/settings">Operator session / sign out</a>'
            '<p class="eyebrow">' + html.escape(source.name) + " connection</p>"
            '<nav aria-label="Setup progress"><ol aria-label="Setup steps">' + steps + "</ol></nav>"
            '<div class="setup-context"><p>Authorization ownership: <b>' + ownership + "</b></p>"
            "<p><b>Current step:</b> " + html.escape(source.current_step) + "</p>"
            "<p><b>Next action:</b> "
            + html.escape(source.next_action)
            + "</p>"
            + documentation
            + "</div></section>"
        )

    @classmethod
    def _secure_mounted_response(
        cls,
        response: SourceOnboardingAdminHttpResponse,
        *,
        source: SourceDetailView | None = None,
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
            style = ("<style>" + SOURCE_ONBOARDING_CSS + "</style>").encode()
            body = body.replace(b"</head>", style + b"</head>", 1)
            if source is not None:
                shell = (
                    '<div class="onboarding-layout"><aside class="setup-sidebar">'
                    + cls._setup_progress(source)
                    + '</aside><div class="onboarding-workspace">'
                    '<header class="workspace-header"><span>Connections / '
                    + html.escape(source.name)
                    + '</span><span class="status-pill">'
                    + html.escape(source.status)
                    + '</span></header><div class="setup-content">'
                ).encode()
                body = body.replace(b"<body>", b"<body>" + shell, 1)
                body = body.replace(
                    b"</body>",
                    cls._sync_status(source).encode() + b"</div></div></div></body>",
                    1,
                )
        return SourceOnboardingAdminHttpResponse(response.status, headers, body)


class _BoundedOperatorServer(ThreadingHTTPServer):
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


def build_source_onboarding_admin_server(
    application: SourceOnboardingAdminHttpApp,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
    allow_non_loopback: bool = False,
    tls_context: ssl.SSLContext | None = None,
) -> ThreadingHTTPServer:
    """Build the operator server; non-loopback binding requires explicit TLS composition."""

    try:
        address = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError("source onboarding admin must bind to a literal loopback IP") from error
    if not address.is_loopback and not (allow_non_loopback and tls_context is not None):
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
            body = self.rfile.read(length)
            if len(body) != length:
                self._send(
                    application._response(
                        400, b"incomplete request body; resend the full request\n"
                    )
                )
                return
            self._respond(body)

        def do_DELETE(self) -> None:
            self._respond(b"")

        def do_PATCH(self) -> None:
            self._respond(b"")

        def do_PUT(self) -> None:
            self._respond(b"")

        def _respond(self, body: bytes) -> None:
            server.finish_admission()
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

    server = _BoundedOperatorServer((host, port), Handler, tls_context)
    return server


__all__ = [
    "SourceCardView",
    "SourceDetailView",
    "SourceOnboardingAdminController",
    "SourceOnboardingAdminHttpApp",
    "SourceOnboardingAdminHttpResponse",
    "build_source_onboarding_admin_server",
]
