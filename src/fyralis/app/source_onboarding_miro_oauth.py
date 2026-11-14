"""Miro OAuth 2.0 authorization-code acquisition for native onboarding."""

from __future__ import annotations

import json
import secrets
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.app.source_oauth_state import (
    MemorySourceOAuthStateStoreV1,
    SourceOAuthStateError,
    SourceOAuthStateStoreV1,
)
from fyralis.foundation import Clock, SystemClock


class MiroOAuthError(Exception):
    """Secret-safe Miro OAuth failure."""


@dataclass(frozen=True)
class MiroOAuthGrantV1:
    token_bundle: SecretStr
    team_id: str
    user_id: str


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class MiroOAuthCoordinatorV1:
    """Issue one-use state and exchange one Miro authorization code."""

    def __init__(
        self,
        *,
        public_base_url: str,
        client_id: str,
        resolve_client_secret: Callable[[], str],
        clock: Clock | None = None,
        token_factory: Callable[[], str] | None = None,
        authorize_origin: str = "https://miro.com",
        api_origin: str = "https://api.miro.com",
        state_ttl: timedelta = timedelta(minutes=10),
        states: SourceOAuthStateStoreV1 | None = None,
    ) -> None:
        if not public_base_url.startswith("https://") or not client_id.strip():
            raise ValueError("Miro OAuth settings are invalid")
        self._public_base_url = public_base_url.rstrip("/")
        self._client_id = client_id
        self._resolve_client_secret = resolve_client_secret
        self._clock = clock or SystemClock()
        self._token_factory = token_factory or (lambda: secrets.token_urlsafe(32))
        self._authorize_origin = authorize_origin.rstrip("/")
        self._api_origin = api_origin.rstrip("/")
        self._state_ttl = state_ttl
        self._states = states or MemorySourceOAuthStateStoreV1()
        self._opener = build_opener(ProxyHandler({}), _NoRedirects())

    @property
    def redirect_uri(self) -> str:
        return f"{self._public_base_url}/oauth/miro/callback"

    def begin(self) -> str:
        state = self._token_factory()
        try:
            self._states.issue(state, expires_at=self._clock.now() + self._state_ttl)
        except SourceOAuthStateError as error:
            raise MiroOAuthError("could not issue unique Miro OAuth state") from error
        query = urlencode(
            {
                "client_id": self._client_id,
                "redirect_uri": self.redirect_uri,
                "response_type": "code",
                "state": state,
            }
        )
        return f"{self._authorize_origin}/oauth/authorize?{query}"

    def deny(self, *, state: str) -> None:
        self._consume_state(state)
        raise MiroOAuthError("Miro authorization was denied")

    def complete(
        self,
        *,
        state: str,
        code: str,
        callback_client_id: str,
        callback_team_id: str | None,
        callback_user_id: str | None,
    ) -> MiroOAuthGrantV1:
        self._consume_state(state)
        if not secrets.compare_digest(callback_client_id, self._client_id):
            raise MiroOAuthError("Miro OAuth client identity changed")
        if callback_team_id is not None and (
            not callback_team_id or len(callback_team_id) > 16_384
        ):
            raise MiroOAuthError("Miro returned an invalid callback team identity")
        if callback_user_id is not None and (
            not callback_user_id or len(callback_user_id) > 16_384
        ):
            raise MiroOAuthError("Miro returned an invalid callback user identity")
        if not code or len(code) > 4096:
            raise MiroOAuthError("Miro returned an invalid authorization code")
        payload = self._token_request(
            f"{self._api_origin}/v1/oauth/token",
            {
                "client_id": self._client_id,
                "client_secret": self._resolve_client_secret(),
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": self.redirect_uri,
            },
        )
        access_token = self._string(payload.get("access_token"), "access token")
        token_type = self._string(payload.get("token_type"), "token type")
        team_id = self._string(payload.get("team_id"), "team ID")
        user_id = self._string(payload.get("user_id"), "user ID")
        if callback_team_id is not None and not secrets.compare_digest(callback_team_id, team_id):
            raise MiroOAuthError("Miro OAuth team identity changed")
        if callback_user_id is not None and not secrets.compare_digest(callback_user_id, user_id):
            raise MiroOAuthError("Miro OAuth user identity changed")
        if token_type.casefold() != "bearer":
            raise MiroOAuthError("Miro returned an unsupported token response")
        refresh_token = self._string(payload.get("refresh_token"), "refresh token")
        expires_in = payload.get("expires_in")
        if type(expires_in) is not int or expires_in <= 0:
            raise MiroOAuthError("Miro returned a malformed token lifetime")
        return MiroOAuthGrantV1(
            token_bundle=self._token_bundle(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_in=expires_in,
            ),
            team_id=team_id,
            user_id=user_id,
        )

    def refresh(self, token_bundle: SecretStr) -> SecretStr:
        """Exchange Miro's one-use rotating refresh token for its successor pair."""

        payload = _bundle_payload(token_bundle)
        response = self._token_request(
            f"{self._api_origin}/v1/oauth/token",
            {
                "client_id": self._client_id,
                "client_secret": self._resolve_client_secret(),
                "grant_type": "refresh_token",
                "refresh_token": str(payload["refresh_token"]),
            },
        )
        access_token = self._string(response.get("access_token"), "access token")
        refresh_token = self._string(response.get("refresh_token"), "refresh token")
        token_type = self._string(response.get("token_type"), "token type")
        expires_in = response.get("expires_in")
        if token_type.casefold() != "bearer" or type(expires_in) is not int or expires_in <= 0:
            raise MiroOAuthError("Miro returned an unsupported refresh response")
        return self._token_bundle(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_in,
        )

    def revoke(self, token_bundle: SecretStr) -> None:
        """Revoke Miro's current access/refresh pair without putting secrets in the URL."""

        payload = _bundle_payload(token_bundle)
        request = Request(
            f"{self._api_origin}/v2/oauth/revoke",
            data=json.dumps(
                {
                    "accessToken": payload["access_token"],
                    "clientId": self._client_id,
                    "clientSecret": self._resolve_client_secret(),
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode(),
            method="POST",
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=30) as response:
                status = getattr(response, "status", response.getcode())
                if status != 204:
                    raise MiroOAuthError(f"Miro OAuth revocation failed (HTTP {status})")
        except HTTPError as error:
            # Miro returns 404 when the exact token is already absent. This makes a successful
            # provider revoke safely retryable if the later durable lifecycle write failed.
            if error.code != 404:
                raise MiroOAuthError(
                    f"Miro OAuth revocation failed (HTTP {error.code})"
                ) from error
        except (TimeoutError, URLError) as error:
            raise MiroOAuthError("Miro OAuth revocation transport failed") from error

    def _consume_state(self, state: str) -> None:
        try:
            self._states.consume(state, now=self._clock.now())
        except SourceOAuthStateError as error:
            raise MiroOAuthError("Miro OAuth state is invalid or already used") from error

    def _token_bundle(
        self,
        *,
        access_token: str,
        refresh_token: str,
        expires_in: int,
    ) -> SecretStr:
        issued_at = self._clock.now().astimezone(UTC)
        expires_at = issued_at + timedelta(seconds=expires_in)
        return SecretStr(
            json.dumps(
                {
                    "access_token": access_token,
                    "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
                    "expires_in": expires_in,
                    "issued_at": issued_at.isoformat().replace("+00:00", "Z"),
                    "refresh_token": refresh_token,
                    "schema_version": "miro-oauth-token-bundle-v1",
                    "token_type": "Bearer",
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )

    def _token_request(self, url: str, parameters: Mapping[str, str]) -> dict[str, object]:
        request = Request(
            f"{url}?{urlencode(parameters)}",
            method="POST",
            headers={"Accept": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=30) as response:
                raw = response.read(1_048_577)
        except HTTPError as error:
            raise MiroOAuthError(f"Miro OAuth request failed (HTTP {error.code})") from error
        except (TimeoutError, URLError) as error:
            raise MiroOAuthError("Miro OAuth transport failed") from error
        if len(raw) > 1_048_576:
            raise MiroOAuthError("Miro OAuth response exceeded byte bound")
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise MiroOAuthError("Miro OAuth returned malformed JSON") from error
        if type(value) is not dict:
            raise MiroOAuthError("Miro OAuth returned malformed JSON")
        return value

    @staticmethod
    def _string(value: object, label: str) -> str:
        if type(value) is not str or not value.strip() or len(value) > 16_384:
            raise MiroOAuthError(f"Miro returned malformed {label}")
        return value


def miro_access_token_from_bundle(bundle: SecretStr) -> SecretStr:
    try:
        payload = _bundle_payload(bundle)
        access_token = payload["access_token"]
        if type(access_token) is not str:
            raise ValueError("invalid access token")
        return SecretStr(access_token)
    except (KeyError, TypeError, ValueError) as error:
        raise MiroOAuthError("stored Miro OAuth token bundle is malformed") from error


def miro_token_bundle_expiration(bundle: SecretStr, _now: datetime) -> datetime:
    try:
        payload = _bundle_payload(bundle)
        value = payload.get("expires_at")
        if type(value) is not str:
            raise ValueError("missing expiration")
        expires_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if expires_at.tzinfo is None or expires_at.utcoffset() is None:
            raise ValueError("naive expiration")
        return expires_at.astimezone(UTC)
    except (json.JSONDecodeError, TypeError, ValueError) as error:
        raise MiroOAuthError("stored Miro OAuth token expiration is malformed") from error


def _bundle_payload(bundle: SecretStr) -> dict[str, str | int]:
    try:
        payload = json.loads(bundle.get_secret_value())
    except json.JSONDecodeError as error:
        raise ValueError("invalid token bundle") from error
    if (
        type(payload) is not dict
        or payload.get("schema_version") != "miro-oauth-token-bundle-v1"
        or type(payload.get("access_token")) is not str
        or not payload["access_token"]
        or type(payload.get("refresh_token")) is not str
        or not payload["refresh_token"]
    ):
        raise ValueError("invalid token bundle")
    return payload


__all__ = [
    "MiroOAuthCoordinatorV1",
    "MiroOAuthError",
    "MiroOAuthGrantV1",
    "miro_access_token_from_bundle",
    "miro_token_bundle_expiration",
]
