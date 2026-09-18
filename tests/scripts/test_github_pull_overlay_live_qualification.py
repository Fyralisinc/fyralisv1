import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import MappingProxyType

from pydantic import SecretStr

from fyralis.connectors.github import (
    GitHubInstallationTokenV1,
    GitHubPullCodeContextInspectionV1,
    GitHubRateLimitSnapshotV1,
    GitHubRuntimeCredentialV1,
    normalize_github_pull_code_context_responses_v1,
)
from scripts import run_github_pull_overlay_live_qualification as runner

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "github" / "pull_code_context_v1"
NOW = datetime(2026, 9, 18, 10, 0, tzinfo=UTC)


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
        "--pull-number",
        "94",
        "--private-key-path",
        str(key),
        "--output-root",
        str(output),
        "--acknowledge-live-read",
    ]


def inspection(authority, *, state: str = "open", head_repository_id: int = 501):  # type: ignore[no-untyped-def]
    detail = json.loads((FIXTURES / "pull_request.json").read_bytes())
    detail["state"] = state
    detail["head"]["repo"]["id"] = head_repository_id
    raw_pull = json.dumps(detail, sort_keys=True).encode()
    raw_files = (
        (FIXTURES / "pull_files_page_1.json").read_bytes(),
        (FIXTURES / "pull_files_page_2.json").read_bytes(),
    )
    context = normalize_github_pull_code_context_responses_v1(
        authority,
        repository_id=501,
        pull_number=94,
        raw_pull_response=raw_pull,
        raw_file_responses=raw_files,
    )
    return GitHubPullCodeContextInspectionV1(
        context=context,
        raw_pull_response=raw_pull,
        raw_pull_digest=hashlib.sha256(raw_pull).hexdigest(),
        raw_file_responses=raw_files,
        raw_file_digests=tuple(hashlib.sha256(item).hexdigest() for item in raw_files),
    )


def token() -> GitHubInstallationTokenV1:
    return GitHubInstallationTokenV1(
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


def test_live_pull_runner_seals_exact_open_same_repository_context(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    key = tmp_path / "github.pem"
    key.write_text("synthetic-private-key")
    key.chmod(0o600)
    output = tmp_path / "pull"
    args = runner.build_parser().parse_args(arguments(key, output))
    authority = runner.build_authority(args)
    rates = iter(
        (
            GitHubRateLimitSnapshotV1(1, 5_000, 4_990, 10, NOW + timedelta(hours=1)),
            GitHubRateLimitSnapshotV1(1, 5_000, 4_985, 15, NOW + timedelta(hours=1)),
        )
    )
    monkeypatch.setattr(runner, "SystemClock", FrozenClock)
    monkeypatch.setattr(runner, "mint_github_installation_token_v1", lambda *a, **k: token())
    monkeypatch.setattr(runner, "inspect_github_rate_limit_v1", lambda *a, **k: next(rates))
    monkeypatch.setattr(
        runner,
        "inspect_github_pull_code_context_v1",
        lambda *a, **k: inspection(authority),
    )

    assert runner.main(arguments(key, output)) == 0

    receipt = json.loads((output / "qualification-receipt.json").read_bytes())
    assert receipt["schema_version"] == "github-pull-overlay-live-qualification-v1"
    assert receipt["pull"] == {
        "base_commit_sha": "a" * 40,
        "changed_file_count": 3,
        "head_commit_sha": "b" * 40,
        "head_is_target_repository": True,
        "provider_pull_request_id": 94001,
        "provider_updated_at": "2026-09-16T12:05:00Z",
        "pull_number": 94,
        "relationship_digest": receipt["pull"]["relationship_digest"],
    }
    assert receipt["rate_limit"]["consumed"] == 5
    assert receipt["claims"] == {
        "database_write": False,
        "github_write": False,
        "model_egress": False,
        "production_qualified": False,
        "think_activation": False,
    }
    for name in (
        "acquisition-authority.json",
        "custody-receipt.json",
        "qualification-receipt.json",
    ):
        assert (output / name).stat().st_mode & 0o777 == 0o600
    assert (output / "capture" / "manifest.json").is_file()
    assert "credential_logged=false" in capsys.readouterr().out


def test_live_pull_runner_rejects_closed_or_fork_head_before_custody_success(
    tmp_path: Path, monkeypatch
) -> None:
    key = tmp_path / "github.pem"
    key.write_text("synthetic-private-key")
    key.chmod(0o600)
    monkeypatch.setattr(runner, "SystemClock", FrozenClock)
    monkeypatch.setattr(runner, "mint_github_installation_token_v1", lambda *a, **k: token())
    monkeypatch.setattr(
        runner,
        "inspect_github_rate_limit_v1",
        lambda *a, **k: GitHubRateLimitSnapshotV1(1, 5_000, 4_990, 10, NOW + timedelta(hours=1)),
    )

    for label, state, head_repository in (
        ("closed", "closed", 501),
        ("fork", "open", 777),
    ):
        output = tmp_path / label
        args = runner.build_parser().parse_args(arguments(key, output))
        authority = runner.build_authority(args)
        monkeypatch.setattr(
            runner,
            "inspect_github_pull_code_context_v1",
            lambda *a, _state=state, _head=head_repository, _authority=authority, **k: inspection(
                _authority, state=_state, head_repository_id=_head
            ),
        )

        assert runner.main(arguments(key, output)) == 78
        assert not (output / "custody-receipt.json").exists()
        assert not (output / "qualification-receipt.json").exists()


def test_live_pull_runner_requires_acknowledgement_and_private_key(
    tmp_path: Path, monkeypatch
) -> None:
    key = tmp_path / "github.pem"
    key.write_text("synthetic-private-key")
    key.chmod(0o644)
    called = False

    def mint(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal called
        called = True
        raise AssertionError("must not mint")

    monkeypatch.setattr(runner, "mint_github_installation_token_v1", mint)
    without_ack = arguments(key, tmp_path / "one")
    without_ack.remove("--acknowledge-live-read")

    assert runner.main(without_ack) == 78
    assert runner.main(arguments(key, tmp_path / "two")) == 78
    assert called is False
