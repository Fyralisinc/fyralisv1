import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from psycopg import errors

from fyralis.app.github_pull_code_admission import (
    GitHubPullCodeAdmissionConflict,
    GitHubPullCodeAdmissionDecisionV1,
    PostgresGitHubPullCodeAdmissionStoreV1,
    derive_github_pull_code_admission_id_v1,
    github_pull_code_admission_identity_v1,
)
from tests.app.test_github_pull_file_query import _composition, _sealed


def _identity(tmp_path: Path, *, tenant_id: str = "tenant-synthetic"):
    _, receipt = _sealed(tmp_path, include_additions=True)
    if tenant_id != "tenant-synthetic":
        receipt = receipt.model_copy(update={"tenant_id": tenant_id})
    composition = _composition("a" * 40)
    if tenant_id != "tenant-synthetic":
        composition = composition.model_copy(update={"tenant_id": tenant_id})
    return github_pull_code_admission_identity_v1(receipt, composition)


def test_postgres_admission_preserves_append_only_history_and_idempotent_replay(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)

    admitted = store.decide(identity, active=True, expected_decision_generation=0)
    replay = store.decide(identity, active=True, expected_decision_generation=1)
    revoked = store.decide(identity, active=False, expected_decision_generation=1)

    assert replay == admitted
    assert revoked.decision_generation == 2
    assert revoked.active is False
    assert store.read(identity) == revoked
    assert store.history(identity) == (admitted, revoked)


def test_postgres_admission_serializes_concurrent_generation_changes(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGitHubPullCodeAdmissionStoreV1(connection_factory)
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
    assert len(store.history(identity)) == 2


def test_postgres_admission_is_tenant_scoped_and_rejects_stale_generation(
    tmp_path: Path, connection_factory
) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGitHubPullCodeAdmissionStoreV1(connection_factory)
    first = _identity(tmp_path / "first")
    other = _identity(tmp_path / "other", tenant_id="tenant-other")

    admitted = store.decide(first, active=True, expected_decision_generation=0)
    other_admitted = store.decide(other, active=True, expected_decision_generation=0)

    assert admitted.admission_id != other_admitted.admission_id
    assert store.read(first).identity.tenant_id == "tenant-synthetic"
    assert store.read(other).identity.tenant_id == "tenant-other"
    with pytest.raises(GitHubPullCodeAdmissionConflict, match="generation"):
        store.decide(first, active=False, expected_decision_generation=0)


def test_postgres_admission_history_rejects_update_delete_and_substitution(
    tmp_path: Path,
    connection_factory,
) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    decision = store.decide(identity, active=True, expected_decision_generation=0)

    with connection_factory() as connection:
        with pytest.raises(errors.RaiseException, match="append-only"):
            connection.execute(
                """
                UPDATE connector_runtime.github_pull_code_admission_decisions
                SET active = false
                WHERE tenant_id = %s AND admission_id = %s
                """,
                (str(identity.tenant_id), decision.admission_id),
            )
        connection.rollback()
        with pytest.raises(errors.RaiseException, match="append-only"):
            connection.execute(
                """
                DELETE FROM connector_runtime.github_pull_code_admission_decisions
                WHERE tenant_id = %s AND admission_id = %s
                """,
                (str(identity.tenant_id), decision.admission_id),
            )

    alternate = _identity(tmp_path / "alternate").model_copy(
        update={"repository_commit_sha": "b" * 40}
    )
    admission_id = derive_github_pull_code_admission_id_v1(identity)
    substituted = GitHubPullCodeAdmissionDecisionV1(
        admission_id=derive_github_pull_code_admission_id_v1(alternate),
        decision_generation=2,
        active=False,
        identity=alternate,
    )
    with connection_factory() as connection:
        connection.execute(
            """
            INSERT INTO connector_runtime.github_pull_code_admission_decisions (
                tenant_id, admission_id, decision_generation, active,
                decision_json, decision_digest
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                str(identity.tenant_id),
                admission_id,
                2,
                False,
                substituted.model_dump_json().encode(),
                "0" * 64,
            ),
        )

    with pytest.raises(GitHubPullCodeAdmissionConflict, match="integrity"):
        store.read(identity)


def test_postgres_admission_read_missing_fails_closed(tmp_path: Path, connection_factory) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGitHubPullCodeAdmissionStoreV1(connection_factory)
    with pytest.raises(GitHubPullCodeAdmissionConflict, match="missing"):
        store.read(_identity(tmp_path))


def test_postgres_admission_rejects_a_generation_gap(tmp_path: Path, connection_factory) -> None:  # type: ignore[no-untyped-def]
    store = PostgresGitHubPullCodeAdmissionStoreV1(connection_factory)
    identity = _identity(tmp_path)
    first = store.decide(identity, active=True, expected_decision_generation=0)
    skipped = first.model_copy(update={"decision_generation": 3, "active": False})
    raw = json.dumps(
        skipped.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    with connection_factory() as connection:
        connection.execute(
            """
            INSERT INTO connector_runtime.github_pull_code_admission_decisions (
                tenant_id, admission_id, decision_generation, active,
                decision_json, decision_digest
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                str(identity.tenant_id),
                first.admission_id,
                3,
                False,
                raw,
                hashlib.sha256(raw).hexdigest(),
            ),
        )

    with pytest.raises(GitHubPullCodeAdmissionConflict, match="generation sequence"):
        store.read(identity)
