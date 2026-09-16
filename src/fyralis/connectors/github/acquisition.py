import hashlib
import ipaddress
import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

from pydantic import SecretStr

from fyralis.connectors.http import SourceHttpLimitsV1

from .errors import (
    GitHubAccessOrExistenceUnknown,
    GitHubAcquisitionConflict,
    GitHubAcquisitionError,
)
from .types import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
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


class GitHubCollectionV1(StrEnum):
    WORK_ITEMS = "work_items"
    ISSUE_COMMENTS = "issue_comments"
    REVIEW_COMMENTS = "review_comments"
    PULL_REVIEWS = "pull_reviews"


@dataclass(frozen=True)
class GitHubRuntimeCredentialV1:
    secret: SecretStr


@dataclass(frozen=True)
class GitHubProviderFreeAcquisitionConfigV1:
    authority: GitHubInstallationAuthorityV1
    base_url: str
    http_limits: SourceHttpLimitsV1
    page_size: int = 100
    max_pages: int = 100
    max_resources: int = 10_000
    max_requests: int = 1_000

    def __post_init__(self) -> None:
        parsed = urlsplit(self.base_url)
        if (
            parsed.scheme != "http"
            or parsed.hostname is None
            or parsed.port is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("provider-free GitHub base URL must be a literal loopback HTTP origin")
        try:
            address = ipaddress.ip_address(parsed.hostname)
        except ValueError as error:
            raise ValueError(
                "provider-free GitHub base URL must use a literal loopback IP"
            ) from error
        if not address.is_loopback:
            raise ValueError("provider-free GitHub base URL must use a literal loopback IP")
        _validate_acquisition_bounds(self)
        object.__setattr__(self, "base_url", self.base_url.rstrip("/"))


@dataclass(frozen=True)
class GitHubCloudAcquisitionConfigV1:
    authority: GitHubInstallationAuthorityV1
    http_limits: SourceHttpLimitsV1
    page_size: int = 100
    max_pages: int = 100
    max_resources: int = 10_000
    max_requests: int = 1_000
    base_url: str = field(default="https://api.github.com", init=False)

    def __post_init__(self) -> None:
        if self.authority.github_cloud_api_base_url != self.base_url:
            raise ValueError("GitHub Cloud acquisition origin differs from authority")
        _validate_acquisition_bounds(self)


type _GitHubAcquisitionConfigurationV1 = (
    GitHubProviderFreeAcquisitionConfigV1 | GitHubCloudAcquisitionConfigV1
)


def _validate_acquisition_bounds(configuration: _GitHubAcquisitionConfigurationV1) -> None:
    if not 1 <= configuration.page_size <= 100:
        raise ValueError("GitHub page size must be between 1 and 100")
    if not 1 <= configuration.max_pages <= 10_000:
        raise ValueError("GitHub page bound is invalid")
    if not 1 <= configuration.max_resources <= 1_000_000:
        raise ValueError("GitHub resource bound is invalid")
    if not 1 <= configuration.max_requests <= 1_000_000:
        raise ValueError("GitHub request bound is invalid")


@dataclass(frozen=True)
class GitHubDiscoveredRepositoryV1:
    repository_id: int
    name: str
    full_name: str
    owner_id: int
    owner_type: GitHubAccountTypeV1


@dataclass(frozen=True)
class GitHubDiscoveryResultV1:
    installation_generation: int
    repositories: tuple[GitHubDiscoveredRepositoryV1, ...]
    ignored_repository_ids: tuple[int, ...]


@dataclass(frozen=True)
class GitHubRawPageV1:
    installation_generation: int
    repository_id: int
    collection: GitHubCollectionV1
    parent_number: int | None
    page_number: int
    items: tuple[Mapping[str, object], ...]
    raw_response: bytes
    raw_digest: str


@dataclass(frozen=True)
class GitHubAcquisitionCheckpointV1:
    installation_generation: int
    repository_id: int
    collection: GitHubCollectionV1
    parent_number: int | None
    next_page_number: int
    complete: bool
    last_page_digest: str


@dataclass(frozen=True)
class GitHubPollOutcomeV1:
    pages: tuple[GitHubRawPageV1, ...]
    checkpoint: GitHubAcquisitionCheckpointV1
    resource_count: int


def _closed_json(raw: bytes) -> object:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON field")
            result[key] = value
        return result

    try:
        return json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GitHubAcquisitionError("GitHub returned malformed JSON") from error


def _object(value: object, label: str) -> dict[str, object]:
    if type(value) is not dict:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value


def _array(value: object, label: str) -> list[object]:
    if type(value) is not list:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value


def _positive_integer(value: object, label: str) -> int:
    if type(value) is not int or value < 1:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 4096:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value


class _GitHubReadOnlyClientV1:
    def __init__(
        self,
        configuration: _GitHubAcquisitionConfigurationV1,
        credential: GitHubRuntimeCredentialV1,
        *,
        sleep: Callable[[float], None],
        opener: OpenerDirector | Any | None,
    ) -> None:
        self.configuration = configuration
        self._credential = credential
        self._sleep = sleep
        self._opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
        self._request_count = 0

    def get(self, path: str, query: Mapping[str, str | int]) -> tuple[bytes, object]:
        if not path.startswith("/") or "?" in path or "#" in path:
            raise ValueError("GitHub request path must be absolute and query-free")
        authority = self.configuration.authority
        url = f"{self.configuration.base_url}{path}?{urlencode(query)}"
        request = Request(
            url,
            method="GET",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self._credential.secret.get_secret_value()}",
                "X-GitHub-Api-Version": authority.github_api_version,
            },
        )
        limits = self.configuration.http_limits
        for attempt in range(1, limits.max_attempts + 1):
            if self._request_count >= self.configuration.max_requests:
                raise GitHubAcquisitionError("GitHub request bound exceeded")
            self._request_count += 1
            try:
                with self._opener.open(request, timeout=limits.request_timeout_seconds) as response:
                    raw = response.read(limits.max_response_bytes + 1)
                    if len(raw) > limits.max_response_bytes:
                        raise GitHubAcquisitionError(
                            "GitHub response exceeded the configured byte bound"
                        )
                    return raw, _closed_json(raw)
            except HTTPError as error:
                if error.code == 401:
                    raise GitHubAcquisitionError("GitHub authentication failed") from error
                retry_after = error.headers.get("Retry-After")
                is_rate_limited = error.code == 429 or (
                    error.code == 403
                    and (
                        retry_after is not None or error.headers.get("X-RateLimit-Remaining") == "0"
                    )
                )
                if is_rate_limited:
                    if (
                        retry_after is None
                        or not retry_after.isascii()
                        or not retry_after.isdigit()
                        or int(retry_after) > limits.max_retry_after_seconds
                    ):
                        raise GitHubAcquisitionError(
                            "GitHub rate limit cannot be retried within the configured bound"
                        ) from error
                    delay = float(int(retry_after))
                elif error.code in {403, 404}:
                    raise GitHubAccessOrExistenceUnknown(error.code) from error
                elif 500 <= error.code <= 599:
                    delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
                else:
                    raise GitHubAcquisitionError(
                        f"GitHub request failed (HTTP {error.code})"
                    ) from error
            except (TimeoutError, URLError) as error:
                if attempt == limits.max_attempts:
                    raise GitHubAcquisitionError(
                        "GitHub transport retry limit exhausted"
                    ) from error
                delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
            if attempt == limits.max_attempts:
                raise GitHubAcquisitionError("GitHub HTTP retry limit exhausted")
            self._sleep(delay)
        raise AssertionError("unreachable")


def _assert_enabled(configuration: _GitHubAcquisitionConfigurationV1) -> None:
    if not configuration.authority.enabled:
        raise GitHubAcquisitionError("GitHub connector is disabled")


def discover_github_repositories_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
) -> GitHubDiscoveryResultV1:
    _assert_enabled(configuration)
    client = _GitHubReadOnlyClientV1(configuration, credential, sleep=sleep, opener=opener)
    discovered: dict[int, GitHubDiscoveredRepositoryV1] = {}
    total_count: int | None = None
    for page_number in range(1, configuration.max_pages + 1):
        _, value = client.get(
            "/installation/repositories",
            {"page": page_number, "per_page": configuration.page_size},
        )
        payload = _object(value, "repository discovery response")
        current_total = _positive_integer(payload.get("total_count"), "repository total")
        if total_count is None:
            total_count = current_total
        elif current_total != total_count:
            raise GitHubAcquisitionConflict("GitHub repository total changed during discovery")
        repositories = _array(payload.get("repositories"), "repository page")
        for raw_repository in repositories:
            repository = _object(raw_repository, "repository")
            owner = _object(repository.get("owner"), "repository owner")
            repository_id = _positive_integer(repository.get("id"), "repository ID")
            owner_id = _positive_integer(owner.get("id"), "repository owner ID")
            owner_type_value = _text(owner.get("type"), "repository owner type").casefold()
            try:
                owner_type = GitHubAccountTypeV1(owner_type_value)
            except ValueError as error:
                raise GitHubAcquisitionError(
                    "GitHub returned unsupported repository owner type"
                ) from error
            if (
                owner_id != configuration.authority.provider_account_id
                or owner_type is not configuration.authority.provider_account_type
            ):
                raise GitHubAcquisitionError("GitHub repository is outside the trusted account")
            parsed = GitHubDiscoveredRepositoryV1(
                repository_id=repository_id,
                name=_text(repository.get("name"), "repository name"),
                full_name=_text(repository.get("full_name"), "repository full name"),
                owner_id=owner_id,
                owner_type=owner_type,
            )
            previous = discovered.get(repository_id)
            if previous is not None and previous != parsed:
                raise GitHubAcquisitionConflict(
                    "GitHub repeated a repository with different content"
                )
            discovered[repository_id] = parsed
        if len(discovered) >= total_count:
            break
        if not repositories:
            raise GitHubAcquisitionError("GitHub repository pagination ended before total")
    else:
        raise GitHubAcquisitionError("GitHub repository discovery page bound exceeded")

    allowed = set(configuration.authority.allowed_repository_ids)
    missing = allowed - discovered.keys()
    if missing:
        raise GitHubAcquisitionError("GitHub allowlisted repositories are missing from discovery")
    return GitHubDiscoveryResultV1(
        installation_generation=configuration.authority.installation_generation,
        repositories=tuple(discovered[item] for item in sorted(allowed)),
        ignored_repository_ids=tuple(sorted(discovered.keys() - allowed)),
    )


_CAPABILITIES_BY_COLLECTION: dict[GitHubCollectionV1, frozenset[GitHubCapabilityV1]] = {
    GitHubCollectionV1.WORK_ITEMS: frozenset(
        {GitHubCapabilityV1.ISSUES, GitHubCapabilityV1.PULL_REQUESTS}
    ),
    GitHubCollectionV1.ISSUE_COMMENTS: frozenset({GitHubCapabilityV1.ISSUES}),
    GitHubCollectionV1.REVIEW_COMMENTS: frozenset({GitHubCapabilityV1.PULL_REQUESTS}),
    GitHubCollectionV1.PULL_REVIEWS: frozenset({GitHubCapabilityV1.PULL_REQUESTS}),
}


def _collection_request(
    collection: GitHubCollectionV1,
    *,
    repository_id: int,
    parent_number: int | None,
    updated_since: datetime | None,
    page_number: int,
    page_size: int,
) -> tuple[str, dict[str, str | int]]:
    if collection is GitHubCollectionV1.PULL_REVIEWS:
        if parent_number is None or parent_number < 1:
            raise ValueError("pull-review acquisition requires a positive pull number")
        path = f"/repositories/{repository_id}/pulls/{parent_number}/reviews"
        query: dict[str, str | int] = {"page": page_number, "per_page": page_size}
        return path, query
    if parent_number is not None:
        raise ValueError("parent number is valid only for pull-review acquisition")
    suffix = {
        GitHubCollectionV1.WORK_ITEMS: "issues",
        GitHubCollectionV1.ISSUE_COMMENTS: "issues/comments",
        GitHubCollectionV1.REVIEW_COMMENTS: "pulls/comments",
    }[collection]
    query = {
        "direction": "asc",
        "page": page_number,
        "per_page": page_size,
        "sort": "updated",
    }
    if collection is GitHubCollectionV1.WORK_ITEMS:
        query["state"] = "all"
    if updated_since is not None:
        query["since"] = updated_since.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return f"/repositories/{repository_id}/{suffix}", query


def poll_github_collection_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    repository_id: int,
    collection: GitHubCollectionV1,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    parent_number: int | None = None,
    updated_since: datetime | None = None,
    start_page: int = 1,
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
) -> GitHubPollOutcomeV1:
    _assert_enabled(configuration)
    authority = configuration.authority
    if repository_id not in authority.allowed_repository_ids:
        raise GitHubAcquisitionError("GitHub repository is not allowlisted")
    if not _CAPABILITIES_BY_COLLECTION[collection].issubset(authority.enabled_capabilities):
        raise GitHubAcquisitionError("GitHub collection capability is not enabled")
    if start_page < 1:
        raise ValueError("GitHub start page must be positive")
    if updated_since is not None:
        if updated_since.tzinfo is None:
            raise ValueError("GitHub backfill time must be timezone-aware")
        oldest = datetime.now(UTC) - timedelta(days=authority.approved_closed_history_days)
        if updated_since.astimezone(UTC) < oldest:
            raise GitHubAcquisitionError("GitHub backfill exceeds the approved history window")
    client = _GitHubReadOnlyClientV1(configuration, credential, sleep=sleep, opener=opener)
    pages: list[GitHubRawPageV1] = []
    seen: dict[int, bytes] = {}
    page_number = start_page
    last_digest = ""
    for _ in range(configuration.max_pages):
        if current_authority() != authority:
            raise GitHubAcquisitionConflict("GitHub installation authority changed during polling")
        path, query = _collection_request(
            collection,
            repository_id=repository_id,
            parent_number=parent_number,
            updated_since=updated_since,
            page_number=page_number,
            page_size=configuration.page_size,
        )
        raw, value = client.get(path, query)
        raw_items = _array(value, "resource page")
        parsed_items: list[Mapping[str, object]] = []
        for raw_item in raw_items:
            item = _object(raw_item, "resource")
            resource_id = _positive_integer(item.get("id"), "resource ID")
            canonical = json.dumps(
                item, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            previous = seen.get(resource_id)
            if previous is not None and previous != canonical:
                raise GitHubAcquisitionConflict(
                    "GitHub repeated a resource ID with different content"
                )
            seen[resource_id] = canonical
            parsed_items.append(MappingProxyType(item))
        if len(seen) > configuration.max_resources:
            raise GitHubAcquisitionError("GitHub resource bound exceeded")
        last_digest = hashlib.sha256(raw).hexdigest()
        pages.append(
            GitHubRawPageV1(
                installation_generation=authority.installation_generation,
                repository_id=repository_id,
                collection=collection,
                parent_number=parent_number,
                page_number=page_number,
                items=tuple(parsed_items),
                raw_response=raw,
                raw_digest=last_digest,
            )
        )
        page_number += 1
        if len(raw_items) < configuration.page_size:
            return GitHubPollOutcomeV1(
                pages=tuple(pages),
                checkpoint=GitHubAcquisitionCheckpointV1(
                    installation_generation=authority.installation_generation,
                    repository_id=repository_id,
                    collection=collection,
                    parent_number=parent_number,
                    next_page_number=page_number,
                    complete=True,
                    last_page_digest=last_digest,
                ),
                resource_count=len(seen),
            )
    raise GitHubAcquisitionError("GitHub page bound exceeded")
