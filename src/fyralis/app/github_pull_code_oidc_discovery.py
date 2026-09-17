"""Provider-free OIDC discovery and bounded signing-key cache."""

import json
import re
import threading
from typing import Annotated, Any, Literal, Protocol
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator

from fyralis.app.github_pull_code_identity import (
    OidcAuthenticationError,
    OidcJwksV1,
    OidcRsaJwkV1,
)
from fyralis.foundation import Clock, Contract

NonBlank = Annotated[str, Field(min_length=1, max_length=2048)]
_DISCOVERY_MAXIMUM_BODY_BYTES_V1 = 65_536
_JWKS_MAXIMUM_BODY_BYTES_V1 = 262_144
_RESPONSE_MAXIMUM_BODY_BYTES_V1 = 1_048_576
_MAX_PROVIDER_KEYS_V1 = 50
_KEY_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,256}$")


class GitHubPullCodeOidcDiscoveryConfigV1(Contract):
    schema_version: Literal["github-pull-code-oidc-discovery-config-v1"] = (
        "github-pull-code-oidc-discovery-config-v1"
    )
    enabled: bool = False
    issuer: NonBlank | None = None
    request_timeout_seconds: Annotated[int, Field(ge=1, le=10)] = 3
    cache_ttl_seconds: Annotated[int, Field(ge=60, le=3600)] = 300
    unknown_key_refresh_interval_seconds: Annotated[int, Field(ge=10, le=300)] = 60

    @field_validator("issuer")
    @classmethod
    def issuer_is_https_without_ambient_authority(cls, value: str | None) -> str | None:
        if value is None:
            return value
        _validated_https_url(value)
        return value

    @model_validator(mode="after")
    def enabled_configuration_is_complete(self) -> "GitHubPullCodeOidcDiscoveryConfigV1":
        if self.enabled and self.issuer is None:
            raise ValueError("enabled OIDC discovery issuer is required")
        return self


class OidcHttpResponseV1(Contract):
    status_code: Annotated[int, Field(ge=100, le=599)]
    final_url: NonBlank
    content_type: Annotated[str, Field(min_length=1, max_length=256)]
    body: Annotated[bytes, Field(max_length=_RESPONSE_MAXIMUM_BODY_BYTES_V1)]


class OidcHttpTransportV1(Protocol):
    def fetch(
        self, url: str, *, timeout_seconds: int, maximum_body_bytes: int
    ) -> OidcHttpResponseV1: ...


class OidcDiscoveryJwksProviderV1:
    """Resolve and cache one issuer's current RS256 signing keys without stale fallback."""

    def __init__(
        self,
        configuration: GitHubPullCodeOidcDiscoveryConfigV1,
        *,
        transport: OidcHttpTransportV1,
        clock: Clock,
    ) -> None:
        if type(configuration) is not GitHubPullCodeOidcDiscoveryConfigV1:
            raise TypeError("OIDC discovery requires exact configuration")
        if not callable(getattr(transport, "fetch", None)):
            raise TypeError("OIDC discovery transport must provide fetch")
        if not callable(getattr(clock, "now", None)):
            raise TypeError("OIDC discovery requires a trusted clock")
        self._configuration = GitHubPullCodeOidcDiscoveryConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        self._transport = transport
        self._clock = clock
        self._lock = threading.Lock()
        self._cached: OidcJwksV1 | None = None
        self._refreshed_at: int | None = None
        self._expires_at = 0
        self._unknown_refresh_after = 0
        self._failure_retry_after = 0

    def read(self, required_kid: str) -> OidcJwksV1:
        try:
            if not self._configuration.enabled or self._configuration.issuer is None:
                raise ValueError("disabled")
            if type(required_kid) is not str or _KEY_ID.fullmatch(required_kid) is None:
                raise ValueError("key ID")
            with self._lock:
                now = self._now()
                if self._refreshed_at is not None and now < self._refreshed_at:
                    self._cached = None
                    self._refreshed_at = None
                    self._expires_at = 0
                    self._unknown_refresh_after = 0
                    self._failure_retry_after = 0
                cached_has_key = self._cached is not None and _has_key(self._cached, required_kid)
                if cached_has_key and now < self._expires_at:
                    assert self._cached is not None
                    return self._cached
                if now < self._failure_retry_after:
                    raise ValueError("refresh backoff")
                refresh_for_unknown = self._cached is not None and not cached_has_key
                if refresh_for_unknown and now < self._unknown_refresh_after:
                    raise ValueError("unknown key refresh backoff")
                if refresh_for_unknown:
                    self._unknown_refresh_after = (
                        now + self._configuration.unknown_key_refresh_interval_seconds
                    )
                try:
                    refreshed = self._refresh()
                except Exception:
                    self._failure_retry_after = (
                        now + self._configuration.unknown_key_refresh_interval_seconds
                    )
                    raise
                self._cached = refreshed
                self._refreshed_at = now
                self._expires_at = now + self._configuration.cache_ttl_seconds
                self._failure_retry_after = 0
                if not _has_key(refreshed, required_kid):
                    self._unknown_refresh_after = max(
                        self._unknown_refresh_after,
                        now + self._configuration.unknown_key_refresh_interval_seconds,
                    )
                    raise ValueError("unknown key")
                return refreshed
        except Exception:
            raise OidcAuthenticationError("OIDC caller authentication failed") from None

    def _refresh(self) -> OidcJwksV1:
        issuer = self._configuration.issuer
        assert issuer is not None
        discovery_url = issuer.rstrip("/") + "/.well-known/openid-configuration"
        discovery = self._fetch_json(
            discovery_url, maximum_body_bytes=_DISCOVERY_MAXIMUM_BODY_BYTES_V1
        )
        if discovery.get("issuer") != issuer:
            raise ValueError("discovery issuer")
        jwks_uri = discovery.get("jwks_uri")
        if type(jwks_uri) is not str or not _same_origin_https(issuer, jwks_uri):
            raise ValueError("discovery JWKS URI")
        raw_jwks = self._fetch_json(jwks_uri, maximum_body_bytes=_JWKS_MAXIMUM_BODY_BYTES_V1)
        return _normalized_jwks(raw_jwks)

    def _fetch_json(self, url: str, *, maximum_body_bytes: int) -> dict[str, Any]:
        response = self._transport.fetch(
            url,
            timeout_seconds=self._configuration.request_timeout_seconds,
            maximum_body_bytes=maximum_body_bytes,
        )
        if type(response) is not OidcHttpResponseV1:
            raise TypeError("OIDC transport returned an invalid response")
        response = OidcHttpResponseV1.model_validate(
            response.model_dump(mode="python"), strict=True
        )
        media_type = response.content_type.partition(";")[0].strip().casefold()
        if (
            response.status_code != 200
            or response.final_url != url
            or media_type != "application/json"
            or len(response.body) > maximum_body_bytes
        ):
            raise ValueError("OIDC provider response")
        return _strict_json_object(response.body)

    def _now(self) -> int:
        instant = self._clock.now()
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("clock instant")
        return int(instant.timestamp())


def _normalized_jwks(value: dict[str, Any]) -> OidcJwksV1:
    raw_keys = value.get("keys")
    if type(raw_keys) is not list or not 1 <= len(raw_keys) <= _MAX_PROVIDER_KEYS_V1:
        raise ValueError("OIDC JWKS keys")
    selected: list[OidcRsaJwkV1] = []
    for raw_key in raw_keys:
        if type(raw_key) is not dict:
            raise ValueError("OIDC JWK")
        if (
            raw_key.get("kty") != "RSA"
            or raw_key.get("use") != "sig"
            or raw_key.get("alg") != "RS256"
        ):
            continue
        selected.append(
            OidcRsaJwkV1.model_validate(
                {name: raw_key.get(name) for name in ("kty", "use", "alg", "kid", "n", "e")},
                strict=True,
            )
        )
    return OidcJwksV1(keys=tuple(selected))


def _has_key(jwks: OidcJwksV1, required_kid: str) -> bool:
    return any(key.kid == required_kid for key in jwks.keys)


def _strict_json_object(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw, object_pairs_hook=_unique_json_object)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("OIDC provider JSON") from error
    if type(value) is not dict:
        raise ValueError("OIDC provider JSON object")
    return value


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate OIDC JSON member")
        result[key] = value
    return result


def _validated_https_url(value: str) -> None:
    parsed = urlsplit(value)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("OIDC URL must be https without credentials, query or fragment")


def _same_origin_https(issuer: str, target: str) -> bool:
    try:
        _validated_https_url(target)
    except ValueError:
        return False
    issuer_url = urlsplit(issuer)
    target_url = urlsplit(target)
    return (
        issuer_url.scheme,
        issuer_url.hostname,
        issuer_url.port or 443,
    ) == (
        target_url.scheme,
        target_url.hostname,
        target_url.port or 443,
    )
