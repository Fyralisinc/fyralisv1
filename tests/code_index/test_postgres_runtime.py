from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection

from fyralis.code_index import (
    CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    PYTHON_CHUNKING_POLICY_DIGEST_V1,
    PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexIntegrityError,
    CodeIndexServiceV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
)
from fyralis.foundation import FrozenClock


def _authority(
    *,
    active: bool = True,
    generation: int = 3,
    repositories: tuple[int, ...] = (501,),
    installation_id: str = "installation-synthetic",
    tenant_id: str = "tenant-synthetic",
):
    return CodeIndexAuthorityV1(
        active=active,
        tenant_id=tenant_id,
        source_instance_id="github:synthetic",
        connector_installation_id=installation_id,
        installation_generation=generation,
        allowed_repository_ids=repositories,
    )


def _identity(commit: str = "a" * 40, *, generation: int = 3):
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        installation_generation=generation,
        provider_repository_id=501,
        repository_commit_sha=commit,
        branch_role="default",
        file_selection_policy_digest=CODE_FILE_SELECTION_POLICY_DIGEST_V1,
        tree_sitter_grammar_bundle_digest=PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
        tree_sitter_grammars=(PYTHON_GRAMMAR_ID_V1,),
        chunking_policy_digest=PYTHON_CHUNKING_POLICY_DIGEST_V1,
        scip_indexer_matrix_digest=None,
        dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
        embedding_model_digest=None,
        embedding_dimensions=None,
        graph_schema_version=1,
    )


def _repository(root: Path, *, changed: bool = False) -> None:
    (root / "src").mkdir(parents=True)
    (root / "src" / "retry.py").write_text(
        "class RateLimiter:\n"
        "    def resume(self, checkpoint: str) -> str:\n"
        f"        return {'checkpoint.upper()' if changed else 'checkpoint'}\n",
        encoding="utf-8",
    )
    (root / "src" / "stable.py").write_text(
        "def stable_helper(value: int) -> int:\n    return value + 1\n", encoding="utf-8"
    )
    (root / "README.md").write_text("synthetic repository", encoding="utf-8")
    if not changed:
        (root / "src" / "obsolete.py").write_text(
            "def obsolete_marker():\n    return True\n", encoding="utf-8"
        )


def test_build_promote_search_rebuild_and_incremental_blob_reuse(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    _repository(first_root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    first = service.build(first_root, identity=_identity(), authority=_authority())
    replay = service.build(first_root, identity=_identity(), authority=_authority())

    with pytest.raises(PermissionError, match="stored connector installation"):
        service.build(
            first_root,
            identity=_identity(),
            authority=_authority(installation_id="replacement-installation"),
        )

    assert first == replay
    assert first.status == "current"
    assert first.total_files == 4
    assert first.selected_files == 3
    assert first.parsed_files == 3
    assert first.excluded_files == 1
    assert first.failed_files == 0
    assert first.reused_blob_analyses == 0
    assert first.tree_sitter_complete is True
    exact = service.search_exact_symbol("RateLimiter.resume", authority=_authority(), limit=5)
    assert len(exact) == 1
    assert exact[0].qualified_name == "src.retry.RateLimiter.resume"
    assert service.search_exact_symbol("%", authority=_authority(), limit=5) == ()
    assert service.search_exact_symbol("_", authority=_authority(), limit=5) == ()
    with pytest.raises(ValueError, match="bounded"):
        service.search_exact_symbol("x" * 513, authority=_authority(), limit=5)
    graph = service.expand_structural(
        CodeNodeReferenceV1(
            node_kind=CodeNodeKindV1.SYMBOL,
            node_key=exact[0].node_key,
        ),
        authority=_authority(),
        limit=10,
    )
    assert graph
    lexical = service.search_lexical("checkpoint", authority=_authority(), limit=5)
    assert lexical and all(item.repository_commit_sha == "a" * 40 for item in lexical)
    with pytest.raises(ValueError, match="bounded"):
        service.search_lexical("x" * 513, authority=_authority(), limit=5)

    second_root = tmp_path / "second"
    _repository(second_root, changed=True)
    second = service.build(
        second_root,
        identity=_identity("b" * 40),
        authority=_authority(),
    )

    assert second.reused_blob_analyses == 1
    assert second.analyzed_blobs == 1
    current = service.search_lexical("checkpoint", authority=_authority(), limit=5)
    assert current[0].repository_commit_sha == "b" * 40
    assert any(".upper()" in (item.text or "") for item in current)
    assert service.search_lexical("obsolete_marker", authority=_authority(), limit=5) == ()


def test_access_and_installation_generation_are_rechecked_before_every_query(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    _repository(tmp_path / "repository")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    service.build(tmp_path / "repository", identity=_identity(), authority=_authority())

    assert service.search_lexical("checkpoint", authority=_authority(), limit=5)
    assert (
        service.search_lexical("checkpoint", authority=_authority(repositories=(999,)), limit=5)
        == ()
    )
    assert service.search_lexical("checkpoint", authority=_authority(active=False), limit=5) == ()
    assert service.search_lexical("checkpoint", authority=_authority(generation=4), limit=5) == ()
    assert (
        service.search_lexical(
            "checkpoint",
            authority=_authority(installation_id="replacement-installation"),
            limit=5,
        )
        == ()
    )
    assert (
        service.search_lexical(
            "checkpoint", authority=_authority(tenant_id="tenant-other"), limit=5
        )
        == ()
    )

    service.reconcile_access(_authority(repositories=()))
    assert service.search_lexical("checkpoint", authority=_authority(), limit=5) == ()


def test_failed_build_is_not_queryable_and_retry_promotes_atomically(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    _repository(tmp_path / "repository")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    with pytest.raises(RuntimeError, match="synthetic build interruption"):
        service.build(
            tmp_path / "repository",
            identity=_identity(),
            authority=_authority(),
            fault=lambda point: (
                (_ for _ in ()).throw(RuntimeError("synthetic build interruption"))
                if point == "after_stage"
                else None
            ),
        )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_repository_heads"
        ).fetchone() == (0,)
    assert service.search_lexical("checkpoint", authority=_authority(), limit=5) == ()

    receipt = service.build(tmp_path / "repository", identity=_identity(), authority=_authority())
    assert receipt.status == "current"
    assert service.search_lexical("checkpoint", authority=_authority(), limit=5)


def test_same_generation_with_different_content_is_an_integrity_conflict(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    service.build(root, identity=_identity(), authority=_authority())
    (root / "src" / "retry.py").write_text("def replaced():\n    return 2\n", encoding="utf-8")

    with pytest.raises(CodeIndexIntegrityError, match="same generation ID"):
        service.build(root, identity=_identity(), authority=_authority())


def test_concurrent_same_generation_builds_converge_on_one_current_graph(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    def build() -> object:
        return service.build(root, identity=_identity(), authority=_authority())

    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = tuple(pool.map(lambda _index: build(), range(2)))

    assert receipts[0] == receipts[1]
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations WHERE status = 'current'"
        ).fetchone() == (1,)


def test_lexical_search_bounds_returned_source_text(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    (root / "large.py").write_text(
        "# bounded_search_marker\n" + ("# synthetic payload\n" * 2_000),
        encoding="utf-8",
    )
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    service.build(root, identity=_identity(), authority=_authority())

    hits = service.search_lexical("bounded_search_marker", authority=_authority(), limit=5)

    assert hits
    assert all(item.text is not None and len(item.text) <= 20_000 for item in hits)


def test_parse_failure_records_partial_coverage_without_publishing_complete_claim(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    (root / "valid.py").write_text("def valid():\n    return 1\n", encoding="utf-8")
    (root / "broken.py").write_text("def broken(:\n", encoding="utf-8")

    receipt = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)).build(
        root, identity=_identity(), authority=_authority()
    )

    assert receipt.parsed_files == 1
    assert receipt.failed_files == 1
    assert receipt.tree_sitter_complete is False
    assert len(receipt.error_digests) >= 1


def test_build_rejects_identity_digests_that_do_not_describe_executed_policies(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    with pytest.raises(ValueError, match="pinned Python structural capability"):
        service.build(
            root,
            identity=_identity().model_copy(update={"file_selection_policy_digest": "0" * 64}),
            authority=_authority(),
        )
    with pytest.raises(ValueError, match="pinned Python structural capability"):
        service.build(
            root,
            identity=_identity().model_copy(update={"dependency_resolver_policy_digest": "0" * 64}),
            authority=_authority(),
        )
