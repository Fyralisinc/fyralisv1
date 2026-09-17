from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.app.github_pull_code_admission import (
    GitHubPullCodeAdmissionConflict,
    GitHubPullCodeAdmissionDecisionV1,
    LocalGitHubPullCodeAdmissionStoreV1,
    derive_github_pull_code_admission_id_v1,
    github_pull_code_admission_identity_v1,
    query_admitted_github_pull_file_code_v1,
)
from tests.app.test_github_pull_file_query import (
    _code_authority,
    _composition,
    _FileReader,
    _principal,
    _sealed,
)
from tests.connectors.test_github_acquisition_runtime import authority
from tests.connectors.test_github_normalization_adapter import trusted


def _identity(tmp_path: Path):
    _, receipt = _sealed(tmp_path, include_additions=True)
    return github_pull_code_admission_identity_v1(receipt, _composition("a" * 40))


def _private_store(tmp_path: Path) -> LocalGitHubPullCodeAdmissionStoreV1:
    root = tmp_path / "admissions"
    root.mkdir(mode=0o700)
    return LocalGitHubPullCodeAdmissionStoreV1(root)


def test_admission_identity_binds_custody_and_exact_composition(tmp_path: Path) -> None:
    identity = _identity(tmp_path)

    assert identity.repository_id == 501
    assert identity.pull_number == 94
    assert identity.repository_commit_sha == "a" * 40
    assert identity.code_generation_id == f"gix_v1_{'4' * 64}"
    assert derive_github_pull_code_admission_id_v1(identity).startswith("gpca_v1_")

    _, receipt = _sealed(tmp_path / "other", include_additions=True)
    changed_receipt = receipt.model_copy(
        update={"provider_updated_at": receipt.provider_updated_at + timedelta(seconds=1)}
    )
    changed_identity = github_pull_code_admission_identity_v1(
        changed_receipt, _composition("a" * 40)
    )
    assert derive_github_pull_code_admission_id_v1(changed_identity) != (
        derive_github_pull_code_admission_id_v1(identity)
    )

    with pytest.raises(PermissionError, match="composition"):
        github_pull_code_admission_identity_v1(
            receipt,
            _composition("a" * 40).model_copy(update={"provider_repository_id": 902}),
        )


def test_local_admission_store_replays_and_persists_revocation(tmp_path: Path) -> None:
    store = _private_store(tmp_path)
    identity = _identity(tmp_path)

    active = store.decide(identity, active=True, expected_decision_generation=0)
    replay = store.decide(identity, active=True, expected_decision_generation=1)
    revoked = store.decide(identity, active=False, expected_decision_generation=1)

    assert replay == active
    assert revoked.decision_generation == 2
    assert revoked.active is False
    assert store.read(identity) == revoked
    assert (tmp_path / "admissions").stat().st_mode & 0o777 == 0o700
    decision_path = tmp_path / "admissions" / f"{active.admission_id}.json"
    assert decision_path.stat().st_mode & 0o777 == 0o600

    reopened = LocalGitHubPullCodeAdmissionStoreV1(tmp_path / "admissions")
    assert reopened.read(identity) == revoked


def test_local_admission_store_rejects_stale_writes_tamper_and_unsafe_root(
    tmp_path: Path,
) -> None:
    store = _private_store(tmp_path)
    identity = _identity(tmp_path)
    decision = store.decide(identity, active=True, expected_decision_generation=0)

    with pytest.raises(GitHubPullCodeAdmissionConflict, match="generation"):
        store.decide(identity, active=False, expected_decision_generation=0)

    decision_path = tmp_path / "admissions" / f"{decision.admission_id}.json"
    decision_path.write_text("{}", encoding="utf-8")
    with pytest.raises(GitHubPullCodeAdmissionConflict, match="malformed"):
        store.read(identity)

    public = tmp_path / "public"
    public.mkdir(mode=0o755)
    with pytest.raises(GitHubPullCodeAdmissionConflict, match="mode 0700"):
        LocalGitHubPullCodeAdmissionStoreV1(public)

    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "link"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(GitHubPullCodeAdmissionConflict, match="symbolic link"):
        LocalGitHubPullCodeAdmissionStoreV1(link)


def test_local_admission_store_serializes_concurrent_decisions(tmp_path: Path) -> None:
    store = _private_store(tmp_path)
    identity = _identity(tmp_path)
    store.decide(identity, active=True, expected_decision_generation=0)

    def revoke() -> object:
        try:
            return store.decide(identity, active=False, expected_decision_generation=1)
        except GitHubPullCodeAdmissionConflict as error:
            return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = tuple(pool.map(lambda _: revoke(), range(2)))

    assert sum(isinstance(item, GitHubPullCodeAdmissionDecisionV1) for item in results) == 1
    assert sum(isinstance(item, GitHubPullCodeAdmissionConflict) for item in results) == 1
    assert store.read(identity).active is False


def test_admitted_query_returns_exact_code_and_rechecks_admission(tmp_path: Path) -> None:
    custody, receipt = _sealed(tmp_path, include_additions=True)
    composition = _composition("a" * 40)
    identity = github_pull_code_admission_identity_v1(receipt, composition)
    decision = GitHubPullCodeAdmissionDecisionV1(
        admission_id=derive_github_pull_code_admission_id_v1(identity),
        decision_generation=1,
        active=True,
        identity=identity,
    )
    reader = _FileReader()

    result = query_admitted_github_pull_file_code_v1(
        custody,
        receipt=receipt,
        acquisition_authority=authority(),
        github_authority_reader=trusted,
        code_authority_reader=_code_authority,
        composition_receipt=composition,
        principal=_principal(),
        code_file_reader=reader,
        admission_reader=lambda _: decision,
        per_file_chunk_limit=2,
        total_chunk_limit=4,
    )

    assert result.file_query.repository_id == 501
    assert reader.calls


def test_inactive_or_changed_admission_prevents_disclosure(tmp_path: Path) -> None:
    custody, receipt = _sealed(tmp_path, include_additions=True)
    composition = _composition("a" * 40)
    identity = github_pull_code_admission_identity_v1(receipt, composition)
    active = GitHubPullCodeAdmissionDecisionV1(
        admission_id=derive_github_pull_code_admission_id_v1(identity),
        decision_generation=1,
        active=True,
        identity=identity,
    )
    revoked = active.model_copy(update={"decision_generation": 2, "active": False})
    reader = _FileReader()
    calls = 0

    def changing_admission(_identity):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        return active if calls == 1 else revoked

    arguments = {
        "receipt": receipt,
        "acquisition_authority": authority(),
        "github_authority_reader": trusted,
        "code_authority_reader": _code_authority,
        "composition_receipt": composition,
        "principal": _principal(),
        "code_file_reader": reader,
        "per_file_chunk_limit": 2,
        "total_chunk_limit": 4,
    }
    with pytest.raises(PermissionError, match="changed during query"):
        query_admitted_github_pull_file_code_v1(
            custody,
            admission_reader=changing_admission,
            **arguments,
        )

    reader.calls.clear()
    with pytest.raises(PermissionError, match="not active"):
        query_admitted_github_pull_file_code_v1(
            custody,
            admission_reader=lambda _: revoked,
            **arguments,
        )
    assert reader.calls == []

    alternate_identity = github_pull_code_admission_identity_v1(receipt, _composition("b" * 40))
    substituted = GitHubPullCodeAdmissionDecisionV1(
        admission_id=derive_github_pull_code_admission_id_v1(alternate_identity),
        decision_generation=1,
        active=True,
        identity=alternate_identity,
    )
    with pytest.raises(PermissionError, match="identity"):
        query_admitted_github_pull_file_code_v1(
            custody,
            admission_reader=lambda _: substituted,
            **arguments,
        )


def test_admission_decision_rejects_identity_or_id_substitution(tmp_path: Path) -> None:
    identity = _identity(tmp_path)
    with pytest.raises(ValueError, match="admission ID"):
        GitHubPullCodeAdmissionDecisionV1(
            admission_id=f"gpca_v1_{'0' * 64}",
            decision_generation=1,
            active=True,
            identity=identity,
        )


def test_store_rejects_decision_file_with_public_mode(tmp_path: Path) -> None:
    store = _private_store(tmp_path)
    identity = _identity(tmp_path)
    decision = store.decide(identity, active=True, expected_decision_generation=0)
    path = tmp_path / "admissions" / f"{decision.admission_id}.json"
    path.chmod(0o644)
    with pytest.raises(GitHubPullCodeAdmissionConflict, match="mode 0600"):
        store.read(identity)
