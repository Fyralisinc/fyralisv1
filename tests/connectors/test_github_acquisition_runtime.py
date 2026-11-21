import base64
import hashlib
import hmac
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.app.github_installation_authority import trusted_github_authority_v1
from fyralis.connectors.github import (
    GitHubAccessOrExistenceUnknown,
    GitHubAcquisitionConflict,
    GitHubAcquisitionError,
    GitHubCollectionV1,
    GitHubDefaultBranchSnapshotV1,
    GitHubProviderFreeAcquisitionConfigV1,
    GitHubRateLimitSnapshotV1,
    GitHubRuntimeCredentialV1,
    GitHubWebhookDeliveryGuardV1,
    custody_github_webhook_v1,
    discover_github_repositories_v1,
    github_acquisition_installation_v1,
    github_collection_resource_v1,
    inspect_github_default_branch_v1,
    inspect_github_rate_limit_v1,
    normalize_github_webhook_control_v1,
    poll_github_collection_v1,
    poll_github_initial_history_v1,
    verify_github_webhook_v1,
    wake_github_webhook_v1,
)
from fyralis.connectors.github.types import (
    GitHubAccountTypeV1,
    GitHubCapabilityV1,
    GitHubInstallationAuthorityV1,
    GitHubSecretReferenceV1,
)
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import (
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)

FIXTURES = Path(__file__).parent / "fixtures" / "github" / "acquisition_v1"
NOW = datetime(2026, 9, 16, 12, 30, tzinfo=UTC)


class MockState:
    def __init__(self, responses: list[tuple[int, dict[str, str], bytes]]) -> None:
        self.responses = responses
        self.requests: list[dict[str, Any]] = []


@contextmanager
def mock_github(
    responses: list[tuple[int, dict[str, str], bytes]],
) -> Iterator[tuple[str, MockState]]:
    state = MockState(responses)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            state.requests.append(
                {
                    "method": "GET",
                    "path": self.path,
                    "authorization": self.headers.get("Authorization"),
                    "api_version": self.headers.get("X-GitHub-Api-Version"),
                    "accept": self.headers.get("Accept"),
                }
            )
            status, headers, body = state.responses.pop(0)
            self.send_response(status)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def authority(**changes: object) -> GitHubInstallationAuthorityV1:
    values: dict[str, object] = {
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "github:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "enabled": True,
        "github_app_id": 2001,
        "provider_installation_id": 3001,
        "provider_account_id": 7001,
        "provider_account_type": GitHubAccountTypeV1.ORGANIZATION,
        "allowed_repository_ids": (501, 902),
        "approved_closed_history_days": 365,
        "enabled_capabilities": (
            GitHubCapabilityV1.ISSUES,
            GitHubCapabilityV1.METADATA,
            GitHubCapabilityV1.PULL_REQUESTS,
        ),
        "credential_private_key_reference": GitHubSecretReferenceV1(
            secret_id="vault://synthetic/github/key"
        ),
        "webhook_secret_reference": GitHubSecretReferenceV1(
            secret_id="vault://synthetic/github/webhook"
        ),
        "github_api_version": "2022-11-28",
        "normalizer_policy_version": "github-normalizer-v1",
        "adapter_policy_version": "github-adapter-v1",
        "graph_policy_version": "github-graph-v1",
    }
    values.update(changes)
    return GitHubInstallationAuthorityV1(**values)


def config(base_url: str, **changes: object) -> GitHubProviderFreeAcquisitionConfigV1:
    values: dict[str, object] = {
        "authority": authority(),
        "base_url": base_url,
        "http_limits": SourceHttpLimitsV1(
            request_timeout_seconds=2,
            max_attempts=3,
            max_retry_after_seconds=30,
            max_response_bytes=64 * 1024,
        ),
        "page_size": 2,
        "max_pages": 3,
        "max_resources": 10,
        "max_requests": 12,
    }
    values.update(changes)
    return GitHubProviderFreeAcquisitionConfigV1(**values)


def credential() -> GitHubRuntimeCredentialV1:
    return GitHubRuntimeCredentialV1(secret=SecretStr("synthetic-installation-token"))


def test_discovery_intersects_exact_allowlist_and_uses_read_only_headers() -> None:
    with mock_github(
        [
            (200, {}, fixture("repositories_page_1.json")),
            (200, {}, fixture("repositories_page_2.json")),
        ]
    ) as (base_url, server):
        result = discover_github_repositories_v1(config(base_url), credential())

    assert [repository.repository_id for repository in result.repositories] == [501, 902]
    assert result.ignored_repository_ids == (777,)
    assert all(request["method"] == "GET" for request in server.requests)
    assert {request["authorization"] for request in server.requests} == {
        "Bearer synthetic-installation-token"
    }
    assert {request["api_version"] for request in server.requests} == {"2022-11-28"}
    assert {request["accept"] for request in server.requests} == {"application/vnd.github+json"}
    assert parse_qs(urlsplit(server.requests[0]["path"]).query) == {
        "page": ["1"],
        "per_page": ["2"],
    }


def test_default_branch_and_rate_limit_inspection_are_bounded_and_exact() -> None:
    repository = json.dumps(
        {
            "id": 501,
            "full_name": "synthetic-org/atlas-api",
            "private": True,
            "archived": False,
            "default_branch": "main",
            "owner": {"id": 7001, "type": "Organization"},
        }
    ).encode()
    branch = json.dumps(
        {"name": "main", "commit": {"sha": "a" * 40, "commit": {"tree": {"sha": "d" * 40}}}}
    ).encode()
    tree = json.dumps(
        {
            "sha": "d" * 40,
            "truncated": False,
            "tree": [
                {"path": "README.md", "type": "blob", "sha": "b" * 40, "size": 42},
                {"path": "src", "type": "tree", "sha": "c" * 40},
            ],
        }
    ).encode()
    rate = json.dumps(
        {
            "resources": {
                "core": {"limit": 5_000, "remaining": 4_990, "reset": 1_789_560_000, "used": 10}
            }
        }
    ).encode()
    with mock_github(
        [(200, {}, repository), (200, {}, branch), (200, {}, tree), (200, {}, rate)]
    ) as (
        base_url,
        server,
    ):
        configuration = config(
            base_url,
            authority=authority(
                enabled_capabilities=(
                    GitHubCapabilityV1.CONTENTS,
                    GitHubCapabilityV1.ISSUES,
                    GitHubCapabilityV1.METADATA,
                    GitHubCapabilityV1.PULL_REQUESTS,
                )
            ),
        )
        repository_result = inspect_github_default_branch_v1(
            configuration,
            credential(),
            repository_id=501,
            current_authority=lambda: configuration.authority,
        )
        rate_result = inspect_github_rate_limit_v1(
            configuration,
            credential(),
            current_authority=lambda: configuration.authority,
        )

    assert repository_result == GitHubDefaultBranchSnapshotV1(
        installation_generation=7,
        repository_id=501,
        full_name="synthetic-org/atlas-api",
        private=True,
        archived=False,
        default_branch="main",
        commit_sha="a" * 40,
        blob_count=1,
        tree_count=1,
        tree_truncated=False,
    )
    assert rate_result == GitHubRateLimitSnapshotV1(
        installation_generation=7,
        limit=5_000,
        remaining=4_990,
        used=10,
        reset_at=datetime.fromtimestamp(1_789_560_000, tz=UTC),
    )
    assert [item["path"].split("?")[0] for item in server.requests] == [
        "/repositories/501",
        "/repositories/501/branches/main",
        f"/repositories/501/git/trees/{'d' * 40}",
        "/rate_limit",
    ]


def test_default_branch_inspection_rejects_truncated_tree_and_authority_change() -> None:
    repository = json.dumps(
        {
            "id": 501,
            "full_name": "synthetic-org/atlas-api",
            "private": True,
            "archived": False,
            "default_branch": "main",
            "owner": {"id": 7001, "type": "Organization"},
        }
    ).encode()
    branch = json.dumps(
        {"name": "main", "commit": {"sha": "a" * 40, "commit": {"tree": {"sha": "d" * 40}}}}
    ).encode()
    tree = json.dumps({"sha": "d" * 40, "truncated": True, "tree": []}).encode()
    with mock_github([(200, {}, repository), (200, {}, branch), (200, {}, tree)]) as (
        base_url,
        _,
    ):
        configuration = config(
            base_url,
            authority=authority(
                enabled_capabilities=(
                    GitHubCapabilityV1.CONTENTS,
                    GitHubCapabilityV1.ISSUES,
                    GitHubCapabilityV1.METADATA,
                    GitHubCapabilityV1.PULL_REQUESTS,
                )
            ),
        )
        with pytest.raises(GitHubAcquisitionError, match="truncated"):
            inspect_github_default_branch_v1(
                configuration,
                credential(),
                repository_id=501,
                current_authority=lambda: configuration.authority,
            )

    with pytest.raises(GitHubAcquisitionConflict, match="authority changed"):
        inspect_github_rate_limit_v1(
            config("http://127.0.0.1:43123"),
            credential(),
            current_authority=lambda: authority(installation_generation=8),
        )


def test_discovery_fails_on_missing_allowlisted_repository_or_wrong_account() -> None:
    one_page = json.dumps(
        {
            "total_count": 1,
            "repositories": [
                {
                    "id": 501,
                    "name": "atlas-api",
                    "full_name": "synthetic/atlas-api",
                    "owner": {"id": 9999, "type": "Organization"},
                }
            ],
        }
    ).encode()
    with (
        mock_github([(200, {}, one_page)]) as (base_url, _),
        pytest.raises(GitHubAcquisitionError, match="trusted account"),
    ):
        discover_github_repositories_v1(config(base_url), credential())

    correct_owner = one_page.replace(b"9999", b"7001")
    with (
        mock_github([(200, {}, correct_owner)]) as (base_url, _),
        pytest.raises(GitHubAcquisitionError, match="allowlisted repositories are missing"),
    ):
        discover_github_repositories_v1(config(base_url), credential())


def test_bounded_poll_reads_arrays_resumes_and_preserves_exact_raw_bytes() -> None:
    with mock_github(
        [(200, {}, fixture("issues_page_1.json")), (200, {}, fixture("issues_page_2.json"))]
    ) as (base_url, server):
        configuration = config(base_url)
        outcome = poll_github_collection_v1(
            configuration,
            credential(),
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
            updated_since=datetime(2026, 9, 1, tzinfo=UTC),
            current_authority=lambda: configuration.authority,
        )

    assert [page.page_number for page in outcome.pages] == [1, 2]
    assert outcome.pages[0].raw_response == fixture("issues_page_1.json")
    assert outcome.pages[0].raw_digest == hashlib.sha256(fixture("issues_page_1.json")).hexdigest()
    assert outcome.checkpoint.complete is True
    assert outcome.checkpoint.next_page_number == 3
    query = parse_qs(urlsplit(server.requests[0]["path"]).query)
    assert urlsplit(server.requests[0]["path"]).path == "/repositories/501/issues"
    assert query == {
        "direction": ["asc"],
        "page": ["1"],
        "per_page": ["2"],
        "since": ["2026-09-01T00:00:00Z"],
        "sort": ["updated"],
        "state": ["all"],
    }

    with mock_github([(200, {}, fixture("issues_page_2.json"))]) as (base_url, resumed):
        resumed_config = config(base_url)
        resumed_outcome = poll_github_collection_v1(
            resumed_config,
            credential(),
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
            start_page=2,
            current_authority=lambda: resumed_config.authority,
        )
    assert parse_qs(urlsplit(resumed.requests[0]["path"]).query)["page"] == ["2"]
    assert resumed_outcome.pages[0].page_number == 2


def test_pull_review_endpoint_is_fixed_and_requires_pull_number() -> None:
    with mock_github([(200, {}, fixture("pull_reviews.json"))]) as (base_url, server):
        configuration = config(base_url)
        outcome = poll_github_collection_v1(
            configuration,
            credential(),
            repository_id=501,
            collection=GitHubCollectionV1.PULL_REVIEWS,
            parent_number=94,
            current_authority=lambda: configuration.authority,
        )
    assert urlsplit(server.requests[0]["path"]).path == "/repositories/501/pulls/94/reviews"
    assert len(outcome.pages[0].items) == 1


@pytest.mark.parametrize(
    ("collection", "expected_path"),
    [
        (GitHubCollectionV1.ISSUE_COMMENTS, "/repositories/501/issues/comments"),
        (GitHubCollectionV1.REVIEW_COMMENTS, "/repositories/501/pulls/comments"),
    ],
)
def test_global_comment_endpoints_are_fixed(
    collection: GitHubCollectionV1, expected_path: str
) -> None:
    with mock_github([(200, {}, fixture("pull_reviews.json"))]) as (base_url, server):
        configuration = config(base_url)
        poll_github_collection_v1(
            configuration,
            credential(),
            repository_id=501,
            collection=collection,
            current_authority=lambda: configuration.authority,
        )
    assert urlsplit(server.requests[0]["path"]).path == expected_path


def test_initial_history_fetches_all_open_recent_closed_and_complete_selected_threads() -> None:
    items = json.loads((FIXTURES.parent / "normalization_v1" / "work_items.json").read_bytes())
    assert isinstance(items, list)
    pull = {**items[0], "state": "open", "updated_at": "2025-01-01T00:00:00Z"}
    issue = {**items[1], "updated_at": "2025-01-02T00:00:00Z"}
    closed = {
        **items[1],
        "id": 81002,
        "number": 82,
        "state": "closed",
        "updated_at": "2026-09-01T00:00:00Z",
    }
    issue_comment = (FIXTURES.parent / "normalization_v1" / "issue_comments.json").read_bytes()
    review_comment = (FIXTURES.parent / "normalization_v1" / "review_comments.json").read_bytes()
    review = (FIXTURES.parent / "normalization_v1" / "pull_reviews.json").read_bytes()
    responses = [
        (200, {}, json.dumps([issue, pull]).encode()),
        (200, {}, json.dumps([closed]).encode()),
        (200, {}, issue_comment),
        (200, {}, b"[]"),
        (200, {}, b"[]"),
        (200, {}, review_comment),
        (200, {}, review),
    ]
    with mock_github(responses) as (base_url, server):
        configuration = config(base_url, page_size=100, max_requests=20)
        outcomes = poll_github_initial_history_v1(
            configuration,
            credential(),
            repository_id=501,
            current_authority=lambda: configuration.authority,
            as_of=NOW,
        )

    assert [(item.checkpoint.collection, item.checkpoint.parent_number) for item in outcomes] == [
        (GitHubCollectionV1.OPEN_WORK_ITEMS, None),
        (GitHubCollectionV1.CLOSED_WORK_ITEMS, None),
        (GitHubCollectionV1.ISSUE_COMMENTS, 81),
        (GitHubCollectionV1.ISSUE_COMMENTS, 82),
        (GitHubCollectionV1.ISSUE_COMMENTS, 94),
        (GitHubCollectionV1.REVIEW_COMMENTS, 94),
        (GitHubCollectionV1.PULL_REVIEWS, 94),
    ]
    paths = [urlsplit(item["path"]) for item in server.requests]
    assert [item.path for item in paths] == [
        "/repositories/501/issues",
        "/repositories/501/issues",
        "/repositories/501/issues/81/comments",
        "/repositories/501/issues/82/comments",
        "/repositories/501/issues/94/comments",
        "/repositories/501/pulls/94/comments",
        "/repositories/501/pulls/94/reviews",
    ]
    assert parse_qs(paths[0].query)["state"] == ["open"]
    assert "since" not in parse_qs(paths[0].query)
    assert parse_qs(paths[1].query)["state"] == ["closed"]
    assert parse_qs(paths[1].query)["since"] == [
        (NOW - timedelta(days=365)).isoformat().replace("+00:00", "Z")
    ]
    assert all("since" not in parse_qs(item.query) for item in paths[2:])


def test_initial_history_rejects_invalid_as_of_before_http() -> None:
    with mock_github([]) as (base_url, server):
        configuration = config(base_url)
        with pytest.raises(ValueError, match="timezone-aware"):
            poll_github_initial_history_v1(
                configuration,
                credential(),
                repository_id=501,
                current_authority=lambda: configuration.authority,
                as_of=datetime(2026, 9, 16),
            )
    assert server.requests == []


def test_initial_history_accepts_a_bounded_incremental_closed_work_cursor() -> None:
    cursor = NOW - timedelta(days=2)
    responses = [
        (200, {}, b"[]"),
        (200, {}, b"[]"),
    ]
    with mock_github(responses) as (base_url, server):
        configuration = config(base_url, page_size=100)
        outcomes = poll_github_initial_history_v1(
            configuration,
            credential(),
            repository_id=501,
            current_authority=lambda: configuration.authority,
            as_of=NOW,
            closed_updated_since=cursor,
        )

    assert len(outcomes) == 2
    paths = [urlsplit(item["path"]) for item in server.requests]
    assert "since" not in parse_qs(paths[0].query)
    assert parse_qs(paths[1].query)["since"] == [cursor.isoformat().replace("+00:00", "Z")]


def test_initial_history_rejects_incremental_cursor_outside_approved_window() -> None:
    with mock_github([]) as (base_url, server):
        configuration = config(base_url)
        with pytest.raises(GitHubAcquisitionError, match="approved history window"):
            poll_github_initial_history_v1(
                configuration,
                credential(),
                repository_id=501,
                current_authority=lambda: configuration.authority,
                as_of=NOW,
                closed_updated_since=NOW - timedelta(days=366),
            )
    assert server.requests == []


def test_initial_history_rejects_provider_state_mismatch() -> None:
    items = json.loads((FIXTURES.parent / "normalization_v1" / "work_items.json").read_bytes())
    assert isinstance(items, list)
    with mock_github([(200, {}, json.dumps([items[0]]).encode()), (200, {}, b"[]")]) as (
        base_url,
        server,
    ):
        configuration = config(base_url, page_size=100)
        with pytest.raises(GitHubAcquisitionConflict, match="unexpected state"):
            poll_github_initial_history_v1(
                configuration,
                credential(),
                repository_id=501,
                current_authority=lambda: configuration.authority,
                as_of=NOW,
            )
    assert len(server.requests) == 2


def test_initial_history_enforces_one_request_budget_across_thread_fanout() -> None:
    items = json.loads((FIXTURES.parent / "normalization_v1" / "work_items.json").read_bytes())
    assert isinstance(items, list)
    issue = {**items[1], "updated_at": "2025-01-02T00:00:00Z"}
    with mock_github([(200, {}, json.dumps([issue]).encode()), (200, {}, b"[]")]) as (
        base_url,
        server,
    ):
        configuration = config(base_url, page_size=100, max_requests=2)
        with pytest.raises(GitHubAcquisitionError, match="request bound"):
            poll_github_initial_history_v1(
                configuration,
                credential(),
                repository_id=501,
                current_authority=lambda: configuration.authority,
                as_of=NOW,
            )
    assert len(server.requests) == 2


def test_disabled_unallowlisted_and_stale_generation_fail_before_next_http() -> None:
    with mock_github([]) as (base_url, server):
        disabled = config(base_url, authority=authority(enabled=False))
        with pytest.raises(GitHubAcquisitionError, match="disabled"):
            discover_github_repositories_v1(disabled, credential())
        enabled = config(base_url)
        with pytest.raises(GitHubAcquisitionError, match="allowlisted"):
            poll_github_collection_v1(
                enabled,
                credential(),
                repository_id=999,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=lambda: enabled.authority,
            )
    assert server.requests == []

    with mock_github([(200, {}, fixture("issues_page_1.json"))]) as (base_url, server):
        configuration = config(base_url)
        calls = 0

        def rotated_authority() -> GitHubInstallationAuthorityV1:
            nonlocal calls
            calls += 1
            return configuration.authority if calls == 1 else authority(installation_generation=8)

        with pytest.raises(GitHubAcquisitionConflict, match="installation authority changed"):
            poll_github_collection_v1(
                configuration,
                credential(),
                repository_id=501,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=rotated_authority,
            )
    assert len(server.requests) == 1


def test_overlap_is_idempotent_but_same_id_different_content_conflicts() -> None:
    first = json.loads(fixture("issues_page_1.json"))
    assert isinstance(first, list)
    same_overlap = json.dumps([first[1]]).encode()
    with mock_github([(200, {}, fixture("issues_page_1.json")), (200, {}, same_overlap)]) as (
        base_url,
        _,
    ):
        configuration = config(base_url)
        outcome = poll_github_collection_v1(
            configuration,
            credential(),
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
            current_authority=lambda: configuration.authority,
        )
    assert outcome.resource_count == 2

    first[1]["title"] = "mutated title"
    conflict = json.dumps([first[1]]).encode()
    with mock_github([(200, {}, fixture("issues_page_1.json")), (200, {}, conflict)]) as (
        base_url,
        _,
    ):
        configuration = config(base_url)
        with pytest.raises(GitHubAcquisitionConflict, match="different content"):
            poll_github_collection_v1(
                configuration,
                credential(),
                repository_id=501,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=lambda: configuration.authority,
            )


def test_page_resource_and_request_bounds_fail_without_silent_truncation() -> None:
    full_page = fixture("issues_page_1.json")
    with mock_github([(200, {}, full_page)]) as (base_url, _):
        configuration = config(base_url, max_pages=1)
        with pytest.raises(GitHubAcquisitionError, match="page bound"):
            poll_github_collection_v1(
                configuration,
                credential(),
                repository_id=501,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=lambda: configuration.authority,
            )
    with mock_github([(200, {}, full_page)]) as (base_url, _):
        configuration = config(base_url, max_resources=1)
        with pytest.raises(GitHubAcquisitionError, match="resource bound"):
            poll_github_collection_v1(
                configuration,
                credential(),
                repository_id=501,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=lambda: configuration.authority,
            )


@pytest.mark.parametrize("status", [403, 404])
def test_access_or_existence_failures_are_ambiguous_not_deletions(status: int) -> None:
    with mock_github([(status, {}, b'{"message":"hidden"}')]) as (base_url, _):
        configuration = config(base_url)
        with pytest.raises(GitHubAccessOrExistenceUnknown) as raised:
            poll_github_collection_v1(
                configuration,
                credential(),
                repository_id=501,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=lambda: configuration.authority,
            )
    assert raised.value.status_code == status
    assert "delet" not in str(raised.value).casefold()


def test_malformed_json_and_primary_rate_limit_fail_closed() -> None:
    with mock_github([(200, {}, b'[{"id":1,"id":2}]')]) as (base_url, _):
        configuration = config(base_url)
        with pytest.raises(GitHubAcquisitionError, match="malformed JSON"):
            poll_github_collection_v1(
                configuration,
                credential(),
                repository_id=501,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=lambda: configuration.authority,
            )
    with mock_github([(403, {"X-RateLimit-Remaining": "0"}, b'{"message":"limited"}')]) as (
        base_url,
        _,
    ):
        configuration = config(base_url)
        with pytest.raises(GitHubAcquisitionError, match="configured bound"):
            poll_github_collection_v1(
                configuration,
                credential(),
                repository_id=501,
                collection=GitHubCollectionV1.WORK_ITEMS,
                current_authority=lambda: configuration.authority,
            )


def test_rate_limit_and_transport_retry_are_bounded_and_safe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    with mock_github(
        [(403, {"Retry-After": "2"}, b"secret body"), (200, {}, fixture("issues_page_2.json"))]
    ) as (base_url, _):
        configuration = config(base_url)
        outcome = poll_github_collection_v1(
            configuration,
            credential(),
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
            current_authority=lambda: configuration.authority,
            sleep=sleeps.append,
        )
    assert outcome.resource_count == 1
    assert sleeps == [2.0]

    class FailingOpener:
        def open(self, *args: object, **kwargs: object) -> object:
            raise URLError(TimeoutError("synthetic timeout with synthetic-installation-token"))

    configuration = config("http://127.0.0.1:43123")
    with pytest.raises(GitHubAcquisitionError) as raised:
        poll_github_collection_v1(
            configuration,
            credential(),
            repository_id=501,
            collection=GitHubCollectionV1.WORK_ITEMS,
            current_authority=lambda: configuration.authority,
            sleep=sleeps.append,
            opener=FailingOpener(),
        )
    assert "synthetic-installation-token" not in repr(raised.value)


def test_webhook_uses_exact_body_signature_authority_and_guid_dedupe() -> None:
    body = fixture("webhook_issue.json")
    secret = SecretStr("synthetic-webhook-secret")
    signature = (
        "sha256=" + hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
    )
    headers = {
        "X-GitHub-Delivery": "8c5c9d52-73f9-4d41-aab3-2af2a7c93d20",
        "X-GitHub-Event": "issues",
        "X-Hub-Signature-256": signature,
    }
    delivery = verify_github_webhook_v1(authority(), headers=headers, body=body, secret=secret)
    assert delivery.repository_id == 501
    assert delivery.work_item_number == 81
    assert delivery.installation_generation == 7
    assert delivery.payload_digest == hashlib.sha256(body).hexdigest()

    guard = GitHubWebhookDeliveryGuardV1(max_delivery_ids=2)
    assert guard.accept(delivery) is True
    assert guard.accept(delivery) is False

    with pytest.raises(GitHubAcquisitionError, match="signature"):
        verify_github_webhook_v1(authority(), headers=headers, body=body + b" ", secret=secret)
    forged = json.dumps({**json.loads(body), "repository": {"id": 999}}).encode()
    forged_signature = (
        "sha256=" + hmac.new(secret.get_secret_value().encode(), forged, hashlib.sha256).hexdigest()
    )
    with pytest.raises(GitHubAcquisitionError, match="allowlisted"):
        verify_github_webhook_v1(
            authority(),
            headers={**headers, "X-Hub-Signature-256": forged_signature},
            body=forged,
            secret=secret,
        )


def test_webhook_custody_is_idempotent_and_normalizes_only_to_control() -> None:
    trusted = authority()
    body = fixture("webhook_issue.json")
    secret = SecretStr("synthetic-webhook-secret")
    headers = {
        "X-GitHub-Delivery": "8c5c9d52-73f9-4d41-aab3-2af2a7c93d20",
        "X-GitHub-Event": "issues",
        "X-Hub-Signature-256": "sha256="
        + hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest(),
    }
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

    first_delivery, first = custody_github_webhook_v1(
        trusted,
        headers=headers,
        body=body,
        secret=secret,
        captured_at=NOW,
        objects=objects,
        broker=broker,
    )
    second_delivery, second = custody_github_webhook_v1(
        trusted,
        headers=headers,
        body=body,
        secret=secret,
        captured_at=NOW,
        objects=objects,
        broker=broker,
    )

    assert first_delivery == second_delivery
    assert first == second
    assert objects.write_count == broker.publish_count == 1
    raw = objects.read(first.object_receipt.object_key)
    custody_envelope = json.loads(raw)
    assert base64.b64decode(custody_envelope["body_base64"], validate=True) == body
    message = deserialize_raw_capture_message_v3(broker.messages[0])
    output = normalize_github_webhook_control_v1(
        message,
        raw,
        RawDeliveryV1(
            stream_name=message.stream_name,
            partition=0,
            offset=0,
            message=broker.messages[0],
        ),
        authority=trusted_github_authority_v1(trusted),
    )
    assert output.kind is NormalizationOutputKindV1.CONTROL
    control = json.loads(output.payload)
    assert control["delivery_id"] == first_delivery.delivery_id
    assert control["canonical_eligible"] is False
    assert first_delivery.payload_digest in output.payload.decode()
    with pytest.raises(GitHubAcquisitionError, match="authority differs"):
        normalize_github_webhook_control_v1(
            message,
            raw + b" ",
            RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=0,
                message=broker.messages[0],
            ),
            authority=trusted_github_authority_v1(trusted),
        )


def test_verified_webhook_wakes_only_exact_native_api_resources() -> None:
    trusted = authority()
    installation = github_acquisition_installation_v1(
        trusted,
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/github/token",
    )
    body = json.dumps(
        {
            "action": "submitted",
            "installation": {"id": 3001},
            "pull_request": {"id": 91_001, "number": 94},
            "review": {"id": 92_001},
            "repository": {"id": 501},
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    secret = SecretStr("synthetic-webhook-secret")
    signature = (
        "sha256=" + hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest()
    )
    delivery = verify_github_webhook_v1(
        trusted,
        headers={
            "X-GitHub-Delivery": "09db36d1-e338-40cf-99c1-0b1e1e9dddcf",
            "X-GitHub-Event": "pull_request_review",
            "X-Hub-Signature-256": signature,
        },
        body=body,
        secret=secret,
    )

    class WakeState:
        def __init__(self) -> None:
            self.resources: list[AcquisitionResourceV1] = []

        def wake_resource(
            self,
            current_installation: object,
            resource: AcquisitionResourceV1,
            *,
            now: datetime,
        ) -> bool:
            assert current_installation == installation
            assert now == NOW
            self.resources.append(resource)
            return True

    state = WakeState()
    receipt = wake_github_webhook_v1(  # type: ignore[arg-type]
        state,
        installation,
        trusted,
        delivery,
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/github/token",
        now=NOW,
    )

    expected = github_collection_resource_v1(
        installation,
        authority=trusted,
        repository_id=501,
        collection=GitHubCollectionV1.PULL_REVIEWS,
        parent_number=94,
    )
    assert state.resources == [expected]
    assert receipt.resource_ids == (expected.resource_id,)
    assert receipt.changed_resource_ids == (expected.resource_id,)


def test_push_webhook_is_not_misrepresented_as_work_ingestion() -> None:
    trusted = authority()
    body = json.dumps(
        {
            "after": "a" * 40,
            "installation": {"id": 3001},
            "repository": {"id": 501},
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    secret = SecretStr("synthetic-webhook-secret")
    delivery = verify_github_webhook_v1(
        trusted,
        headers={
            "X-GitHub-Delivery": "ccb3e588-78c9-45a8-a48c-56e9a3f901bb",
            "X-GitHub-Event": "push",
            "X-Hub-Signature-256": "sha256="
            + hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).hexdigest(),
        },
        body=body,
        secret=secret,
    )
    installation = github_acquisition_installation_v1(
        trusted,
        authority_digest="b" * 64,
        credential_reference="secret://synthetic/github/token",
    )

    class NoWakeState:
        def wake_resource(self, *args: object, **kwargs: object) -> bool:
            raise AssertionError("push must not fabricate a work-resource wake")

    receipt = wake_github_webhook_v1(  # type: ignore[arg-type]
        NoWakeState(),
        installation,
        trusted,
        delivery,
        authority_digest="b" * 64,
        credential_reference="secret://synthetic/github/token",
        now=NOW,
    )

    assert receipt.resource_ids == ()
    assert receipt.changed_resource_ids == ()


def test_provider_free_base_url_must_be_literal_loopback() -> None:
    with pytest.raises(ValueError, match="loopback"):
        config("https://api.github.com")


def test_provider_free_fixtures_are_immutable_and_sanitized() -> None:
    manifest = json.loads(fixture("manifest.json"))
    assert isinstance(manifest, dict)
    files = manifest["files"]
    assert isinstance(files, dict)
    for name, expected_digest in files.items():
        assert isinstance(name, str)
        assert isinstance(expected_digest, str)
        assert hashlib.sha256(fixture(name)).hexdigest() == expected_digest
    joined = b"".join(fixture(name) for name in sorted(files))
    assert b"api.github.com" not in joined
    assert b"github.com/" not in joined
    assert b"ghs_" not in joined
    assert b"PRIVATE KEY" not in joined
