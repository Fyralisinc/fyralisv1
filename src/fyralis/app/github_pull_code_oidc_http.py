"""Disabled HTTP request boundary for authenticated pull-code admission decisions."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from fyralis.app.github_pull_code_admission import (
    GitHubPullCodeAdmissionCommandV1,
    GitHubPullCodeAdmissionConflict,
    GitHubPullCodeAdmissionIdentityV1,
)
from fyralis.app.github_pull_code_identity import OidcAuthenticationError
from fyralis.foundation import Contract

_DECISION_PATH_V1 = "/v1/github/pull-code/admission-decisions"
_MAXIMUM_BODY_BYTES_V1 = 65_536
_MAXIMUM_HEADER_COUNT_V1 = 32
_MAXIMUM_HEADER_BYTES_V1 = 32_768
_MAXIMUM_TOKEN_BYTES_V1 = 16_384


class GitHubPullCodeOidcHttpConfigV1(Contract):
    schema_version: Literal["github-pull-code-oidc-http-config-v1"] = (
        "github-pull-code-oidc-http-config-v1"
    )
    enabled: bool = False


class GitHubPullCodeAdmissionHttpRequestV1(Contract):
    schema_version: Literal["github-pull-code-admission-http-request-v1"] = (
        "github-pull-code-admission-http-request-v1"
    )
    identity: GitHubPullCodeAdmissionIdentityV1
    command: GitHubPullCodeAdmissionCommandV1


@dataclass(frozen=True)
class GitHubPullCodeOidcHttpResponseV1:
    status: int
    headers: dict[str, str] = field(repr=False)
    body: bytes = field(repr=False)


class _DecisionService(Protocol):
    def decide(
        self,
        identity: GitHubPullCodeAdmissionIdentityV1,
        command: GitHubPullCodeAdmissionCommandV1,
        *,
        bearer_token: str,
    ) -> object: ...


class _HeaderError(ValueError):
    def __init__(self, *, authentication: bool = False) -> None:
        self.authentication = authentication
        super().__init__("invalid request header")


class GitHubPullCodeOidcHttpHandlerV1:
    """Parse one strict bearer-authenticated command without owning a network listener."""

    def __init__(
        self,
        configuration: GitHubPullCodeOidcHttpConfigV1,
        *,
        decisions: _DecisionService,
    ) -> None:
        if type(configuration) is not GitHubPullCodeOidcHttpConfigV1:
            raise TypeError("OIDC HTTP boundary requires exact configuration")
        if not callable(getattr(decisions, "decide", None)):
            raise TypeError("OIDC HTTP boundary requires a decision service")
        self._configuration = GitHubPullCodeOidcHttpConfigV1.model_validate(
            configuration.model_dump(mode="python"), strict=True
        )
        self._decisions = decisions

    def handle(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
    ) -> GitHubPullCodeOidcHttpResponseV1:
        if type(method) is not str or type(target) is not str or target != _DECISION_PATH_V1:
            return _response(404, b"not found\n")
        if not self._configuration.enabled:
            return _response(404, b"not found\n")
        if method != "POST":
            return _response(405, b"method not allowed\n", extra_headers={"Allow": "POST"})
        if type(body) is not bytes:
            return _response(400, b"invalid request\n")
        if len(body) > _MAXIMUM_BODY_BYTES_V1:
            return _response(413, b"request exceeded byte bound\n")
        try:
            normalized = _normalized_headers(headers)
        except _HeaderError as error:
            if error.authentication:
                return _authentication_required()
            return _response(400, b"invalid request\n")
        try:
            token = _bearer_token(normalized)
        except _HeaderError:
            return _authentication_required()
        if normalized.get("content-type") != "application/json":
            return _response(415, b"unsupported request content type\n")
        if "transfer-encoding" in normalized or "content-encoding" in normalized:
            return _response(400, b"invalid request\n")
        length = normalized.get("content-length")
        if length is not None and (
            not length.isascii() or not length.isdigit() or int(length) != len(body)
        ):
            return _response(400, b"invalid request\n")
        try:
            parsed_body = _strict_json_object(body)
            request = GitHubPullCodeAdmissionHttpRequestV1.model_validate_json(
                json.dumps(parsed_body, sort_keys=True, separators=(",", ":")), strict=True
            )
        except Exception:
            return _response(400, b"invalid request\n")
        try:
            self._decisions.decide(
                request.identity,
                request.command,
                bearer_token=token,
            )
        except OidcAuthenticationError:
            return _authentication_required()
        except PermissionError:
            return _response(403, b"decision forbidden\n")
        except GitHubPullCodeAdmissionConflict:
            return _response(409, b"decision conflict\n")
        except Exception:
            return _response(503, b"decision unavailable\n")
        return _response(204, b"")


def _normalized_headers(headers: Sequence[tuple[str, str]]) -> dict[str, str]:
    if not isinstance(headers, Sequence) or isinstance(headers, (str, bytes)):
        raise _HeaderError()
    if len(headers) > _MAXIMUM_HEADER_COUNT_V1:
        raise _HeaderError()
    normalized: dict[str, str] = {}
    total_bytes = 0
    for item in headers:
        if not isinstance(item, tuple) or len(item) != 2:
            raise _HeaderError()
        name, value = item
        if type(name) is not str or type(value) is not str:
            raise _HeaderError()
        try:
            raw_name = name.encode("ascii")
            raw_value = value.encode("ascii")
        except UnicodeEncodeError:
            raise _HeaderError(authentication=name.casefold() == "authorization") from None
        lowered = name.casefold()
        if (
            not raw_name
            or not all(character.isalnum() or character == "-" for character in name)
            or "\r" in value
            or "\n" in value
            or lowered in normalized
        ):
            raise _HeaderError(authentication=lowered == "authorization")
        total_bytes += len(raw_name) + len(raw_value)
        if total_bytes > _MAXIMUM_HEADER_BYTES_V1:
            raise _HeaderError(authentication=lowered == "authorization")
        normalized[lowered] = value
    return normalized


def _bearer_token(headers: Mapping[str, str]) -> str:
    authorization = headers.get("authorization")
    if authorization is None or not authorization.startswith("Bearer "):
        raise _HeaderError(authentication=True)
    token = authorization.removeprefix("Bearer ")
    if (
        not token
        or any(character.isspace() for character in token)
        or len(token.encode("ascii")) > _MAXIMUM_TOKEN_BYTES_V1
    ):
        raise _HeaderError(authentication=True)
    return token


def _strict_json_object(raw: bytes) -> dict[str, object]:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON member")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=unique)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise ValueError("invalid request JSON") from error
    if type(value) is not dict:
        raise ValueError("request JSON must be an object")
    return value


def _authentication_required() -> GitHubPullCodeOidcHttpResponseV1:
    return _response(
        401,
        b"authentication required\n",
        extra_headers={"WWW-Authenticate": "Bearer"},
    )


def _response(
    status: int,
    body: bytes,
    *,
    extra_headers: Mapping[str, str] | None = None,
) -> GitHubPullCodeOidcHttpResponseV1:
    headers = {
        "Cache-Control": "no-store",
        "Content-Length": str(len(body)),
        "Content-Security-Policy": "default-src 'none'",
        "Content-Type": "text/plain; charset=utf-8",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        **dict(extra_headers or {}),
    }
    return GitHubPullCodeOidcHttpResponseV1(status=status, headers=headers, body=body)
