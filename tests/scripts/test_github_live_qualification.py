import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import MappingProxyType

from pydantic import SecretStr

from fyralis.connectors.github import (
    GitHubCollectionV1,
    GitHubDefaultBranchSnapshotV1,
    GitHubDiscoveredRepositoryV1,
    GitHubDiscoveryResultV1,
    GitHubInstallationTokenV1,
    GitHubRateLimitSnapshotV1,
    GitHubRuntimeCredentialV1,
)
from fyralis.connectors.github.types import GitHubAccountTypeV1
from scripts import run_github_live_qualification
from tests.connectors.test_github_normalization_adapter import outcome, page

NOW = datetime(2026, 9, 16, 12, 30, tzinfo=UTC)


class FrozenClock:
    def now(self) -> datetime:
        return NOW


def arguments(key: Path, output: Path) -> list[str]:
    return [
        "--tenant-id",
        "tenant-live-synthetic",
        "--source-instance-id",
        "github:live-synthetic",
        "--connector-installation-id",
        "github-installation-3001",
        "--installation-generation",
        "1",
        "--app-id",
        "2001",
        "--installation-id",
        "3001",
        "--account-id",
        "7001",
        "--account-type",
        "organization",
        "--repository-id",
        "501",
        "--private-key-path",
        str(key),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
    ]


def test_live_runner_seals_raw_and_normalized_artifacts_without_model_or_database(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    key = tmp_path / "github.pem"
    key.write_text("synthetic-private-key")
    key.chmod(0o600)
    output = tmp_path / "qualification"

    token = GitHubInstallationTokenV1(
        installation_generation=1,
        repository_ids=(501,),
        permissions=MappingProxyType(
            {
                "contents": "read",
                "issues": "read",
                "metadata": "read",
                "pull_requests": "read",
            }
        ),
        expires_at=NOW + timedelta(hours=1),
        credential=GitHubRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
    )
    monkeypatch.setattr(run_github_live_qualification, "SystemClock", FrozenClock)
    monkeypatch.setattr(
        run_github_live_qualification,
        "mint_github_installation_token_v1",
        lambda *args, **kwargs: token,
    )
    monkeypatch.setattr(
        run_github_live_qualification,
        "discover_github_repositories_v1",
        lambda *args, **kwargs: GitHubDiscoveryResultV1(
            installation_generation=1,
            repositories=(
                GitHubDiscoveredRepositoryV1(
                    repository_id=501,
                    name="atlas-api",
                    full_name="synthetic-org/atlas-api",
                    owner_id=7001,
                    owner_type=GitHubAccountTypeV1.ORGANIZATION,
                ),
            ),
            ignored_repository_ids=(),
        ),
    )
    monkeypatch.setattr(
        run_github_live_qualification,
        "inspect_github_default_branch_v1",
        lambda *args, **kwargs: GitHubDefaultBranchSnapshotV1(
            installation_generation=1,
            repository_id=501,
            full_name="synthetic-org/atlas-api",
            private=True,
            archived=False,
            default_branch="main",
            commit_sha="a" * 40,
            blob_count=120,
            tree_count=20,
            tree_truncated=False,
        ),
    )
    rates = iter(
        (
            GitHubRateLimitSnapshotV1(1, 5_000, 4_990, 10, NOW + timedelta(hours=1)),
            GitHubRateLimitSnapshotV1(1, 5_000, 4_980, 20, NOW + timedelta(hours=1)),
        )
    )
    monkeypatch.setattr(
        run_github_live_qualification,
        "inspect_github_rate_limit_v1",
        lambda *args, **kwargs: next(rates),
    )

    def initial_history(*args, **kwargs):
        assert kwargs["repository_id"] == 501
        return (
            outcome(page("work_items.json", GitHubCollectionV1.WORK_ITEMS, generation=1)),
            outcome(page("issue_comments.json", GitHubCollectionV1.ISSUE_COMMENTS, generation=1)),
            outcome(page("review_comments.json", GitHubCollectionV1.REVIEW_COMMENTS, generation=1)),
            outcome(
                page(
                    "pull_reviews.json",
                    GitHubCollectionV1.PULL_REVIEWS,
                    parent_number=94,
                    generation=1,
                )
            ),
        )

    monkeypatch.setattr(
        run_github_live_qualification, "poll_github_initial_history_v1", initial_history
    )

    assert run_github_live_qualification.main(arguments(key, output)) == 0
    receipt = json.loads((output / "qualification-receipt.json").read_bytes())
    assert receipt["schema_version"] == "github-live-qualification-v1"
    assert receipt["repository"] == {
        "archived": False,
        "blob_count": 120,
        "commit_sha": "a" * 40,
        "default_branch": "main",
        "full_name": "synthetic-org/atlas-api",
        "gitlink_count": 0,
        "private": True,
        "repository_id": 501,
        "tree_count": 20,
        "tree_truncated": False,
    }
    assert receipt["normalized_count"] == 8
    assert receipt["resource_counts"] == {
        "issue": 1,
        "issue_comment": 1,
        "pull_request": 1,
        "pull_request_review": 1,
        "pull_request_review_comment": 1,
    }
    assert receipt["rate_limit"]["consumed"] == 10
    assert receipt["history"]["qualification"] == (
        "all open work plus approved closed window and complete selected threads"
    )
    assert len(tuple((output / "normalized").glob("*.json"))) == 8
    assert (output / "capture" / "manifest.json").is_file()
    assert "credential_logged=false" in capsys.readouterr().out


def test_live_runner_requires_acknowledgement_and_protected_external_paths(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    key = tmp_path / "github.pem"
    key.write_text("synthetic-private-key")
    key.chmod(0o644)
    called = False

    def mint(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("must not mint")

    monkeypatch.setattr(run_github_live_qualification, "mint_github_installation_token_v1", mint)
    without_ack = arguments(key, tmp_path / "one")
    without_ack.remove("--acknowledge-live-read")
    assert run_github_live_qualification.main(without_ack) == 78
    assert run_github_live_qualification.main(arguments(key, tmp_path / "two")) == 78
    assert called is False
    assert "failed safely" in capsys.readouterr().out
