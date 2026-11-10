"""Atlassian OAuth 2.0 (3LO) authority acquisition for Jira Cloud onboarding."""

from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.foundation import Clock, SystemClock

JIRA_OAUTH_SCOPES = ("offline_access", "read:jira-user", "read:jira-work")


class JiraOAuthError(Exception):
    """Secret-safe Jira OAuth failure."""


@dataclass(frozen=True)
class JiraOAuthSiteV1:
    cloud_id: str
    name: str
    site_url: str


@dataclass(frozen=True)
class JiraOAuthGrantV1:
    token_bundle: SecretStr
    sites: tuple[JiraOAuthSiteV1, ...]


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class JiraOAuthCoordinatorV1:
    """Issue one-use state, exchange a code and enumerate its Jira Cloud sites."""

    def __init__(
        self,
        *,
        public_base_url: str,
        client_id: str,
        resolve_client_secret: Callable[[], str],
        clock: Clock | None = None,
        token_factory: Callable[[], str] | None = None,
        authorize_origin: str = "https://auth.atlassian.com",
        api_origin: str = "https://api.atlassian.com",
        state_ttl: timedelta = timedelta(minutes=10),
    ) -> None:
        if not public_base_url.startswith("https://") or not client_id.strip():
            raise ValueError("Jira OAuth settings are invalid")
        self._public_base_url = public_base_url.rstrip("/")
        self._client_id = client_id
        self._resolve_client_secret = resolve_client_secret
        self._clock = clock or SystemClock()
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._authorize_origin = authorize_origin.rstrip("/")
        self._api_origin = api_origin.rstrip("/")
        self._state_ttl = state_ttl
        self._states: dict[str, datetime] = {}
        self._issued: set[str] = set()
        self._lock = threading.Lock()
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    def begin(self) -> str:
        state = self._token_factory()
        with self._lock:
            if not state or len(state) > 1024 or state in self._issued:
                raise JiraOAuthError("could not issue unique Jira OAuth state")
            self._issued.add(state)
            self._states[state] = self._clock.now() + self._state_ttl
        query = {
            "audience": "api.atlassian.com",
            "client_id": self._client_id,
            "prompt": "consent",
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": " ".join(JIRA_OAUTH_SCOPES),
            "state": state,
        }
        return f"{self._authorize_origin}/authorize?{urlencode(query)}"

    def deny(self, *, state: str) -> None:
        self._consume_state(state)
        raise JiraOAuthError("Jira authorization was denied")

    def complete(self, *, state: str, code: str) -> JiraOAuthGrantV1:
        self._consume_state(state)
        if not code or len(code) > 4096:
            raise JiraOAuthError("Jira returned an invalid authorization code")
        payload = self._json_request(
            f"{self._authorize_origin}/oauth/token",
            method="POST",
            body={
                "client_id": self._client_id,
                "client_secret": self._resolve_client_secret(),
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": self.redirect_uri,
            },
        )
        access_token = self._string(payload.get("access_token"), "access token")
        refresh_token = self._string(payload.get("refresh_token"), "refresh token")
        token_type = self._string(payload.get("token_type"), "token type")
        expires_in = payload.get("expires_in")
        if token_type.lower() != "bearer" or type(expires_in) is not int or expires_in <= 0:
            raise JiraOAuthError("Jira returned an unsupported token response")
        sites_payload = self._json_request(
            f"{self._api_origin}/oauth/token/accessible-resources",
            method="GET",
            bearer=access_token,
        )
        raw_sites = sites_payload.get("resources")
        if type(raw_sites) is not list:
            raise JiraOAuthError("Jira returned malformed accessible resources")
        sites: list[JiraOAuthSiteV1] = []
        for raw in raw_sites:
            if type(raw) is not dict:
                raise JiraOAuthError("Jira returned malformed accessible resources")
            scopes = raw.get("scopes")
            if type(scopes) is not list or not {"read:jira-user", "read:jira-work"} <= set(scopes):
                continue
            sites.append(
                JiraOAuthSiteV1(
                    cloud_id=self._string(raw.get("id"), "cloud ID"),
                    name=self._string(raw.get("name"), "site name"),
                    site_url=self._string(raw.get("url"), "site URL").rstrip("/"),
                )
            )
        if not sites:
            raise JiraOAuthError("Jira authorization did not expose an eligible site")
        bundle = json.dumps(
            {
                "access_token": access_token,
                "expires_in": expires_in,
                "refresh_token": refresh_token,
                "schema_version": "jira-oauth-token-pair-v1",
                "token_type": "Bearer",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return JiraOAuthGrantV1(
            token_bundle=SecretStr(bundle),
            sites=tuple(sorted(sites, key=lambda item: (item.name, item.cloud_id))),
        )

    @property
    def redirect_uri(self) -> str:
        return f"{self._public_base_url}/oauth/jira/callback"

    def _consume_state(self, state: str) -> None:
        with self._lock:
            expires_at = self._states.pop(state, None)
        if expires_at is None:
            raise JiraOAuthError("Jira OAuth state is invalid or already used")
        if self._clock.now() >= expires_at:
            raise JiraOAuthError("Jira OAuth state expired")

    def _json_request(
        self,
        url: str,
        *,
        method: str,
        body: Mapping[str, object] | None = None,
        bearer: str | None = None,
    ) -> dict[str, object]:
        raw_body = None
        headers = {"Accept": "application/json"}
        if body is not None:
            raw_body = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            headers["Content-Type"] = "application/json"
        if bearer is not None:
            headers["Authorization"] = f"Bearer {bearer}"
        request = Request(url, data=raw_body, method=method, headers=headers)
        try:
            with self._opener.open(request, timeout=30) as response:
                raw = response.read(1_048_577)
        except HTTPError as error:
            raise JiraOAuthError(f"Jira OAuth request failed (HTTP {error.code})") from error
        except (TimeoutError, URLError) as error:
            raise JiraOAuthError("Jira OAuth transport failed") from error
        if len(raw) > 1_048_576:
            raise JiraOAuthError("Jira OAuth response exceeded byte bound")
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise JiraOAuthError("Jira OAuth returned malformed JSON") from error
        if type(value) is list:
            return {"resources": value}
        if type(value) is not dict:
            raise JiraOAuthError("Jira OAuth returned malformed JSON")
        return value

    @staticmethod
    def _string(value: object, label: str) -> str:
        if type(value) is not str or not value.strip() or len(value) > 16_384:
            raise JiraOAuthError(f"Jira returned malformed {label}")
        return value


def jira_access_token_from_bundle(bundle: SecretStr) -> SecretStr:
    """Resolve only the bearer value from the atomically stored access/refresh pair."""

    try:
        payload = json.loads(bundle.get_secret_value())
        if (
            type(payload) is not dict
            or payload.get("schema_version") != "jira-oauth-token-pair-v1"
            or type(payload.get("access_token")) is not str
            or type(payload.get("refresh_token")) is not str
        ):
            raise ValueError("invalid token pair")
        return SecretStr(payload["access_token"])
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise JiraOAuthError("stored Jira OAuth token pair is malformed") from error


__all__ = [
    "JIRA_OAUTH_SCOPES",
    "JiraOAuthCoordinatorV1",
    "JiraOAuthError",
    "JiraOAuthGrantV1",
    "JiraOAuthSiteV1",
    "jira_access_token_from_bundle",
]
