import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.app.github_pull_code_admission import (
    LocalGitHubPullCodeAdmissionStoreV1,
    github_pull_code_admission_identity_v1,
)
from fyralis.app.github_pull_code_runtime import (
    GitHubPullCodeLocalRuntimeConfigV1,
    GitHubPullCodeRuntimeConfigurationError,
    compose_github_pull_code_local_runtime_v1,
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


class _Bomb:
    def __call__(self):  # type: ignore[no-untyped-def]
        raise AssertionError("disabled composition must not open a dependency")

    def read_file_contexts(self, **_kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("disabled composition must not read code")


def _write_contract(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(
            value.model_dump(mode="json"),  # type: ignore[attr-defined]
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    path.chmod(0o600)


def _active_runtime(tmp_path: Path, *, active: bool = True):
    custody, receipt = _sealed(tmp_path, include_additions=True)
    composition = _composition("a" * 40)
    composition_path = tmp_path / "composition.json"
    _write_contract(composition_path, composition)
    admission_root = tmp_path / "admissions"
    admission_root.mkdir(mode=0o700)
    admissions = LocalGitHubPullCodeAdmissionStoreV1(admission_root)
    identity = github_pull_code_admission_identity_v1(receipt, composition)
    admissions.decide(identity, active=active, expected_decision_generation=0)
    configuration = GitHubPullCodeLocalRuntimeConfigV1(
        enabled=True,
        custody_root=tmp_path / "capture-777",
        admission_root=admission_root,
        composition_receipt_path=composition_path,
        repository_id=501,
        pull_number=94,
        per_file_chunk_limit=2,
        total_chunk_limit=4,
    )
    reader = _FileReader()
    runtime = compose_github_pull_code_local_runtime_v1(
        configuration,
        acquisition_authority=authority(),
        github_authority_reader=trusted,
        code_authority_reader=_code_authority,
        code_file_reader=reader,
    )
    return runtime, admissions, identity, reader, custody


def test_runtime_is_disabled_by_default_without_opening_dependencies() -> None:
    runtime = compose_github_pull_code_local_runtime_v1(
        GitHubPullCodeLocalRuntimeConfigV1(),
        acquisition_authority=authority(),
        github_authority_reader=_Bomb(),
        code_authority_reader=_Bomb(),
        code_file_reader=_Bomb(),
    )

    assert runtime.health().model_dump(mode="json") == {
        "schema_version": "github-pull-code-runtime-health-v1",
        "enabled": False,
        "status": "disabled",
        "admission_active": False,
        "decision_generation": None,
        "retrieval_authority": None,
    }
    with pytest.raises(PermissionError, match="disabled"):
        runtime.query(principal=_principal())


def test_enabled_configuration_requires_complete_absolute_distinct_paths(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="required"):
        GitHubPullCodeLocalRuntimeConfigV1(enabled=True)
    with pytest.raises(ValidationError, match="absolute"):
        GitHubPullCodeLocalRuntimeConfigV1(
            enabled=True,
            custody_root=Path("relative/custody"),
            admission_root=tmp_path / "admissions",
            composition_receipt_path=tmp_path / "composition.json",
            repository_id=501,
            pull_number=94,
        )
    with pytest.raises(ValidationError, match="distinct"):
        GitHubPullCodeLocalRuntimeConfigV1(
            enabled=True,
            custody_root=tmp_path,
            admission_root=tmp_path,
            composition_receipt_path=tmp_path / "composition.json",
            repository_id=501,
            pull_number=94,
        )


def test_enabled_runtime_queries_only_through_active_admission(tmp_path: Path) -> None:
    runtime, admissions, identity, reader, _ = _active_runtime(tmp_path)

    assert runtime.health().status == "admitted"
    result = runtime.query(principal=_principal())
    assert result.file_query.repository_id == 501
    assert reader.calls

    admissions.decide(identity, active=False, expected_decision_generation=1)
    health = runtime.health()
    assert health.status == "revoked"
    assert health.admission_active is False
    prior_reads = len(reader.calls)
    with pytest.raises(PermissionError, match="not active"):
        runtime.query(principal=_principal())
    assert len(reader.calls) == prior_reads


def test_enabled_startup_and_health_do_not_open_current_authority_or_code_reader(
    tmp_path: Path,
) -> None:
    _, receipt = _sealed(tmp_path, include_additions=True)
    composition = _composition("a" * 40)
    composition_path = tmp_path / "composition.json"
    _write_contract(composition_path, composition)
    admission_root = tmp_path / "admissions"
    admission_root.mkdir(mode=0o700)
    admissions = LocalGitHubPullCodeAdmissionStoreV1(admission_root)
    identity = github_pull_code_admission_identity_v1(receipt, composition)
    admissions.decide(identity, active=True, expected_decision_generation=0)

    runtime = compose_github_pull_code_local_runtime_v1(
        GitHubPullCodeLocalRuntimeConfigV1(
            enabled=True,
            custody_root=tmp_path / "capture-777",
            admission_root=admission_root,
            composition_receipt_path=composition_path,
            repository_id=501,
            pull_number=94,
        ),
        acquisition_authority=authority(),
        github_authority_reader=_Bomb(),
        code_authority_reader=_Bomb(),
        code_file_reader=_Bomb(),
    )

    assert runtime.health().status == "admitted"


def test_health_is_content_free_and_reports_unavailable_admission(tmp_path: Path) -> None:
    runtime, admissions, identity, _, _ = _active_runtime(tmp_path)
    decision_path = tmp_path / "admissions" / f"{admissions.read(identity).admission_id}.json"
    decision_path.write_text("{}", encoding="utf-8")

    health = runtime.health()
    rendered = repr(health)
    assert health.status == "unavailable"
    assert str(tmp_path) not in rendered
    assert identity.capture_digest not in rendered
    assert identity.repository_commit_sha not in rendered


def test_startup_rejects_public_or_malformed_composition_receipt(tmp_path: Path) -> None:
    _, receipt = _sealed(tmp_path, include_additions=True)
    composition = _composition("a" * 40)
    composition_path = tmp_path / "composition.json"
    _write_contract(composition_path, composition)
    admission_root = tmp_path / "admissions"
    admission_root.mkdir(mode=0o700)
    admissions = LocalGitHubPullCodeAdmissionStoreV1(admission_root)
    identity = github_pull_code_admission_identity_v1(receipt, composition)
    admissions.decide(identity, active=True, expected_decision_generation=0)
    configuration = GitHubPullCodeLocalRuntimeConfigV1(
        enabled=True,
        custody_root=tmp_path / "capture-777",
        admission_root=admission_root,
        composition_receipt_path=composition_path,
        repository_id=501,
        pull_number=94,
    )
    arguments = {
        "acquisition_authority": authority(),
        "github_authority_reader": trusted,
        "code_authority_reader": _code_authority,
        "code_file_reader": _FileReader(),
    }

    composition_path.chmod(0o644)
    with pytest.raises(GitHubPullCodeRuntimeConfigurationError, match="mode 0600"):
        compose_github_pull_code_local_runtime_v1(configuration, **arguments)

    composition_path.chmod(0o600)
    composition_path.write_text("{}", encoding="utf-8")
    with pytest.raises(GitHubPullCodeRuntimeConfigurationError, match="malformed"):
        compose_github_pull_code_local_runtime_v1(configuration, **arguments)
