from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from types import MappingProxyType
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

import jwt
from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.foundation import Clock, SystemClock

from .acquisition import GitHubDiscoveredRepositoryV1, GitHubRuntimeCredentialV1
from .errors import GitHubAcquisitionConflict, GitHubAcquisitionError
from .types import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
    GitHubRepositorySelectionV1,
)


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
    repository_selection: GitHubRepositorySelectionV1 = GitHubRepositorySelectionV1.SELECTED


@dataclass(frozen=True)
class GitHubAllRepositoriesDiscoveryConfigV1:
    github_app_id: int
    enabled_capabilities: tuple[GitHubCapabilityV1, ...]
    http_limits: SourceHttpLimitsV1
    page_size: int = 100
    max_pages: int = 100
    github_cloud_api_base_url: str = "https://api.github.com"
    github_api_version: str = "2022-11-28"

    def __post_init__(self) -> None:
        if self.github_app_id < 1:
            raise ValueError("GitHub App ID must be positive")
        if self.github_cloud_api_base_url != "https://api.github.com":
            raise ValueError("GitHub App discovery origin must be GitHub Cloud")
        if not 1 <= self.page_size <= 100 or not 1 <= self.max_pages <= 10_000:
            raise ValueError("GitHub App discovery pagination bound is invalid")
        capabilities = tuple(sorted(self.enabled_capabilities, key=lambda item: item.value))
        if (
            not capabilities
            or len(capabilities) != len(set(capabilities))
            or GitHubCapabilityV1.METADATA not in capabilities
        ):
            raise ValueError("GitHub App discovery capabilities are invalid")
        object.__setattr__(self, "enabled_capabilities", capabilities)


@dataclass(frozen=True)
class GitHubAllRepositoriesDiscoveryV1:
    github_app_id: int
    provider_installation_id: int
    provider_account_id: int
    provider_account_type: GitHubAccountTypeV1
    repositories: tuple[GitHubDiscoveredRepositoryV1, ...]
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


def _closed_json_value(raw: bytes) -> object:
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
    return value


def _closed_json(raw: bytes) -> dict[str, object]:
    value = _closed_json_value(raw)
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
    return _app_jwt_for_id(authority.github_app_id, private_key, now)


def _app_jwt_for_id(
    github_app_id: int,
    private_key: GitHubAppPrivateKeyV1,
    now: datetime,
) -> str:
    claims = {
        "iat": int((now - timedelta(seconds=60)).timestamp()),
        "exp": int((now + timedelta(minutes=9)).timestamp()),
        "iss": str(github_app_id),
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
    configuration: GitHubAppTokenExchangeConfigV1 | GitHubAllRepositoriesDiscoveryConfigV1,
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
    if value.get("repository_selection") != authority.repository_selection.value:
        raise GitHubAcquisitionError("GitHub token repository selection differs from authority")

    expected_permissions = _requested_permissions(authority)
    permissions = value.get("permissions")
    if type(permissions) is not dict or permissions != expected_permissions:
        raise GitHubAcquisitionError("GitHub token permission set differs from authority")

    repositories = value.get("repositories")
    if authority.repository_selection is GitHubRepositorySelectionV1.ALL:
        if repositories is not None:
            raise GitHubAcquisitionError("GitHub all-repository token returned an ambiguous set")
        actual_ids: tuple[int, ...] = ()
    elif type(repositories) is not list:
        raise GitHubAcquisitionError("GitHub token repository set is malformed")
    else:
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
        repository_selection=authority.repository_selection,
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
    if (
        authority.repository_selection is GitHubRepositorySelectionV1.SELECTED
        and len(authority.allowed_repository_ids) > 500
    ):
        raise GitHubAcquisitionError("GitHub token repository allowlist exceeds provider bound")
    if current_authority() != authority:
        raise GitHubAcquisitionConflict("GitHub installation authority changed before token mint")

    current_clock = clock or SystemClock()
    now = current_clock.now().astimezone(UTC)
    encoded_jwt = _app_jwt(authority, private_key, now)
    body_value: dict[str, object] = {"permissions": _requested_permissions(authority)}
    if authority.repository_selection is GitHubRepositorySelectionV1.SELECTED:
        body_value["repository_ids"] = list(authority.allowed_repository_ids)
    body = json.dumps(
        body_value,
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


def discover_github_all_repositories_v1(
    configuration: GitHubAllRepositoriesDiscoveryConfigV1,
    private_key: GitHubAppPrivateKeyV1,
    *,
    clock: Clock | None = None,
    opener: OpenerDirector | Any | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> GitHubAllRepositoriesDiscoveryV1:
    """Discover one active `all` installation and its complete Repository inventory.

    This is the pre-authority bootstrap boundary. The returned Repository IDs must be frozen into a
    normal ``GitHubInstallationAuthorityV1`` before any raw custody or canonical work begins.
    """

    current_clock = clock or SystemClock()
    now = current_clock.now().astimezone(UTC)
    encoded_jwt = _app_jwt_for_id(configuration.github_app_id, private_key, now)
    active_opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
    common_headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {encoded_jwt}",
        "X-GitHub-Api-Version": configuration.github_api_version,
    }

    installations: dict[int, dict[str, object]] = {}
    for page_number in range(1, configuration.max_pages + 1):
        request = Request(
            (
                f"{configuration.github_cloud_api_base_url}/app/installations?"
                f"{urlencode({'page': page_number, 'per_page': configuration.page_size})}"
            ),
            method="GET",
            headers=common_headers,
        )
        raw = _post_token_request(request, configuration, opener=active_opener, sleep=sleep)
        value = _closed_json_value(raw)
        if type(value) is not list:
            raise GitHubAcquisitionError("GitHub returned malformed App installation inventory")
        for item in value:
            if type(item) is not dict:
                raise GitHubAcquisitionError("GitHub returned malformed App installation inventory")
            installation_id = _positive_integer(item.get("id"), "installation ID")
            if installation_id in installations:
                raise GitHubAcquisitionConflict("GitHub repeated an App installation")
            installations[installation_id] = item
        if len(value) < configuration.page_size:
            break
    else:
        raise GitHubAcquisitionError("GitHub App installation discovery page bound exceeded")

    eligible = [
        item
        for item in installations.values()
        if item.get("suspended_at") is None and item.get("repository_selection") == "all"
    ]
    if len(installations) != 1 or len(eligible) != 1:
        raise GitHubAcquisitionError(
            "GitHub App discovery requires exactly one active all-repositories installation"
        )
    installation = eligible[0]
    installation_id = _positive_integer(installation.get("id"), "installation ID")
    account = installation.get("account")
    if type(account) is not dict:
        raise GitHubAcquisitionError("GitHub returned malformed installation account")
    account_id = _positive_integer(account.get("id"), "installation account ID")
    account_type_raw = account.get("type")
    if type(account_type_raw) is not str:
        raise GitHubAcquisitionError("GitHub returned malformed installation account type")
    try:
        account_type = GitHubAccountTypeV1(account_type_raw.casefold())
    except ValueError as error:
        raise GitHubAcquisitionError(
            "GitHub returned unsupported installation account type"
        ) from error

    granted_permissions = installation.get("permissions")
    requested_permissions = {
        _PERMISSION_BY_CAPABILITY[capability]: "read"
        for capability in configuration.enabled_capabilities
    }
    if type(granted_permissions) is not dict or any(
        type(name) is not str or level != "read" for name, level in granted_permissions.items()
    ):
        raise GitHubAcquisitionError("GitHub App installation is not read-only")
    if any(granted_permissions.get(name) != "read" for name in requested_permissions):
        raise GitHubAcquisitionError("GitHub App installation lacks a required read permission")

    token_request = Request(
        (
            f"{configuration.github_cloud_api_base_url}/app/installations/"
            f"{installation_id}/access_tokens"
        ),
        data=json.dumps(
            {"permissions": requested_permissions}, sort_keys=True, separators=(",", ":")
        ).encode(),
        method="POST",
        headers={**common_headers, "Content-Type": "application/json"},
    )
    token_raw = _post_token_request(token_request, configuration, opener=active_opener, sleep=sleep)
    token_value = _closed_json(token_raw)
    token = token_value.get("token")
    if type(token) is not str or not token or len(token) > 4096:
        raise GitHubAcquisitionError("GitHub token response is malformed")
    if token_value.get("repository_selection") != "all" or "repositories" in token_value:
        raise GitHubAcquisitionError("GitHub bootstrap token is not all-repositories exact")
    if token_value.get("permissions") != requested_permissions:
        raise GitHubAcquisitionError("GitHub token permission set differs from requested scope")
    expires_at = _parse_expiration(token_value.get("expires_at"), now)

    token_headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": configuration.github_api_version,
    }
    repositories: dict[int, GitHubDiscoveredRepositoryV1] = {}
    total_count: int | None = None
    for page_number in range(1, configuration.max_pages + 1):
        repository_request = Request(
            (
                f"{configuration.github_cloud_api_base_url}/installation/repositories?"
                f"{urlencode({'page': page_number, 'per_page': configuration.page_size})}"
            ),
            method="GET",
            headers=token_headers,
        )
        repository_raw = _post_token_request(
            repository_request, configuration, opener=active_opener, sleep=sleep
        )
        repository_value = _closed_json(repository_raw)
        current_total = _positive_integer(repository_value.get("total_count"), "repository total")
        if total_count is None:
            total_count = current_total
        elif current_total != total_count:
            raise GitHubAcquisitionConflict(
                "GitHub repository total changed during all-repositories discovery"
            )
        page = repository_value.get("repositories")
        if type(page) is not list:
            raise GitHubAcquisitionError("GitHub returned malformed repository inventory")
        for item in page:
            if type(item) is not dict or type(item.get("owner")) is not dict:
                raise GitHubAcquisitionError("GitHub returned malformed repository inventory")
            owner = item["owner"]
            assert isinstance(owner, dict)
            repository_id = _positive_integer(item.get("id"), "repository ID")
            owner_id = _positive_integer(owner.get("id"), "repository owner ID")
            owner_type_raw = owner.get("type")
            if type(owner_type_raw) is not str:
                raise GitHubAcquisitionError("GitHub returned malformed repository owner type")
            try:
                owner_type = GitHubAccountTypeV1(owner_type_raw.casefold())
            except ValueError as error:
                raise GitHubAcquisitionError(
                    "GitHub returned unsupported repository owner type"
                ) from error
            if owner_id != account_id or owner_type is not account_type:
                raise GitHubAcquisitionError(
                    "GitHub repository is outside the installation account"
                )
            name = item.get("name")
            full_name = item.get("full_name")
            if (
                type(name) is not str
                or not name.strip()
                or type(full_name) is not str
                or not full_name.strip()
            ):
                raise GitHubAcquisitionError("GitHub returned malformed repository identity")
            parsed = GitHubDiscoveredRepositoryV1(
                repository_id=repository_id,
                name=name,
                full_name=full_name,
                owner_id=owner_id,
                owner_type=owner_type,
            )
            previous = repositories.get(repository_id)
            if previous is not None and previous != parsed:
                raise GitHubAcquisitionConflict(
                    "GitHub repeated a repository with different content"
                )
            repositories[repository_id] = parsed
        if len(repositories) >= current_total:
            break
        if not page:
            raise GitHubAcquisitionError("GitHub repository pagination ended before total")
    else:
        raise GitHubAcquisitionError("GitHub repository discovery page bound exceeded")
    if total_count is None or len(repositories) != total_count:
        raise GitHubAcquisitionError("GitHub repository discovery was incomplete")

    return GitHubAllRepositoriesDiscoveryV1(
        github_app_id=configuration.github_app_id,
        provider_installation_id=installation_id,
        provider_account_id=account_id,
        provider_account_type=account_type,
        repositories=tuple(repositories[item] for item in sorted(repositories)),
        permissions=MappingProxyType(requested_permissions),
        expires_at=expires_at,
        credential=GitHubRuntimeCredentialV1(secret=SecretStr(token)),
    )


def _positive_integer(value: object, label: str) -> int:
    if type(value) is not int or value < 1:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value
