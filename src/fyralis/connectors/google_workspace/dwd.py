from __future__ import annotations

import ipaddress
import json
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import jwt
from pydantic import Field, SecretStr, field_validator, model_validator

from fyralis.connectors.gmail.types import GMAIL_READONLY_SCOPE
from fyralis.connectors.google_calendar.types import GOOGLE_CALENDAR_READONLY_SCOPES
from fyralis.connectors.http import (
    SourceHttpError,
    SourceHttpLimitsV1,
    SourceHttpUnavailable,
    SourceRuntimeCredentialV1,
    validated_retry_after_seconds,
)
from fyralis.foundation import Clock, Contract, SystemClock, TenantId

GOOGLE_DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
GOOGLE_DIRECTORY_USER_READONLY_SCOPE = (
    "https://www.googleapis.com/auth/admin.directory.user.readonly"
)
GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE = (
    "https://www.googleapis.com/auth/admin.directory.group.readonly"
)
GOOGLE_WORKSPACE_DWD_READONLY_SCOPES = frozenset(
    (
        GOOGLE_DIRECTORY_GROUP_READONLY_SCOPE,
        GOOGLE_DIRECTORY_USER_READONLY_SCOPE,
        GMAIL_READONLY_SCOPE,
        GOOGLE_DRIVE_READONLY_SCOPE,
        *GOOGLE_CALENDAR_READONLY_SCOPES,
    )
)
_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
_JWT_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:jwt-bearer"


class GoogleWorkspaceDwdError(Exception):
    """Safe DWD failure; messages exclude key, assertion, token, and provider body."""


class GoogleWorkspaceDwdUnavailable(SourceHttpUnavailable, GoogleWorkspaceDwdError):
    """Safe assertion exchange exhausted bounded transient retries."""


class GoogleWorkspaceDwdKeyReferenceV1(Contract):
    secret_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9+.-]*://[^\s]{1,240}$")]


def _email(value: str, *, label: str) -> str:
    normalized = unicodedata.normalize("NFC", value).casefold()
    if (
        len(normalized) > 320
        or normalized.count("@") != 1
        or normalized.startswith("@")
        or normalized.endswith("@")
        or any(character.isspace() or ord(character) < 32 for character in normalized)
    ):
        raise ValueError(f"Google Workspace {label} is malformed")
    return normalized


def _token_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("DWD token URL must be unambiguous")
    if value == _GOOGLE_TOKEN_URL:
        return value
    try:
        address = ipaddress.ip_address(parsed.hostname or "")
    except ValueError as error:
        raise ValueError("provider-free DWD token URL must use loopback HTTP") from error
    if (
        parsed.scheme != "http"
        or not address.is_loopback
        or parsed.port is None
        or parsed.path != "/token"
    ):
        raise ValueError("provider-free DWD token URL must use loopback HTTP /token")
    return value


class GoogleWorkspaceDwdAuthorityV1(Contract):
    enabled: bool = False
    tenant_id: TenantId
    authority_id: Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
    authority_generation: Annotated[int, Field(ge=1)]
    workspace_domain: Annotated[str, Field(min_length=3, max_length=253)]
    service_account_email: Annotated[str, Field(min_length=3, max_length=320)]
    service_account_client_id: Annotated[str, Field(pattern=r"^[0-9]{10,32}$")]
    key_reference: GoogleWorkspaceDwdKeyReferenceV1
    token_url: str = _GOOGLE_TOKEN_URL
    allowed_subjects: Annotated[tuple[str, ...], Field(min_length=1, max_length=100_000)]
    granted_scopes: Annotated[tuple[str, ...], Field(min_length=1, max_length=8)]
    http_limits: SourceHttpLimitsV1 = SourceHttpLimitsV1(max_attempts=3, max_response_bytes=65_536)

    @field_validator("workspace_domain")
    @classmethod
    def normalize_domain(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value).casefold().strip(".")
        if (
            "." not in normalized
            or not normalized.isascii()
            or any(not part or len(part) > 63 for part in normalized.split("."))
        ):
            raise ValueError("Google Workspace domain is malformed")
        return normalized

    @field_validator("service_account_email")
    @classmethod
    def normalize_service_account_email(cls, value: str) -> str:
        return _email(value, label="service account email")

    @field_validator("token_url")
    @classmethod
    def validate_token_url(cls, value: str) -> str:
        return _token_url(value)

    @field_validator("allowed_subjects")
    @classmethod
    def normalize_subjects(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        normalized = tuple(_email(value, label="subject") for value in values)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Google Workspace DWD subjects must be unique")
        return tuple(sorted(normalized))

    @field_validator("granted_scopes")
    @classmethod
    def validate_scopes(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if len(values) != len(set(values)):
            raise ValueError("Google Workspace DWD scopes must be unique")
        if not set(values) <= GOOGLE_WORKSPACE_DWD_READONLY_SCOPES:
            raise ValueError("Google Workspace DWD scopes must be approved read-only scopes")
        return tuple(sorted(values))

    @model_validator(mode="after")
    def subjects_match_workspace_domain(self) -> GoogleWorkspaceDwdAuthorityV1:
        if any(
            subject.rsplit("@", 1)[1] != self.workspace_domain for subject in self.allowed_subjects
        ):
            raise ValueError("Google Workspace DWD subject must match workspace domain")
        return self


class _ServiceAccountKeyV1(Contract):
    type: str
    project_id: str
    private_key_id: str
    private_key: SecretStr
    client_email: str
    client_id: str
    auth_uri: str
    token_uri: str
    auth_provider_x509_cert_url: str
    client_x509_cert_url: str
    universe_domain: str | None = None


@dataclass(frozen=True)
class _CachedToken:
    credential: SourceRuntimeCredentialV1
    expires_at: datetime


class _Opener(Protocol):
    def open(self, request: Request, timeout: int): ...  # type: ignore[no-untyped-def]


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class GoogleWorkspaceDwdTokenIssuerV1:
    """Memory-only, subject-bound DWD access-token issuer with bounded refresh."""

    def __init__(
        self,
        authority: GoogleWorkspaceDwdAuthorityV1,
        *,
        key_loader: Callable[[GoogleWorkspaceDwdKeyReferenceV1], SecretStr],
        current_authority: Callable[[], GoogleWorkspaceDwdAuthorityV1],
        clock: Clock | None = None,
        opener: _Opener | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        self._authority = authority
        self._key_loader = key_loader
        self._current_authority = current_authority
        self._clock = clock or SystemClock()
        self._opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
        self._sleep = sleep or time.sleep
        self._key: _ServiceAccountKeyV1 | None = None
        self._cache: dict[tuple[str, tuple[str, ...]], _CachedToken] = {}
        self._lock = threading.Lock()

    def __repr__(self) -> str:
        return (
            "GoogleWorkspaceDwdTokenIssuerV1("
            f"authority_id={self._authority.authority_id!r}, credential=**********)"
        )

    @property
    def authority(self) -> GoogleWorkspaceDwdAuthorityV1:
        return self._authority

    def credential(self, subject: str, scopes: tuple[str, ...]) -> SourceRuntimeCredentialV1:
        normalized_subject, normalized_scopes = self._validated_request(subject, scopes)
        cache_key = (normalized_subject, normalized_scopes)
        with self._lock:
            self._assert_current()
            cached = self._cache.get(cache_key)
            now = self._now()
            if cached is not None and now < cached.expires_at - timedelta(minutes=5):
                return cached.credential
            credential, expires_at = self._mint(normalized_subject, normalized_scopes, now)
            self._assert_current()
            self._cache[cache_key] = _CachedToken(credential, expires_at)
            return credential

    def invalidate(self, subject: str, scopes: tuple[str, ...]) -> None:
        normalized_subject, normalized_scopes = self._validated_request(subject, scopes)
        with self._lock:
            self._cache.pop((normalized_subject, normalized_scopes), None)

    def refreshing_credential(
        self, subject: str, scopes: tuple[str, ...]
    ) -> Callable[[], SourceRuntimeCredentialV1]:
        def refresh() -> SourceRuntimeCredentialV1:
            self.invalidate(subject, scopes)
            return self.credential(subject, scopes)

        return refresh

    def _validated_request(
        self, subject: str, scopes: tuple[str, ...]
    ) -> tuple[str, tuple[str, ...]]:
        try:
            normalized_subject = _email(subject, label="subject")
        except ValueError as error:
            raise GoogleWorkspaceDwdError("DWD subject is malformed") from error
        normalized_scopes = tuple(sorted(scopes))
        if normalized_subject not in self._authority.allowed_subjects:
            raise GoogleWorkspaceDwdError("DWD subject is outside approved authority")
        if not normalized_scopes or not set(normalized_scopes) <= set(
            self._authority.granted_scopes
        ):
            raise GoogleWorkspaceDwdError("DWD scope is outside approved authority")
        return normalized_subject, normalized_scopes

    def _assert_current(self) -> None:
        if not self._authority.enabled:
            raise GoogleWorkspaceDwdError("DWD authority is disabled")
        if self._current_authority() != self._authority:
            raise GoogleWorkspaceDwdError("DWD authority changed during token issuance")

    def _key_material(self) -> _ServiceAccountKeyV1:
        if self._key is not None:
            return self._key
        secret = self._key_loader(self._authority.key_reference).get_secret_value()
        try:
            raw = json.loads(secret, object_pairs_hook=self._reject_duplicates)
            key = _ServiceAccountKeyV1.model_validate(raw)
        except Exception as error:
            raise GoogleWorkspaceDwdError("DWD service account key is malformed") from error
        if (
            key.type != "service_account"
            or key.client_email.casefold() != self._authority.service_account_email
            or key.client_id != self._authority.service_account_client_id
            or key.token_uri != _GOOGLE_TOKEN_URL
        ):
            raise GoogleWorkspaceDwdError("DWD service account key does not match authority")
        self._key = key
        return key

    @staticmethod
    def _reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for name, value in pairs:
            if name in result:
                raise ValueError("duplicate field")
            result[name] = value
        return result

    def _mint(
        self, subject: str, scopes: tuple[str, ...], now: datetime
    ) -> tuple[SourceRuntimeCredentialV1, datetime]:
        key = self._key_material()
        issued_at = int(now.timestamp())
        assertion = jwt.encode(
            {
                "iss": self._authority.service_account_email,
                "sub": subject,
                "scope": " ".join(scopes),
                "aud": _GOOGLE_TOKEN_URL,
                "iat": issued_at,
                "exp": issued_at + 50 * 60,
            },
            key.private_key.get_secret_value(),
            algorithm="RS256",
            headers={"kid": key.private_key_id},
        )
        body = urlencode({"grant_type": _JWT_GRANT_TYPE, "assertion": assertion}).encode()
        request = Request(
            self._authority.token_url,
            data=body,
            method="POST",
            headers={
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        for attempt in range(1, self._authority.http_limits.max_attempts + 1):
            try:
                with self._opener.open(
                    request, timeout=self._authority.http_limits.request_timeout_seconds
                ) as response:
                    raw = response.read(self._authority.http_limits.max_response_bytes + 1)
                if len(raw) > self._authority.http_limits.max_response_bytes:
                    raise GoogleWorkspaceDwdError("DWD token response exceeded byte bound")
                return self._parse_token(raw, now)
            except HTTPError as error:
                if error.code != 429 and not 500 <= error.code <= 599:
                    raise GoogleWorkspaceDwdError(
                        f"DWD token exchange failed (HTTP {error.code})"
                    ) from error
                header = error.headers.get("Retry-After")
                try:
                    delay = (
                        validated_retry_after_seconds(
                            header, maximum=self._authority.http_limits.max_retry_after_seconds
                        )
                        if error.code == 429 or header is not None
                        else float(
                            min(
                                2 ** (attempt - 1),
                                self._authority.http_limits.max_retry_after_seconds,
                            )
                        )
                    )
                except SourceHttpError as invalid_header:
                    raise GoogleWorkspaceDwdError(
                        "DWD Retry-After is invalid or exceeds bound"
                    ) from invalid_header
                if attempt == self._authority.http_limits.max_attempts:
                    raise GoogleWorkspaceDwdUnavailable(
                        "DWD token exchange temporarily unavailable", retry_after_seconds=delay
                    ) from error
            except (TimeoutError, URLError) as error:
                delay = float(
                    min(2 ** (attempt - 1), self._authority.http_limits.max_retry_after_seconds)
                )
                if attempt == self._authority.http_limits.max_attempts:
                    raise GoogleWorkspaceDwdUnavailable(
                        "DWD token exchange transport unavailable", retry_after_seconds=delay
                    ) from error
            self._assert_current()
            self._sleep(delay)
            self._assert_current()
        raise AssertionError("unreachable")

    @staticmethod
    def _parse_token(raw: bytes, now: datetime) -> tuple[SourceRuntimeCredentialV1, datetime]:
        try:
            value = json.loads(
                raw, object_pairs_hook=GoogleWorkspaceDwdTokenIssuerV1._reject_duplicates
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
            raise GoogleWorkspaceDwdError("DWD token response is malformed") from error
        if type(value) is not dict or not {"access_token", "expires_in", "token_type"} <= set(
            value
        ):
            raise GoogleWorkspaceDwdError("DWD token response is malformed")
        if not set(value) <= {"access_token", "expires_in", "token_type", "scope"}:
            raise GoogleWorkspaceDwdError("DWD token response contains unknown fields")
        token = value["access_token"]
        expires_in = value["expires_in"]
        if (
            type(token) is not str
            or not token
            or type(expires_in) is not int
            or not 300 <= expires_in <= 86_400
            or value["token_type"] != "Bearer"
        ):
            raise GoogleWorkspaceDwdError("DWD token response is malformed")
        return (
            SourceRuntimeCredentialV1(secret=SecretStr(token)),
            now + timedelta(seconds=expires_in),
        )

    def _now(self) -> datetime:
        value = self._clock.now()
        if value.tzinfo is None:
            raise GoogleWorkspaceDwdError("DWD clock must be timezone-aware")
        return value.astimezone(UTC)
