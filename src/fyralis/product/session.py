"""Browser session boundary for the bearer-authenticated product host."""

import json
import secrets
from collections.abc import Awaitable, Callable, Mapping
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr

from fyralis.foundation import Contract

SESSION_CONTRACT_VERSION: Literal["product-browser-session-v1"] = "product-browser-session-v1"


class BrowserIdentity(Contract):
    tenant_id: str = Field(min_length=1)
    principal_id: str = Field(min_length=1)
    actor_object_id: str | None = None
    policy_revision: str = Field(min_length=1)


class BrowserOption(Contract):
    object_id: str = Field(min_length=1)
    name: str


class BrowserSessionView(Contract):
    """Final browser metadata, including restrictions applied by an outer host."""

    schema_version: Literal["product-browser-session-v1"] = SESSION_CONTRACT_VERSION
    authenticated: Literal[True] = True
    csrf_token: str = Field(min_length=1)
    session_context: str = Field(min_length=1)
    context_required: bool = False
    identity: BrowserIdentity | None = None
    release_id: str | None = None
    company_name: str | None = Field(default=None, exclude_if=lambda value: value is None)
    reporting_timezone: str | None = Field(default=None, exclude_if=lambda value: value is None)
    actor_object_id: str | None = None
    operations: dict[str, bool] = Field(default_factory=dict)
    goal_owner_options: tuple[BrowserOption, ...] = ()
    capability_provider_options: tuple[BrowserOption, ...] = ()


_MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class ProductBrowserSessionApp:
    """Exchange an operator bearer once, then use an origin-bound HttpOnly session."""

    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        *,
        bearer_secret: SecretStr,
        origin: str,
        secure_cookie: bool = True,
        token_factory: Callable[[], str] | None = None,
        actor_object_id: str | None = None,
        operation_availability: Mapping[str, bool] | None = None,
        company_name: str | None = None,
        reporting_timezone: str | None = None,
        goal_owner_options: tuple[Mapping[str, str], ...] = (),
        direct_local_access: bool = False,
        capability_provider_options: tuple[Mapping[str, str], ...] = (),
        identity: BrowserIdentity | None = None,
        release_id: str | None = None,
        require_session_context: bool = False,
    ) -> None:
        self._app = app
        self._bearer = bearer_secret
        self._origin = origin.rstrip("/")
        if direct_local_access and (
            urlsplit(self._origin).scheme != "http"
            or urlsplit(self._origin).hostname not in {"127.0.0.1", "::1"}
        ):
            raise ValueError("Direct local access requires an HTTP loopback origin")
        self._direct_local_access = direct_local_access
        # Cookies share a hostname across ports; simultaneous local previews do not.
        self._cookie_name = (
            f"fyralis_session_{urlsplit(self._origin).port or 80}"
            if direct_local_access
            else "fyralis_session"
        )
        self._secure_cookie = secure_cookie
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._sessions: dict[str, str] = {}
        self._contexts: dict[str, str] = {}
        self._require_session_context = require_session_context
        self._identity = identity
        self._release_id = release_id
        self._metadata = (
            {
                "actor_object_id": actor_object_id,
                "operations": dict(operation_availability or {}),
                "company_name": company_name,
                "reporting_timezone": reporting_timezone,
                "goal_owner_options": tuple(dict(item) for item in goal_owner_options),
                **(
                    {
                        "capability_provider_options": tuple(
                            dict(item) for item in capability_provider_options
                        )
                    }
                    if capability_provider_options
                    else {}
                ),
            }
            if actor_object_id is not None or operation_availability is not None
            else {}
        )

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http":
            await self._app(scope, receive, send)
            return
        headers = self._headers(scope)
        path, method = str(scope.get("path", "")), str(scope.get("method", "GET")).upper()
        if path == "/session":
            if method == "POST":
                await self._bootstrap(headers, send)
            elif method == "GET":
                if self._direct_local_access and self._session(headers) is None:
                    client = scope.get("client")
                    if (
                        not client
                        or client[0] not in {"127.0.0.1", "::1"}
                        or headers.get("host") != urlsplit(self._origin).netloc
                        or headers.get("origin", self._origin) != self._origin
                        or headers.get("sec-fetch-site") == "cross-site"
                    ):
                        await self._json(send, 403, {"error": "origin_denied"})
                        return
                    await self._bootstrap(
                        {
                            **headers,
                            "origin": self._origin,
                            "authorization": "Bearer " + self._bearer.get_secret_value(),
                        },
                        send,
                    )
                else:
                    await self._status(headers, send)
            elif method == "DELETE":
                await self._logout(headers, send)
            else:
                await self._json(send, 405, {"error": "method_not_allowed"})
            return

        session = self._session(headers)
        if session is None:
            await self._json(send, 401, {"error": "authentication_required"})
            return
        _, csrf = session
        if not self._context_matches(headers, session):
            await self._json(send, 401, {"error": "session_changed"})
            return
        if method in _MUTATING and (
            headers.get("origin") != self._origin
            or not secrets.compare_digest(headers.get("x-fyralis-csrf", ""), csrf)
        ):
            await self._json(send, 403, {"error": "csrf_required"})
            return
        forwarded = dict(scope)
        forwarded["headers"] = [
            (key, value)
            for key, value in scope.get("headers", ())
            if key.lower() != b"authorization"
        ] + [(b"authorization", ("Bearer " + self._bearer.get_secret_value()).encode("ascii"))]
        context = self._contexts[session[0]]

        async def bound_send(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                message = {
                    **message,
                    "headers": [
                        *message.get("headers", ()),
                        (b"x-fyralis-session-context", context.encode()),
                    ],
                }
            await send(message)

        await self._app(forwarded, receive, bound_send)

    async def _bootstrap(
        self, headers: Mapping[str, str], send: Callable[[dict[str, Any]], Awaitable[None]]
    ) -> None:
        if headers.get("origin") != self._origin:
            await self._json(send, 403, {"error": "origin_denied"})
            return
        supplied = headers.get("authorization", "")
        expected = "Bearer " + self._bearer.get_secret_value()
        if not secrets.compare_digest(supplied, expected):
            await self._json(send, 401, {"error": "authentication_required"})
            return
        token, csrf = self._token_factory(), self._token_factory()
        if not token or not csrf:
            await self._json(send, 500, {"error": "session_unavailable"})
            return
        self._sessions[token] = csrf
        self._contexts[token] = secrets.token_urlsafe(24)
        flags = "; Path=/; HttpOnly; SameSite=Strict"
        if self._secure_cookie:
            flags += "; Secure"
        await self._json(
            send,
            201,
            self._view(token, csrf),
            extra_headers=[(b"set-cookie", f"{self._cookie_name}={token}{flags}".encode())],
        )

    async def _status(
        self, headers: Mapping[str, str], send: Callable[[dict[str, Any]], Awaitable[None]]
    ) -> None:
        session = self._session(headers)
        if session is None:
            await self._json(send, 401, {"error": "authentication_required"})
            return
        await self._json(send, 200, self._view(*session))

    async def _logout(
        self, headers: Mapping[str, str], send: Callable[[dict[str, Any]], Awaitable[None]]
    ) -> None:
        session = self._session(headers)
        if session is None:
            await self._json(send, 401, {"error": "authentication_required"})
            return
        if not self._context_matches(headers, session):
            await self._json(send, 401, {"error": "session_changed"})
            return
        if headers.get("origin") != self._origin or not secrets.compare_digest(
            headers.get("x-fyralis-csrf", ""), session[1]
        ):
            await self._json(send, 403, {"error": "csrf_required"})
            return
        self._sessions.pop(session[0], None)
        self._contexts.pop(session[0], None)
        flags = "; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
        if self._secure_cookie:
            flags += "; Secure"
        await self._json(
            send,
            200,
            {"authenticated": False},
            extra_headers=[(b"set-cookie", f"{self._cookie_name}={flags}".encode())],
        )

    def _view(self, token: str, csrf: str) -> dict[str, Any]:
        return BrowserSessionView.model_validate(
            {
                **self._metadata,
                "csrf_token": csrf,
                "session_context": self._contexts[token],
                "identity": self._identity,
                "release_id": self._release_id,
                "context_required": self._require_session_context,
            }
        ).model_dump(mode="json")

    def _context_matches(self, headers: Mapping[str, str], session: tuple[str, str]) -> bool:
        supplied = headers.get("x-fyralis-session-context")
        return (not self._require_session_context and supplied is None) or secrets.compare_digest(
            supplied or "", self._contexts[session[0]]
        )

    def _session(self, headers: Mapping[str, str]) -> tuple[str, str] | None:
        cookies = dict(
            item.strip().partition("=")[::2]
            for item in headers.get("cookie", "").split(";")
            if "=" in item
        )
        token = cookies.get(self._cookie_name, "")
        csrf = self._sessions.get(token)
        return (token, csrf) if csrf is not None else None

    @staticmethod
    def _headers(scope: Mapping[str, Any]) -> dict[str, str]:
        return {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }

    @staticmethod
    async def _json(
        send: Callable[[dict[str, Any]], Awaitable[None]],
        status: int,
        payload: Mapping[str, Any],
        *,
        extra_headers: list[tuple[bytes, bytes]] | None = None,
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        headers = [
            (b"content-type", b"application/json; charset=utf-8"),
            (b"content-length", str(len(body)).encode()),
            (b"cache-control", b"no-store"),
            (b"x-content-type-options", b"nosniff"),
        ] + (extra_headers or [])
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})


__all__ = ["ProductBrowserSessionApp"]


class ProductOperatorRouter:
    """Several explicitly configured operators, reusing the existing session boundary.

    Credentials select a server-owned profile only at login. Subsequent requests select the
    profile by its opaque cookie; client Authorization/body fields cannot switch the actor.
    No account database, inferred roles or alternative CSRF implementation is introduced.
    """

    def __init__(self, operators: tuple[tuple[SecretStr, ProductBrowserSessionApp], ...]) -> None:
        if not operators:
            raise ValueError("Configure at least one operator")
        secrets_ = [secret.get_secret_value() for secret, _app in operators]
        if len(set(secrets_)) != len(secrets_):
            raise ValueError("Operator access secrets must be distinct")
        self._operators = operators

    async def __call__(
        self, scope: Mapping[str, Any], receive: Callable[..., Any], send: Callable[..., Any]
    ) -> None:
        if scope.get("type") != "http":
            await self._operators[0][1](scope, receive, send)
            return
        headers = ProductBrowserSessionApp._headers(scope)
        if scope.get("path") == "/session" and scope.get("method") == "POST":
            from fyralis.foundation import parse_bearer_authorization

            supplied = [
                v.decode("latin-1")
                for k, v in scope.get("headers", ())
                if k.lower() == b"authorization"
            ]
            token = parse_bearer_authorization(supplied[0]) if len(supplied) == 1 else None
            if token is not None:
                for secret, app in self._operators:
                    if secrets.compare_digest(
                        token.encode("ascii"), secret.get_secret_value().encode("ascii")
                    ):
                        await app(scope, receive, send)
                        return
        else:
            matches = [app for _secret, app in self._operators if app._session(headers) is not None]
            if len(matches) == 1:
                await matches[0](scope, receive, send)
                return
        await ProductBrowserSessionApp._json(send, 401, {"error": "authentication_required"})
