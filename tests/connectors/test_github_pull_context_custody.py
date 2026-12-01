import hashlib
import json
from pathlib import Path

import pytest

from fyralis.connectors.github import (
    GitHubPullCodeContextInspectionV1,
    normalize_github_pull_code_context_responses_v1,
    replay_github_pull_code_context_v1,
    seal_github_pull_code_context_v1,
)
from fyralis.connectors.runtime import TrialCustodyConflict, TrialFileCustody
from tests.connectors.test_github_acquisition_runtime import authority

FIXTURES = Path(__file__).parent / "fixtures" / "github" / "pull_code_context_v1"


def _raw(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _inspection(
    *, pull: bytes | None = None, files: tuple[bytes, ...] | None = None
) -> GitHubPullCodeContextInspectionV1:
    raw_pull = pull or _raw("pull_request.json")
    raw_files = files or (_raw("pull_files_page_1.json"), _raw("pull_files_page_2.json"))
    context = normalize_github_pull_code_context_responses_v1(
        authority(),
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


def test_pull_context_is_durably_sealed_replayed_and_idempotent(tmp_path: Path) -> None:
    custody = TrialFileCustody(tmp_path / "capture")
    inspection = _inspection()

    receipt = seal_github_pull_code_context_v1(
        custody, authority=authority(), inspection=inspection
    )
    replay = replay_github_pull_code_context_v1(
        TrialFileCustody(tmp_path / "capture"),
        authority=authority(),
        repository_id=501,
        pull_number=94,
    )

    assert replay.context == inspection.context
    assert replay.receipt == receipt
    assert replay.receipt.capture_digest == custody.verify_sealed().capture_digest
    assert replay.receipt.relationship_digest == receipt.relationship_digest
    assert replay.receipt.link_authority == "custody_only"
    assert [raw for _, raw in custody.iter_all_pages("github")] == [
        inspection.raw_pull_response,
        *inspection.raw_file_responses,
    ]
    assert (
        seal_github_pull_code_context_v1(custody, authority=authority(), inspection=inspection)
        == receipt
    )


def test_same_revision_with_different_relationship_conflicts(tmp_path: Path) -> None:
    custody = TrialFileCustody(tmp_path / "capture")
    original = _inspection()
    seal_github_pull_code_context_v1(custody, authority=authority(), inspection=original)

    files = json.loads(_raw("pull_files_page_1.json"))
    files[0] = {**files[0], "additions": 9, "changes": 11}
    changed = _inspection(files=(json.dumps(files).encode(), _raw("pull_files_page_2.json")))
    assert changed.context.provider_updated_at == original.context.provider_updated_at

    with pytest.raises(TrialCustodyConflict, match="same revision contains different content"):
        seal_github_pull_code_context_v1(custody, authority=authority(), inspection=changed)


def test_pull_context_capture_resumes_after_a_durable_page_prefix(tmp_path: Path) -> None:
    root = tmp_path / "capture"
    completed = 0

    def interrupt(stage: str) -> None:
        nonlocal completed
        if stage == "checkpoint_durable":
            completed += 1
            if completed == 2:
                raise RuntimeError("synthetic interruption")

    with pytest.raises(RuntimeError, match="synthetic interruption"):
        seal_github_pull_code_context_v1(
            TrialFileCustody(root, after_stage=interrupt),
            authority=authority(),
            inspection=_inspection(),
        )

    custody = TrialFileCustody(root)
    receipt = seal_github_pull_code_context_v1(
        custody, authority=authority(), inspection=_inspection()
    )
    assert custody.verify_sealed().capture_digest == receipt.capture_digest
    pages = custody.read_resource_pages("github", "repository:501:pull:94:code-context")
    assert len(pages) == 3


def test_replay_rejects_generation_change_and_raw_tamper(tmp_path: Path) -> None:
    root = tmp_path / "capture"
    custody = TrialFileCustody(root)
    seal_github_pull_code_context_v1(custody, authority=authority(), inspection=_inspection())

    with pytest.raises(TrialCustodyConflict, match="authority"):
        replay_github_pull_code_context_v1(
            custody,
            authority=authority(installation_generation=8),
            repository_id=501,
            pull_number=94,
        )

    raw_object = next((root / "raw").glob("*.json"))
    raw_object.write_bytes(b"{}")
    with pytest.raises(TrialCustodyConflict, match="raw object"):
        replay_github_pull_code_context_v1(
            custody,
            authority=authority(),
            repository_id=501,
            pull_number=94,
        )


def test_replay_rejects_wrong_pull_identity(tmp_path: Path) -> None:
    custody = TrialFileCustody(tmp_path / "capture")
    seal_github_pull_code_context_v1(custody, authority=authority(), inspection=_inspection())

    with pytest.raises(TrialCustodyConflict, match="resource"):
        replay_github_pull_code_context_v1(
            custody,
            authority=authority(),
            repository_id=501,
            pull_number=95,
        )
