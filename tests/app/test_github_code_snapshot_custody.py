from __future__ import annotations

import hashlib
from datetime import timedelta
from pathlib import Path

import pytest

from fyralis.app.code_index import CodeIndexWorker
from fyralis.app.github_code_custody import (
    GitHubCodeSnapshotCustodyV1,
    GitHubCodeSnapshotError,
    GitHubCodeSourceReceiptV1,
    S3CodeSnapshotResolverV1,
    github_workspace_tree_digest_v1,
)
from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexServiceV1,
    derive_code_index_generation_id_v1,
)
from fyralis.connectors.runtime import S3CodeObjectStore, S3CodeObjectStoreConfig
from fyralis.foundation import FrozenClock, TenantId
from tests.connectors.test_s3_raw_object_store import FakeS3Client


def _identity(
    commit: str = "a" * 40, *, role: str = "default", repository: int = 501
) -> CodeIndexGenerationIdentityV1:
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-code-custody",
        source_instance_id="github:custody",
        installation_generation=3,
        provider_repository_id=repository,
        repository_commit_sha=commit,
        branch_role=role,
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


def _authority(*, repositories: tuple[int, ...] = (501,)) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id="tenant-code-custody",
        source_instance_id="github:custody",
        connector_installation_id="installation-custody",
        installation_generation=3,
        allowed_repository_ids=repositories,
    )


def _repository(root: Path) -> Path:
    repository = root / "repository"
    (repository / "src").mkdir(parents=True)
    (repository / "src" / "worker.py").write_text(
        "def durable_checkpoint():\n    return 'captured'\n", encoding="utf-8"
    )
    (repository / "README.md").write_text("synthetic repository\n", encoding="utf-8")
    return repository


def _store(client: FakeS3Client) -> S3CodeObjectStore:
    return S3CodeObjectStore(
        S3CodeObjectStoreConfig(
            bucket="fyralis-v1-code",
            endpoint_url="http://127.0.0.1:9000",
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="code-rebuildable",
            max_object_bytes=2_000_000,
        ),
        client=client,
    )


def _receipt(source: Path, identity: CodeIndexGenerationIdentityV1) -> GitHubCodeSourceReceiptV1:
    return GitHubCodeSourceReceiptV1(
        installation_generation=identity.installation_generation,
        provider_repository_id=identity.provider_repository_id,
        repository_commit_sha=identity.repository_commit_sha,
        workspace_tree_digest=github_workspace_tree_digest_v1(source),
        upstream_custody_digest="9" * 64,
    )


def test_exact_snapshot_is_deterministic_immutable_and_materialized_privately(
    tmp_path: Path,
) -> None:
    client = FakeS3Client()
    store = _store(client)
    source = _repository(tmp_path)
    authority = [_authority()]
    custody = GitHubCodeSnapshotCustodyV1(
        store,
        authority_reader=lambda: authority[0],
        maximum_files=10,
        maximum_bytes=100_000,
    )

    source_receipt = _receipt(source, _identity())
    first = custody.capture(source, identity=_identity(), source_receipt=source_receipt)
    replay = custody.capture(source, identity=_identity(), source_receipt=source_receipt)
    (source / "src" / "worker.py").write_text("changed after capture\n", encoding="utf-8")
    cache = tmp_path / "cache"
    cache.mkdir(mode=0o700)
    resolver = S3CodeSnapshotResolverV1(store, cache_root=cache)
    materialized = resolver.resolve(first)

    assert replay == first
    assert first.generation_id == derive_code_index_generation_id_v1(_identity())
    assert first.custody_key.startswith(f"code/v1/{first.generation_id}/")
    assert len(client.objects) == 1
    assert (materialized / "src" / "worker.py").read_text() == (
        "def durable_checkpoint():\n    return 'captured'\n"
    )
    assert oct(materialized.stat().st_mode & 0o777) == "0o500"
    assert resolver.resolve(first) == materialized
    (materialized / "src" / "worker.py").chmod(0o600)
    (materialized / "src" / "worker.py").write_text("tampered cache\n")
    with pytest.raises(GitHubCodeSnapshotError, match="content differs"):
        resolver.resolve(first)


def test_snapshot_rejects_links_scope_change_and_tampered_object(tmp_path: Path) -> None:
    client = FakeS3Client()
    store = _store(client)
    source = _repository(tmp_path)
    authority = [_authority()]
    custody = GitHubCodeSnapshotCustodyV1(store, authority_reader=lambda: authority[0])
    (source / "link.py").symlink_to(source / "src" / "worker.py")
    with pytest.raises(GitHubCodeSnapshotError, match="symbolic link"):
        custody.capture(
            source,
            identity=_identity(),
            source_receipt=GitHubCodeSourceReceiptV1(
                installation_generation=3,
                provider_repository_id=501,
                repository_commit_sha="a" * 40,
                workspace_tree_digest="8" * 64,
                upstream_custody_digest="9" * 64,
            ),
        )
    (source / "link.py").unlink()

    snapshot = custody.capture(
        source, identity=_identity(), source_receipt=_receipt(source, _identity())
    )
    authority[0] = _authority(repositories=())
    with pytest.raises(PermissionError, match="authority"):
        custody.capture(
            source,
            identity=_identity("b" * 40),
            source_receipt=_receipt(source, _identity("b" * 40)),
        )

    client.objects[snapshot.custody_key]["body"] = (
        b"tampered" + client.objects[snapshot.custody_key]["body"]
    )
    cache = tmp_path / "cache"
    cache.mkdir(mode=0o700)
    with pytest.raises(Exception, match="content"):
        S3CodeSnapshotResolverV1(store, cache_root=cache).resolve(snapshot)


def test_custodied_snapshot_drives_c11_worker_and_revocation_hides_head(
    connection_factory, instant, tmp_path: Path
) -> None:
    client = FakeS3Client()
    store = _store(client)
    source = _repository(tmp_path)
    authority = [_authority()]
    snapshot = GitHubCodeSnapshotCustodyV1(store, authority_reader=lambda: authority[0]).capture(
        source, identity=_identity(), source_receipt=_receipt(source, _identity())
    )
    cache = tmp_path / "cache"
    cache.mkdir(mode=0o700)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    worker = CodeIndexWorker(
        connection_factory,
        service,
        snapshot_resolver=S3CodeSnapshotResolverV1(store, cache_root=cache),
        authority_reader=lambda _tenant, _source: authority[0],
        clock=FrozenClock(instant),
    )

    job = worker.enqueue(_identity(), snapshot=snapshot)
    complete = worker.run_one(
        TenantId("tenant-code-custody"),
        worker_id="code-custody-worker",
        lease_until=instant + timedelta(minutes=5),
    )
    authority[0] = _authority(repositories=())
    service.reconcile_access(authority[0])

    assert complete is not None and complete.state == "COMPLETE"
    assert complete.generation_id == job.generation_id
    with connection_factory() as connection:
        assert connection.execute(
            """SELECT visible FROM retrieval.code_repository_heads
               WHERE tenant_id=%s AND provider_repository_id=501""",
            ("tenant-code-custody",),
        ).fetchone() == (False,)


def test_snapshot_contract_rejects_generation_mismatch_before_enqueue(
    connection_factory, instant, tmp_path: Path
) -> None:
    client = FakeS3Client()
    store = _store(client)
    authority = [_authority()]
    source = _repository(tmp_path)
    snapshot = GitHubCodeSnapshotCustodyV1(store, authority_reader=lambda: authority[0]).capture(
        source, identity=_identity(), source_receipt=_receipt(source, _identity())
    )
    cache = tmp_path / "cache"
    cache.mkdir(mode=0o700)
    worker = CodeIndexWorker(
        connection_factory,
        CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)),
        snapshot_resolver=S3CodeSnapshotResolverV1(store, cache_root=cache),
        authority_reader=lambda _tenant, _source: authority[0],
        clock=FrozenClock(instant),
    )

    with pytest.raises(ValueError, match="generation"):
        worker.enqueue(_identity("b" * 40), snapshot=snapshot)


def test_archive_digest_is_not_a_workspace_file_digest(tmp_path: Path) -> None:
    client = FakeS3Client()
    source = _repository(tmp_path)
    snapshot = GitHubCodeSnapshotCustodyV1(_store(client), authority_reader=_authority).capture(
        source, identity=_identity(), source_receipt=_receipt(source, _identity())
    )
    file_digest = hashlib.sha256(
        (tmp_path / "repository" / "src" / "worker.py").read_bytes()
    ).hexdigest()
    assert snapshot.custody_digest != file_digest


def test_multi_repository_refresh_narrowing_and_restore(
    connection_factory, instant, tmp_path: Path
) -> None:
    client = FakeS3Client()
    store = _store(client)
    authority = [_authority(repositories=(501, 902))]
    custody = GitHubCodeSnapshotCustodyV1(store, authority_reader=lambda: authority[0])
    first_source = _repository(tmp_path / "first")
    second_source = _repository(tmp_path / "second")
    first_identity = _identity(repository=501)
    second_identity = _identity("b" * 40, repository=902)
    first = custody.capture(
        first_source,
        identity=first_identity,
        source_receipt=_receipt(first_source, first_identity),
    )
    second = custody.capture(
        second_source,
        identity=second_identity,
        source_receipt=_receipt(second_source, second_identity),
    )
    cache = tmp_path / "cache"
    cache.mkdir(mode=0o700)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    worker = CodeIndexWorker(
        connection_factory,
        service,
        snapshot_resolver=S3CodeSnapshotResolverV1(store, cache_root=cache),
        authority_reader=lambda _tenant, _source: authority[0],
        clock=FrozenClock(instant),
    )
    worker.enqueue(first_identity, snapshot=first)
    worker.enqueue(second_identity, snapshot=second)
    tenant = TenantId("tenant-code-custody")
    assert (
        worker.run_one(
            tenant, worker_id="multi-a", lease_until=instant + timedelta(minutes=5)
        ).state
        == "COMPLETE"
    )
    assert (
        worker.run_one(
            tenant, worker_id="multi-b", lease_until=instant + timedelta(minutes=5)
        ).state
        == "COMPLETE"
    )

    authority[0] = _authority(repositories=(902,))
    service.reconcile_access(authority[0])
    with connection_factory() as connection:
        assert connection.execute(
            """SELECT provider_repository_id, visible FROM retrieval.code_repository_heads
               WHERE tenant_id=%s ORDER BY provider_repository_id""",
            ("tenant-code-custody",),
        ).fetchall() == [(501, False), (902, True)]

    authority[0] = _authority(repositories=(501, 902))
    service.reconcile_access(authority[0])
    refreshed_source = _repository(tmp_path / "refreshed")
    (refreshed_source / "src" / "worker.py").write_text(
        "def durable_checkpoint():\n    return 'refreshed'\n", encoding="utf-8"
    )
    refreshed_identity = _identity("c" * 40, repository=902)
    refreshed = custody.capture(
        refreshed_source,
        identity=refreshed_identity,
        source_receipt=_receipt(refreshed_source, refreshed_identity),
    )
    job = worker.enqueue(refreshed_identity, snapshot=refreshed)
    assert (
        worker.run_one(
            tenant, worker_id="refresh", lease_until=instant + timedelta(minutes=5)
        ).state
        == "COMPLETE"
    )
    with connection_factory() as connection:
        assert connection.execute(
            """SELECT current_generation_id, visible FROM retrieval.code_repository_heads
               WHERE tenant_id=%s AND provider_repository_id=902""",
            ("tenant-code-custody",),
        ).fetchone() == (job.generation_id, True)
