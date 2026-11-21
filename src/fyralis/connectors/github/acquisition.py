import hashlib
import ipaddress
import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener

from pydantic import SecretStr, ValidationError

from fyralis.connectors.http import SourceHttpLimitsV1

from .errors import (
    GitHubAccessOrExistenceUnknown,
    GitHubAcquisitionConflict,
    GitHubAcquisitionError,
    GitHubAcquisitionUnavailable,
    GitHubRequestBudgetExhausted,
    GitHubResponseTooLarge,
    github_retry_delay_seconds,
)
from .types import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
    GitHubPullChangedFileV1,
    GitHubPullCodeContextV1,
    GitHubPullCommitReferenceV1,
    GitHubPullFileStatusV1,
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
    OPEN_WORK_ITEMS = "open_work_items"
    CLOSED_WORK_ITEMS = "closed_work_items"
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


@dataclass(frozen=True)
class GitHubDefaultBranchSnapshotV1:
    installation_generation: int
    repository_id: int
    full_name: str
    private: bool
    archived: bool
    default_branch: str
    commit_sha: str
    blob_count: int
    tree_count: int
    tree_truncated: bool
    gitlink_count: int = 0


@dataclass(frozen=True)
class GitHubPullCodeContextInspectionV1:
    context: GitHubPullCodeContextV1
    raw_pull_response: bytes
    raw_pull_digest: str
    raw_file_responses: tuple[bytes, ...]
    raw_file_digests: tuple[str, ...]


@dataclass(frozen=True)
class GitHubRateLimitSnapshotV1:
    installation_generation: int
    limit: int
    remaining: int
    used: int
    reset_at: datetime


@dataclass
class _GitHubRequestBudgetV1:
    limit: int
    used: int = 0

    def consume(self) -> None:
        if self.used >= self.limit:
            raise GitHubRequestBudgetExhausted()
        self.used += 1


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


def _nonnegative_integer(value: object, label: str) -> int:
    if type(value) is not int or value < 0:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value


def _boolean(value: object, label: str) -> bool:
    if type(value) is not bool:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value


def _text(value: object, label: str) -> str:
    if type(value) is not str or not value.strip() or len(value) > 4096:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return value


def _timestamp(value: object, label: str) -> datetime:
    text = _text(value, label)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}") from error
    if parsed.tzinfo is None:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return parsed.astimezone(UTC)


class _GitHubReadOnlyClientV1:
    def __init__(
        self,
        configuration: _GitHubAcquisitionConfigurationV1,
        credential: GitHubRuntimeCredentialV1,
        *,
        sleep: Callable[[float], None],
        opener: OpenerDirector | Any | None,
        request_budget: _GitHubRequestBudgetV1 | None = None,
    ) -> None:
        self.configuration = configuration
        self._credential = credential
        self._sleep = sleep
        self._opener = opener or build_opener(ProxyHandler({}), _NoRedirects())
        self._request_budget = request_budget or _GitHubRequestBudgetV1(configuration.max_requests)

    def get(
        self, path: str, query: Mapping[str, str | int], *, raw_blob: bool = False
    ) -> tuple[bytes, object]:
        if not path.startswith("/") or "?" in path or "#" in path:
            raise ValueError("GitHub request path must be absolute and query-free")
        if raw_blob and (
            query or re.fullmatch(r"/repositories/[1-9][0-9]*/git/blobs/[a-f0-9]{40}", path) is None
        ):
            raise ValueError("raw GitHub media is restricted to exact blob reads")
        authority = self.configuration.authority
        encoded_query = urlencode(query)
        url = f"{self.configuration.base_url}{path}"
        if encoded_query:
            url = f"{url}?{encoded_query}"
        request = Request(
            url,
            method="GET",
            headers={
                "Accept": "application/vnd.github.raw+json"
                if raw_blob
                else "application/vnd.github+json",
                "Authorization": f"Bearer {self._credential.secret.get_secret_value()}",
                "X-GitHub-Api-Version": authority.github_api_version,
            },
        )
        limits = self.configuration.http_limits
        for attempt in range(1, limits.max_attempts + 1):
            self._request_budget.consume()
            try:
                with self._opener.open(request, timeout=limits.request_timeout_seconds) as response:
                    raw = response.read(limits.max_response_bytes + 1)
                    if len(raw) > limits.max_response_bytes:
                        raise GitHubResponseTooLarge(
                            "GitHub response exceeded the configured byte bound"
                        )
                    return raw, raw if raw_blob else _closed_json(raw)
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
                        deferred = github_retry_delay_seconds(
                            retry_after, error.headers.get("X-RateLimit-Reset")
                        )
                        raise GitHubAcquisitionUnavailable(
                            "GitHub rate limit cannot be retried within the configured bound",
                            retry_after_seconds=deferred,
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
                    raise GitHubAcquisitionUnavailable(
                        "GitHub transport retry limit exhausted"
                    ) from error
                delay = float(min(2 ** (attempt - 1), limits.max_retry_after_seconds))
            if attempt == limits.max_attempts:
                raise GitHubAcquisitionUnavailable(
                    "GitHub HTTP retry limit exhausted", retry_after_seconds=max(30, int(delay))
                )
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
    discovered = _discover_github_repository_inventory_v1(
        configuration, credential, sleep=sleep, opener=opener
    )
    allowed = set(configuration.authority.allowed_repository_ids)
    missing = allowed - discovered.keys()
    if missing:
        raise GitHubAcquisitionError("GitHub allowlisted repositories are missing from discovery")
    return GitHubDiscoveryResultV1(
        installation_generation=configuration.authority.installation_generation,
        repositories=tuple(discovered[item] for item in sorted(allowed)),
        ignored_repository_ids=tuple(sorted(discovered.keys() - allowed)),
    )


def discover_github_installation_repositories_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
) -> GitHubDiscoveryResultV1:
    """Discover the complete bounded selected-installation inventory before local scoping."""

    discovered = _discover_github_repository_inventory_v1(
        configuration, credential, sleep=sleep, opener=opener
    )
    return GitHubDiscoveryResultV1(
        installation_generation=configuration.authority.installation_generation,
        repositories=tuple(discovered[item] for item in sorted(discovered)),
        ignored_repository_ids=(),
    )


def _discover_github_repository_inventory_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    sleep: Callable[[float], None],
    opener: OpenerDirector | Any | None,
) -> dict[int, GitHubDiscoveredRepositoryV1]:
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
        if current_total > configuration.max_resources:
            raise GitHubAcquisitionError(
                "GitHub repository inventory exceeds the configured resource bound"
            )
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

    return discovered


def _assert_current_authority(
    expected: GitHubInstallationAuthorityV1,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
) -> None:
    if current_authority() != expected:
        raise GitHubAcquisitionConflict("GitHub installation authority changed during inspection")


def inspect_github_default_branch_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    repository_id: int,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
) -> GitHubDefaultBranchSnapshotV1:
    _assert_enabled(configuration)
    authority = configuration.authority
    if repository_id not in authority.allowed_repository_ids:
        raise GitHubAcquisitionError("GitHub repository is not allowlisted")
    if GitHubCapabilityV1.CONTENTS not in authority.enabled_capabilities:
        raise GitHubAcquisitionError("GitHub contents capability is not enabled")
    _assert_current_authority(authority, current_authority)
    client = _GitHubReadOnlyClientV1(configuration, credential, sleep=sleep, opener=opener)

    _, raw_repository = client.get(f"/repositories/{repository_id}", {})
    repository = _object(raw_repository, "repository response")
    if _positive_integer(repository.get("id"), "repository ID") != repository_id:
        raise GitHubAcquisitionConflict("GitHub repository identity changed during inspection")
    owner = _object(repository.get("owner"), "repository owner")
    if (
        _positive_integer(owner.get("id"), "repository owner ID") != authority.provider_account_id
        or _text(owner.get("type"), "repository owner type").casefold()
        != authority.provider_account_type.value
    ):
        raise GitHubAcquisitionError("GitHub repository is outside the trusted account")
    full_name = _text(repository.get("full_name"), "repository full name")
    default_branch = _text(repository.get("default_branch"), "default branch")
    private = _boolean(repository.get("private"), "repository visibility")
    archived = _boolean(repository.get("archived"), "repository archive state")

    _assert_current_authority(authority, current_authority)
    _, raw_branch = client.get(
        f"/repositories/{repository_id}/branches/{quote(default_branch, safe='')}", {}
    )
    branch = _object(raw_branch, "default branch response")
    if _text(branch.get("name"), "default branch name") != default_branch:
        raise GitHubAcquisitionConflict("GitHub default branch changed during inspection")
    commit = _object(branch.get("commit"), "default branch commit")
    commit_sha = _text(commit.get("sha"), "default branch commit SHA")
    if re.fullmatch(r"[a-f0-9]{40}", commit_sha) is None:
        raise GitHubAcquisitionError("GitHub returned malformed default branch commit SHA")
    commit_body = _object(commit.get("commit"), "default branch commit body")
    tree = _object(commit_body.get("tree"), "default branch commit tree")
    tree_sha = _text(tree.get("sha"), "default branch tree SHA")
    if re.fullmatch(r"[a-f0-9]{40}", tree_sha) is None:
        raise GitHubAcquisitionError("GitHub returned malformed default branch tree SHA")

    _assert_current_authority(authority, current_authority)
    _, raw_tree = client.get(
        f"/repositories/{repository_id}/git/trees/{tree_sha}", {"recursive": 1}
    )
    tree_response = _object(raw_tree, "default branch tree response")
    if _text(tree_response.get("sha"), "default branch tree SHA") != tree_sha:
        raise GitHubAcquisitionConflict("GitHub default branch tree changed during inspection")
    truncated = _boolean(tree_response.get("truncated"), "default branch tree coverage")
    if truncated:
        raise GitHubAcquisitionError("GitHub default branch tree is truncated")
    entries = _array(tree_response.get("tree"), "default branch tree")
    seen_paths: set[str] = set()
    blob_count = 0
    tree_count = 0
    gitlink_count = 0
    for raw_entry in entries:
        entry = _object(raw_entry, "default branch tree entry")
        path = _text(entry.get("path"), "default branch tree path")
        if path in seen_paths:
            raise GitHubAcquisitionConflict("GitHub default branch tree repeated a path")
        seen_paths.add(path)
        entry_type = _text(entry.get("type"), "default branch tree entry type")
        if entry_type == "blob":
            blob_count += 1
        elif entry_type == "tree":
            tree_count += 1
        elif entry_type == "commit":
            gitlink_count += 1
        else:
            raise GitHubAcquisitionError("GitHub returned unsupported tree entry type")
    _assert_current_authority(authority, current_authority)
    return GitHubDefaultBranchSnapshotV1(
        installation_generation=authority.installation_generation,
        repository_id=repository_id,
        full_name=full_name,
        private=private,
        archived=archived,
        default_branch=default_branch,
        commit_sha=commit_sha,
        blob_count=blob_count,
        tree_count=tree_count,
        tree_truncated=False,
        gitlink_count=gitlink_count,
    )


def inspect_github_rate_limit_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
) -> GitHubRateLimitSnapshotV1:
    _assert_enabled(configuration)
    authority = configuration.authority
    _assert_current_authority(authority, current_authority)
    client = _GitHubReadOnlyClientV1(configuration, credential, sleep=sleep, opener=opener)
    _, raw_rate = client.get("/rate_limit", {})
    response = _object(raw_rate, "rate-limit response")
    resources = _object(response.get("resources"), "rate-limit resources")
    core = _object(resources.get("core"), "core rate limit")
    limit = _positive_integer(core.get("limit"), "core rate-limit ceiling")
    remaining = _nonnegative_integer(core.get("remaining"), "core rate-limit remaining")
    used = _nonnegative_integer(core.get("used"), "core rate-limit used")
    reset = _positive_integer(core.get("reset"), "core rate-limit reset")
    if remaining > limit or used > limit:
        raise GitHubAcquisitionError("GitHub core rate-limit counters exceed ceiling")
    _assert_current_authority(authority, current_authority)
    return GitHubRateLimitSnapshotV1(
        installation_generation=authority.installation_generation,
        limit=limit,
        remaining=remaining,
        used=used,
        reset_at=datetime.fromtimestamp(reset, tz=UTC),
    )


def _commit_sha(value: object, label: str) -> str:
    sha = _text(value, label)
    if re.fullmatch(r"[a-f0-9]{40}", sha) is None:
        raise GitHubAcquisitionError(f"GitHub returned malformed {label}")
    return sha


def _pull_commit_reference(
    value: object,
    *,
    label: str,
    repository_required: bool,
) -> GitHubPullCommitReferenceV1:
    reference = _object(value, f"pull {label}")
    raw_repository = reference.get("repo")
    if raw_repository is None and not repository_required:
        repository_id = None
    else:
        repository_id = _positive_integer(
            _object(raw_repository, f"pull {label} repository").get("id"),
            f"pull {label} repository ID",
        )
    try:
        return GitHubPullCommitReferenceV1(
            repository_id=repository_id,
            ref=_text(reference.get("ref"), f"pull {label} ref"),
            commit_sha=_commit_sha(reference.get("sha"), f"pull {label} commit SHA"),
        )
    except ValidationError as error:
        raise GitHubAcquisitionError(f"GitHub returned malformed pull {label}") from error


def normalize_github_pull_code_context_responses_v1(
    authority: GitHubInstallationAuthorityV1,
    *,
    repository_id: int,
    pull_number: int,
    raw_pull_response: bytes,
    raw_file_responses: tuple[bytes, ...],
) -> GitHubPullCodeContextV1:
    """Normalize already-captured PR responses without making a provider request."""
    if type(authority) is not GitHubInstallationAuthorityV1:
        raise TypeError("GitHub pull normalization requires exact installation authority")
    if (
        type(raw_pull_response) is not bytes
        or type(raw_file_responses) is not tuple
        or any(type(item) is not bytes for item in raw_file_responses)
    ):
        raise TypeError("GitHub pull normalization requires exact raw response bytes")
    authority = GitHubInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    if not authority.enabled:
        raise GitHubAcquisitionError("GitHub connector is disabled")
    if repository_id not in authority.allowed_repository_ids:
        raise GitHubAcquisitionError("GitHub repository is not allowlisted")
    if GitHubCapabilityV1.PULL_REQUESTS not in authority.enabled_capabilities:
        raise GitHubAcquisitionError("GitHub pull-request capability is not enabled")
    if pull_number < 1:
        raise ValueError("GitHub pull number must be positive")
    pull = _object(_closed_json(raw_pull_response), "pull-request response")
    if _positive_integer(pull.get("number"), "pull number") != pull_number:
        raise GitHubAcquisitionConflict("GitHub pull number changed during inspection")
    provider_pull_request_id = _positive_integer(pull.get("id"), "pull-request ID")
    base = _pull_commit_reference(pull.get("base"), label="base", repository_required=True)
    if base.repository_id != repository_id:
        raise GitHubAcquisitionConflict("GitHub pull target repository changed during inspection")
    head = _pull_commit_reference(pull.get("head"), label="head", repository_required=False)
    provider_updated_at = _timestamp(pull.get("updated_at"), "pull updated time")
    changed_file_count = _nonnegative_integer(pull.get("changed_files"), "changed-file count")
    if changed_file_count > 3_000:
        raise GitHubAcquisitionError("GitHub pull exceeds the provider's 3,000-file inspection cap")
    raw_merged = pull.get("merged_commit_sha")
    merged_commit_sha = (
        None if raw_merged is None else _commit_sha(raw_merged, "pull merged commit SHA")
    )

    files: list[GitHubPullChangedFileV1] = []
    seen_paths: set[str] = set()
    for raw_page in raw_file_responses:
        items = _array(_closed_json(raw_page), "pull changed-file page")
        if not items:
            raise GitHubAcquisitionConflict(
                "GitHub pull changed-file capture contains an empty page"
            )
        for value in items:
            item = _object(value, "pull changed file")
            path = _text(item.get("filename"), "changed-file path")
            if path in seen_paths:
                raise GitHubAcquisitionConflict(
                    "GitHub pull repeated a changed-file path during inspection"
                )
            seen_paths.add(path)
            previous_value = item.get("previous_filename")
            if previous_value is not None and type(previous_value) is not str:
                raise GitHubAcquisitionError("GitHub returned malformed previous changed-file path")
            sha_value = item.get("sha")
            try:
                parsed = GitHubPullChangedFileV1(
                    path=path,
                    previous_path=previous_value,
                    status=GitHubPullFileStatusV1(
                        _text(item.get("status"), "changed-file status").casefold()
                    ),
                    blob_sha=(
                        None
                        if sha_value is None
                        else _commit_sha(sha_value, "changed-file blob SHA")
                    ),
                    additions=_nonnegative_integer(item.get("additions"), "file additions"),
                    deletions=_nonnegative_integer(item.get("deletions"), "file deletions"),
                    changes=_nonnegative_integer(item.get("changes"), "file changes"),
                )
            except (ValidationError, ValueError) as error:
                raise GitHubAcquisitionError(
                    "GitHub returned malformed changed-file metadata"
                ) from error
            files.append(parsed)
    if changed_file_count == 0 and raw_file_responses:
        raise GitHubAcquisitionConflict("GitHub pull with no changed files has file pages")
    try:
        return GitHubPullCodeContextV1(
            installation_generation=authority.installation_generation,
            target_repository_id=repository_id,
            provider_pull_request_id=provider_pull_request_id,
            pull_number=pull_number,
            provider_updated_at=provider_updated_at,
            base=base,
            head=head,
            head_is_target_repository=head.repository_id == repository_id,
            merged_commit_sha=merged_commit_sha,
            provider_changed_file_count=changed_file_count,
            changed_files=tuple(files),
        )
    except ValidationError as error:
        raise GitHubAcquisitionConflict("GitHub pull context is internally inconsistent") from error


def inspect_github_pull_code_context_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    repository_id: int,
    pull_number: int,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
) -> GitHubPullCodeContextInspectionV1:
    """Read one exact PR's commit/file facts without creating Evidence or graph edges."""
    _assert_enabled(configuration)
    authority = configuration.authority
    if repository_id not in authority.allowed_repository_ids:
        raise GitHubAcquisitionError("GitHub repository is not allowlisted")
    if GitHubCapabilityV1.PULL_REQUESTS not in authority.enabled_capabilities:
        raise GitHubAcquisitionError("GitHub pull-request capability is not enabled")
    if pull_number < 1:
        raise ValueError("GitHub pull number must be positive")
    _assert_current_authority(authority, current_authority)
    client = _GitHubReadOnlyClientV1(configuration, credential, sleep=sleep, opener=opener)

    raw_pull, raw_value = client.get(f"/repositories/{repository_id}/pulls/{pull_number}", {})
    pull = _object(raw_value, "pull-request response")
    if _positive_integer(pull.get("number"), "pull number") != pull_number:
        raise GitHubAcquisitionConflict("GitHub pull number changed during inspection")
    _positive_integer(pull.get("id"), "pull-request ID")
    base = _pull_commit_reference(pull.get("base"), label="base", repository_required=True)
    if base.repository_id != repository_id:
        raise GitHubAcquisitionConflict("GitHub pull target repository changed during inspection")
    _pull_commit_reference(pull.get("head"), label="head", repository_required=False)
    _timestamp(pull.get("updated_at"), "pull updated time")
    changed_file_count = _nonnegative_integer(pull.get("changed_files"), "changed-file count")
    if changed_file_count > 3_000:
        raise GitHubAcquisitionError("GitHub pull exceeds the provider's 3,000-file inspection cap")
    if changed_file_count > configuration.max_resources:
        raise GitHubAcquisitionError("GitHub pull changed-file resource bound exceeded")
    if pull.get("merged_commit_sha") is not None:
        _commit_sha(pull.get("merged_commit_sha"), "pull merged commit SHA")

    raw_file_responses: list[bytes] = []
    raw_file_digests: list[str] = []
    observed_files = 0
    page_number = 1
    while observed_files < changed_file_count:
        if page_number > configuration.max_pages:
            raise GitHubAcquisitionError("GitHub pull file page bound exceeded")
        _assert_current_authority(authority, current_authority)
        raw_files, raw_page = client.get(
            f"/repositories/{repository_id}/pulls/{pull_number}/files",
            {"page": page_number, "per_page": configuration.page_size},
        )
        items = _array(raw_page, "pull changed-file page")
        if not items:
            raise GitHubAcquisitionConflict("GitHub pull changed-file pagination ended early")
        raw_file_responses.append(raw_files)
        raw_file_digests.append(hashlib.sha256(raw_files).hexdigest())
        observed_files += len(items)
        if observed_files > changed_file_count:
            raise GitHubAcquisitionConflict(
                "GitHub pull changed-file count changed during inspection"
            )
        page_number += 1

    _assert_current_authority(authority, current_authority)
    context = normalize_github_pull_code_context_responses_v1(
        authority,
        repository_id=repository_id,
        pull_number=pull_number,
        raw_pull_response=raw_pull,
        raw_file_responses=tuple(raw_file_responses),
    )
    return GitHubPullCodeContextInspectionV1(
        context=context,
        raw_pull_response=raw_pull,
        raw_pull_digest=hashlib.sha256(raw_pull).hexdigest(),
        raw_file_responses=tuple(raw_file_responses),
        raw_file_digests=tuple(raw_file_digests),
    )


_CAPABILITIES_BY_COLLECTION: dict[GitHubCollectionV1, frozenset[GitHubCapabilityV1]] = {
    GitHubCollectionV1.WORK_ITEMS: frozenset(
        {GitHubCapabilityV1.ISSUES, GitHubCapabilityV1.PULL_REQUESTS}
    ),
    GitHubCollectionV1.OPEN_WORK_ITEMS: frozenset(
        {GitHubCapabilityV1.ISSUES, GitHubCapabilityV1.PULL_REQUESTS}
    ),
    GitHubCollectionV1.CLOSED_WORK_ITEMS: frozenset(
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
        if parent_number < 1:
            raise ValueError("GitHub thread parent number must be positive")
        if updated_since is not None:
            raise ValueError("parent-scoped GitHub threads must not use a time cutoff")
        if collection is GitHubCollectionV1.ISSUE_COMMENTS:
            return f"/repositories/{repository_id}/issues/{parent_number}/comments", {
                "page": page_number,
                "per_page": page_size,
            }
        if collection is GitHubCollectionV1.REVIEW_COMMENTS:
            return f"/repositories/{repository_id}/pulls/{parent_number}/comments", {
                "page": page_number,
                "per_page": page_size,
            }
        raise ValueError("parent number is invalid for this GitHub collection")
    suffix = {
        GitHubCollectionV1.WORK_ITEMS: "issues",
        GitHubCollectionV1.OPEN_WORK_ITEMS: "issues",
        GitHubCollectionV1.CLOSED_WORK_ITEMS: "issues",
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
    elif collection is GitHubCollectionV1.OPEN_WORK_ITEMS:
        if updated_since is not None:
            raise ValueError("open GitHub work history must not use a time cutoff")
        query["state"] = "open"
    elif collection is GitHubCollectionV1.CLOSED_WORK_ITEMS:
        if updated_since is None:
            raise ValueError("closed GitHub work history requires a time cutoff")
        query["state"] = "closed"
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
    history_as_of: datetime | None = None,
    start_page: int = 1,
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
    _request_budget: _GitHubRequestBudgetV1 | None = None,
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
        if history_as_of is not None and history_as_of.tzinfo is None:
            raise ValueError("GitHub history reference time must be timezone-aware")
        reference_time = (
            datetime.now(UTC) if history_as_of is None else history_as_of.astimezone(UTC)
        )
        oldest = reference_time - timedelta(days=authority.approved_closed_history_days)
        if updated_since.astimezone(UTC) < oldest:
            raise GitHubAcquisitionError("GitHub backfill exceeds the approved history window")
    client = _GitHubReadOnlyClientV1(
        configuration,
        credential,
        sleep=sleep,
        opener=opener,
        request_budget=_request_budget,
    )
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


def poll_github_initial_history_v1(
    configuration: _GitHubAcquisitionConfigurationV1,
    credential: GitHubRuntimeCredentialV1,
    *,
    repository_id: int,
    current_authority: Callable[[], GitHubInstallationAuthorityV1],
    as_of: datetime,
    max_thread_parents: int = 2_000,
    closed_updated_since: datetime | None = None,
    sleep: Callable[[float], None] = time.sleep,
    opener: OpenerDirector | Any | None = None,
) -> tuple[GitHubPollOutcomeV1, ...]:
    """Capture all open work and bounded changed closed work with complete selected threads."""
    if as_of.tzinfo is None:
        raise ValueError("GitHub history reference time must be timezone-aware")
    if not 1 <= max_thread_parents <= 10_000:
        raise ValueError("GitHub thread parent bound is invalid")
    authority = configuration.authority
    approved_cutoff = as_of.astimezone(UTC) - timedelta(days=authority.approved_closed_history_days)
    if closed_updated_since is None:
        cutoff = approved_cutoff
    else:
        if closed_updated_since.tzinfo is None:
            raise ValueError("GitHub closed-work cursor must be timezone-aware")
        cutoff = closed_updated_since.astimezone(UTC)
        if cutoff < approved_cutoff:
            raise GitHubAcquisitionError("GitHub backfill exceeds the approved history window")
        if cutoff > as_of.astimezone(UTC):
            raise GitHubAcquisitionError("GitHub closed-work cursor is in the future")
    request_budget = _GitHubRequestBudgetV1(configuration.max_requests)

    def poll(
        collection: GitHubCollectionV1,
        *,
        parent_number: int | None = None,
        updated_since: datetime | None = None,
    ) -> GitHubPollOutcomeV1:
        return poll_github_collection_v1(
            configuration,
            credential,
            repository_id=repository_id,
            collection=collection,
            current_authority=current_authority,
            parent_number=parent_number,
            updated_since=updated_since,
            history_as_of=as_of,
            sleep=sleep,
            opener=opener,
            _request_budget=request_budget,
        )

    open_work = poll(GitHubCollectionV1.OPEN_WORK_ITEMS)
    closed_work = poll(GitHubCollectionV1.CLOSED_WORK_ITEMS, updated_since=cutoff)
    selected: dict[int, tuple[int, bool]] = {}
    for outcome, expected_state in ((open_work, "open"), (closed_work, "closed")):
        for page in outcome.pages:
            for item in page.items:
                if _text(item.get("state"), "work item state").casefold() != expected_state:
                    raise GitHubAcquisitionConflict(
                        "GitHub work history returned an unexpected state"
                    )
                if (
                    expected_state == "closed"
                    and _timestamp(item.get("updated_at"), "work item updated time") < cutoff
                ):
                    raise GitHubAcquisitionConflict(
                        "GitHub closed work history predates the approved cutoff"
                    )
                number = _positive_integer(item.get("number"), "work item number")
                identity = (
                    _positive_integer(item.get("id"), "work item ID"),
                    type(item.get("pull_request")) is dict,
                )
                previous = selected.get(number)
                if previous is not None and previous != identity:
                    raise GitHubAcquisitionConflict(
                        "GitHub repeated a work number with different identity"
                    )
                selected[number] = identity
    if len(selected) > max_thread_parents:
        raise GitHubAcquisitionError("GitHub thread parent bound exceeded")

    outcomes: list[GitHubPollOutcomeV1] = [open_work, closed_work]
    for number in sorted(selected):
        outcomes.append(poll(GitHubCollectionV1.ISSUE_COMMENTS, parent_number=number))
    for number, (_, is_pull) in sorted(selected.items()):
        if not is_pull:
            continue
        for collection in (
            GitHubCollectionV1.REVIEW_COMMENTS,
            GitHubCollectionV1.PULL_REVIEWS,
        ):
            outcomes.append(poll(collection, parent_number=number))
    return tuple(outcomes)
