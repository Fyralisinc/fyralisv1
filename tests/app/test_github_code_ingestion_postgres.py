from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.code_index import CodeIndexWorker
from fyralis.app.github_code_custody import (
    GitHubCodeSnapshotCustodyV1,
    GitHubCodeSnapshotError,
    S3CodeSnapshotResolverV1,
)
from fyralis.app.github_code_ingestion import (
    PostgresGitHubCodeAuthorityReader,
    enqueue_github_code_snapshot_v1,
)
from fyralis.code_index import CodeIndexServiceV1
from fyralis.foundation import FrozenClock, TenantId
from tests.app.test_code_index_worker_postgres import _authority, _identity, _repository, _Snapshots
from tests.app.test_github_code_snapshot_custody import _store
from tests.code_index.test_postgres_runtime import _EmbeddingModel
from tests.connectors.test_github_code_snapshot import run_capture
from tests.connectors.test_s3_raw_object_store import FakeS3Client


def test_native_snapshot_custody_lexical_tree_and_complete_vector_upgrade(
    connection_factory,
    instant,
    tmp_path,
):
    capture, root, _, _ = run_capture(tmp_path)
    current = [
        _authority().model_copy(
            update={
                "tenant_id": capture.tenant_id,
                "source_instance_id": capture.source_instance_id,
                "connector_installation_id": capture.connector_installation_id,
                "installation_generation": 7,
            }
        )
    ]
    store = _store(FakeS3Client())
    cache = tmp_path / "cache"
    cache.mkdir(mode=0o700)
    resolver = S3CodeSnapshotResolverV1(store, cache_root=cache)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    model = _EmbeddingModel()  # Deterministic contract proof, not pinned-model qualification.

    def worker(embedder=model):
        return CodeIndexWorker(
            connection_factory,
            service,
            snapshot_resolver=resolver,
            authority_reader=lambda _tenant, _source: current[0],
            embedding_model=embedder,
            source_instance_id=current[0].source_instance_id,
            clock=FrozenClock(instant),
        )

    custody = GitHubCodeSnapshotCustodyV1(store, authority_reader=lambda: current[0])
    original = (root / "src/worker.py").read_bytes()
    (root / "src/worker.py").write_bytes(b"changed after capture")
    with pytest.raises(GitHubCodeSnapshotError, match="upstream receipt"):
        enqueue_github_code_snapshot_v1(
            root, capture, authority=current[0], custody=custody, worker=worker()
        )
    (root / "src/worker.py").write_bytes(original)
    with pytest.raises(PermissionError, match="different source"):
        enqueue_github_code_snapshot_v1(
            root,
            replace(capture, tenant_id="another-tenant"),
            authority=current[0],
            custody=custody,
            worker=worker(),
        )
    lexical = enqueue_github_code_snapshot_v1(
        root, capture, authority=current[0], custody=custody, worker=worker()
    )
    tenant = current[0].tenant_id
    completed = worker().run_one(
        tenant, worker_id="lexical", lease_until=instant + timedelta(minutes=5)
    )
    assert completed.state == "COMPLETE" and completed.generation_id == lexical.generation_id
    assert not model.inputs
    assert service.search_lexical("checkpoint", authority=current[0], limit=5)
    with connection_factory() as c:
        relations = c.execute(
            "SELECT DISTINCT source_kind,target_kind,relationship FROM retrieval.code_edges "
            "WHERE tenant_id=%s AND generation_id=%s",
            (tenant, lexical.generation_id),
        ).fetchall()
        lineage = c.execute(
            """SELECT h.provider_repository_id,g.repository_commit_sha,f.path
               FROM retrieval.code_repository_heads h
               JOIN retrieval.code_index_generations g
                 ON g.tenant_id=h.tenant_id AND g.generation_id=h.current_generation_id
               JOIN retrieval.code_generation_files f
                 ON f.tenant_id=g.tenant_id AND f.generation_id=g.generation_id
               WHERE h.tenant_id=%s""",
            (tenant,),
        ).fetchall()
    assert set(relations) >= {("file", "chunk", "contains")}
    assert lineage == [(capture.repository_id, capture.commit_sha, "src/worker.py")]

    vector = enqueue_github_code_snapshot_v1(
        root,
        capture,
        authority=current[0],
        custody=custody,
        worker=worker(),
        embedding_model_digest=model.model_digest,
        embedding_dimensions=model.dimensions,
    )
    assert vector.generation_id != lexical.generation_id
    # Enqueue does not hide/replace the complete lexical baseline.
    with connection_factory() as c:
        assert c.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads WHERE tenant_id=%s",
            (tenant,),
        ).fetchone() == (lexical.generation_id,)

    class FailedEmbedder(_EmbeddingModel):
        def embed(self, texts):
            raise RuntimeError("injected local embedding failure")

    failed = worker(FailedEmbedder()).run_one(
        tenant, worker_id="failed-vector", lease_until=instant + timedelta(minutes=5)
    )
    assert failed.state == "FAILED" and failed.last_failure_code == "RuntimeError"
    assert service.search_lexical("checkpoint", authority=current[0], limit=5)
    with connection_factory() as c:
        assert c.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads WHERE tenant_id=%s",
            (tenant,),
        ).fetchone() == (lexical.generation_id,)
    worker().retry(tenant, failed.job_id, requested_by="qualification")
    complete = worker().run_one(
        tenant, worker_id="vector", lease_until=instant + timedelta(minutes=5)
    )
    assert complete.state == "COMPLETE" and model.inputs
    assert service.search_semantic(
        "checkpoint", authority=current[0], embedding_model=model, limit=5
    )
    input_count = len(model.inputs)
    assert (
        enqueue_github_code_snapshot_v1(
            root,
            capture,
            authority=current[0],
            custody=custody,
            worker=worker(),
            embedding_model_digest=model.model_digest,
            embedding_dimensions=model.dimensions,
        ).job_id
        == vector.job_id
    )
    assert (
        worker().run_one(tenant, worker_id="restart", lease_until=instant + timedelta(minutes=5))
        is None
    )
    assert len(model.inputs) == input_count
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
    current[0] = current[0].model_copy(update={"active": False})
    assert service.search_lexical("checkpoint", authority=current[0], limit=5) == ()
    with pytest.raises(PermissionError):
        enqueue_github_code_snapshot_v1(
            root, capture, authority=current[0], custody=custody, worker=worker()
        )


def test_vector_job_requires_exact_model_before_enqueue(connection_factory, instant, tmp_path):
    root = tmp_path / "snapshot"
    digest = _repository(root, "checkpoint")
    worker = CodeIndexWorker(
        connection_factory,
        CodeIndexServiceV1(connection_factory),
        snapshot_resolver=_Snapshots({"snapshot": root}),
        authority_reader=lambda _tenant, _source: _authority(),
    )
    from fyralis.app.code_index import CodeIndexSnapshotV1
    from fyralis.code_index import JINA_CODE_MODEL_DIGEST_V1, JINA_CODE_MODEL_DIMENSIONS_V1

    identity = _identity("a" * 40).model_copy(
        update={
            "embedding_model_digest": JINA_CODE_MODEL_DIGEST_V1,
            "embedding_dimensions": JINA_CODE_MODEL_DIMENSIONS_V1,
        }
    )
    with pytest.raises(ValueError, match="exact configured"):
        worker.enqueue(
            identity, snapshot=CodeIndexSnapshotV1(custody_key="snapshot", custody_digest=digest)
        )
    assert worker.health(TenantId("tenant-code-worker")).queued_jobs == 0


def test_managed_code_authority_follows_pause_and_is_source_scoped(connection_factory, tmp_path):
    from fyralis.connectors.github import GitHubCapabilityV1
    from tests.app.test_github_prethink_postgres import _setup
    from tests.connectors.test_github_acquisition_runtime import authority

    source, life, *_ = _setup(
        connection_factory,
        tmp_path,
        source=authority(
            enabled_capabilities=(
                GitHubCapabilityV1.METADATA,
                GitHubCapabilityV1.ISSUES,
                GitHubCapabilityV1.PULL_REQUESTS,
                GitHubCapabilityV1.CONTENTS,
            )
        ),
    )
    reader = PostgresGitHubCodeAuthorityReader(
        connection_factory,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
    )
    assert reader(source.tenant_id, source.source_instance_id).active
    life.pause(installation_generation=source.installation_generation)
    assert not reader(source.tenant_id, source.source_instance_id).active
    with pytest.raises(PermissionError, match="configured source"):
        reader(TenantId("another-tenant"), source.source_instance_id)


def test_managed_code_authority_requires_contents_even_for_healthy_source(
    connection_factory, tmp_path
):
    from tests.app.test_github_prethink_postgres import _setup

    source, *_ = _setup(connection_factory, tmp_path)
    reader = PostgresGitHubCodeAuthorityReader(
        connection_factory,
        tenant_id=source.tenant_id,
        source_instance_id=source.source_instance_id,
        connector_installation_id=source.connector_installation_id,
    )
    assert not reader(source.tenant_id, source.source_instance_id).active
