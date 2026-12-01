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
from .errors import (
    GitHubAcquisitionConflict,
    GitHubAcquisitionError,
    GitHubAcquisitionUnavailable,
    github_retry_delay_seconds,
)
from .policy import GITHUB_NATIVE_WEBHOOK_EVENTS_V1, github_permissions_for_capabilities_v1
from .types import GitHubAccountTypeV1, GitHubCapabilityV1, GitHubInstallationAuthorityV1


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


@dataclass(frozen=True)
class GitHubAppInstallationDiscoveryConfigV1:
    app_id: int
    owner_id: int
    owner_type: GitHubAccountTypeV1
    enabled_capabilities: tuple[GitHubCapabilityV1, ...]
    http_limits: SourceHttpLimitsV1
    page_size: int = 100
    max_pages: int = 10
    api_origin: str = "https://api.github.com"
    api_version: str = "2022-11-28"

    def __post_init__(self) -> None:
        if (
            type(self.app_id) is not int
            or self.app_id < 1
            or type(self.owner_id) is not int
            or self.owner_id < 1
            or not isinstance(self.owner_type, GitHubAccountTypeV1)
            or not self.enabled_capabilities
            or len(self.enabled_capabilities) != len(set(self.enabled_capabilities))
            or any(
                not isinstance(capability, GitHubCapabilityV1)
                for capability in self.enabled_capabilities
            )
            or GitHubCapabilityV1.METADATA not in self.enabled_capabilities
            or not isinstance(self.http_limits, SourceHttpLimitsV1)
            or not 1 <= self.page_size <= 100
            or not 1 <= self.max_pages <= 100
            or self.api_origin != "https://api.github.com"
            or self.api_version != "2022-11-28"
        ):
            raise ValueError("GitHub App installation discovery settings are invalid")


@dataclass(frozen=True)
class GitHubDiscoveredAppInstallationV1:
    installation_id: int
    account_id: int
    account_login: str
    account_type: GitHubAccountTypeV1
    repository_selection: str


@dataclass(frozen=True)
class GitHubRepositoryDiscoveryTokenConfigV1:
    app_id: int
    installation_id: int
    enabled_capabilities: tuple[GitHubCapabilityV1, ...]
    http_limits: SourceHttpLimitsV1
    api_origin: str = "https://api.github.com"
    api_version: str = "2022-11-28"

    def __post_init__(self) -> None:
        if (
            type(self.app_id) is not int
            or self.app_id < 1
            or type(self.installation_id) is not int
            or self.installation_id < 1
            or not self.enabled_capabilities
            or len(self.enabled_capabilities) != len(set(self.enabled_capabilities))
            or any(
                not isinstance(capability, GitHubCapabilityV1)
                for capability in self.enabled_capabilities
            )
            or GitHubCapabilityV1.METADATA not in self.enabled_capabilities
            or not isinstance(self.http_limits, SourceHttpLimitsV1)
            or self.api_origin != "https://api.github.com"
            or self.api_version != "2022-11-28"
        ):
            raise ValueError("GitHub repository discovery token settings are invalid")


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
    return github_permissions_for_capabilities_v1(authority.enabled_capabilities)


def _app_jwt(
    app_id: int,
    private_key: GitHubAppPrivateKeyV1,
    now: datetime,
) -> str:
    claims = {
        "iat": int((now - timedelta(seconds=60)).timestamp()),
        "exp": int((now + timedelta(minutes=9)).timestamp()),
        "iss": str(app_id),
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
    limits: SourceHttpLimitsV1,
    *,
    opener: OpenerDirector | Any,
    sleep: Callable[[float], None],
) -> bytes:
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
                    raise GitHubAcquisitionUnavailable(
                        "GitHub token rate limit cannot be retried within the configured bound",
                        retry_after_seconds=github_retry_delay_seconds(
                            retry_after, error.headers.get("X-RateLimit-Reset")
                        ),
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
            raise GitHubAcquisitionUnavailable(
                "GitHub token exchange retry limit exhausted",
                retry_after_seconds=max(30, int(delay)),
            )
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


def discover_github_app_installation_v1(
    configuration: GitHubAppInstallationDiscoveryConfigV1,
    private_key: GitHubAppPrivateKeyV1,
    *,
    clock: Clock | None = None,
    opener: OpenerDirector | Any | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> GitHubDiscoveredAppInstallationV1:
    """Derive the exact installed account authority from the authenticated App API."""

    current_clock = clock or SystemClock()
    active_opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
    expected_permissions = github_permissions_for_capabilities_v1(
        configuration.enabled_capabilities
    )
    matches: list[GitHubDiscoveredAppInstallationV1] = []
    limits = configuration.http_limits
    for page in range(1, configuration.max_pages + 1):
        encoded_jwt = _app_jwt(
            configuration.app_id,
            private_key,
            current_clock.now().astimezone(UTC),
        )
        request = Request(
            (
                f"{configuration.api_origin}/app/installations"
                f"?per_page={configuration.page_size}&page={page}"
            ),
            method="GET",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {encoded_jwt}",
                "X-GitHub-Api-Version": configuration.api_version,
            },
        )
        raw: bytes | None = None
        for attempt in range(1, limits.max_attempts + 1):
            try:
                with active_opener.open(
                    request, timeout=limits.request_timeout_seconds
                ) as response:
                    raw = _read_response(response, limits.max_response_bytes)
                    break
            except HTTPError as error:
                retry_after = error.headers.get("Retry-After")
                rate_limited = error.code == 429 or (
                    error.code == 403
                    and (
                        retry_after is not None or error.headers.get("X-RateLimit-Remaining") == "0"
                    )
                )
                if rate_limited:
                    if (
                        retry_after is None
                        or not retry_after.isascii()
                        or not retry_after.isdigit()
                        or int(retry_after) > limits.max_retry_after_seconds
                    ):
                        raise GitHubAcquisitionUnavailable(
                            "GitHub installation discovery rate limit is outside the retry bound",
                            retry_after_seconds=github_retry_delay_seconds(
                                retry_after, error.headers.get("X-RateLimit-Reset")
                            ),
                        ) from error
                    delay = float(int(retry_after))
                elif error.code in {401, 403, 404}:
                    raise GitHubAcquisitionError(
                        "GitHub App installation discovery authority was rejected"
                    ) from error
                elif 500 <= error.code <= 599:
                    delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
                else:
                    raise GitHubAcquisitionError(
                        f"GitHub installation discovery failed (HTTP {error.code})"
                    ) from error
            except (TimeoutError, URLError):
                delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
            if attempt == limits.max_attempts:
                raise GitHubAcquisitionUnavailable(
                    "GitHub installation discovery retry limit exhausted",
                    retry_after_seconds=max(30, int(delay)),
                )
            sleep(delay)
        if raw is None:
            raise AssertionError("unreachable")
        values = _closed_list(raw)
        for value in values:
            installation = _parse_app_installation(
                value,
                expected_app_id=configuration.app_id,
                expected_permissions=expected_permissions,
            )
            if (
                installation.account_id == configuration.owner_id
                and installation.account_type is configuration.owner_type
            ):
                matches.append(installation)
        if len(values) < configuration.page_size:
            break
        if page == configuration.max_pages:
            raise GitHubAcquisitionError(
                "GitHub installation discovery exceeded the configured page bound"
            )
    if len(matches) != 1:
        raise GitHubAcquisitionError(
            "GitHub App must have exactly one active selected-repository installation "
            "for its reviewed owner. Open the App installation link, finish installation for "
            "the reviewed organization, choose Only select repositories, and retry verification. "
            "If GitHub shows a pending request, an organization owner must approve it first."
        )
    return matches[0]


def mint_github_repository_discovery_token_v1(
    configuration: GitHubRepositoryDiscoveryTokenConfigV1,
    private_key: GitHubAppPrivateKeyV1,
    *,
    clock: Clock | None = None,
    opener: OpenerDirector | Any | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> GitHubRuntimeCredentialV1:
    """Mint an un-narrowed token only for discovering the selected installation inventory."""

    now = (clock or SystemClock()).now().astimezone(UTC)
    request = Request(
        (
            f"{configuration.api_origin}/app/installations/"
            f"{configuration.installation_id}/access_tokens"
        ),
        data=json.dumps(
            {
                "permissions": github_permissions_for_capabilities_v1(
                    configuration.enabled_capabilities
                )
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode(),
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": ("Bearer " + _app_jwt(configuration.app_id, private_key, now)),
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": configuration.api_version,
        },
    )
    raw = _post_token_request(
        request,
        configuration.http_limits,
        opener=opener or build_opener(ProxyHandler({}), _NoRedirects()),
        sleep=sleep,
    )
    value = _closed_json(raw)
    token = value.get("token")
    if (
        type(token) is not str
        or not token
        or len(token) > 4096
        or value.get("repository_selection") != "selected"
        or value.get("permissions")
        != github_permissions_for_capabilities_v1(configuration.enabled_capabilities)
    ):
        raise GitHubAcquisitionError(
            "GitHub repository discovery token differs from the reviewed installation"
        )
    _parse_expiration(value.get("expires_at"), now)
    return GitHubRuntimeCredentialV1(secret=SecretStr(token))


def _closed_list(raw: bytes) -> list[dict[str, object]]:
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
        raise GitHubAcquisitionError("GitHub returned malformed installation JSON") from error
    if type(value) is not list or any(type(item) is not dict for item in value):
        raise GitHubAcquisitionError("GitHub returned malformed installation JSON")
    return value


def _parse_app_installation(
    value: dict[str, object],
    *,
    expected_app_id: int,
    expected_permissions: dict[str, str],
) -> GitHubDiscoveredAppInstallationV1:
    account = value.get("account")
    events = value.get("events")
    if (
        not {
            "account",
            "app_id",
            "events",
            "id",
            "permissions",
            "repository_selection",
            "suspended_at",
        }
        <= value.keys()
        or value.get("app_id") != expected_app_id
        or value.get("permissions") != expected_permissions
        or type(events) is not list
        or any(type(item) is not str for item in events)
        or tuple(sorted(events)) != GITHUB_NATIVE_WEBHOOK_EVENTS_V1
        or value.get("repository_selection") != "selected"
        or value.get("suspended_at") is not None
        or type(account) is not dict
    ):
        raise GitHubAcquisitionError("GitHub App installation differs from the reviewed manifest")
    installation_id = value.get("id")
    account_id = account.get("id")
    account_login = account.get("login")
    account_type = account.get("type")
    if (
        type(installation_id) is not int
        or installation_id < 1
        or type(account_id) is not int
        or account_id < 1
        or type(account_login) is not str
        or not account_login.strip()
        or len(account_login) > 512
        or type(account_type) is not str
    ):
        raise GitHubAcquisitionError("GitHub returned malformed installation identity")
    try:
        normalized_type = GitHubAccountTypeV1(account_type.casefold())
    except ValueError as error:
        raise GitHubAcquisitionError("GitHub returned unsupported installation owner") from error
    return GitHubDiscoveredAppInstallationV1(
        installation_id=installation_id,
        account_id=account_id,
        account_login=account_login,
        account_type=normalized_type,
        repository_selection="selected",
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
    encoded_jwt = _app_jwt(authority.github_app_id, private_key, now)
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
        configuration.http_limits,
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
    encoded_jwt = _app_jwt(authority.github_app_id, private_key, now)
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
            with active_opener.open(request, timeout=limits.request_timeout_seconds) as response:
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
