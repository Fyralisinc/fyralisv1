import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError

from fyralis.connectors.github import (
    GitHubAcquisitionConflict,
    GitHubAcquisitionError,
    GitHubPullChangedFileV1,
    GitHubPullFileStatusV1,
    inspect_github_pull_code_context_v1,
)
from fyralis.connectors.github.types import (
    derive_github_pull_code_context_digest_v1,
    github_pull_code_context_canonical_bytes_v1,
)

from .test_github_acquisition_runtime import config, credential, mock_github

FIXTURES = Path(__file__).parent / "fixtures" / "github" / "pull_code_context_v1"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_pr_code_context_fixtures_are_immutable() -> None:
    assert {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(FIXTURES.glob("*.json"))
    } == {
        "pull_files_page_1.json": (
            "d3490ec257588f22e8a2aacee5e740453dce63cb5a72a62c153447d46be3fa49"
        ),
        "pull_files_page_2.json": (
            "29961cdf6c36c64491063110c1cb948c14573632e902e386ada20ed3e59d7a30"
        ),
        "pull_request.json": "280bc33cb0f671bc0b6b402a49dc9ecc0a18ac8c736767f3fca49666f333d41f",
    }


def test_pr_code_context_is_exact_paginated_deterministic_and_content_free() -> None:
    with mock_github(
        [
            (200, {}, fixture("pull_request.json")),
            (200, {}, fixture("pull_files_page_1.json")),
            (200, {}, fixture("pull_files_page_2.json")),
        ]
    ) as (base_url, server):
        configuration = config(base_url)
        result = inspect_github_pull_code_context_v1(
            configuration,
            credential(),
            repository_id=501,
            pull_number=94,
            current_authority=lambda: configuration.authority,
        )

    context = result.context
    assert context.target_repository_id == 501
    assert context.provider_pull_request_id == 94001
    assert context.pull_number == 94
    assert context.base.repository_id == 501
    assert context.base.commit_sha == "a" * 40
    assert context.head.repository_id == 777
    assert context.head.commit_sha == "b" * 40
    assert context.head_is_target_repository is False
    assert context.merged_commit_sha is None
    assert context.provider_changed_file_count == 3
    assert [item.path for item in context.changed_files] == [
        "docs/obsolete.md",
        "src/café_policy.go",
        "src/new_name.go",
    ]
    assert context.changed_files[2].previous_path == "src/old_name.go"
    assert result.raw_pull_digest == hashlib.sha256(fixture("pull_request.json")).hexdigest()
    assert result.raw_file_digests == (
        hashlib.sha256(fixture("pull_files_page_1.json")).hexdigest(),
        hashlib.sha256(fixture("pull_files_page_2.json")).hexdigest(),
    )
    assert result.raw_pull_response == fixture("pull_request.json")
    assert result.raw_file_responses == (
        fixture("pull_files_page_1.json"),
        fixture("pull_files_page_2.json"),
    )
    assert [urlsplit(item["path"]).path for item in server.requests] == [
        "/repositories/501/pulls/94",
        "/repositories/501/pulls/94/files",
        "/repositories/501/pulls/94/files",
    ]
    assert parse_qs(urlsplit(server.requests[1]["path"]).query) == {
        "page": ["1"],
        "per_page": ["2"],
    }
    assert parse_qs(urlsplit(server.requests[2]["path"]).query)["page"] == ["2"]

    canonical = github_pull_code_context_canonical_bytes_v1(context)
    assert b"volatile" not in canonical
    assert b"patch" not in canonical
    assert (
        derive_github_pull_code_context_digest_v1(context) == hashlib.sha256(canonical).hexdigest()
    )


def test_pr_context_canonicalization_ignores_raw_payload_volatility() -> None:
    detail = json.loads(fixture("pull_request.json"))
    files = json.loads(fixture("pull_files_page_1.json"))
    last = json.loads(fixture("pull_files_page_2.json"))
    volatile_detail = json.dumps(
        {
            **detail,
            "html_url": "https://changed.invalid",
            "updated_at": "2026-09-16T12:06:00Z",
        }
    ).encode()
    volatile_files = json.dumps(
        [{**item, "patch": "different", "blob_url": "https://changed.invalid"} for item in files]
    ).encode()

    contexts = []
    for first_detail, first_files in (
        (fixture("pull_request.json"), fixture("pull_files_page_1.json")),
        (volatile_detail, volatile_files),
    ):
        with mock_github(
            [(200, {}, first_detail), (200, {}, first_files), (200, {}, json.dumps(last).encode())]
        ) as (
            base_url,
            _,
        ):
            configuration = config(base_url)
            contexts.append(
                inspect_github_pull_code_context_v1(
                    configuration,
                    credential(),
                    repository_id=501,
                    pull_number=94,
                    current_authority=lambda configured=configuration: configured.authority,
                ).context
            )

    assert contexts[0].provider_updated_at != contexts[1].provider_updated_at
    assert github_pull_code_context_canonical_bytes_v1(
        contexts[0]
    ) == github_pull_code_context_canonical_bytes_v1(contexts[1])

    changed_file = contexts[0].changed_files[0].model_copy(update={"additions": 1, "changes": 5})
    conflicting = contexts[0].model_copy(
        update={"changed_files": (changed_file, *contexts[0].changed_files[1:])}
    )
    assert conflicting.provider_updated_at == contexts[0].provider_updated_at
    assert derive_github_pull_code_context_digest_v1(conflicting) != (
        derive_github_pull_code_context_digest_v1(contexts[0])
    )


@pytest.mark.parametrize("path", ("../secret", "/absolute", "src\\escape.go", "src//x.go"))
def test_changed_file_contract_rejects_unsafe_paths(path: str) -> None:
    with pytest.raises(ValidationError, match="repository-relative"):
        GitHubPullChangedFileV1(
            path=path,
            previous_path=None,
            status=GitHubPullFileStatusV1.MODIFIED,
            blob_sha="c" * 40,
            additions=1,
            deletions=0,
            changes=1,
        )


def test_changed_file_contract_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="extra_forbidden"):
        GitHubPullChangedFileV1.model_validate(
            {
                "path": "src/main.go",
                "previous_path": None,
                "status": "modified",
                "blob_sha": "c" * 40,
                "additions": 1,
                "deletions": 0,
                "changes": 1,
                "patch": "must remain raw-only",
            }
        )


def test_pr_with_no_changed_files_does_not_request_a_file_page() -> None:
    detail = json.loads(fixture("pull_request.json"))
    raw_detail = json.dumps({**detail, "changed_files": 0}).encode()
    with mock_github([(200, {}, raw_detail)]) as (base_url, server):
        configuration = config(base_url)
        result = inspect_github_pull_code_context_v1(
            configuration,
            credential(),
            repository_id=501,
            pull_number=94,
            current_authority=lambda: configuration.authority,
        )

    assert result.context.changed_files == ()
    assert result.raw_file_responses == ()
    assert len(server.requests) == 1


def test_pr_context_fails_closed_on_authority_identity_count_and_duplicate_conflicts() -> None:
    detail = json.loads(fixture("pull_request.json"))
    files = json.loads(fixture("pull_files_page_1.json"))

    cases = (
        (
            json.dumps({**detail, "number": 95}).encode(),
            fixture("pull_files_page_1.json"),
            "pull number",
        ),
        (
            json.dumps({**detail, "base": {**detail["base"], "repo": {"id": 902}}}).encode(),
            fixture("pull_files_page_1.json"),
            "target repository",
        ),
        (
            json.dumps({**detail, "changed_files": 1}).encode(),
            fixture("pull_files_page_1.json"),
            "changed-file count",
        ),
        (
            json.dumps({**detail, "changed_files": 2}).encode(),
            json.dumps([files[0], {**files[0], "additions": 9}]).encode(),
            "repeated a changed-file path",
        ),
    )
    for raw_detail, raw_files, message in cases:
        with mock_github([(200, {}, raw_detail), (200, {}, raw_files)]) as (base_url, _):
            configuration = config(base_url)
            with pytest.raises((GitHubAcquisitionError, GitHubAcquisitionConflict), match=message):
                inspect_github_pull_code_context_v1(
                    configuration,
                    credential(),
                    repository_id=501,
                    pull_number=94,
                    current_authority=lambda configured=configuration: configured.authority,
                )


def test_pr_context_fails_closed_on_fork_head_authorization_drift_and_provider_cap() -> None:
    detail = json.loads(fixture("pull_request.json"))
    too_large = json.dumps({**detail, "changed_files": 3001}).encode()
    with mock_github([(200, {}, too_large)]) as (base_url, _):
        configuration = config(base_url)
        with pytest.raises(GitHubAcquisitionError, match="3,000"):
            inspect_github_pull_code_context_v1(
                configuration,
                credential(),
                repository_id=501,
                pull_number=94,
                current_authority=lambda: configuration.authority,
            )

    calls = 0

    def changed_authority():
        nonlocal calls
        calls += 1
        configured = configuration.authority
        return (
            configured
            if calls == 1
            else configured.model_copy(update={"installation_generation": 8})
        )

    with mock_github([(200, {}, fixture("pull_request.json"))]) as (base_url, _):
        configuration = config(base_url)
        with pytest.raises(GitHubAcquisitionConflict, match="authority changed"):
            inspect_github_pull_code_context_v1(
                configuration,
                credential(),
                repository_id=501,
                pull_number=94,
                current_authority=changed_authority,
            )
