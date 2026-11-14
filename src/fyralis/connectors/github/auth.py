from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

import jwt
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.foundation import Clock, SystemClock

from .acquisition import GitHubRuntimeCredentialV1
from .errors import GitHubAcquisitionConflict, GitHubAcquisitionError
from .types import GitHubCapabilityV1, GitHubInstallationAuthorityV1


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        req: Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


@dataclass(frozen=True)
class GitHubAppPrivateKeyV1:
    private_key: SecretStr


@dataclass(frozen=True)
class GitHubAppTokenExchangeConfigV1:
    authority: GitHubInstallationAuthorityV1
    http_limits: SourceHttpLimitsV1


@dataclass(frozen=True)
class GitHubInstallationTokenV1:
    installation_generation: int
    repository_ids: tuple[int, ...]
    permissions: Mapping[str, str]
    expires_at: datetime
    credential: GitHubRuntimeCredentialV1


_PERMISSION_BY_CAPABILITY = MappingProxyType(
    {
        GitHubCapabilityV1.ACTIONS: "actions",
        GitHubCapabilityV1.CHECKS: "checks",
        GitHubCapabilityV1.CONTENTS: "contents",
        GitHubCapabilityV1.DEPLOYMENTS: "deployments",
        GitHubCapabilityV1.ISSUES: "issues",
        GitHubCapabilityV1.MEMBERS: "members",
        GitHubCapabilityV1.METADATA: "metadata",
        GitHubCapabilityV1.PULL_REQUESTS: "pull_requests",
        GitHubCapabilityV1.STATUSES: "statuses",
    }
)


def _closed_json(raw: bytes) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for name, item in pairs:
            if name in value:
                raise ValueError("duplicate JSON field")
            value[name] = item
        return value

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GitHubAcquisitionError("GitHub returned malformed JSON") from error
    if type(value) is not dict:
        raise GitHubAcquisitionError("GitHub returned malformed token response")
    return value


def _requested_permissions(authority: GitHubInstallationAuthorityV1) -> dict[str, str]:
    return {
        _PERMISSION_BY_CAPABILITY[capability]: "read"
        for capability in authority.enabled_capabilities
    }


def _app_jwt(
    authority: GitHubInstallationAuthorityV1,
    private_key: GitHubAppPrivateKeyV1,
    now: datetime,
) -> str:
    claims = {
        "iat": int((now - timedelta(seconds=60)).timestamp()),
        "exp": int((now + timedelta(minutes=9)).timestamp()),
        "iss": str(authority.github_app_id),
    }
    try:
        encoded = jwt.encode(
            claims,
            private_key.private_key.get_secret_value(),
            algorithm="RS256",
        )
    except Exception as error:
        raise GitHubAcquisitionError("GitHub App private key is invalid") from error
    if not isinstance(encoded, str) or not encoded:
        raise GitHubAcquisitionError("GitHub App private key is invalid")
    return encoded


def _read_response(response: Any, limit: int) -> bytes:
    raw = response.read(limit + 1)
    if type(raw) is not bytes:
        raise GitHubAcquisitionError("GitHub token response is malformed")
    if len(raw) > limit:
        raise GitHubAcquisitionError("GitHub token response exceeded the configured byte bound")
    return raw


def _post_token_request(
    request: Request,
    configuration: GitHubAppTokenExchangeConfigV1,
    *,
    opener: OpenerDirector | Any,
    sleep: Callable[[float], None],
) -> bytes:
    limits = configuration.http_limits
    for attempt in range(1, limits.max_attempts + 1):
        try:
            with opener.open(request, timeout=limits.request_timeout_seconds) as response:
                return _read_response(response, limits.max_response_bytes)
        except HTTPError as error:
            retry_after = error.headers.get("Retry-After")
            rate_limited = error.code == 429 or (
                error.code == 403
                and (retry_after is not None or error.headers.get("X-RateLimit-Remaining") == "0")
            )
            if rate_limited:
                if (
                    retry_after is None
                    or not retry_after.isascii()
                    or not retry_after.isdigit()
                    or int(retry_after) > limits.max_retry_after_seconds
                ):
                    raise GitHubAcquisitionError(
                        "GitHub token rate limit cannot be retried within the configured bound"
                    ) from error
                delay = float(int(retry_after))
            elif error.code in {401, 403, 404}:
                raise GitHubAcquisitionError(
                    "GitHub App installation authentication or access failed"
                ) from error
            elif 500 <= error.code <= 599:
                delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
            else:
                raise GitHubAcquisitionError(
                    f"GitHub token request failed (HTTP {error.code})"
                ) from error
        except (TimeoutError, URLError):
            delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
        if attempt == limits.max_attempts:
            raise GitHubAcquisitionError("GitHub token exchange retry limit exhausted")
        sleep(delay)
    raise AssertionError("unreachable")


def _parse_expiration(value: object, now: datetime) -> datetime:
    if type(value) is not str:
        raise GitHubAcquisitionError("GitHub token expiration is malformed")
    try:
        expires_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise GitHubAcquisitionError("GitHub token expiration is malformed") from error
    if expires_at.tzinfo is None:
        raise GitHubAcquisitionError("GitHub token expiration is malformed")
    expires_at = expires_at.astimezone(UTC)
    if not now + timedelta(minutes=5) <= expires_at <= now + timedelta(minutes=65):
        raise GitHubAcquisitionError("GitHub token expiration is outside the trusted bound")
    return expires_at


def _parse_token_response(
    raw: bytes,
    authority: GitHubInstallationAuthorityV1,
    now: datetime,
) -> GitHubInstallationTokenV1:
    value = _closed_json(raw)
    token = value.get("token")
    if type(token) is not str or not token or len(token) > 4096:
        raise GitHubAcquisitionError("GitHub token response is malformed")
    if value.get("repository_selection") != "selected":
        raise GitHubAcquisitionError("GitHub token repository selection is not exact")

    expected_permissions = _requested_permissions(authority)
    permissions = value.get("permissions")
    if type(permissions) is not dict or permissions != expected_permissions:
        raise GitHubAcquisitionError("GitHub token permission set differs from authority")

    repositories = value.get("repositories")
    if type(repositories) is not list:
        raise GitHubAcquisitionError("GitHub token repository set is malformed")
    repository_ids: list[int] = []
    for repository in repositories:
        if type(repository) is not dict:
            raise GitHubAcquisitionError("GitHub token repository set is malformed")
        repository_id = repository.get("id")
        if type(repository_id) is not int or repository_id < 1:
            raise GitHubAcquisitionError("GitHub token repository set is malformed")
        repository_ids.append(repository_id)
    if len(repository_ids) != len(set(repository_ids)):
        raise GitHubAcquisitionError("GitHub token repository set contains duplicates")
    actual_ids = tuple(sorted(repository_ids))
    if actual_ids != authority.allowed_repository_ids:
        raise GitHubAcquisitionError("GitHub token repository set differs from authority")

    return GitHubInstallationTokenV1(
        installation_generation=authority.installation_generation,
        repository_ids=actual_ids,
        permissions=MappingProxyType(expected_permissions),
        expires_at=_parse_expiration(value.get("expires_at"), now),
        credential=GitHubRuntimeCredentialV1(secret=SecretStr(token)),
    )


def mint_github_installation_token_v1(
    configuration: GitHubAppTokenExchangeConfigV1,
    private_key: GitHubAppPrivateKeyV1,
    *,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    clock: Clock | None = None,
    opener: OpenerDirector | Any | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> GitHubInstallationTokenV1:
    authority = configuration.authority
    if not authority.enabled:
        raise GitHubAcquisitionError("GitHub connector is disabled")
    if len(authority.allowed_repository_ids) > 500:
        raise GitHubAcquisitionError("GitHub token repository allowlist exceeds provider bound")
    if current_authority() != authority:
        raise GitHubAcquisitionConflict("GitHub installation authority changed before token mint")

    current_clock = clock or SystemClock()
    now = current_clock.now().astimezone(UTC)
    encoded_jwt = _app_jwt(authority, private_key, now)
    body = json.dumps(
        {
            "permissions": _requested_permissions(authority),
            "repository_ids": list(authority.allowed_repository_ids),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    request = Request(
        (
            f"{authority.github_cloud_api_base_url}/app/installations/"
            f"{authority.provider_installation_id}/access_tokens"
        ),
        data=body,
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {encoded_jwt}",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": authority.github_api_version,
        },
    )
    active_opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
    raw = _post_token_request(
        request,
        configuration,
        opener=active_opener,
        sleep=sleep,
    )
    if current_authority() != authority:
        raise GitHubAcquisitionConflict("GitHub installation authority changed during token mint")
    return _parse_token_response(raw, authority, now)


def uninstall_github_app_v1(
    configuration: GitHubAppTokenExchangeConfigV1,
    private_key: GitHubAppPrivateKeyV1,
    *,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    clock: Clock | None = None,
    opener: OpenerDirector | Any | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Uninstall the exact reviewed GitHub App installation with app JWT authority."""

    authority = configuration.authority
    if not authority.enabled or current_authority() != authority:
        raise GitHubAcquisitionConflict("GitHub installation authority changed before uninstall")
    now = (clock or SystemClock()).now().astimezone(UTC)
    encoded_jwt = _app_jwt(authority, private_key, now)
    request = Request(
        (
            f"{authority.github_cloud_api_base_url}/app/installations/"
            f"{authority.provider_installation_id}"
        ),
        method="DELETE",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {encoded_jwt}",
            "X-GitHub-Api-Version": authority.github_api_version,
        },
    )
    limits = configuration.http_limits
    active_opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
    for attempt in range(1, limits.max_attempts + 1):
        if current_authority() != authority:
            raise GitHubAcquisitionConflict(
                "GitHub installation authority changed during uninstall"
            )
        try:
            with active_opener.open(
                request, timeout=limits.request_timeout_seconds
            ) as response:
                status = getattr(response, "status", None)
                _read_response(response, limits.max_response_bytes)
                if status not in {202, 204}:
                    raise GitHubAcquisitionError("GitHub App uninstall returned an invalid status")
                return
        except HTTPError as error:
            if error.code == 404:
                return
            retry_after = error.headers.get("Retry-After")
            rate_limited = error.code == 429 or (
                error.code == 403
                and (retry_after is not None or error.headers.get("X-RateLimit-Remaining") == "0")
            )
            if rate_limited:
                if (
                    retry_after is None
                    or not retry_after.isascii()
                    or not retry_after.isdigit()
                    or int(retry_after) > limits.max_retry_after_seconds
                ):
                    raise GitHubAcquisitionError(
                        "GitHub uninstall rate limit cannot be retried within the configured bound"
                    ) from error
                delay = float(int(retry_after))
            elif error.code in {401, 403}:
                raise GitHubAcquisitionError(
                    "GitHub App uninstall authority was rejected"
                ) from error
            elif 500 <= error.code <= 599:
                delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
            else:
                raise GitHubAcquisitionError(
                    f"GitHub App uninstall failed (HTTP {error.code})"
                ) from error
        except (TimeoutError, URLError):
            delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
        if attempt == limits.max_attempts:
            raise GitHubAcquisitionError("GitHub App uninstall retry limit exhausted")
        sleep(delay)
    raise AssertionError("unreachable")
