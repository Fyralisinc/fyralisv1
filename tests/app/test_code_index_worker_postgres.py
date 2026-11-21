from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from psycopg import Connection

from fyralis.app.code_index import CodeIndexSnapshotV1, CodeIndexWorker
from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexServiceV1,
)
from fyralis.foundation import FrozenClock, TenantId


def _authority(
    *,
    active: bool = True,
    repositories: tuple[int, ...] = (501,),
    installation_id: str = "installation-worker",
) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=active,
        tenant_id="tenant-code-worker",
        source_instance_id="github:worker",
        connector_installation_id=installation_id,
        installation_generation=4,
        allowed_repository_ids=repositories,
    )


def _identity(commit: str) -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-code-worker",
        source_instance_id="github:worker",
        installation_generation=4,
        provider_repository_id=501,
        repository_commit_sha=commit,
        branch_role="default",
        file_selection_policy_digest=COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=COCOINDEX_GRAMMAR_PROFILE_V1,
        chunking_policy_digest=COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )


class _Snapshots:
    def __init__(self, roots: dict[str, Path]) -> None:
        self.roots = roots
        self.calls: list[str] = []

    def resolve(self, snapshot: CodeIndexSnapshotV1) -> Path:
        self.calls.append(snapshot.custody_key)
        return self.roots[snapshot.custody_key]


def _repository(root: Path, marker: str) -> str:
    root.mkdir(parents=True)
    content = f"def {marker}():\n    return '{marker}'\n"
    (root / "worker.py").write_text(content, encoding="utf-8")
    return hashlib.sha256(content.encode()).hexdigest()


def _worker(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    snapshots: _Snapshots,
    authority: list[CodeIndexAuthorityV1],
) -> CodeIndexWorker:
    return CodeIndexWorker(
        connection_factory,
        CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)),
        snapshot_resolver=snapshots,
        authority_reader=lambda _tenant, _source: authority[0],
        clock=FrozenClock(instant),
    )


def test_job_is_deterministic_and_exact_snapshot_promotes_only_after_complete_build(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    tenant = TenantId("tenant-code-worker")
    root = tmp_path / "snapshot"
    digest = _repository(root, "durable_checkpoint")
    snapshots = _Snapshots({"custody/default-a": root})
    authority = [_authority()]
    worker = _worker(connection_factory, instant, snapshots, authority)
    snapshot = CodeIndexSnapshotV1(custody_key="custody/default-a", custody_digest=digest)

    first = worker.enqueue(_identity("a" * 40), snapshot=snapshot)
    replay = worker.enqueue(_identity("a" * 40), snapshot=snapshot)
    completed = worker.run_one(
        tenant, worker_id="code-worker-a", lease_until=instant + timedelta(minutes=5)
    )

    assert replay.job_id == first.job_id
    assert completed is not None and completed.state == "COMPLETE"
    assert completed.generation_id == first.generation_id
    assert worker.enqueue(_identity("a" * 40), snapshot=snapshot).state == "COMPLETE"
    assert snapshots.calls == ["custody/default-a"]
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT current_generation_id, visible FROM retrieval.code_repository_heads "
            "WHERE tenant_id=%s AND provider_repository_id=501",
            (str(tenant),),
        ).fetchone() == (first.generation_id, True)


def test_same_generation_with_different_custody_is_a_job_identity_conflict(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "snapshot"
    digest = _repository(root, "collision_checkpoint")
    worker = _worker(
        connection_factory,
        instant,
        _Snapshots({"custody/one": root, "custody/two": root}),
        [_authority()],
    )
    worker.enqueue(
        _identity("4" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/one", custody_digest=digest),
    )

    with pytest.raises(ValueError, match="different job identity"):
        worker.enqueue(
            _identity("4" * 40),
            snapshot=CodeIndexSnapshotV1(custody_key="custody/two", custody_digest=digest),
        )


def test_expired_lease_is_reclaimed_and_cancelled_job_never_resolves_snapshot(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    tenant = TenantId("tenant-code-worker")
    root = tmp_path / "snapshot"
    digest = _repository(root, "lease_checkpoint")
    snapshots = _Snapshots({"custody/lease": root})
    worker = _worker(connection_factory, instant, snapshots, [_authority()])
    job = worker.enqueue(
        _identity("b" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/lease", custody_digest=digest),
    )
    claimed = worker.claim_one(
        tenant, worker_id="code-worker-a", lease_until=instant + timedelta(minutes=5)
    )
    assert claimed is not None and claimed.attempt_number == 1
    assert (
        worker.claim_one(
            tenant, worker_id="code-worker-b", lease_until=instant + timedelta(minutes=5)
        )
        is None
    )
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE retrieval.code_index_jobs SET lease_expires_at=%s "
            "WHERE tenant_id=%s AND job_id=%s",
            (instant - timedelta(seconds=1), str(tenant), job.job_id),
        )
    reclaimed = worker.claim_one(
        tenant, worker_id="code-worker-b", lease_until=instant + timedelta(minutes=5)
    )
    assert reclaimed is not None and reclaimed.attempt_number == 2

    queued = worker.enqueue(
        _identity("c" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/lease", custody_digest=digest),
    )
    cancelled = worker.request_cancel(tenant, queued.job_id, requested_by="operator")
    assert cancelled.state == "CANCELLED"
    assert snapshots.calls == []


def test_cancel_request_survives_worker_death_and_terminalizes_after_lease(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    tenant = TenantId("tenant-code-worker")
    root = tmp_path / "snapshot"
    digest = _repository(root, "cancel_checkpoint")
    worker = _worker(
        connection_factory,
        instant,
        _Snapshots({"custody/cancel": root}),
        [_authority()],
    )
    job = worker.enqueue(
        _identity("3" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/cancel", custody_digest=digest),
    )
    assert (
        worker.claim_one(
            tenant, worker_id="dead-worker", lease_until=instant + timedelta(minutes=5)
        )
        is not None
    )
    assert worker.request_cancel(tenant, job.job_id, requested_by="operator").state == (
        "CANCEL_REQUESTED"
    )
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE retrieval.code_index_jobs SET lease_expires_at=%s "
            "WHERE tenant_id=%s AND job_id=%s",
            (instant - timedelta(seconds=1), str(tenant), job.job_id),
        )

    assert (
        worker.claim_one(tenant, worker_id="recovery", lease_until=instant + timedelta(minutes=5))
        is None
    )
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT state FROM retrieval.code_index_jobs WHERE tenant_id=%s AND job_id=%s",
            (str(tenant), job.job_id),
        ).fetchone() == ("CANCELLED",)


def test_revoked_repository_fails_closed_and_hides_existing_head(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    tenant = TenantId("tenant-code-worker")
    root = tmp_path / "snapshot"
    digest = _repository(root, "authority_checkpoint")
    snapshots = _Snapshots({"custody/authority": root})
    authority = [_authority()]
    worker = _worker(connection_factory, instant, snapshots, authority)
    worker.enqueue(
        _identity("d" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/authority", custody_digest=digest),
    )
    assert (
        worker.run_one(
            tenant, worker_id="code-worker", lease_until=instant + timedelta(minutes=5)
        ).state
        == "COMPLETE"
    )

    denied = worker.enqueue(
        _identity("e" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/authority", custody_digest=digest),
    )
    authority[0] = _authority(repositories=())
    failed = worker.run_one(
        tenant, worker_id="code-worker", lease_until=instant + timedelta(minutes=5)
    )

    assert failed is not None and failed.job_id == denied.job_id
    assert failed.state == "FAILED" and failed.last_failure_code == "authority_denied"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT visible FROM retrieval.code_repository_heads "
            "WHERE tenant_id=%s AND provider_repository_id=501",
            (str(tenant),),
        ).fetchone() == (False,)


def test_connector_installation_change_after_enqueue_is_denied(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    tenant = TenantId("tenant-code-worker")
    root = tmp_path / "snapshot"
    digest = _repository(root, "installation_checkpoint")
    snapshots = _Snapshots({"custody/installation": root})
    authority = [_authority()]
    worker = _worker(connection_factory, instant, snapshots, authority)
    job = worker.enqueue(
        _identity("2" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/installation", custody_digest=digest),
    )
    authority[0] = _authority(installation_id="replacement-installation")

    failed = worker.run_one(
        tenant, worker_id="code-worker", lease_until=instant + timedelta(minutes=5)
    )

    assert failed is not None and failed.job_id == job.job_id
    assert failed.state == "FAILED" and failed.last_failure_code == "authority_denied"
    assert snapshots.calls == []


def test_older_job_finishing_after_newer_head_is_superseded_not_promoted(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    tenant = TenantId("tenant-code-worker")
    old_root, new_root = tmp_path / "old", tmp_path / "new"
    old_digest = _repository(old_root, "old_checkpoint")
    new_digest = _repository(new_root, "new_checkpoint")
    snapshots = _Snapshots({"custody/old": old_root, "custody/new": new_root})
    worker = _worker(connection_factory, instant, snapshots, [_authority()])
    old = worker.enqueue(
        _identity("f" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/old", custody_digest=old_digest),
    )
    claimed = worker.claim_one(tenant, worker_id="slow", lease_until=instant + timedelta(minutes=5))
    assert claimed is not None and claimed.job_id == old.job_id
    newer = worker.enqueue(
        _identity("1" * 40),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/new", custody_digest=new_digest),
    )
    completed = worker.run_one(tenant, worker_id="fast", lease_until=instant + timedelta(minutes=5))
    assert completed is not None and completed.job_id == newer.job_id
    with connection_factory() as connection, connection.transaction():
        connection.execute(
            "UPDATE retrieval.code_index_jobs SET lease_expires_at=%s "
            "WHERE tenant_id=%s AND job_id=%s",
            (instant - timedelta(seconds=1), str(tenant), old.job_id),
        )
    late = worker.run_one(tenant, worker_id="recovery", lease_until=instant + timedelta(minutes=5))

    assert late is not None and late.job_id == old.job_id and late.state == "SUPERSEDED"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads "
            "WHERE tenant_id=%s AND provider_repository_id=501",
            (str(tenant),),
        ).fetchone() == (newer.generation_id,)


def test_code_index_lifecycle_tables_are_tenant_rls_protected(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    with connection_factory() as connection:
        policies = connection.execute(
            """SELECT tablename FROM pg_policies
               WHERE schemaname='retrieval'
                 AND tablename IN (
                    'code_index_jobs', 'code_index_attempts', 'code_index_controls'
                 ) ORDER BY tablename"""
        ).fetchall()
    assert policies == [
        ("code_index_attempts",),
        ("code_index_controls",),
        ("code_index_jobs",),
    ]


def test_source_scoped_worker_does_not_claim_or_enqueue_another_source(
    connection_factory,
    instant,
    tmp_path,
):
    root = tmp_path / "snapshot"
    digest = _repository(root, "source_checkpoint")
    snapshots = _Snapshots({"custody/scoped": root})
    snapshot = CodeIndexSnapshotV1(custody_key="custody/scoped", custody_digest=digest)
    default = _worker(connection_factory, instant, snapshots, [_authority()])
    default.enqueue(_identity("a" * 40), snapshot=snapshot)
    other = CodeIndexWorker(
        connection_factory,
        CodeIndexServiceV1(connection_factory),
        snapshot_resolver=snapshots,
        authority_reader=lambda _tenant, _source: _authority(),
        source_instance_id="github:another",
        clock=FrozenClock(instant),
    )
    assert (
        other.run_one(
            TenantId("tenant-code-worker"),
            worker_id="scoped",
            lease_until=instant + timedelta(minutes=5),
        )
        is None
    )
    with pytest.raises(PermissionError, match="another source"):
        other.enqueue(_identity("a" * 40), snapshot=snapshot)
    same = CodeIndexWorker(
        connection_factory,
        CodeIndexServiceV1(connection_factory),
        snapshot_resolver=snapshots,
        authority_reader=lambda _tenant, _source: _authority(),
        source_instance_id="github:worker",
        clock=FrozenClock(instant),
    )
    assert (
        same.run_one(
            TenantId("tenant-code-worker"),
            worker_id="correct-source",
            lease_until=instant + timedelta(minutes=5),
        ).state
        == "COMPLETE"
    )
