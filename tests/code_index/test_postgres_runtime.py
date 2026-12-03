import hashlib
import shutil
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Literal

import psycopg
import pytest
from psycopg import Connection

from fyralis.code_index import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    GO_GRAMMAR_ID_V1,
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_CHUNKING_POLICY_DIGEST_V1,
    PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    RUST_GRAMMAR_ID_V1,
    SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1,
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    CodeIndexIntegrityError,
    CodeIndexServiceV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeRepositoryMappingV1,
    PythonStructuralAnalyzerV1,
    derive_code_index_generation_id_v1,
    derive_dependency_resolver_policy_digest_v1,
    import_scip_python_json_v1,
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


def _identity(
    commit: str = "a" * 40,
    *,
    generation: int = 3,
    embedding: bool = False,
    scip: bool = False,
    repository: int = 501,
    dependency_mappings: tuple[CodeRepositoryMappingV1, ...] | None = None,
    multi_language: bool = False,
    cocoindex: bool = False,
    branch_role: Literal["default", "pull_request_head_overlay"] = "default",
):
    return CodeIndexGenerationIdentityV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        installation_generation=generation,
        provider_repository_id=repository,
        repository_commit_sha=commit,
        branch_role=branch_role,
        file_selection_policy_digest=(
            COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1
            if cocoindex
            else MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1
            if multi_language
            else CODE_FILE_SELECTION_POLICY_DIGEST_V1
        ),
        tree_sitter_grammar_bundle_digest=(
            COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1
            if cocoindex
            else MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1
            if multi_language
            else PYTHON_GRAMMAR_BUNDLE_DIGEST_V1
        ),
        tree_sitter_grammars=(
            COCOINDEX_GRAMMAR_PROFILE_V1
            if cocoindex
            else tuple(sorted((GO_GRAMMAR_ID_V1, PYTHON_GRAMMAR_ID_V1, RUST_GRAMMAR_ID_V1)))
            if multi_language
            else (PYTHON_GRAMMAR_ID_V1,)
        ),
        chunking_policy_digest=(
            COCOINDEX_CHUNKING_POLICY_DIGEST_V1
            if cocoindex
            else MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1
            if multi_language
            else PYTHON_CHUNKING_POLICY_DIGEST_V1
        ),
        scip_indexer_matrix_digest=SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1 if scip else None,
        dependency_resolver_policy_digest=(
            DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
            if dependency_mappings is None
            else derive_dependency_resolver_policy_digest_v1(dependency_mappings)
        ),
        embedding_model_digest=JINA_CODE_MODEL_DIGEST_V1 if embedding else None,
        embedding_dimensions=JINA_CODE_MODEL_DIMENSIONS_V1 if embedding else None,
        graph_schema_version=1,
    )


class _EmbeddingModel:
    model_digest = JINA_CODE_MODEL_DIGEST_V1
    dimensions = JINA_CODE_MODEL_DIMENSIONS_V1

    def __init__(self) -> None:
        self.inputs: list[tuple[str, ...]] = []

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        self.inputs.append(texts)
        vectors = []
        for text in texts:
            values = [0.0] * self.dimensions
            if "checkpoint" in text.casefold():
                values[0] = 1.0
            elif "stable" in text.casefold():
                values[1] = 1.0
            elif "obsolete" in text.casefold():
                values[2] = 1.0
            else:
                values[3] = 1.0
            vectors.append(tuple(values))
        return tuple(vectors)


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


def _scip_fixture_import(identity: CodeIndexGenerationIdentityV1, root: Path):
    fixture = Path(__file__).parent / "fixtures" / "scip_python_v1"
    shutil.copytree(fixture / "src", root / "src")
    shutil.copytree(fixture / "tests", root / "tests")
    shutil.copyfile(fixture / "pyproject.toml", root / "pyproject.toml")
    generation_id = derive_code_index_generation_id_v1(identity)
    sources = {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for directory in (root / "src", root / "tests")
        for path in directory.rglob("*.py")
    }
    analyzer = PythonStructuralAnalyzerV1()
    symbols = tuple(
        symbol
        for path, source in sorted(sources.items())
        for symbol in analyzer.analyze(generation_id, path, source.encode()).symbols
    )
    return root, import_scip_python_json_v1(
        (fixture / "index.json").read_bytes(),
        index_digest=hashlib.sha256((fixture / "index.scip").read_bytes()).hexdigest(),
        lint_clean=True,
        generation_id=generation_id,
        sources=sources,
        symbols=symbols,
    )


def test_multi_language_profile_builds_and_searches_rust_go_and_python(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    fixtures = Path(__file__).parent / "fixtures" / "rust_go_v1"
    shutil.copyfile(fixtures / "consensus.rs", root / "consensus.rs")
    shutil.copyfile(fixtures / "verifier.go", root / "verifier.go")
    (root / "helper.py").write_text("def checkpoint():\n    return 42\n", encoding="utf-8")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    receipt = service.build(
        root,
        identity=_identity(multi_language=True),
        authority=_authority(),
    )

    assert receipt.selected_files == 3
    assert receipt.parsed_files == 3
    assert receipt.failed_files == 0
    assert service.search_exact_symbol("BlockVerifier.Verify", authority=_authority(), limit=5)
    rust = service.search_exact_symbol("BlockVerifier::verify", authority=_authority(), limit=5)
    assert {item.qualified_name for item in rust} == {"consensus::BlockVerifier::verify"}
    assert service.search_exact_symbol("checkpoint", authority=_authority(), limit=5)


def test_cocoindex_profile_builds_broad_chunks_and_preserves_python_symbols(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    (root / "retry.ts").write_text(
        "export function retryLimit(): number { return 8; }\n", encoding="utf-8"
    )
    (root / "RetryVault.sol").write_text(
        "contract RetryVault { uint256 public retryLimit = 8; }\n", encoding="utf-8"
    )
    (root / "checkpoint.py").write_text(
        "def checkpoint() -> int:\n    return 42\n", encoding="utf-8"
    )
    (root / "future.zig").write_text("pub fn main() void {}\n", encoding="utf-8")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    first = service.build(root, identity=_identity(cocoindex=True), authority=_authority())
    replay = service.build(
        root,
        identity=_identity("b" * 40, cocoindex=True),
        authority=_authority(),
    )

    assert first.selected_files == 3
    assert first.excluded_files == 1
    assert first.parsed_files == 3
    assert first.failed_files == 0
    assert first.tree_sitter_complete is True
    assert first.extraction_profile == "cocoindex_core_v1"
    assert first.syntax_diagnostics_available is False
    assert first.symbol_enrichment_eligible_files == 1
    assert first.symbol_enrichment_completed_files == 1
    assert first.symbol_enrichment_failed_files == 0
    assert first.symbol_enrichment_error_digests == ()
    assert first.chunk_count >= 3
    assert first.symbol_count == 1
    assert replay.reused_blob_analyses == 3
    assert service.search_lexical("retryLimit", authority=_authority(), limit=10)
    assert service.search_exact_symbol("checkpoint", authority=_authority(), limit=5)


def test_cocoindex_profile_does_not_treat_optional_enrichment_failure_as_chunk_failure(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    (root / "incomplete.py").write_text("def incomplete(:\n    pass\n", encoding="utf-8")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    receipt = service.build(root, identity=_identity(cocoindex=True), authority=_authority())

    assert receipt.selected_files == 1
    assert receipt.parsed_files == 1
    assert receipt.failed_files == 0
    assert receipt.tree_sitter_complete is True
    assert receipt.syntax_diagnostics_available is False
    assert receipt.symbol_enrichment_eligible_files == 1
    assert receipt.symbol_enrichment_completed_files == 0
    assert receipt.symbol_enrichment_failed_files == 1
    assert receipt.symbol_enrichment_error_digests
    assert receipt.chunk_count >= 1
    assert receipt.symbol_count == 0
    assert service.search_lexical("incomplete", authority=_authority(), limit=5)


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
    hydrated = service.hydrate_symbols(
        exact,
        authority=_authority(),
        per_symbol_chunk_limit=2,
        total_chunk_limit=4,
    )
    assert hydrated
    assert hydrated[0].hit_kind == "chunk"
    assert "def resume" in (hydrated[0].text or "")
    assert hydrated[0].repository_commit_sha == "a" * 40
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


def test_pull_overlay_build_is_durable_ready_and_never_replaces_default_head(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    default_root = tmp_path / "default"
    _repository(default_root)
    overlay_root = tmp_path / "overlay"
    (overlay_root / "src").mkdir(parents=True)
    (overlay_root / "src" / "retry.py").write_text(
        "def pull_head_marker():\n    return 'unmerged'\n", encoding="utf-8"
    )
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    default = service.build(default_root, identity=_identity(), authority=_authority())

    overlay = service.build(
        overlay_root,
        identity=_identity("b" * 40, branch_role="pull_request_head_overlay"),
        authority=_authority(),
    )
    replay = service.build(
        overlay_root,
        identity=_identity("b" * 40, branch_role="pull_request_head_overlay"),
        authority=_authority(),
    )

    assert default.status == "current"
    assert overlay.status == "ready"
    assert replay == overlay
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT status, count(*) FROM retrieval.code_index_generations "
            "GROUP BY status ORDER BY status"
        ).fetchall() == [("current", 1), ("ready", 1)]
        head = connection.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads"
        ).fetchone()
        assert head == (default.generation_id,)
    assert service.search_lexical("obsolete_marker", authority=_authority(), limit=5)
    assert service.search_lexical("pull_head_marker", authority=_authority(), limit=5) == ()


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


def test_lexical_search_prioritizes_exact_path_terms(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    (root / "src").mkdir(parents=True)
    (root / "src" / "github_qualification.py").write_text(
        "def validate_authority() -> bool:\n    return True\n",
        encoding="utf-8",
    )
    (root / "src" / "unrelated.py").write_text(
        "# github qualification\n" * 50 + "def unrelated() -> None:\n    pass\n",
        encoding="utf-8",
    )
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    service.build(root, identity=_identity(), authority=_authority())

    hits = service.search_lexical("github qualification", authority=_authority(), limit=5)

    assert hits
    assert hits[0].path == "src/github_qualification.py"


def test_read_file_contexts_uses_exact_current_generation_and_reports_excluded_files(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    receipt = service.build(root, identity=_identity(), authority=_authority())

    contexts = service.read_file_contexts(
        generation_id=receipt.generation_id,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        paths=("README.md", "src/retry.py"),
        authority=_authority(),
        per_file_chunk_limit=1,
        total_chunk_limit=1,
    )

    assert [item.path for item in contexts] == ["README.md", "src/retry.py"]
    assert contexts[0].excluded is True
    assert contexts[0].chunks == ()
    assert contexts[1].available_chunk_count >= 1
    assert len(contexts[1].chunks) == 1
    assert contexts[1].chunks_truncated == (contexts[1].available_chunk_count > 1)
    assert contexts[1].chunks[0].repository_commit_sha == "a" * 40

    with pytest.raises(PermissionError, match="exact current generation"):
        service.read_file_contexts(
            generation_id=receipt.generation_id,
            provider_repository_id=501,
            repository_commit_sha="a" * 40,
            paths=("src/retry.py",),
            authority=_authority(active=False),
            per_file_chunk_limit=1,
            total_chunk_limit=1,
        )
    with pytest.raises(CodeIndexIntegrityError, match="missing requested paths"):
        service.read_file_contexts(
            generation_id=receipt.generation_id,
            provider_repository_id=501,
            repository_commit_sha="a" * 40,
            paths=("src/missing.py",),
            authority=_authority(),
            per_file_chunk_limit=1,
            total_chunk_limit=1,
        )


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
    with pytest.raises(ValueError, match="dependency resolver policy"):
        service.build(
            root,
            identity=_identity().model_copy(update={"dependency_resolver_policy_digest": "0" * 64}),
            authority=_authority(),
        )


def test_embedding_build_search_and_incremental_reuse_are_generation_bound(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    _repository(first_root)
    model = _EmbeddingModel()

    def restricted_connect():
        connection = connection_factory()
        connection.execute("SET search_path TO pg_catalog")
        connection.commit()
        return connection

    service = CodeIndexServiceV1(restricted_connect, clock=FrozenClock(instant))

    first = service.build(
        first_root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=model,
    )

    assert first.embedding_enabled is True
    assert first.embedding_complete is True
    assert first.embedded_chunks == first.chunk_count
    assert first.reused_chunk_embeddings == 0
    hits = service.search_semantic(
        "checkpoint recovery", authority=_authority(), embedding_model=model, limit=3
    )
    assert hits
    assert "checkpoint" in (hits[0].text or "")

    second_root = tmp_path / "second"
    _repository(second_root, changed=True)
    second = service.build(
        second_root,
        identity=_identity("b" * 40, embedding=True),
        authority=_authority(),
        embedding_model=model,
    )

    assert second.embedding_complete is True
    assert second.reused_chunk_embeddings >= 1
    assert second.embedded_chunks + second.reused_chunk_embeddings == second.chunk_count


def test_semantic_search_checks_access_before_embedding_query(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    model = _EmbeddingModel()
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=model,
    )
    calls_after_build = len(model.inputs)

    assert (
        service.search_semantic(
            "checkpoint", authority=_authority(active=False), embedding_model=model, limit=3
        )
        == ()
    )
    assert (
        service.search_semantic(
            "checkpoint",
            authority=_authority(repositories=(999,)),
            embedding_model=model,
            limit=3,
        )
        == ()
    )
    assert (
        service.search_semantic(
            "checkpoint", authority=_authority(generation=4), embedding_model=model, limit=3
        )
        == ()
    )
    assert len(model.inputs) == calls_after_build

    assert service.search_semantic(
        "checkpoint", authority=_authority(), embedding_model=model, limit=3
    )
    assert len(model.inputs) == calls_after_build + 1


def test_semantic_search_rechecks_access_after_query_embedding(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=_EmbeddingModel(),
    )

    class _RevokingModel(_EmbeddingModel):
        def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
            service.reconcile_access(_authority(active=False))
            return super().embed(texts)

    assert (
        service.search_semantic(
            "checkpoint", authority=_authority(), embedding_model=_RevokingModel(), limit=3
        )
        == ()
    )


def test_semantic_snapshot_search_is_bound_to_one_exact_authorized_generation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    model = _EmbeddingModel()
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    receipt = service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=model,
    )
    calls_after_build = len(model.inputs)

    hits = service.search_semantic_snapshot(
        "checkpoint recovery",
        generation_id=receipt.generation_id,
        provider_repository_id=501,
        repository_commit_sha="a" * 40,
        include_paths=(),
        exclude_paths=(),
        authority=_authority(),
        embedding_model=model,
        limit=3,
    )

    assert hits
    assert {item.generation_id for item in hits} == {receipt.generation_id}
    assert {item.repository_commit_sha for item in hits} == {"a" * 40}
    assert len(model.inputs) == calls_after_build + 1


def test_semantic_snapshot_rejects_unauthorized_scope_before_embedding(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    model = _EmbeddingModel()
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    receipt = service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=model,
    )
    calls_after_build = len(model.inputs)

    with pytest.raises(PermissionError, match=r"overlay include paths|not authorized"):
        service.search_semantic_snapshot(
            "checkpoint recovery",
            generation_id=receipt.generation_id,
            provider_repository_id=501,
            repository_commit_sha="a" * 40,
            include_paths=("src/retry.py",),
            exclude_paths=(),
            authority=_authority(),
            embedding_model=model,
            limit=3,
        )

    assert len(model.inputs) == calls_after_build


def test_semantic_snapshot_rechecks_authority_after_query_embedding(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    receipt = service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=_EmbeddingModel(),
    )

    class _RevokingModel(_EmbeddingModel):
        def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
            service.reconcile_access(_authority(active=False))
            return super().embed(texts)

    with pytest.raises(PermissionError, match="not authorized"):
        service.search_semantic_snapshot(
            "checkpoint recovery",
            generation_id=receipt.generation_id,
            provider_repository_id=501,
            repository_commit_sha="a" * 40,
            include_paths=(),
            exclude_paths=(),
            authority=_authority(),
            embedding_model=_RevokingModel(),
            limit=3,
        )


def test_embedding_model_identity_mismatch_fails_before_model_execution(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    model = _EmbeddingModel()
    model.model_digest = "0" * 64

    with pytest.raises(ValueError, match="embedding model identity"):
        CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)).build(
            root,
            identity=_identity(embedding=True),
            authority=_authority(),
            embedding_model=model,
        )
    assert model.inputs == []


def test_embedding_checkpoint_survives_interrupted_generation_and_is_reused(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    model = _EmbeddingModel()
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    progress: list[tuple[int, int, int]] = []

    with pytest.raises(RuntimeError, match="embedding interruption"):
        service.build(
            root,
            identity=_identity(embedding=True),
            authority=_authority(),
            embedding_model=model,
            embedding_progress=lambda total, reused, completed: progress.append(
                (total, reused, completed)
            ),
            fault=lambda point: (
                (_ for _ in ()).throw(RuntimeError("embedding interruption"))
                if point == "after_stage"
                else None
            ),
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_chunk_embeddings"
        ).fetchone() == (0,)
        cached = connection.execute(
            "SELECT count(*) FROM retrieval.code_embedding_cache"
        ).fetchone()[0]
        assert cached > 0
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations"
        ).fetchone() == (0,)

    assert progress[0][1:] == (0, 0)
    assert progress[-1] == (progress[0][0], 0, progress[0][0])
    calls_after_interruption = len(model.inputs)

    receipt = service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=model,
    )
    assert receipt.embedding_complete is True
    assert receipt.reused_chunk_embeddings == receipt.chunk_count
    assert len(model.inputs) == calls_after_interruption


def test_embedding_batches_checkpoint_before_model_failure_and_resume_only_missing_work(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    for number in range(12):
        (root / f"worker_{number}.py").write_text(
            f"def worker_{number}():\n    return {number}\n", encoding="utf-8"
        )

    class FailingModel(_EmbeddingModel):
        def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
            if self.inputs:
                raise RuntimeError("synthetic embedding failure")
            return super().embed(texts)

    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    failed_progress: list[tuple[int, int, int]] = []
    with pytest.raises(RuntimeError, match="synthetic embedding failure"):
        service.build(
            root,
            identity=_identity(embedding=True),
            authority=_authority(),
            embedding_model=FailingModel(),
            embedding_progress=lambda total, reused, completed: failed_progress.append(
                (total, reused, completed)
            ),
        )

    total, reused, checkpointed = failed_progress[-1]
    assert total > checkpointed > 0
    assert reused == 0
    with psycopg.connect(postgres_database_url) as connection:
        cached = connection.execute(
            "SELECT count(*) FROM retrieval.code_embedding_cache"
        ).fetchone()[0]
        assert cached > 0
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_chunk_embeddings"
        ).fetchone() == (0,)

    retry_model = _EmbeddingModel()
    resumed_progress: list[tuple[int, int, int]] = []
    receipt = service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=retry_model,
        embedding_progress=lambda total, reused, completed: resumed_progress.append(
            (total, reused, completed)
        ),
    )

    assert receipt.embedding_complete is True
    assert receipt.reused_chunk_embeddings == checkpointed
    assert resumed_progress[0] == (total, checkpointed, checkpointed)
    assert resumed_progress[-1] == (total, checkpointed, total)
    assert sum(len(batch) for batch in retry_model.inputs) < total


def test_lexical_generation_remains_current_until_hybrid_upgrade_is_complete(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    for number in range(12):
        (root / f"worker_{number}.py").write_text(
            f"def checkpoint_worker_{number}():\n    return {number}\n", encoding="utf-8"
        )
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    lexical_identity = _identity()
    hybrid_identity = _identity(embedding=True)
    lexical = service.build(root, identity=lexical_identity, authority=_authority())

    assert lexical.embedding_enabled is False
    assert service.search_lexical("checkpoint", authority=_authority(), limit=3)

    class FailingHybridModel(_EmbeddingModel):
        def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
            if self.inputs:
                raise RuntimeError("synthetic hybrid upgrade failure")
            return super().embed(texts)

    with pytest.raises(RuntimeError, match="synthetic hybrid upgrade failure"):
        service.build(
            root,
            identity=hybrid_identity,
            authority=_authority(),
            embedding_model=FailingHybridModel(),
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads"
        ).fetchone() == (lexical.generation_id,)
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations WHERE status='current'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations WHERE generation_id=%s",
            (derive_code_index_generation_id_v1(hybrid_identity),),
        ).fetchone() == (0,)
    assert service.search_lexical("checkpoint", authority=_authority(), limit=3)

    hybrid_model = _EmbeddingModel()
    hybrid = service.build(
        root,
        identity=hybrid_identity,
        authority=_authority(),
        embedding_model=hybrid_model,
    )

    assert hybrid.embedding_complete is True
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT current_generation_id FROM retrieval.code_repository_heads"
        ).fetchone() == (hybrid.generation_id,)
        assert connection.execute(
            "SELECT status FROM retrieval.code_index_generations WHERE generation_id=%s",
            (lexical.generation_id,),
        ).fetchone() == ("retired",)
    assert service.search_semantic(
        "checkpoint recovery",
        authority=_authority(),
        embedding_model=hybrid_model,
        limit=3,
    )


def test_multi_repository_hybrid_upgrade_stages_every_generation_before_atomic_promotion(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    roots = (tmp_path / "repo-501", tmp_path / "repo-902")
    for repository_id, root in zip((501, 902), roots, strict=True):
        root.mkdir()
        for number in range(12):
            (root / f"worker_{number}.py").write_text(
                f"def checkpoint_worker_{repository_id}_{number}():\n    return {number}\n",
                encoding="utf-8",
            )
    authority = _authority(repositories=(501, 902))
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    lexical_identities = (_identity(repository=501), _identity(repository=902))
    hybrid_identities = (
        _identity(repository=501, embedding=True),
        _identity(repository=902, embedding=True),
    )
    lexical = tuple(
        service.build(root, identity=identity, authority=authority)
        for root, identity in zip(roots, lexical_identities, strict=True)
    )

    first_hybrid = service.build(
        roots[0],
        identity=hybrid_identities[0],
        authority=authority,
        embedding_model=_EmbeddingModel(),
        promote_default=False,
    )
    assert first_hybrid.status == "ready"

    class FailingHybridModel(_EmbeddingModel):
        def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
            if self.inputs:
                raise RuntimeError("synthetic second Repository failure")
            return super().embed(texts)

    with pytest.raises(RuntimeError, match="synthetic second Repository failure"):
        service.build(
            roots[1],
            identity=hybrid_identities[1],
            authority=authority,
            embedding_model=FailingHybridModel(),
            promote_default=False,
        )

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT provider_repository_id, current_generation_id "
            "FROM retrieval.code_repository_heads ORDER BY provider_repository_id"
        ).fetchall() == [(501, lexical[0].generation_id), (902, lexical[1].generation_id)]
        assert connection.execute(
            "SELECT status FROM retrieval.code_index_generations WHERE generation_id=%s",
            (first_hybrid.generation_id,),
        ).fetchone() == ("ready",)

    second_hybrid = service.build(
        roots[1],
        identity=hybrid_identities[1],
        authority=authority,
        embedding_model=_EmbeddingModel(),
        promote_default=False,
    )
    assert second_hybrid.status == "ready"
    service.promote_default_generations(hybrid_identities, authority=authority)

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT provider_repository_id, current_generation_id "
            "FROM retrieval.code_repository_heads ORDER BY provider_repository_id"
        ).fetchall() == [
            (501, first_hybrid.generation_id),
            (902, second_hybrid.generation_id),
        ]
        assert connection.execute(
            "SELECT count(*) FROM retrieval.code_index_generations WHERE status='current'"
        ).fetchone() == (2,)


def test_staged_hybrid_generation_cannot_promote_after_access_revocation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    lexical = service.build(root, identity=_identity(), authority=_authority())
    hybrid_identity = _identity(embedding=True)
    hybrid = service.build(
        root,
        identity=hybrid_identity,
        authority=_authority(),
        embedding_model=_EmbeddingModel(),
        promote_default=False,
    )
    service.reconcile_access(_authority(active=False))

    with pytest.raises(PermissionError, match="authority does not cover"):
        service.promote_default_generations((hybrid_identity,), authority=_authority(active=False))

    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT current_generation_id, visible FROM retrieval.code_repository_heads"
        ).fetchone() == (lexical.generation_id, False)
        assert connection.execute(
            "SELECT status FROM retrieval.code_index_generations WHERE generation_id=%s",
            (hybrid.generation_id,),
        ).fetchone() == ("ready",)


def test_embedding_build_bounds_model_batch_size(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    for number in range(12):
        (root / f"worker_{number}.py").write_text(
            f"def worker_{number}():\n    return {number}\n", encoding="utf-8"
        )
    model = _EmbeddingModel()

    receipt = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)).build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=model,
    )

    assert receipt.embedding_complete is True
    assert len(model.inputs) > 1
    assert max(len(batch) for batch in model.inputs) <= 8


def test_scip_build_persists_exact_references_and_rechecks_access(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    identity = _identity(scip=True)
    root, scip_import = _scip_fixture_import(identity, tmp_path / "repository")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    receipt = service.build(
        root,
        identity=identity,
        authority=_authority(),
        scip_import=scip_import,
    )

    assert receipt.scip_enabled is True
    assert receipt.scip_complete is True
    assert receipt.scip_lint_clean is True
    assert receipt.scip_index_digest == scip_import.index_digest
    assert receipt.scip_definition_count == 14
    assert receipt.scip_mapped_definitions == 4
    assert receipt.scip_reference_count == scip_import.reference_count
    assert receipt.scip_resolved_references == scip_import.resolved_reference_count
    assert receipt.scip_unresolved_references == scip_import.unresolved_reference_count
    target = next(
        reference.target
        for reference in scip_import.references
        if reference.target is not None
        and reference.symbol_locator.endswith("CheckpointStore#load().")
    )
    references = service.references_to(target, authority=_authority(), limit=20)
    assert {reference.path for reference in references} == {"src/atlas/worker.py"}
    definition = service.resolve_symbol(target, authority=_authority())
    assert definition is not None
    assert definition.path == "src/atlas/checkpoint.py"
    assert definition.start_line == 2
    assert service.references_to(target, authority=_authority(repositories=(999,)), limit=20) == ()
    assert service.resolve_symbol(target, authority=_authority(repositories=(999,))) is None
    assert service.references_to(target, authority=_authority(generation=4), limit=20) == ()

    service.reconcile_access(_authority(active=False))
    assert service.references_to(target, authority=_authority(), limit=20) == ()


def test_scip_import_enriches_the_selected_cocoindex_generation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    identity = _identity(scip=True, cocoindex=True)
    root, scip_import = _scip_fixture_import(identity, tmp_path / "repository")

    receipt = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)).build(
        root,
        identity=identity,
        authority=_authority(),
        scip_import=scip_import,
    )

    assert receipt.extraction_profile == "cocoindex_core_v1"
    assert receipt.scip_complete is True
    assert receipt.scip_resolved_references == 8


def test_scip_identity_and_import_must_match_before_database_work(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root, scip_import = _scip_fixture_import(_identity(scip=True), tmp_path / "scip-repository")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    with pytest.raises(ValueError, match="SCIP import requires"):
        service.build(root, identity=_identity(scip=True), authority=_authority())
    with pytest.raises(ValueError, match="SCIP-disabled"):
        service.build(
            root,
            identity=_identity(),
            authority=_authority(),
            scip_import=scip_import,
        )
    wrong = scip_import.__class__(
        **{
            **scip_import.__dict__,
            "references": tuple(
                reference.model_copy(update={"generation_id": "gix_v1_" + "9" * 64})
                for reference in scip_import.references
            ),
        }
    )
    with pytest.raises(ValueError, match="generation"):
        service.build(
            root,
            identity=_identity(scip=True),
            authority=_authority(),
            scip_import=wrong,
        )
    wrong_coverage = scip_import.__class__(
        **{
            **scip_import.__dict__,
            "document_count": scip_import.document_count + 1,
        }
    )
    with pytest.raises(ValueError, match="coverage"):
        service.build(
            root,
            identity=_identity(scip=True),
            authority=_authority(),
            scip_import=wrong_coverage,
        )

    _repository(tmp_path / "structural")
    assert (
        service.build(
            tmp_path / "structural", identity=_identity(), authority=_authority()
        ).scip_enabled
        is False
    )


def test_scip_references_roll_back_with_interrupted_generation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    identity = _identity(scip=True)
    root, scip_import = _scip_fixture_import(identity, tmp_path / "repository")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    with pytest.raises(RuntimeError, match="SCIP interruption"):
        service.build(
            root,
            identity=identity,
            authority=_authority(),
            scip_import=scip_import,
            fault=lambda point: (
                (_ for _ in ()).throw(RuntimeError("SCIP interruption"))
                if point == "after_stage"
                else None
            ),
        )
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute("SELECT count(*) FROM retrieval.code_references").fetchone() == (
            0,
        )

    assert (
        service.build(
            root,
            identity=identity,
            authority=_authority(),
            scip_import=scip_import,
        ).scip_complete
        is True
    )


def test_manifest_dependencies_require_approved_mapping_and_both_repository_access(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    mapping = CodeRepositoryMappingV1(
        external_locator="github:fyralisinc/platform-workflows",
        target_provider_repository_id=502,
        approval_reference="catalog-change-17",
    )
    authority = _authority(repositories=(501, 502))
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    target_root = tmp_path / "target"
    _repository(target_root)
    service.build(
        target_root,
        identity=_identity(commit="b" * 40, repository=502),
        authority=authority,
    )
    source_root = tmp_path / "source"
    shutil.copytree(Path(__file__).parent / "fixtures" / "manifest_dependencies_v1", source_root)
    (source_root / ".github/workflows/duplicate.yml").unlink()
    (source_root / "app.py").write_text("def app():\n    return 'atlas'\n")
    identity = _identity(dependency_mappings=(mapping,))

    receipt = service.build(
        source_root,
        identity=identity,
        authority=authority,
        repository_mappings=(mapping,),
    )

    assert receipt.dependency_enabled is True
    assert receipt.dependency_complete is True
    assert receipt.dependency_document_count == 3
    assert receipt.dependency_declaration_count == 8
    assert receipt.dependency_mapped_declarations == 1
    assert receipt.dependency_unmapped_declarations == 7
    assert receipt.dependency_ignored_references == 3
    dependencies = service.repository_dependencies(501, authority=authority, limit=20)
    assert len(dependencies) == 1
    assert dependencies[0].declaration_path == ".github/workflows/verify.yml"
    assert dependencies[0].external_locator == "github:fyralisinc/platform-workflows"
    assert dependencies[0].target_provider_repository_id == 502
    assert dependencies[0].target_repository_commit_sha == "b" * 40
    assert dependencies[0].approval_reference == "catalog-change-17"
    narrowed = _authority(repositories=(501,))
    assert service.repository_dependencies(501, authority=narrowed, limit=20) == ()
    wrong_tenant = authority.model_copy(update={"tenant_id": "tenant-other"})
    assert service.repository_dependencies(501, authority=wrong_tenant, limit=20) == ()

    package = source_root / "package.json"
    package.write_text(package.read_text().replace('"react": "^19.0.0"', '"react": "^20.0.0"'))
    with pytest.raises(CodeIndexIntegrityError, match="same generation"):
        service.build(
            source_root,
            identity=identity,
            authority=authority,
            repository_mappings=(mapping,),
        )

    service.reconcile_access(_authority(repositories=(501,)))
    assert service.repository_dependencies(501, authority=authority, limit=20) == ()


def test_manifest_mapping_policy_mismatch_fails_before_persistence(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    shutil.copytree(Path(__file__).parent / "fixtures" / "manifest_dependencies_v1", root)
    (root / ".github/workflows/duplicate.yml").unlink()
    approved = CodeRepositoryMappingV1(
        external_locator="github:fyralisinc/platform-workflows",
        target_provider_repository_id=502,
        approval_reference="catalog-change-17",
    )
    substituted = approved.model_copy(update={"target_provider_repository_id": 999})
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))

    with pytest.raises(ValueError, match="dependency resolver policy"):
        service.build(
            root,
            identity=_identity(dependency_mappings=(approved,)),
            authority=_authority(repositories=(501, 502, 999)),
            repository_mappings=(substituted,),
        )
    with pytest.raises(PermissionError, match="outside current authority"):
        service.build(
            root,
            identity=_identity(dependency_mappings=(substituted,)),
            authority=_authority(repositories=(501, 502)),
            repository_mappings=(substituted,),
        )


def test_embedding_retains_canonical_text_only_for_the_current_batch(
    connection_factory, instant, tmp_path, monkeypatch
):
    import weakref

    from fyralis.code_index import service as implementation

    live = weakref.WeakSet()
    delivered = []
    original = implementation.canonical_code_embedding_input_bytes_v1

    class Text(str):
        def __new__(cls, value):
            instance = super().__new__(cls, value)
            live.add(instance)
            return instance

    class Encoded(bytes):
        def decode(self, encoding="utf-8", errors="strict"):
            return Text(super().decode(encoding, errors))

    monkeypatch.setattr(
        implementation,
        "canonical_code_embedding_input_bytes_v1",
        lambda chunk: Encoded(original(chunk)),
    )

    class Model:
        model_digest = JINA_CODE_MODEL_DIGEST_V1
        dimensions = JINA_CODE_MODEL_DIMENSIONS_V1

        def embed(self, texts):
            assert 0 < len(live) <= 8
            delivered.extend(hashlib.sha256(text.encode()).hexdigest() for text in texts)
            return tuple((1.0,) + (0.0,) * (self.dimensions - 1) for _ in texts)

    root = tmp_path / "repository"
    root.mkdir()
    for number in range(12):
        (root / f"worker_{number}.py").write_text(f"def worker_{number}():\n    return {number}\n")
    receipt = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant)).build(
        root, identity=_identity(embedding=True), authority=_authority(), embedding_model=Model()
    )
    assert receipt.embedding_complete and receipt.chunk_count > 8
    assert len(delivered) == len(set(delivered)) == receipt.chunk_count
    assert not live


@pytest.mark.parametrize("cached", [False, True])
def test_build_releases_inventory_content_before_graph_hash_and_embedding(
    connection_factory, instant, tmp_path, monkeypatch, cached
):
    import weakref

    from fyralis.code_index import service as implementation

    root = tmp_path / "repository"
    root.mkdir()
    (root / "worker.py").write_text("def worker(value):\n    return value + 1\n")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    if cached:
        service.build(root, identity=_identity(), authority=_authority())
    original_inventory = implementation.inventory_repository_v1
    original_digest = implementation._canonical_graph_digest
    retained = []
    files = []
    checked = []

    def inventory(*args, **kwargs):
        entries = original_inventory(*args, **kwargs)
        retained.extend(weakref.ref(entry) for entry in entries if entry.content is not None)
        files.extend(entry.file.model_dump(mode="json") for entry in entries)
        return entries

    def digest(**kwargs):
        assert retained and all(ref() is None for ref in retained)
        assert all(entry.content is None for entry in kwargs["inventory"])
        assert [entry.file.model_dump(mode="json") for entry in kwargs["inventory"]] == files
        checked.append(True)
        return original_digest(**kwargs)

    monkeypatch.setattr(implementation, "inventory_repository_v1", inventory)
    monkeypatch.setattr(implementation, "_canonical_graph_digest", digest)
    receipt = service.build(
        root,
        identity=_identity(embedding=True),
        authority=_authority(),
        embedding_model=_EmbeddingModel(),
    )
    assert checked == [True] and receipt.embedding_complete
    assert receipt.reused_blob_analyses == int(cached)
