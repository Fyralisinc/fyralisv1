import hashlib
import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, Protocol

from psycopg import Connection

from fyralis.code_index.embedding import (
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    canonical_code_embedding_input_bytes_v1,
    derive_code_embedding_input_digest_v1,
)
from fyralis.code_index.selection import (
    CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    inventory_repository_v1,
)
from fyralis.code_index.tree_sitter import (
    PYTHON_CHUNKING_POLICY_DIGEST_V1,
    PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    PythonStructuralAnalysisV1,
    PythonStructuralAnalyzerV1,
    rebind_python_analysis_v1,
)
from fyralis.code_index.types import (
    CodeChunkV1,
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeIndexAuthorityV1,
    CodeIndexBuildReceiptV1,
    CodeIndexGenerationIdentityV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSearchHitV1,
    CodeSymbolV1,
    derive_code_index_generation_id_v1,
)
from fyralis.foundation import Clock, SystemClock

ConnectionFactory = Callable[[], Connection[Any]]
FaultInjector = Callable[[Literal["after_stage", "before_promote"]], None]


class CodeEmbeddingModelV1(Protocol):
    model_digest: str
    dimensions: int

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


_ANALYZER_POLICY_DIGEST_V1 = hashlib.sha256(
    (
        "fyralis-python-analyzer-v1:tree-sitter==0.25.2:tree-sitter-python==0.25.0:"
        + PYTHON_CHUNKING_POLICY_DIGEST_V1
    ).encode()
).hexdigest()
_EMBEDDING_BATCH_SIZE_V1 = 8
DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1 = hashlib.sha256(
    b"fyralis-code-dependency-resolver-v1\x00disabled"
).hexdigest()


class CodeIndexIntegrityError(RuntimeError):
    pass


def _validated_authority(value: CodeIndexAuthorityV1) -> CodeIndexAuthorityV1:
    if type(value) is not CodeIndexAuthorityV1:
        raise TypeError("code-index authority requires exact CodeIndexAuthorityV1")
    return CodeIndexAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_identity(value: CodeIndexGenerationIdentityV1) -> CodeIndexGenerationIdentityV1:
    if type(value) is not CodeIndexGenerationIdentityV1:
        raise TypeError("code-index build requires exact CodeIndexGenerationIdentityV1")
    return CodeIndexGenerationIdentityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _assert_build_authority(
    identity: CodeIndexGenerationIdentityV1, authority: CodeIndexAuthorityV1
) -> None:
    if (
        not authority.active
        or authority.tenant_id != identity.tenant_id
        or authority.source_instance_id != identity.source_instance_id
        or authority.installation_generation != identity.installation_generation
        or identity.provider_repository_id not in authority.allowed_repository_ids
    ):
        raise PermissionError("code-index build authority does not cover the generation")


def _analysis_json(value: PythonStructuralAnalysisV1) -> dict[str, object]:
    return {
        "chunks": [item.model_dump(mode="json") for item in value.chunks],
        "symbols": [item.model_dump(mode="json") for item in value.symbols],
        "edges": [item.model_dump(mode="json") for item in value.edges],
        "parse_error_digests": list(value.parse_error_digests),
    }


def _analysis_from_json(value: object) -> PythonStructuralAnalysisV1:
    if not isinstance(value, dict):
        raise CodeIndexIntegrityError("cached code analysis is not an object")
    try:
        return PythonStructuralAnalysisV1(
            chunks=tuple(
                CodeChunkV1.model_validate_json(json.dumps(item), strict=True)
                for item in value["chunks"]
            ),
            symbols=tuple(
                CodeSymbolV1.model_validate_json(json.dumps(item), strict=True)
                for item in value["symbols"]
            ),
            edges=tuple(
                CodeEdgeV1.model_validate_json(json.dumps(item), strict=True)
                for item in value["edges"]
            ),
            parse_error_digests=tuple(str(item) for item in value["parse_error_digests"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise CodeIndexIntegrityError("cached code analysis is invalid") from error


def _canonical_digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def _vector_literal(vector: tuple[float, ...]) -> str:
    return "[" + ",".join(format(value, ".17g") for value in vector) + "]"


def _validated_embedding_vectors(
    model: CodeEmbeddingModelV1, texts: tuple[str, ...]
) -> tuple[tuple[float, ...], ...]:
    vectors = model.embed(texts)
    if len(vectors) != len(texts):
        raise ValueError("code embedding model returned the wrong number of vectors")
    for vector in vectors:
        if len(vector) != model.dimensions:
            raise ValueError("code embedding model returned the wrong vector dimensions")
        if not all(math.isfinite(value) for value in vector):
            raise ValueError("code embedding model returned a non-finite value")
        if not any(value != 0 for value in vector):
            raise ValueError("code embedding model returned a zero vector")
    return vectors


class CodeIndexServiceV1:
    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._analyzer = PythonStructuralAnalyzerV1()

    def build(
        self,
        root: Path,
        *,
        identity: CodeIndexGenerationIdentityV1,
        authority: CodeIndexAuthorityV1,
        embedding_model: CodeEmbeddingModelV1 | None = None,
        fault: FaultInjector | None = None,
    ) -> CodeIndexBuildReceiptV1:
        identity = _validated_identity(identity)
        authority = _validated_authority(authority)
        _assert_build_authority(identity, authority)
        if (
            identity.file_selection_policy_digest != CODE_FILE_SELECTION_POLICY_DIGEST_V1
            or identity.tree_sitter_grammar_bundle_digest != PYTHON_GRAMMAR_BUNDLE_DIGEST_V1
            or identity.tree_sitter_grammars != (PYTHON_GRAMMAR_ID_V1,)
            or identity.chunking_policy_digest != PYTHON_CHUNKING_POLICY_DIGEST_V1
            or identity.scip_indexer_matrix_digest is not None
            or identity.dependency_resolver_policy_digest != DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
        ):
            raise ValueError("GH-E supports only the pinned Python structural capability")
        embedding_enabled = identity.embedding_model_digest is not None
        if embedding_enabled:
            if (
                identity.embedding_model_digest != JINA_CODE_MODEL_DIGEST_V1
                or identity.embedding_dimensions != JINA_CODE_MODEL_DIMENSIONS_V1
                or embedding_model is None
                or embedding_model.model_digest != identity.embedding_model_digest
                or embedding_model.dimensions != identity.embedding_dimensions
            ):
                raise ValueError("code embedding model identity does not match the generation")
        elif embedding_model is not None:
            raise ValueError("code embedding model requires an embedding-enabled generation")
        generation_id = derive_code_index_generation_id_v1(identity)
        inventory = inventory_repository_v1(root, generation_id)
        analyses: dict[str, PythonStructuralAnalysisV1] = {}
        reused = 0
        analyzed = 0
        with self._connect() as connection:
            selected = [item for item in inventory if not item.file.excluded]
            digests = [item.file.blob_digest for item in selected]
            cached_rows = connection.execute(
                """
                SELECT blob_digest, source_path, analysis
                FROM retrieval.code_blob_analyses
                WHERE tenant_id = %s
                  AND analyzer_policy_digest = %s
                  AND blob_digest = ANY(%s::text[])
                """,
                (str(identity.tenant_id), _ANALYZER_POLICY_DIGEST_V1, digests),
            ).fetchall()
        cached = {(str(row[0]), str(row[1])): _analysis_from_json(row[2]) for row in cached_rows}
        cache_writes: dict[tuple[str, str], PythonStructuralAnalysisV1] = {}
        for entry in inventory:
            if entry.file.excluded:
                continue
            assert entry.content is not None
            existing = cached.get((entry.file.blob_digest, entry.file.path))
            if existing is None:
                analysis = self._analyzer.analyze(generation_id, entry.file.path, entry.content)
                cache_writes[(entry.file.blob_digest, entry.file.path)] = analysis
                analyzed += 1
            else:
                analysis = rebind_python_analysis_v1(existing, generation_id)
                reused += 1
            analyses[entry.file.path] = analysis
        graph_value = {
            "identity": identity.model_dump(mode="json"),
            "files": [item.file.model_dump(mode="json") for item in inventory],
            "analyses": {path: _analysis_json(analyses[path]) for path in sorted(analyses)},
        }
        graph_digest = _canonical_digest(graph_value)
        errors = tuple(
            sorted(
                {
                    digest
                    for analysis in analyses.values()
                    for digest in analysis.parse_error_digests
                }
            )
        )
        parsed = sum(not analysis.parse_error_digests for analysis in analyses.values())
        failed = len(analyses) - parsed
        chunks = tuple(item for path in sorted(analyses) for item in analyses[path].chunks)
        symbols = tuple(item for path in sorted(analyses) for item in analyses[path].symbols)
        edges = tuple(item for path in sorted(analyses) for item in analyses[path].edges)
        embedding_inputs = (
            {
                derive_code_embedding_input_digest_v1(
                    chunk
                ): canonical_code_embedding_input_bytes_v1(chunk).decode("utf-8")
                for chunk in chunks
            }
            if embedding_enabled
            else {}
        )
        cached_embeddings: dict[str, tuple[float, ...]] = {}
        if embedding_enabled and embedding_inputs:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT input_digest, embedding::text
                    FROM retrieval.code_embedding_cache
                    WHERE tenant_id = %s AND embedding_model_digest = %s
                      AND input_digest = ANY(%s::text[])
                    """,
                    (
                        str(identity.tenant_id),
                        identity.embedding_model_digest,
                        list(embedding_inputs),
                    ),
                ).fetchall()
            cached_embeddings = {
                str(row[0]): tuple(float(value) for value in json.loads(str(row[1])))
                for row in rows
            }
        missing_digests = tuple(sorted(set(embedding_inputs) - set(cached_embeddings)))
        new_embeddings: dict[str, tuple[float, ...]] = {}
        if missing_digests:
            assert embedding_model is not None
            for offset in range(0, len(missing_digests), _EMBEDDING_BATCH_SIZE_V1):
                batch_digests = missing_digests[offset : offset + _EMBEDDING_BATCH_SIZE_V1]
                vectors = _validated_embedding_vectors(
                    embedding_model, tuple(embedding_inputs[digest] for digest in batch_digests)
                )
                new_embeddings.update(dict(zip(batch_digests, vectors, strict=True)))
        all_embeddings = {**cached_embeddings, **new_embeddings}
        reused_embedding_chunks = sum(
            derive_code_embedding_input_digest_v1(chunk) in cached_embeddings for chunk in chunks
        )
        receipt = CodeIndexBuildReceiptV1(
            generation_id=generation_id,
            status="current",
            graph_digest=graph_digest,
            total_files=len(inventory),
            selected_files=len(analyses),
            parsed_files=parsed,
            excluded_files=sum(item.file.excluded for item in inventory),
            failed_files=failed,
            reused_blob_analyses=reused,
            analyzed_blobs=analyzed,
            chunk_count=len(chunks),
            symbol_count=len(symbols),
            edge_count=len(edges),
            tree_sitter_complete=failed == 0,
            embedding_enabled=embedding_enabled,
            embedding_complete=embedding_enabled and len(all_embeddings) == len(embedding_inputs),
            embedded_chunks=(len(chunks) - reused_embedding_chunks) if embedding_enabled else 0,
            reused_chunk_embeddings=reused_embedding_chunks,
            error_digests=errors,
        )
        with self._connect() as connection, connection.transaction():
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (
                    f"fyralis-code-index-v1:{identity.tenant_id}:"
                    f"{identity.source_instance_id}:{identity.provider_repository_id}",
                ),
            )
            existing = connection.execute(
                """
                SELECT graph_digest, receipt, connector_installation_id
                FROM retrieval.code_index_generations
                WHERE tenant_id = %s AND generation_id = %s
                FOR UPDATE
                """,
                (str(identity.tenant_id), generation_id),
            ).fetchone()
            if existing is not None:
                if str(existing[2]) != authority.connector_installation_id:
                    raise PermissionError(
                        "code-index replay authority does not match stored connector installation"
                    )
                if str(existing[0]) != graph_digest:
                    raise CodeIndexIntegrityError(
                        "same generation ID produced different code-index content"
                    )
                return CodeIndexBuildReceiptV1.model_validate_json(
                    json.dumps(existing[1]), strict=True
                )
            now = self._clock.now()
            connection.execute(
                """
                INSERT INTO retrieval.code_index_generations (
                    tenant_id, generation_id, source_instance_id, installation_generation,
                    connector_installation_id, provider_repository_id, repository_commit_sha,
                    identity, status, graph_digest, receipt, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'building', %s, %s, %s)
                """,
                (
                    str(identity.tenant_id),
                    generation_id,
                    str(identity.source_instance_id),
                    identity.installation_generation,
                    authority.connector_installation_id,
                    identity.provider_repository_id,
                    identity.repository_commit_sha,
                    json.dumps(identity.model_dump(mode="json")),
                    graph_digest,
                    json.dumps(receipt.model_dump(mode="json")),
                    now,
                ),
            )
            self._insert_files(connection, str(identity.tenant_id), inventory)
            self._insert_analyses(connection, str(identity.tenant_id), cache_writes, now)
            self._insert_graph(connection, str(identity.tenant_id), chunks, symbols, edges)
            if embedding_enabled:
                assert identity.embedding_model_digest is not None
                self._insert_embeddings(
                    connection,
                    str(identity.tenant_id),
                    identity.embedding_model_digest,
                    chunks,
                    new_embeddings,
                    all_embeddings,
                    now,
                )
            if fault is not None:
                fault("after_stage")
            _assert_build_authority(identity, _validated_authority(authority))
            if fault is not None:
                fault("before_promote")
            connection.execute(
                """
                UPDATE retrieval.code_index_generations
                SET status = 'retired'
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND provider_repository_id = %s AND status = 'current'
                """,
                (
                    str(identity.tenant_id),
                    str(identity.source_instance_id),
                    identity.provider_repository_id,
                ),
            )
            connection.execute(
                """
                UPDATE retrieval.code_index_generations
                SET status = 'current', promoted_at = %s
                WHERE tenant_id = %s AND generation_id = %s AND status = 'building'
                """,
                (now, str(identity.tenant_id), generation_id),
            )
            connection.execute(
                """
                INSERT INTO retrieval.code_repository_heads (
                    tenant_id, source_instance_id, provider_repository_id,
                    connector_installation_id, installation_generation,
                    current_generation_id, visible, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, true, %s)
                ON CONFLICT (tenant_id, source_instance_id, provider_repository_id)
                DO UPDATE SET connector_installation_id = EXCLUDED.connector_installation_id,
                              installation_generation = EXCLUDED.installation_generation,
                              current_generation_id = EXCLUDED.current_generation_id,
                              visible = true,
                              updated_at = EXCLUDED.updated_at
                """,
                (
                    str(identity.tenant_id),
                    str(identity.source_instance_id),
                    identity.provider_repository_id,
                    authority.connector_installation_id,
                    identity.installation_generation,
                    generation_id,
                    now,
                ),
            )
        return receipt

    @staticmethod
    def _insert_files(
        connection: Connection[Any], tenant_id: str, inventory: tuple[Any, ...]
    ) -> None:
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_generation_files (
                tenant_id, generation_id, path, blob_digest, language,
                byte_size, excluded, exclusion_reason
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    tenant_id,
                    item.file.generation_id,
                    item.file.path,
                    item.file.blob_digest,
                    item.file.language,
                    item.file.byte_size,
                    item.file.excluded,
                    item.file.exclusion_reason,
                )
                for item in inventory
            ],
        )

    @staticmethod
    def _insert_analyses(
        connection: Connection[Any],
        tenant_id: str,
        values: dict[tuple[str, str], PythonStructuralAnalysisV1],
        now: object,
    ) -> None:
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_blob_analyses (
                tenant_id, blob_digest, source_path, analyzer_policy_digest, analysis, created_at
            ) VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (tenant_id, blob_digest, source_path, analyzer_policy_digest) DO NOTHING
            """,
            [
                (
                    tenant_id,
                    key[0],
                    key[1],
                    _ANALYZER_POLICY_DIGEST_V1,
                    json.dumps(_analysis_json(analysis)),
                    now,
                )
                for key, analysis in values.items()
            ],
        )

    @staticmethod
    def _insert_graph(
        connection: Connection[Any],
        tenant_id: str,
        chunks: tuple[CodeChunkV1, ...],
        symbols: tuple[CodeSymbolV1, ...],
        edges: tuple[CodeEdgeV1, ...],
    ) -> None:
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_chunks (
                tenant_id, generation_id, chunk_id, path, structural_path,
                start_line, end_line, content_digest, text
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    tenant_id,
                    item.generation_id,
                    item.chunk_id,
                    item.path,
                    list(item.structural_path),
                    item.start_line,
                    item.end_line,
                    item.content_digest,
                    item.text,
                )
                for item in chunks
            ],
        )
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_symbols (
                tenant_id, generation_id, symbol_id, language, qualified_name,
                symbol_kind, path, start_line, end_line
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    tenant_id,
                    item.generation_id,
                    item.symbol_id,
                    item.language,
                    item.qualified_name,
                    item.symbol_kind,
                    item.path,
                    item.start_line,
                    item.end_line,
                )
                for item in symbols
            ],
        )
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_edges (
                tenant_id, generation_id, edge_id, source_kind, source_key,
                relationship, target_kind, target_key, unresolved_target_locator,
                authority, producer, producer_version
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    tenant_id,
                    item.generation_id,
                    item.edge_id,
                    item.source.node_kind.value,
                    item.source.node_key,
                    item.relationship.value,
                    None if item.target is None else item.target.node_kind.value,
                    None if item.target is None else item.target.node_key,
                    item.unresolved_target_locator,
                    item.authority.value,
                    item.producer,
                    item.producer_version,
                )
                for item in edges
            ],
        )

    @staticmethod
    def _insert_embeddings(
        connection: Connection[Any],
        tenant_id: str,
        model_digest: str,
        chunks: tuple[CodeChunkV1, ...],
        new_embeddings: dict[str, tuple[float, ...]],
        all_embeddings: dict[str, tuple[float, ...]],
        now: object,
    ) -> None:
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_embedding_cache (
                tenant_id, embedding_model_digest, input_digest,
                dimensions, embedding, created_at
            ) VALUES (%s, %s, %s, %s, %s::vector, %s)
            ON CONFLICT (tenant_id, embedding_model_digest, input_digest) DO NOTHING
            """,
            [
                (
                    tenant_id,
                    model_digest,
                    input_digest,
                    JINA_CODE_MODEL_DIMENSIONS_V1,
                    _vector_literal(vector),
                    now,
                )
                for input_digest, vector in sorted(new_embeddings.items())
            ],
        )
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_chunk_embeddings (
                tenant_id, generation_id, chunk_id, embedding_model_digest,
                input_digest, embedding
            ) VALUES (%s, %s, %s, %s, %s, %s::vector)
            """,
            [
                (
                    tenant_id,
                    chunk.generation_id,
                    chunk.chunk_id,
                    model_digest,
                    input_digest,
                    _vector_literal(all_embeddings[input_digest]),
                )
                for chunk in chunks
                for input_digest in (derive_code_embedding_input_digest_v1(chunk),)
            ],
        )

    def reconcile_access(self, authority: CodeIndexAuthorityV1) -> None:
        authority = _validated_authority(authority)
        with self._connect() as connection, connection.transaction():
            connection.execute(
                """
                UPDATE retrieval.code_repository_heads
                SET visible = (
                    %s AND connector_installation_id = %s
                    AND installation_generation = %s
                    AND provider_repository_id = ANY(%s::bigint[])
                ), updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                """,
                (
                    authority.active,
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    self._clock.now(),
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                ),
            )

    def search_lexical(
        self, query: str, *, authority: CodeIndexAuthorityV1, limit: int
    ) -> tuple[CodeSearchHitV1, ...]:
        if not query.strip() or len(query) > 512 or not 1 <= limit <= 50:
            raise ValueError("code lexical query and limit must be bounded")
        authority = _validated_authority(authority)
        if not authority.active:
            return ()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT generation.generation_id, generation.provider_repository_id,
                       generation.repository_commit_sha, chunk.path,
                       chunk.start_line, chunk.end_line, left(chunk.text, 20000), chunk.chunk_id
                FROM retrieval.code_repository_heads AS head
                JOIN retrieval.code_index_generations AS generation
                  ON generation.tenant_id = head.tenant_id
                 AND generation.generation_id = head.current_generation_id
                JOIN retrieval.code_chunks AS chunk
                  ON chunk.tenant_id = generation.tenant_id
                 AND chunk.generation_id = generation.generation_id
                WHERE head.tenant_id = %s AND head.source_instance_id = %s
                  AND head.visible
                  AND head.connector_installation_id = %s
                  AND head.installation_generation = %s
                  AND head.provider_repository_id = ANY(%s::bigint[])
                  AND generation.status = 'current'
                  AND to_tsvector('simple', chunk.text) @@ plainto_tsquery('simple', %s)
                ORDER BY ts_rank_cd(
                    to_tsvector('simple', chunk.text), plainto_tsquery('simple', %s)
                ) DESC, chunk.path, chunk.start_line, chunk.chunk_id
                LIMIT %s
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    query,
                    query,
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeSearchHitV1(
                hit_kind="chunk",
                node_key=str(row[7]),
                generation_id=str(row[0]),
                provider_repository_id=int(row[1]),
                repository_commit_sha=str(row[2]),
                path=str(row[3]),
                start_line=int(row[4]),
                end_line=int(row[5]),
                qualified_name=None,
                text=str(row[6]),
            )
            for row in rows
        )

    def search_exact_symbol(
        self, query: str, *, authority: CodeIndexAuthorityV1, limit: int
    ) -> tuple[CodeSearchHitV1, ...]:
        if not query.strip() or len(query) > 512 or not 1 <= limit <= 50:
            raise ValueError("code symbol query and limit must be bounded")
        authority = _validated_authority(authority)
        if not authority.active:
            return ()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT generation.generation_id, generation.provider_repository_id,
                       generation.repository_commit_sha, symbol.path,
                       symbol.start_line, symbol.end_line, symbol.qualified_name,
                       symbol.symbol_id
                FROM retrieval.code_repository_heads AS head
                JOIN retrieval.code_index_generations AS generation
                  ON generation.tenant_id = head.tenant_id
                 AND generation.generation_id = head.current_generation_id
                JOIN retrieval.code_symbols AS symbol
                  ON symbol.tenant_id = generation.tenant_id
                 AND symbol.generation_id = generation.generation_id
                WHERE head.tenant_id = %s AND head.source_instance_id = %s
                  AND head.visible
                  AND head.connector_installation_id = %s
                  AND head.installation_generation = %s
                  AND head.provider_repository_id = ANY(%s::bigint[])
                  AND generation.status = 'current'
                  AND (
                    symbol.qualified_name = %s
                    OR right(symbol.qualified_name, length(%s) + 1) = '.' || %s
                  )
                ORDER BY symbol.qualified_name, symbol.path, symbol.start_line
                LIMIT %s
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    query,
                    query,
                    query,
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeSearchHitV1(
                hit_kind="symbol",
                node_key=str(row[7]),
                generation_id=str(row[0]),
                provider_repository_id=int(row[1]),
                repository_commit_sha=str(row[2]),
                path=str(row[3]),
                start_line=int(row[4]),
                end_line=int(row[5]),
                qualified_name=str(row[6]),
                text=None,
            )
            for row in rows
        )

    def search_semantic(
        self,
        query: str,
        *,
        authority: CodeIndexAuthorityV1,
        embedding_model: CodeEmbeddingModelV1,
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        if not query.strip() or len(query) > 2_000 or not 1 <= limit <= 50:
            raise ValueError("code semantic query and limit must be bounded")
        if (
            embedding_model.model_digest != JINA_CODE_MODEL_DIGEST_V1
            or embedding_model.dimensions != JINA_CODE_MODEL_DIMENSIONS_V1
        ):
            raise ValueError("code semantic query requires the pinned embedding model identity")
        authority = _validated_authority(authority)
        if not authority.active:
            return ()
        with self._connect() as connection:
            authorized = connection.execute(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM retrieval.code_repository_heads AS head
                    JOIN retrieval.code_index_generations AS generation
                      ON generation.tenant_id = head.tenant_id
                     AND generation.generation_id = head.current_generation_id
                    WHERE head.tenant_id = %s AND head.source_instance_id = %s
                      AND head.visible
                      AND head.connector_installation_id = %s
                      AND head.installation_generation = %s
                      AND head.provider_repository_id = ANY(%s::bigint[])
                      AND generation.status = 'current'
                      AND generation.identity ->> 'embedding_model_digest' = %s
                      AND (generation.identity ->> 'embedding_dimensions')::integer = %s
                )
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    embedding_model.model_digest,
                    embedding_model.dimensions,
                ),
            ).fetchone()
        if authorized is None or not bool(authorized[0]):
            return ()
        query_vector = _validated_embedding_vectors(embedding_model, (query,))[0]
        with self._connect() as connection:
            rows = connection.execute(
                """
                WITH query_vector AS (SELECT %s::vector(768) AS embedding)
                SELECT generation.generation_id, generation.provider_repository_id,
                       generation.repository_commit_sha, chunk.path,
                       chunk.start_line, chunk.end_line, left(chunk.text, 20000), chunk.chunk_id
                FROM retrieval.code_repository_heads AS head
                JOIN retrieval.code_index_generations AS generation
                  ON generation.tenant_id = head.tenant_id
                 AND generation.generation_id = head.current_generation_id
                JOIN retrieval.code_chunks AS chunk
                  ON chunk.tenant_id = generation.tenant_id
                 AND chunk.generation_id = generation.generation_id
                JOIN retrieval.code_chunk_embeddings AS candidate
                  ON candidate.tenant_id = chunk.tenant_id
                 AND candidate.generation_id = chunk.generation_id
                 AND candidate.chunk_id = chunk.chunk_id
                CROSS JOIN query_vector
                WHERE head.tenant_id = %s AND head.source_instance_id = %s
                  AND head.visible
                  AND head.connector_installation_id = %s
                  AND head.installation_generation = %s
                  AND head.provider_repository_id = ANY(%s::bigint[])
                  AND generation.status = 'current'
                  AND generation.identity ->> 'embedding_model_digest' = %s
                  AND (generation.identity ->> 'embedding_dimensions')::integer = %s
                  AND candidate.embedding_model_digest = %s
                ORDER BY candidate.embedding <=> query_vector.embedding,
                         chunk.path, chunk.start_line, chunk.chunk_id
                LIMIT %s
                """,
                (
                    _vector_literal(query_vector),
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    embedding_model.model_digest,
                    embedding_model.dimensions,
                    embedding_model.model_digest,
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeSearchHitV1(
                hit_kind="chunk",
                node_key=str(row[7]),
                generation_id=str(row[0]),
                provider_repository_id=int(row[1]),
                repository_commit_sha=str(row[2]),
                path=str(row[3]),
                start_line=int(row[4]),
                end_line=int(row[5]),
                qualified_name=None,
                text=str(row[6]),
            )
            for row in rows
        )

    def expand_structural(
        self,
        node: CodeNodeReferenceV1,
        *,
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeEdgeV1, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("code graph expansion limit must be bounded")
        if type(node) is not CodeNodeReferenceV1:
            raise TypeError("code graph expansion requires exact CodeNodeReferenceV1")
        node = CodeNodeReferenceV1.model_validate(node.model_dump(mode="python"), strict=True)
        authority = _validated_authority(authority)
        if not authority.active:
            return ()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT edge.generation_id, edge.edge_id, edge.source_kind, edge.source_key,
                       edge.relationship, edge.target_kind, edge.target_key,
                       edge.unresolved_target_locator, edge.authority,
                       edge.producer, edge.producer_version
                FROM retrieval.code_repository_heads AS head
                JOIN retrieval.code_index_generations AS generation
                  ON generation.tenant_id = head.tenant_id
                 AND generation.generation_id = head.current_generation_id
                JOIN retrieval.code_edges AS edge
                  ON edge.tenant_id = generation.tenant_id
                 AND edge.generation_id = generation.generation_id
                WHERE head.tenant_id = %s AND head.source_instance_id = %s
                  AND head.visible
                  AND head.connector_installation_id = %s
                  AND head.installation_generation = %s
                  AND head.provider_repository_id = ANY(%s::bigint[])
                  AND generation.status = 'current'
                  AND (
                    (edge.source_kind = %s AND edge.source_key = %s)
                    OR (edge.target_kind = %s AND edge.target_key = %s)
                  )
                ORDER BY edge.relationship, edge.edge_id
                LIMIT %s
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    node.node_kind.value,
                    node.node_key,
                    node.node_kind.value,
                    node.node_key,
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeEdgeV1(
                generation_id=str(row[0]),
                edge_id=str(row[1]),
                source=CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1(str(row[2])), node_key=str(row[3])
                ),
                relationship=CodeEdgeRelationshipV1(str(row[4])),
                target=(
                    None
                    if row[6] is None
                    else CodeNodeReferenceV1(
                        node_kind=CodeNodeKindV1(str(row[5])), node_key=str(row[6])
                    )
                ),
                unresolved_target_locator=None if row[7] is None else str(row[7]),
                authority=CodeEdgeAuthorityV1(str(row[8])),
                producer=str(row[9]),
                producer_version=str(row[10]),
            )
            for row in rows
        )
