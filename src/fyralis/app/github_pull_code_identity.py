"""Provider-free OIDC identity boundary for governed GitHub pull-code decisions."""

import base64
import binascii
import hashlib
import json
from typing import Annotated, Any, Literal, cast
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt.algorithms import RSAAlgorithm
from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract, PrincipalContext, PrincipalId, TenantId

NonBlank = Annotated[str, Field(min_length=1, max_length=1024)]
OrganizationId = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_.:-]+$")]
Base64UrlUInt = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"^[A-Za-z0-9_-]+$")]
_PRINCIPAL_ID_DOMAIN_V1 = b"fyralis-oidc-principal-v1\x00"
_MAX_TOKEN_BYTES_V1 = 16_384
_MAX_KEYS_V1 = 10


class OidcAuthenticationError(PermissionError):
    """A deliberately content-free OIDC authentication failure."""


class GitHubPullCodeOidcTenantBindingV1(Contract):
    schema_version: Literal["github-pull-code-oidc-tenant-binding-v1"] = (
        "github-pull-code-oidc-tenant-binding-v1"
    )
    organization_id: OrganizationId
    tenant_id: TenantId

    @field_validator("tenant_id")
    @classmethod
    def tenant_is_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("OIDC tenant binding tenant cannot be blank")
        return value


class GitHubPullCodeOidcConfigV1(Contract):
    schema_version: Literal["github-pull-code-oidc-config-v1"] = "github-pull-code-oidc-config-v1"
    enabled: bool = False
    issuer: NonBlank | None = None
    audience: NonBlank | None = None
    tenant_bindings: tuple[GitHubPullCodeOidcTenantBindingV1, ...] = ()
    clock_skew_seconds: Annotated[int, Field(ge=0, le=60)] = 60
    maximum_token_age_seconds: Annotated[int, Field(ge=60, le=900)] = 900

    @field_validator("issuer")
    @classmethod
    def issuer_is_origin_like_https_url(cls, value: str | None) -> str | None:
        if value is None:
            return value
        return _validated_oidc_issuer_url_v1(value)

    @model_validator(mode="after")
    def enabled_configuration_is_complete_and_unambiguous(self) -> "GitHubPullCodeOidcConfigV1":
        if self.enabled and (
            self.issuer is None or self.audience is None or not self.tenant_bindings
        ):
            raise ValueError("enabled OIDC issuer, audience and tenant bindings are required")
        organization_ids = [binding.organization_id for binding in self.tenant_bindings]
        tenant_ids = [binding.tenant_id for binding in self.tenant_bindings]
        if len(organization_ids) != len(set(organization_ids)) or len(tenant_ids) != len(
            set(tenant_ids)
        ):
            raise ValueError("OIDC organization and tenant bindings must be unique")
        return self


class OidcRsaJwkV1(Contract):
    kty: Literal["RSA"] = "RSA"
    use: Literal["sig"] = "sig"
    alg: Literal["RS256"] = "RS256"
    kid: Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9_.:-]+$")]
    n: Base64UrlUInt
    e: Base64UrlUInt

    @model_validator(mode="after")
    def key_is_valid_and_at_least_2048_bits(self) -> "OidcRsaJwkV1":
        modulus = _decode_base64url_uint(self.n)
        exponent = _decode_base64url_uint(self.e)
        if modulus.bit_length() < 2048 or exponent < 3 or exponent % 2 == 0:
            raise ValueError("OIDC RSA signing key is invalid or smaller than 2048 bits")
        return self


class OidcJwksV1(Contract):
    keys: Annotated[tuple[OidcRsaJwkV1, ...], Field(min_length=1, max_length=_MAX_KEYS_V1)]

    @model_validator(mode="after")
    def key_ids_are_unique(self) -> "OidcJwksV1":
        key_ids = [key.kid for key in self.keys]
        if len(key_ids) != len(set(key_ids)):
            raise ValueError("OIDC JWKS key IDs must be unique")
        return self


def authenticate_github_pull_code_caller_v1(
    token: str,
    *,
    configuration: GitHubPullCodeOidcConfigV1,
    jwks: OidcJwksV1,
    now: int,
) -> PrincipalContext:
    """Verify one bearer token and return only its stable, tenant-bound internal identity."""

    try:
        configuration = _validated_configuration(configuration)
        jwks = _validated_jwks(jwks)
        if (
            not configuration.enabled
            or configuration.issuer is None
            or configuration.audience is None
        ):
            raise ValueError("disabled")
        if type(token) is not str or not token or len(token.encode("utf-8")) > _MAX_TOKEN_BYTES_V1:
            raise ValueError("token")
        if type(now) is not int or isinstance(now, bool) or now < 0:
            raise ValueError("clock")

        header, unverified_claims = _strict_jwt_json(token)
        required_kid = _validated_header_key_id(header)
        selected = [key for key in jwks.keys if key.kid == required_kid]
        if len(selected) != 1:
            raise ValueError("key")
        public_key = cast(RSAPublicKey, RSAAlgorithm.from_jwk(selected[0].model_dump_json()))
        claims = jwt.decode(
            token,
            key=public_key,
            algorithms=["RS256"],
            audience=configuration.audience,
            issuer=configuration.issuer,
            options={
                "require": ["iss", "aud", "sub", "org_id", "iat", "exp"],
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
            },
        )
        if claims != unverified_claims:
            raise ValueError("claims")
        _validate_temporal_claims(claims, configuration=configuration, now=now)
        subject = claims["sub"]
        organization_id = claims["org_id"]
        if (
            type(subject) is not str
            or not subject
            or len(subject) > 1024
            or type(organization_id) is not str
        ):
            raise ValueError("identity")
        matches = [
            binding
            for binding in configuration.tenant_bindings
            if binding.organization_id == organization_id
        ]
        if len(matches) != 1:
            raise ValueError("organization")
        principal_id = PrincipalId(
            "oidc_v1_"
            + hashlib.sha256(
                _PRINCIPAL_ID_DOMAIN_V1
                + configuration.issuer.encode("utf-8")
                + b"\x00"
                + subject.encode("utf-8")
            ).hexdigest()
        )
        return PrincipalContext(
            tenant_id=matches[0].tenant_id,
            principal_id=principal_id,
            compartments=frozenset(),
            policy_version=1,
        )
    except OidcAuthenticationError:
        raise
    except Exception:
        raise OidcAuthenticationError("OIDC caller authentication failed") from None


def oidc_token_key_id_v1(token: str) -> str:
    """Return an untrusted routing key ID; authentication must still verify the complete token."""

    try:
        if type(token) is not str or not token or len(token.encode("utf-8")) > _MAX_TOKEN_BYTES_V1:
            raise ValueError("token")
        header, _ = _strict_jwt_json(token)
        return _validated_header_key_id(header)
    except Exception:
        raise OidcAuthenticationError("OIDC caller authentication failed") from None


def oidc_token_untrusted_issuer_v1(token: str) -> str:
    """Return an allowlist-routing hint; the selected verifier must authenticate the token."""

    try:
        if type(token) is not str or not token or len(token.encode("utf-8")) > _MAX_TOKEN_BYTES_V1:
            raise ValueError("token")
        _, claims = _strict_jwt_json(token)
        issuer = claims.get("iss")
        if type(issuer) is not str:
            raise ValueError("issuer")
        return _validated_oidc_issuer_url_v1(issuer)
    except Exception:
        raise OidcAuthenticationError("OIDC caller authentication failed") from None


def _validated_configuration(
    configuration: GitHubPullCodeOidcConfigV1,
) -> GitHubPullCodeOidcConfigV1:
    if type(configuration) is not GitHubPullCodeOidcConfigV1:
        raise TypeError("OIDC authentication requires exact configuration")
    return GitHubPullCodeOidcConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )


def _validated_oidc_issuer_url_v1(value: str) -> str:
    parsed = urlsplit(value)
    try:
        _ = parsed.port
    except ValueError as error:
        raise ValueError("OIDC issuer port is invalid") from error
    if (
        not value
        or len(value) > 1024
        or value != value.strip()
        or any(ord(character) < 32 or ord(character) == 127 for character in value)
        or "\\" in value
        or parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("OIDC issuer must be an https URL without credentials or query")
    return value


def _validated_jwks(jwks: OidcJwksV1) -> OidcJwksV1:
    if type(jwks) is not OidcJwksV1:
        raise TypeError("OIDC authentication requires exact JWKS")
    return OidcJwksV1.model_validate(jwks.model_dump(mode="python"), strict=True)


def _strict_jwt_json(token: str) -> tuple[dict[str, Any], dict[str, Any]]:
    parts = token.split(".")
    if len(parts) != 3 or any(not part for part in parts):
        raise ValueError("compact JWT")
    header = _decode_json_object(parts[0])
    claims = _decode_json_object(parts[1])
    return header, claims


def _validated_header_key_id(header: dict[str, Any]) -> str:
    if set(header) not in ({"alg", "kid"}, {"alg", "kid", "typ"}):
        raise ValueError("header")
    key_id = header["kid"]
    if (
        header["alg"] != "RS256"
        or header.get("typ", "JWT") != "JWT"
        or type(key_id) is not str
        or not key_id
        or len(key_id) > 256
    ):
        raise ValueError("header")
    return key_id


def _decode_json_object(segment: str) -> dict[str, Any]:
    padding = "=" * (-len(segment) % 4)
    try:
        raw = base64.urlsafe_b64decode((segment + padding).encode("ascii"))
        result = json.loads(raw, object_pairs_hook=_unique_json_object)
    except (
        UnicodeEncodeError,
        UnicodeDecodeError,
        binascii.Error,
        json.JSONDecodeError,
        ValueError,
    ) as error:
        raise ValueError("JWT JSON") from error
    if type(result) is not dict:
        raise ValueError("JWT object")
    return result


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for pair in pairs:
        if not isinstance(pair, tuple) or len(pair) != 2 or type(pair[0]) is not str:
            raise ValueError("JWT object")
        key, value = pair
        if key in result:
            raise ValueError("duplicate JWT member")
        result[key] = value
    return result


def _validate_temporal_claims(
    claims: dict[str, Any], *, configuration: GitHubPullCodeOidcConfigV1, now: int
) -> None:
    values = tuple(claims.get(name) for name in ("iat", "exp"))
    if any(type(value) is not int for value in values):
        raise ValueError("time")
    issued_at, expires_at = values
    assert isinstance(issued_at, int)
    assert isinstance(expires_at, int)
    not_before = claims.get("nbf", issued_at)
    if type(not_before) is not int:
        raise ValueError("time")
    if (
        expires_at <= now
        or not_before > now + configuration.clock_skew_seconds
        or issued_at > now + configuration.clock_skew_seconds
        or issued_at < now - configuration.maximum_token_age_seconds
        or expires_at <= issued_at
        or expires_at - issued_at > configuration.maximum_token_age_seconds
    ):
        raise ValueError("time")


def _decode_base64url_uint(value: str) -> int:
    padding = "=" * (-len(value) % 4)
    try:
        raw = base64.urlsafe_b64decode((value + padding).encode("ascii"))
    except (UnicodeEncodeError, binascii.Error) as error:
        raise ValueError("invalid base64url integer") from error
    if not raw or (len(raw) > 1 and raw[0] == 0):
        raise ValueError("invalid base64url integer")
    return int.from_bytes(raw, "big")
