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


def test_background_vectors_checkpoint_yield_to_lexical_and_resume_without_duplicate_model_work(
    connection_factory, instant, tmp_path
):
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    model = _EmbeddingModel()
    tenant = TenantId("tenant-code-worker")
    root = tmp_path / "vector-source"
    digest = _repository(root, "background_checkpoint")
    pr = tmp_path / "pr-source"
    pr_digest = _repository(pr, "new_live_revision")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    original = _identity("a" * 40)
    first = service.build(root, identity=original, authority=_authority())
    snapshots = _Snapshots({"custody/vector": root, "custody/pr": pr})

    def pending_lexical(identity, _keep_alive):
        with connection_factory() as c:
            return (
                c.execute(
                    "SELECT 1 FROM retrieval.code_index_jobs WHERE state='QUEUED' "
                    "AND generation_identity->>'embedding_model_digest' IS NULL"
                ).fetchone()
                is not None
            )

    worker = CodeIndexWorker(
        connection_factory,
        service,
        snapshot_resolver=snapshots,
        authority_reader=lambda _tenant, _source: _authority(),
        embedding_model=model,
        prefer_lexical_jobs=True,
        between_embedding_batches=pending_lexical,
        clock=FrozenClock(instant),
    )
    vector = worker.enqueue(
        original.model_copy(
            update={
                "embedding_model_digest": model.model_digest,
                "embedding_dimensions": model.dimensions,
            }
        ),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/vector", custody_digest=digest),
    )
    encode = model.embed
    added = []

    def encode_then_queue(texts):
        result = encode(texts)
        if not added:
            worker._clock._instant += timedelta(seconds=1)
            added.append(
                worker.enqueue(
                    _identity("b" * 40).model_copy(
                        update={"branch_role": "pull_request_head_overlay"}
                    ),
                    snapshot=CodeIndexSnapshotV1(
                        custody_key="custody/pr", custody_digest=pr_digest
                    ),
                )
            )
        return result

    model.embed = encode_then_queue
    yielded = worker.run_one(
        tenant, worker_id="background", lease_until=instant + timedelta(minutes=5)
    )
    assert yielded.job_id == vector.job_id and yielded.state == "QUEUED"
    assert yielded.last_failure_code == "lexical_priority"
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM retrieval.code_embedding_cache").fetchone() == (1,)
        assert c.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads"
        ).fetchone() == (first.generation_id,)
    lexical = worker.run_one(
        tenant, worker_id="lexical", lease_until=instant + timedelta(minutes=5)
    )
    assert lexical.job_id == added[0].job_id and lexical.state == "COMPLETE"
    calls = len(model.inputs)
    resumed = worker.run_one(
        tenant, worker_id="resumed", lease_until=instant + timedelta(minutes=5)
    )
    assert resumed.job_id == vector.job_id and resumed.state == "COMPLETE"
    assert len(model.inputs) == calls


def test_superseded_background_upgrade_resumes_only_after_exact_verified_head_revert(
    connection_factory, instant, tmp_path
):
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    model = _EmbeddingModel()
    root = tmp_path / "original"
    digest = _repository(root, "original_head")
    other = tmp_path / "successor"
    other_digest = _repository(other, "successor_head")
    identity = _identity("a" * 40)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    original = service.build(root, identity=identity, authority=_authority())
    snapshots = _Snapshots({"custody/vector-a": root, "custody/vector-b": other})
    worker = CodeIndexWorker(
        connection_factory,
        service,
        snapshot_resolver=snapshots,
        authority_reader=lambda _tenant, _source: _authority(),
        embedding_model=model,
        prefer_lexical_jobs=True,
        clock=FrozenClock(instant),
    )
    vector = worker.enqueue(
        identity.model_copy(
            update={
                "embedding_model_digest": model.model_digest,
                "embedding_dimensions": model.dimensions,
            }
        ),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/vector-a", custody_digest=digest),
    )
    successor = service.build(other, identity=_identity("b" * 40), authority=_authority())
    old = worker.run_one(
        identity.tenant_id, worker_id="old", lease_until=instant + timedelta(minutes=5)
    )
    assert old.state == "SUPERSEDED" and not snapshots.calls and not model.inputs
    with pytest.raises(PermissionError, match="no longer current"):
        worker.retry(
            identity.tenant_id,
            vector.job_id,
            requested_by="managed-test",
            verified_lexical_head=original.generation_id,
        )
    service.restore_default_generation(
        identity, authority=_authority(), expected_current_generation_id=successor.generation_id
    )
    queued = worker.retry(
        identity.tenant_id,
        vector.job_id,
        requested_by="managed-test",
        verified_lexical_head=original.generation_id,
    )
    assert queued.state == "QUEUED"
    completed = worker.run_one(
        identity.tenant_id, worker_id="revert", lease_until=instant + timedelta(minutes=5)
    )
    assert completed.state == "COMPLETE" and model.inputs
    service.restore_default_generation(
        _identity("b" * 40),
        authority=_authority(),
        expected_current_generation_id=completed.generation_id,
    )
    cancelled = worker.enqueue(
        _identity("b" * 40).model_copy(
            update={
                "embedding_model_digest": model.model_digest,
                "embedding_dimensions": model.dimensions,
            }
        ),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/vector-b", custody_digest=other_digest),
    )
    worker.request_cancel(identity.tenant_id, cancelled.job_id, requested_by="human-cancel")
    with pytest.raises(ValueError):
        worker.retry(
            identity.tenant_id,
            cancelled.job_id,
            requested_by="managed-test",
            verified_lexical_head=successor.generation_id,
        )


@pytest.mark.parametrize("intervention", ["resume", "cancel", "revoke", "successor"])
def test_same_owner_expiry_preserves_checkpoints_and_recovers_without_bypassing_fences(
    connection_factory, instant, tmp_path, intervention
):
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    tenant = TenantId("tenant-code-worker")
    root = tmp_path / "suspend-source"
    digest = _repository(root, "suspend_checkpoint")
    clock = FrozenClock(instant)
    service = CodeIndexServiceV1(connection_factory, clock=clock)
    identity = _identity("a" * 40)
    lexical = service.build(root, identity=identity, authority=_authority())
    authority = [_authority()]
    model = _EmbeddingModel()
    snapshots = _Snapshots({"custody/suspend": root})
    worker = CodeIndexWorker(
        connection_factory,
        service,
        snapshot_resolver=snapshots,
        authority_reader=lambda _t, _s: authority[0],
        embedding_model=model,
        clock=clock,
    )
    vector = worker.enqueue(
        identity.model_copy(
            update={
                "embedding_model_digest": model.model_digest,
                "embedding_dimensions": model.dimensions,
            }
        ),
        snapshot=CodeIndexSnapshotV1(custody_key="custody/suspend", custody_digest=digest),
    )
    original = model.embed
    interrupted = []

    def suspend_after_inference(texts):
        result = original(texts)
        if not interrupted:
            interrupted.append(True)
            clock._instant += timedelta(minutes=6)
            if intervention == "cancel":
                worker.request_cancel(tenant, vector.job_id, requested_by="operator")
            elif intervention == "revoke":
                authority[0] = _authority(active=False)
            elif intervention == "successor":
                claimed = worker.claim_one(
                    tenant, worker_id="successor", lease_until=clock.now() + timedelta(minutes=5)
                )
                assert claimed and claimed.attempt_number == 2
        return result

    model.embed = suspend_after_inference
    if intervention == "successor":
        with pytest.raises(RuntimeError, match="lease was lost"):
            worker.run_one(
                tenant, worker_id="suspended", lease_until=instant + timedelta(minutes=5)
            )
        with connection_factory() as c:
            assert c.execute(
                "SELECT state,lease_owner,attempt_number FROM retrieval.code_index_jobs "
                "WHERE job_id=%s",
                (vector.job_id,),
            ).fetchone() == ("RUNNING", "successor", 2)
        return
    interrupted_job = worker.run_one(
        tenant, worker_id="suspended", lease_until=instant + timedelta(minutes=5)
    )
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM retrieval.code_embedding_cache").fetchone() == (1,)
        assert c.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads"
        ).fetchone() == (lexical.generation_id,)
    if intervention == "cancel":
        assert interrupted_job.state == "CANCELLED"
        assert (
            worker.run_one(
                tenant, worker_id="later", lease_until=clock.now() + timedelta(minutes=5)
            )
            is None
        )
        return
    assert (
        interrupted_job.state == "QUEUED" and interrupted_job.last_failure_code == "lease_expired"
    )
    with connection_factory() as c:
        assert c.execute(
            "SELECT state,failure_code FROM retrieval.code_index_attempts "
            "WHERE job_id=%s AND attempt_number=1",
            (vector.job_id,),
        ).fetchone() == ("FAILED", "lease_expired")
    calls = len(model.inputs)
    resumed = worker.run_one(
        tenant, worker_id="resumed", lease_until=clock.now() + timedelta(minutes=5)
    )
    assert len(model.inputs) == calls
    assert resumed.state == ("FAILED" if intervention == "revoke" else "COMPLETE")
    if intervention == "revoke":
        assert resumed.last_failure_code == "authority_denied"
        assert (
            worker.run_one(
                tenant, worker_id="no-retry", lease_until=clock.now() + timedelta(minutes=5)
            )
            is None
        )
    with connection_factory() as c:
        head = c.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads"
        ).fetchone()[0]
        assert head == (lexical.generation_id if intervention == "revoke" else vector.generation_id)
