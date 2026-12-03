import hashlib
import json
import math
from collections import Counter
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from psycopg import Connection

from fyralis.code_index.cocoindex_adapter import (
    COCOINDEX_CHUNKING_POLICY_DIGEST_V1,
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1,
    COCOINDEX_GRAMMAR_PROFILE_V1,
    CocoIndexStructuralAnalyzerV1,
)
from fyralis.code_index.embedding import (
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    canonical_code_embedding_input_bytes_v1,
    derive_code_embedding_input_digest_v1,
)
from fyralis.code_index.manifests import (
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    ManifestDependencyAnalysisV1,
    analyze_manifest_dependencies_v1,
    derive_dependency_resolver_policy_digest_v1,
)
from fyralis.code_index.scip import (
    SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1,
    SCIP_PYTHON_INDEXER_SPEC_V1,
    ScipImportBundleV1,
    ScipImportV1,
    ScipIndexerMatrixV1,
    compose_scip_import_bundle_v1,
    derive_scip_indexer_matrix_digest_v1,
)
from fyralis.code_index.selection import (
    CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    CodeInventoryEntryV1,
    inventory_repository_v1,
)
from fyralis.code_index.tree_sitter import (
    GO_GRAMMAR_ID_V1,
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_CHUNKING_POLICY_DIGEST_V1,
    PYTHON_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    RUST_GRAMMAR_ID_V1,
    GoStructuralAnalyzerV1,
    PythonStructuralAnalyzerV1,
    RustStructuralAnalyzerV1,
    StructuralAnalysisV1,
    rebind_structural_analysis_v1,
)
from fyralis.code_index.types import (
    CodeChunkV1,
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeFileContextV1,
    CodeIndexAuthorityV1,
    CodeIndexBuildReceiptV1,
    CodeIndexGenerationIdentityV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeReferenceV1,
    CodeRepositoryDependencyV1,
    CodeRepositoryMappingV1,
    CodeSearchHitV1,
    CodeSymbolV1,
    derive_code_index_generation_id_v1,
)
from fyralis.foundation import Clock, SystemClock

ConnectionFactory = Callable[[], Connection[Any]]
FaultInjector = Callable[[Literal["after_stage", "before_promote"]], None]
EmbeddingProgressReporter = Callable[[int, int, int], None]
ContinueRequested = Callable[[], bool]
AuthorityReader = Callable[[], "CodeIndexAuthorityV1"]
_UNFENCED_HEAD = object()


class CodeEmbeddingModelV1(Protocol):
    model_digest: str
    dimensions: int

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]: ...


class StructuralAnalyzerV1(Protocol):
    def analyze(self, generation_id: str, path: str, source: bytes) -> StructuralAnalysisV1: ...


_ANALYZER_POLICY_DIGEST_V1 = hashlib.sha256(
    (
        "fyralis-python-analyzer-v1:tree-sitter==0.25.2:tree-sitter-python==0.25.0:"
        + PYTHON_CHUNKING_POLICY_DIGEST_V1
    ).encode()
).hexdigest()
_MULTI_LANGUAGE_ANALYZER_POLICY_DIGEST_V1 = hashlib.sha256(
    (
        "fyralis-multi-language-analyzer-v1:tree-sitter==0.25.2:"
        "tree-sitter-go==0.25.0:tree-sitter-python==0.25.0:"
        "tree-sitter-rust==0.24.2:" + MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1
    ).encode()
).hexdigest()
_COCOINDEX_ANALYZER_POLICY_DIGEST_V1 = hashlib.sha256(
    (
        "fyralis-cocoindex-generation-analyzer-v3:labeled-optional-enrichment:"
        + COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1
        + ":"
        + COCOINDEX_CHUNKING_POLICY_DIGEST_V1
    ).encode()
).hexdigest()
_EMBEDDING_BATCH_SIZE_V1 = 8


class CodeIndexIntegrityError(RuntimeError):
    pass


class CodeIndexBuildInterrupted(RuntimeError):
    pass


class CodeIndexBuildYielded(RuntimeError):
    """Checkpointed background work yields to a queued lexical index."""


class CodeIndexGenerationSuperseded(RuntimeError):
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


def _analysis_json(value: StructuralAnalysisV1) -> dict[str, object]:
    return {
        "chunks": [item.model_dump(mode="json") for item in value.chunks],
        "symbols": [item.model_dump(mode="json") for item in value.symbols],
        "edges": [item.model_dump(mode="json") for item in value.edges],
        "parse_error_digests": list(value.parse_error_digests),
        "enrichment_error_digests": list(value.enrichment_error_digests),
    }


def _analysis_from_json(value: object) -> StructuralAnalysisV1:
    if not isinstance(value, dict):
        raise CodeIndexIntegrityError("cached code analysis is not an object")

    def decoded_edges() -> Iterator[CodeEdgeV1]:
        # References are frozen values. Preserve one object per node within this
        # analysis instead of a fresh nested Pydantic model for every edge use.
        references: dict[tuple[CodeNodeKindV1, str], CodeNodeReferenceV1] = {}
        for item in value["edges"]:
            edge = CodeEdgeV1.model_validate_json(json.dumps(item), strict=True)
            source = references.setdefault(
                (edge.source.node_kind, edge.source.node_key), edge.source
            )
            target = edge.target
            if target is not None:
                target = references.setdefault((target.node_kind, target.node_key), target)
            yield edge.model_copy(update={"source": source, "target": target})

    try:
        return StructuralAnalysisV1(
            chunks=tuple(
                CodeChunkV1.model_validate_json(json.dumps(item), strict=True)
                for item in value["chunks"]
            ),
            symbols=tuple(
                CodeSymbolV1.model_validate_json(json.dumps(item), strict=True)
                for item in value["symbols"]
            ),
            edges=tuple(decoded_edges()),
            parse_error_digests=tuple(str(item) for item in value["parse_error_digests"]),
            enrichment_error_digests=tuple(
                str(item) for item in value.get("enrichment_error_digests", ())
            ),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise CodeIndexIntegrityError("cached code analysis is invalid") from error


def _canonical_digest(value: object) -> str:
    # Preserve canonical bytes without retaining a repository-sized string and byte copy.
    digest = hashlib.sha256()
    encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    for fragment in encoder.iterencode(value):
        digest.update(fragment.encode("utf-8"))
    return digest.hexdigest()


def _canonical_graph_digest(
    *,
    identity: CodeIndexGenerationIdentityV1,
    inventory: tuple[CodeInventoryEntryV1, ...],
    analyses: dict[str, StructuralAnalysisV1],
    scip: dict[str, object] | None,
    dependencies: dict[str, object] | None,
) -> str:
    # Match the existing sorted canonical object exactly, projecting one file at a
    # time. Streaming an already-materialized graph still retains a second graph.
    digest = hashlib.sha256()
    encoder = json.JSONEncoder(ensure_ascii=False, separators=(",", ":"), sort_keys=True)

    def value(item: object) -> None:
        for fragment in encoder.iterencode(item):
            digest.update(fragment.encode("utf-8"))

    digest.update(b'{"analyses":{')
    for index, path in enumerate(sorted(analyses)):
        if index:
            digest.update(b",")
        value(path)
        digest.update(b":")
        value(_analysis_json(analyses[path]))
    digest.update(b'},"dependencies":')
    value(dependencies)
    digest.update(b',"files":[')
    for index, entry in enumerate(inventory):
        if index:
            digest.update(b",")
        value(entry.file.model_dump(mode="json"))
    digest.update(b'],"identity":')
    value(identity.model_dump(mode="json"))
    digest.update(b',"scip":')
    value(scip)
    digest.update(b"}")
    return digest.hexdigest()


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


def _validated_scip_import(
    value: ScipImportV1 | ScipImportBundleV1,
    *,
    generation_id: str,
    paths: set[str],
    symbols: tuple[CodeSymbolV1, ...],
) -> ScipImportV1 | ScipImportBundleV1:
    if type(value) not in {ScipImportV1, ScipImportBundleV1}:
        raise TypeError("SCIP import requires an exact validated SCIP artifact or bundle")
    if isinstance(value, ScipImportV1):
        single_matrix_digest = derive_scip_indexer_matrix_digest_v1(
            ScipIndexerMatrixV1(entries=(value.indexer,))
        )
        legacy_python = (
            value.indexer == SCIP_PYTHON_INDEXER_SPEC_V1
            and value.indexer_matrix_digest == SCIP_PYTHON_INDEXER_MATRIX_DIGEST_V1
        )
        if value.indexer_matrix_digest != single_matrix_digest and not legacy_python:
            raise ValueError("single SCIP import does not match its one-language indexer matrix")
    else:
        matrix = ScipIndexerMatrixV1(entries=tuple(item.indexer for item in value.imports))
        if compose_scip_import_bundle_v1(matrix=matrix, imports=value.imports) != value:
            raise ValueError("SCIP import bundle is not its deterministic matrix composition")
    symbol_ids = {symbol.symbol_id for symbol in symbols}
    references = tuple(
        CodeReferenceV1.model_validate(item.model_dump(mode="python"), strict=True)
        for item in value.references
    )
    edges = tuple(
        CodeEdgeV1.model_validate(item.model_dump(mode="python"), strict=True)
        for item in value.edges
    )
    coverage_counts = (
        value.document_count,
        value.definition_count,
        value.mapped_definition_count,
        value.reference_count,
        value.resolved_reference_count,
        value.unresolved_reference_count,
    )
    if (
        len(value.index_digest) != 64
        or any(character not in "0123456789abcdef" for character in value.index_digest)
        or any(type(count) is not int or count < 0 for count in coverage_counts)
        or value.document_count != len(value.document_paths)
        or len(value.document_paths) != len(set(value.document_paths))
        or not set(value.document_paths).issubset(paths)
        or value.mapped_definition_count > value.definition_count
        or value.mapped_definition_count > len(symbols)
        or any(item.generation_id != generation_id or item.path not in paths for item in references)
        or any(item.generation_id != generation_id for item in edges)
        or value.reference_count != len(references)
        or value.resolved_reference_count != sum(item.target is not None for item in references)
        or value.unresolved_reference_count
        != sum(item.unresolved_target_locator is not None for item in references)
        or len(edges) < len(references)
        or value.lint_clean is not True
    ):
        raise ValueError("SCIP import generation or coverage does not match the build")

    def known_node(node: CodeNodeReferenceV1) -> bool:
        return (node.node_kind is CodeNodeKindV1.FILE and node.node_key in paths) or (
            node.node_kind is CodeNodeKindV1.SYMBOL and node.node_key in symbol_ids
        )

    if any(
        not known_node(item.source) or (item.target is not None and not known_node(item.target))
        for item in references
    ):
        raise ValueError("SCIP import references unknown generation nodes")
    if any(
        not known_node(item.source) or (item.target is not None and not known_node(item.target))
        for item in edges
    ):
        raise ValueError("SCIP import edges reference unknown generation nodes")
    reference_links = sorted(
        (
            item.source.model_dump_json(),
            "" if item.target is None else item.target.model_dump_json(),
            item.unresolved_target_locator or "",
        )
        for item in references
    )
    edge_links = sorted(
        (
            item.source.model_dump_json(),
            "" if item.target is None else item.target.model_dump_json(),
            item.unresolved_target_locator or "",
        )
        for item in edges
        if item.relationship is CodeEdgeRelationshipV1.REFERENCES
        and item.authority is CodeEdgeAuthorityV1.SCIP_EXACT
    )
    if edge_links != reference_links:
        raise ValueError("SCIP reference and graph edge do not agree")
    return value


class CodeIndexServiceV1:
    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._analyzers: dict[str, StructuralAnalyzerV1] = {
            "python": PythonStructuralAnalyzerV1(),
            "rust": RustStructuralAnalyzerV1(),
            "go": GoStructuralAnalyzerV1(),
        }
        self._cocoindex_analyzer = CocoIndexStructuralAnalyzerV1()

    def build(
        self,
        root: Path,
        *,
        identity: CodeIndexGenerationIdentityV1,
        authority: CodeIndexAuthorityV1,
        embedding_model: CodeEmbeddingModelV1 | None = None,
        scip_import: ScipImportV1 | ScipImportBundleV1 | None = None,
        repository_mappings: tuple[CodeRepositoryMappingV1, ...] = (),
        fault: FaultInjector | None = None,
        embedding_progress: EmbeddingProgressReporter | None = None,
        promote_default: bool = True,
        authority_reader: AuthorityReader | None = None,
        continue_requested: ContinueRequested | None = None,
        expected_current_generation_id: str | object | None = _UNFENCED_HEAD,
    ) -> CodeIndexBuildReceiptV1:
        if type(promote_default) is not bool:
            raise TypeError("code-index default promotion flag must be exact bool")
        if expected_current_generation_id is not _UNFENCED_HEAD and (
            expected_current_generation_id is not None
            and (
                type(expected_current_generation_id) is not str
                or not expected_current_generation_id.startswith("gix_v1_")
                or len(expected_current_generation_id) != 71
            )
        ):
            raise ValueError("expected code-index head must be an exact generation ID or null")
        identity = _validated_identity(identity)
        authority = _validated_authority(authority)
        _assert_build_authority(identity, authority)

        def check_continue() -> CodeIndexAuthorityV1:
            if continue_requested is not None and not continue_requested():
                raise CodeIndexBuildInterrupted("code-index build no longer owns its lease")
            current = (
                authority if authority_reader is None else _validated_authority(authority_reader())
            )
            _assert_build_authority(identity, current)
            if current.connector_installation_id != authority.connector_installation_id:
                raise PermissionError("code-index connector installation changed during build")
            return current

        check_continue()
        python_profile = (
            identity.file_selection_policy_digest == CODE_FILE_SELECTION_POLICY_DIGEST_V1
            and identity.tree_sitter_grammar_bundle_digest == PYTHON_GRAMMAR_BUNDLE_DIGEST_V1
            and identity.tree_sitter_grammars == (PYTHON_GRAMMAR_ID_V1,)
            and identity.chunking_policy_digest == PYTHON_CHUNKING_POLICY_DIGEST_V1
        )
        multi_profile = (
            identity.file_selection_policy_digest
            == MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1
            and identity.tree_sitter_grammar_bundle_digest
            == MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1
            and identity.tree_sitter_grammars
            == tuple(sorted((GO_GRAMMAR_ID_V1, PYTHON_GRAMMAR_ID_V1, RUST_GRAMMAR_ID_V1)))
            and identity.chunking_policy_digest == MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1
        )
        cocoindex_profile = (
            identity.file_selection_policy_digest == COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1
            and identity.tree_sitter_grammar_bundle_digest == COCOINDEX_GRAMMAR_BUNDLE_DIGEST_V1
            and identity.tree_sitter_grammars == COCOINDEX_GRAMMAR_PROFILE_V1
            and identity.chunking_policy_digest == COCOINDEX_CHUNKING_POLICY_DIGEST_V1
        )
        if not python_profile and not multi_profile and not cocoindex_profile:
            raise ValueError(
                "code indexing supports only a pinned Python structural capability "
                "or exact pinned multi-language or CocoIndex structural capability profile"
            )
        enabled_languages = (
            frozenset({"python", "rust", "go"}) if multi_profile else frozenset({"python"})
        )
        analyzer_policy_digest = (
            _COCOINDEX_ANALYZER_POLICY_DIGEST_V1
            if cocoindex_profile
            else (
                _MULTI_LANGUAGE_ANALYZER_POLICY_DIGEST_V1
                if multi_profile
                else _ANALYZER_POLICY_DIGEST_V1
            )
        )
        dependency_enabled = (
            identity.dependency_resolver_policy_digest != DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
        )
        if dependency_enabled:
            if identity.dependency_resolver_policy_digest != (
                derive_dependency_resolver_policy_digest_v1(repository_mappings)
            ):
                raise ValueError("dependency resolver policy does not match approved mappings")
            if any(
                mapping.target_provider_repository_id not in authority.allowed_repository_ids
                for mapping in repository_mappings
            ):
                raise PermissionError("repository mapping target is outside current authority")
        elif repository_mappings:
            raise ValueError("disabled dependency resolver cannot accept repository mappings")
        scip_enabled = identity.scip_indexer_matrix_digest is not None
        if scip_enabled:
            if (
                not (python_profile or cocoindex_profile)
                or scip_import is None
                or scip_import.indexer_matrix_digest != identity.scip_indexer_matrix_digest
            ):
                raise ValueError(
                    "SCIP import requires the exact generation indexer matrix on a qualified "
                    "Python or CocoIndex extraction profile"
                )
        elif scip_import is not None:
            raise ValueError("SCIP-disabled generation cannot accept a SCIP import")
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
        inventory = inventory_repository_v1(
            root,
            generation_id,
            enabled_languages=enabled_languages,
            path_selector=(
                self._cocoindex_analyzer.blob_analyzer.select_syntax_path
                if cocoindex_profile
                else None
            ),
        )
        check_continue()
        dependency_analysis: ManifestDependencyAnalysisV1 | None = None
        if dependency_enabled:
            dependency_analysis = analyze_manifest_dependencies_v1(
                root,
                generation_id=generation_id,
                inventory=inventory,
                repository_mappings=repository_mappings,
            )
        analyses: dict[str, StructuralAnalysisV1] = {}
        reused = 0
        analyzed = 0
        cached: dict[tuple[str, str], StructuralAnalysisV1] = {}
        with self._connect() as connection:
            selected = [item for item in inventory if not item.file.excluded]
            digests = [item.file.blob_digest for item in selected]
            del selected
            # Decode incrementally: retaining the complete JSON result alongside its
            # typed graph and the local embedding model exceeds the worker budget.
            with connection.cursor(name="code_blob_analysis_cache") as cursor:
                cursor.itersize = 16
                cursor.execute(
                    """
                SELECT blob_digest, source_path, analysis
                FROM retrieval.code_blob_analyses
                WHERE tenant_id = %s
                  AND analyzer_policy_digest = %s
                  AND blob_digest = ANY(%s::text[])
                    """,
                    (str(identity.tenant_id), analyzer_policy_digest, digests),
                )
                for index, row in enumerate(cursor):
                    if index % cursor.itersize == 0:
                        check_continue()
                    cached[(str(row[0]), str(row[1]))] = _analysis_from_json(row[2])
        cache_writes: dict[tuple[str, str], StructuralAnalysisV1] = {}
        for entry in inventory:
            if entry.file.excluded:
                continue
            check_continue()
            assert entry.content is not None
            existing = cached.pop((entry.file.blob_digest, entry.file.path), None)
            if existing is None:
                assert entry.file.language is not None
                analysis = (
                    self._cocoindex_analyzer.analyze(generation_id, entry.file.path, entry.content)
                    if cocoindex_profile
                    else self._analyzers[entry.file.language].analyze(
                        generation_id, entry.file.path, entry.content
                    )
                )
                cache_writes[(entry.file.blob_digest, entry.file.path)] = analysis
                analyzed += 1
            else:
                analysis = rebind_structural_analysis_v1(existing, generation_id)
                reused += 1
            analyses[entry.file.path] = analysis
        del cached
        # Analysis is complete; hashing and publication only consume file metadata.
        # Drop both the inventory's raw bytes and the loop's last content owner.
        if inventory:
            del entry
        inventory = tuple(CodeInventoryEntryV1(file=item.file, content=None) for item in inventory)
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
        enrichment_eligible = (
            sum(
                entry.file.language in self._cocoindex_analyzer.symbol_enrichment_languages
                for entry in inventory
                if not entry.file.excluded
            )
            if cocoindex_profile
            else None
        )
        enrichment_failed = (
            sum(bool(analysis.enrichment_error_digests) for analysis in analyses.values())
            if cocoindex_profile
            else None
        )
        enrichment_completed = (
            enrichment_eligible - enrichment_failed
            if enrichment_eligible is not None and enrichment_failed is not None
            else None
        )
        enrichment_errors = tuple(
            sorted(
                {
                    digest
                    for analysis in analyses.values()
                    for digest in analysis.enrichment_error_digests
                }
            )
        )
        chunks = tuple(item for path in sorted(analyses) for item in analyses[path].chunks)
        symbols = tuple(item for path in sorted(analyses) for item in analyses[path].symbols)
        structural_edges = tuple(item for path in sorted(analyses) for item in analyses[path].edges)
        if scip_import is not None:
            scip_import = _validated_scip_import(
                scip_import,
                generation_id=generation_id,
                paths=set(analyses),
                symbols=symbols,
            )
        scip_edges = () if scip_import is None else scip_import.edges
        dependency_edges = () if dependency_analysis is None else dependency_analysis.edges
        edges = (*structural_edges, *scip_edges, *dependency_edges)
        scip_value: dict[str, object] | None = (
            None
            if scip_import is None
            else {
                "index_digest": scip_import.index_digest,
                "references": [item.model_dump(mode="json") for item in scip_import.references],
                "edges": [item.model_dump(mode="json") for item in scip_import.edges],
            }
        )
        dependency_value: dict[str, object] | None = (
            None
            if dependency_analysis is None
            else {
                "documents": dependency_analysis.document_count,
                "declarations": [
                    {"path": item.path, "external_locator": item.external_locator}
                    for item in dependency_analysis.declarations
                ],
                "ignored_references": dependency_analysis.ignored_reference_count,
                "edges": [item.model_dump(mode="json") for item in dependency_analysis.edges],
            }
        )
        graph_digest = _canonical_graph_digest(
            identity=identity,
            inventory=inventory,
            analyses=analyses,
            scip=scip_value,
            dependencies=dependency_value,
        )
        # Retain existing frozen chunks, not a second whole-repository text copy.
        # Materialize the exact canonical input only for the bounded model batch.
        embedding_inputs = (
            {derive_code_embedding_input_digest_v1(chunk): chunk for chunk in chunks}
            if embedding_enabled
            else {}
        )
        cached_embeddings: set[str] = set()
        if embedding_enabled and embedding_inputs:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT input_digest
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
            cached_embeddings = {str(row[0]) for row in rows}
        embedding_digest_by_chunk = tuple(
            derive_code_embedding_input_digest_v1(chunk) for chunk in chunks
        )
        chunks_by_embedding_digest = Counter(embedding_digest_by_chunk)
        reused_embedding_chunks = sum(
            chunks_by_embedding_digest[digest] for digest in cached_embeddings
        )
        if embedding_progress is not None:
            embedding_progress(len(chunks), reused_embedding_chunks, reused_embedding_chunks)
        missing_digests = tuple(sorted(set(embedding_inputs) - set(cached_embeddings)))
        new_embeddings: set[str] = set()
        completed_embedding_chunks = reused_embedding_chunks
        if missing_digests:
            assert embedding_model is not None
            for offset in range(0, len(missing_digests), _EMBEDDING_BATCH_SIZE_V1):
                check_continue()
                batch_digests = missing_digests[offset : offset + _EMBEDDING_BATCH_SIZE_V1]
                vectors = _validated_embedding_vectors(
                    embedding_model,
                    tuple(
                        canonical_code_embedding_input_bytes_v1(embedding_inputs[digest]).decode(
                            "utf-8"
                        )
                        for digest in batch_digests
                    ),
                )
                batch_embeddings = dict(zip(batch_digests, vectors, strict=True))
                self._checkpoint_embedding_cache(
                    tenant_id=str(identity.tenant_id),
                    model_digest=identity.embedding_model_digest,
                    values=batch_embeddings,
                )
                new_embeddings.update(batch_digests)
                completed_embedding_chunks += sum(
                    chunks_by_embedding_digest[digest] for digest in batch_digests
                )
                if embedding_progress is not None:
                    embedding_progress(
                        len(chunks), reused_embedding_chunks, completed_embedding_chunks
                    )
                check_continue()
        all_embeddings = cached_embeddings | new_embeddings
        receipt = CodeIndexBuildReceiptV1(
            generation_id=generation_id,
            status=(
                "current" if identity.branch_role == "default" and promote_default else "ready"
            ),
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
            extraction_profile=(
                "cocoindex_core_v1" if cocoindex_profile else "owned_tree_sitter_v1"
            ),
            syntax_diagnostics_available=not cocoindex_profile,
            symbol_enrichment_eligible_files=enrichment_eligible,
            symbol_enrichment_completed_files=enrichment_completed,
            symbol_enrichment_failed_files=enrichment_failed,
            symbol_enrichment_error_digests=enrichment_errors,
            tree_sitter_complete=failed == 0,
            scip_enabled=scip_enabled,
            scip_complete=scip_enabled,
            scip_lint_clean=scip_import is not None and scip_import.lint_clean,
            scip_index_digest=None if scip_import is None else scip_import.index_digest,
            scip_document_count=0 if scip_import is None else scip_import.document_count,
            scip_definition_count=0 if scip_import is None else scip_import.definition_count,
            scip_mapped_definitions=(
                0 if scip_import is None else scip_import.mapped_definition_count
            ),
            scip_reference_count=0 if scip_import is None else scip_import.reference_count,
            scip_resolved_references=(
                0 if scip_import is None else scip_import.resolved_reference_count
            ),
            scip_unresolved_references=(
                0 if scip_import is None else scip_import.unresolved_reference_count
            ),
            dependency_enabled=dependency_enabled,
            dependency_complete=dependency_enabled,
            dependency_document_count=(
                0 if dependency_analysis is None else dependency_analysis.document_count
            ),
            dependency_declaration_count=(
                0 if dependency_analysis is None else len(dependency_analysis.declarations)
            ),
            dependency_mapped_declarations=(
                0 if dependency_analysis is None else dependency_analysis.mapped_declaration_count
            ),
            dependency_unmapped_declarations=(
                0 if dependency_analysis is None else dependency_analysis.unmapped_declaration_count
            ),
            dependency_ignored_references=(
                0 if dependency_analysis is None else dependency_analysis.ignored_reference_count
            ),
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
            current_authority = check_continue()
            if identity.branch_role == "default" and promote_default:
                current_head = connection.execute(
                    """
                    SELECT current_generation_id
                    FROM retrieval.code_repository_heads
                    WHERE tenant_id = %s AND source_instance_id = %s
                      AND provider_repository_id = %s
                    FOR UPDATE
                    """,
                    (
                        str(identity.tenant_id),
                        str(identity.source_instance_id),
                        identity.provider_repository_id,
                    ),
                ).fetchone()
                actual_head = None if current_head is None else str(current_head[0])
                if (
                    expected_current_generation_id is not _UNFENCED_HEAD
                    and actual_head != expected_current_generation_id
                ):
                    raise CodeIndexGenerationSuperseded(
                        "code-index Repository head changed before promotion"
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
            self._insert_analyses(
                connection,
                str(identity.tenant_id),
                cache_writes,
                analyzer_policy_digest,
                now,
            )
            self._insert_graph(connection, str(identity.tenant_id), chunks, symbols, edges)
            if scip_import is not None:
                self._insert_references(connection, str(identity.tenant_id), scip_import.references)
            if embedding_enabled:
                assert identity.embedding_model_digest is not None
                self._insert_embeddings(
                    connection,
                    str(identity.tenant_id),
                    identity.embedding_model_digest,
                    chunks,
                )
            if fault is not None:
                fault("after_stage")
            current_authority = check_continue()
            if fault is not None:
                fault("before_promote")
            if identity.branch_role == "default" and promote_default:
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
                        current_authority.connector_installation_id,
                        identity.installation_generation,
                        generation_id,
                        now,
                    ),
                )
            else:
                connection.execute(
                    """
                    UPDATE retrieval.code_index_generations
                    SET status = 'ready'
                    WHERE tenant_id = %s AND generation_id = %s AND status = 'building'
                    """,
                    (str(identity.tenant_id), generation_id),
                )
        return receipt

    def restore_default_generation(
        self,
        identity: CodeIndexGenerationIdentityV1,
        *,
        authority: CodeIndexAuthorityV1,
        expected_current_generation_id: str,
    ) -> None:
        """Repoint a freshly witnessed branch revert to its immutable completed graph."""
        identity = _validated_identity(identity)
        authority = _validated_authority(authority)
        _assert_build_authority(identity, authority)
        if identity.branch_role != "default":
            raise ValueError("only reviewed default generations can restore a Repository head")
        generation_id = derive_code_index_generation_id_v1(identity)
        with self._connect() as c, c.transaction():
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (
                    f"fyralis-code-index-v1:{identity.tenant_id}:"
                    f"{identity.source_instance_id}:{identity.provider_repository_id}",
                ),
            )
            head = c.execute(
                """SELECT current_generation_id FROM retrieval.code_repository_heads
                WHERE tenant_id=%s AND source_instance_id=%s AND provider_repository_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s AND visible
                FOR UPDATE""",
                (
                    identity.tenant_id,
                    identity.source_instance_id,
                    identity.provider_repository_id,
                    authority.connector_installation_id,
                    identity.installation_generation,
                ),
            ).fetchone()
            if head is None or head[0] != expected_current_generation_id:
                raise CodeIndexGenerationSuperseded("Repository head changed before branch restore")
            row = c.execute(
                """SELECT identity,status,connector_installation_id
                FROM retrieval.code_index_generations
                WHERE tenant_id=%s AND generation_id=%s FOR UPDATE""",
                (identity.tenant_id, generation_id),
            ).fetchone()
            if (
                row is None
                or row[1] not in {"retired", "current", "ready"}
                or row[2] != authority.connector_installation_id
                or CodeIndexGenerationIdentityV1.model_validate_json(json.dumps(row[0])) != identity
            ):
                raise PermissionError("branch restore requires an exact completed authorized graph")
            now = self._clock.now()
            c.execute(
                """UPDATE retrieval.code_index_generations SET status='retired'
                WHERE tenant_id=%s AND source_instance_id=%s AND provider_repository_id=%s
                  AND status='current'""",
                (identity.tenant_id, identity.source_instance_id, identity.provider_repository_id),
            )
            c.execute(
                """UPDATE retrieval.code_index_generations SET status='current',promoted_at=%s
                WHERE tenant_id=%s AND generation_id=%s""",
                (now, identity.tenant_id, generation_id),
            )
            c.execute(
                """UPDATE retrieval.code_repository_heads SET current_generation_id=%s,updated_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s AND provider_repository_id=%s""",
                (
                    generation_id,
                    now,
                    identity.tenant_id,
                    identity.source_instance_id,
                    identity.provider_repository_id,
                ),
            )

    def promote_default_generations(
        self,
        identities: tuple[CodeIndexGenerationIdentityV1, ...],
        *,
        authority: CodeIndexAuthorityV1,
    ) -> None:
        if type(identities) is not tuple or not identities:
            raise TypeError("default generation promotion requires a nonempty exact tuple")
        identities = tuple(_validated_identity(item) for item in identities)
        authority = _validated_authority(authority)
        repository_ids = tuple(item.provider_repository_id for item in identities)
        if repository_ids != tuple(sorted(set(repository_ids))):
            raise ValueError("default generation promotion Repositories must be unique and sorted")
        for identity in identities:
            if identity.branch_role != "default":
                raise ValueError(
                    "only default code generations can be promoted as Repository heads"
                )
            _assert_build_authority(identity, authority)

        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            for identity in identities:
                connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                    (
                        f"fyralis-code-index-v1:{identity.tenant_id}:"
                        f"{identity.source_instance_id}:{identity.provider_repository_id}",
                    ),
                )
            rows = connection.execute(
                """
                SELECT generation_id, provider_repository_id, connector_installation_id,
                       installation_generation, source_instance_id, identity, status
                FROM retrieval.code_index_generations
                WHERE tenant_id = %s AND generation_id = ANY(%s::text[])
                ORDER BY provider_repository_id
                FOR UPDATE
                """,
                (
                    str(authority.tenant_id),
                    [derive_code_index_generation_id_v1(item) for item in identities],
                ),
            ).fetchall()
            if len(rows) != len(identities):
                raise CodeIndexIntegrityError("default generation promotion is missing staged data")
            for row, identity in zip(rows, identities, strict=True):
                stored_identity = CodeIndexGenerationIdentityV1.model_validate(row[5], strict=True)
                if (
                    str(row[0]) != derive_code_index_generation_id_v1(identity)
                    or int(row[1]) != identity.provider_repository_id
                    or str(row[2]) != authority.connector_installation_id
                    or int(row[3]) != authority.installation_generation
                    or str(row[4]) != str(authority.source_instance_id)
                    or stored_identity != identity
                    or str(row[6]) not in {"ready", "current"}
                ):
                    raise PermissionError(
                        "default generation promotion does not match current authority"
                    )

            connection.execute(
                """
                UPDATE retrieval.code_index_generations
                SET status = 'retired'
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND provider_repository_id = ANY(%s::bigint[]) AND status = 'current'
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    list(repository_ids),
                ),
            )
            for identity in identities:
                generation_id = derive_code_index_generation_id_v1(identity)
                connection.execute(
                    """
                    UPDATE retrieval.code_index_generations
                    SET status = 'current', promoted_at = %s
                    WHERE tenant_id = %s AND generation_id = %s AND status IN ('ready', 'retired')
                    """,
                    (now, str(authority.tenant_id), generation_id),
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
                        str(authority.tenant_id),
                        str(authority.source_instance_id),
                        identity.provider_repository_id,
                        authority.connector_installation_id,
                        authority.installation_generation,
                        generation_id,
                        now,
                    ),
                )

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
        values: dict[tuple[str, str], StructuralAnalysisV1],
        analyzer_policy_digest: str,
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
                    analyzer_policy_digest,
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
    def _insert_embedding_cache(
        connection: Connection[Any],
        tenant_id: str,
        model_digest: str,
        values: dict[str, tuple[float, ...]],
        now: object,
    ) -> None:
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_embedding_cache (
                tenant_id, embedding_model_digest, input_digest,
                dimensions, embedding, created_at
            ) VALUES (%s, %s, %s, %s, %s::public.vector, %s)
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
                for input_digest, vector in sorted(values.items())
            ],
        )

    def _checkpoint_embedding_cache(
        self,
        *,
        tenant_id: str,
        model_digest: str | None,
        values: dict[str, tuple[float, ...]],
    ) -> None:
        if model_digest is None:
            raise ValueError("embedding checkpoint requires a model digest")
        with self._connect() as connection, connection.transaction():
            self._insert_embedding_cache(
                connection,
                tenant_id,
                model_digest,
                values,
                self._clock.now(),
            )

    @staticmethod
    def _insert_embeddings(
        connection: Connection[Any],
        tenant_id: str,
        model_digest: str,
        chunks: tuple[CodeChunkV1, ...],
    ) -> None:
        # Every model batch is already checkpointed. Copy vectors inside PostgreSQL
        # instead of retaining the repository's entire vector matrix in Python.
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_chunk_embeddings (
                tenant_id, generation_id, chunk_id, embedding_model_digest,
                input_digest, embedding
            ) SELECT %s, %s, %s, %s, cache.input_digest, cache.embedding
              FROM retrieval.code_embedding_cache cache
              WHERE cache.tenant_id=%s AND cache.embedding_model_digest=%s
                AND cache.input_digest=%s
            """,
            (
                (
                    tenant_id,
                    chunk.generation_id,
                    chunk.chunk_id,
                    model_digest,
                    tenant_id,
                    model_digest,
                    derive_code_embedding_input_digest_v1(chunk),
                )
                for chunk in chunks
            ),
        )
        if chunks:
            count = connection.execute(
                """SELECT count(*) FROM retrieval.code_chunk_embeddings
                WHERE tenant_id=%s AND generation_id=%s AND embedding_model_digest=%s""",
                (tenant_id, chunks[0].generation_id, model_digest),
            ).fetchone()
            if count is None or count[0] != len(chunks):
                raise CodeIndexIntegrityError("code vector cache did not cover every chunk")

    @staticmethod
    def _insert_references(
        connection: Connection[Any],
        tenant_id: str,
        references: tuple[CodeReferenceV1, ...],
    ) -> None:
        connection.cursor().executemany(
            """
            INSERT INTO retrieval.code_references (
                tenant_id, generation_id, reference_id, path,
                start_line, start_character, end_line, end_character,
                position_encoding, symbol_locator, source_kind, source_key,
                target_kind, target_key, unresolved_target_locator,
                authority, producer, producer_version
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            """,
            [
                (
                    tenant_id,
                    item.generation_id,
                    item.reference_id,
                    item.path,
                    item.start_line,
                    item.start_character,
                    item.end_line,
                    item.end_character,
                    item.position_encoding,
                    item.symbol_locator,
                    item.source.node_kind.value,
                    item.source.node_key,
                    None if item.target is None else item.target.node_kind.value,
                    None if item.target is None else item.target.node_key,
                    item.unresolved_target_locator,
                    item.authority.value,
                    item.producer,
                    item.producer_version,
                )
                for item in references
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

    def read_file_contexts(
        self,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        paths: tuple[str, ...],
        authority: CodeIndexAuthorityV1,
        per_file_chunk_limit: int,
        total_chunk_limit: int,
    ) -> tuple[CodeFileContextV1, ...]:
        if (
            not 1 <= len(paths) <= 100
            or tuple(sorted(paths)) != paths
            or len(paths) != len(set(paths))
            or not 1 <= per_file_chunk_limit <= 10
            or not 1 <= total_chunk_limit <= 100
        ):
            raise ValueError("code file retrieval paths and limits must be bounded")
        authority = _validated_authority(authority)
        if not authority.active:
            raise PermissionError("code file retrieval requires the exact current generation")
        with self._connect() as connection:
            authorized = connection.execute(
                """
                SELECT generation.generation_id
                FROM retrieval.code_repository_heads AS head
                JOIN retrieval.code_index_generations AS generation
                  ON generation.tenant_id = head.tenant_id
                 AND generation.generation_id = head.current_generation_id
                WHERE head.tenant_id = %s AND head.source_instance_id = %s
                  AND head.visible
                  AND head.connector_installation_id = %s
                  AND head.installation_generation = %s
                  AND head.provider_repository_id = %s
                  AND head.provider_repository_id = ANY(%s::bigint[])
                  AND head.current_generation_id = %s
                  AND generation.repository_commit_sha = %s
                  AND generation.status = 'current'
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    provider_repository_id,
                    list(authority.allowed_repository_ids),
                    generation_id,
                    repository_commit_sha,
                ),
            ).fetchone()
            if authorized is None:
                raise PermissionError("code file retrieval requires the exact current generation")
            file_rows = connection.execute(
                """
                SELECT file.path, file.blob_digest, file.language, file.byte_size,
                       file.excluded, file.exclusion_reason, count(chunk.chunk_id)
                FROM retrieval.code_generation_files AS file
                LEFT JOIN retrieval.code_chunks AS chunk
                  ON chunk.tenant_id = file.tenant_id
                 AND chunk.generation_id = file.generation_id
                 AND chunk.path = file.path
                WHERE file.tenant_id = %s AND file.generation_id = %s
                  AND file.path = ANY(%s::text[])
                GROUP BY file.path, file.blob_digest, file.language, file.byte_size,
                         file.excluded, file.exclusion_reason
                ORDER BY file.path
                """,
                (str(authority.tenant_id), generation_id, list(paths)),
            ).fetchall()
            actual_paths = tuple(str(row[0]) for row in file_rows)
            if actual_paths != paths:
                missing = sorted(set(paths) - set(actual_paths))
                raise CodeIndexIntegrityError(
                    "exact code generation is missing requested paths: " + ", ".join(missing)
                )
            chunk_rows = connection.execute(
                """
                WITH ranked AS (
                    SELECT chunk.path, chunk.chunk_id, chunk.start_line, chunk.end_line,
                           left(chunk.text, 20000) AS text,
                           row_number() OVER (
                               PARTITION BY chunk.path
                               ORDER BY chunk.start_line, chunk.end_line, chunk.chunk_id
                           ) AS position
                    FROM retrieval.code_chunks AS chunk
                    WHERE chunk.tenant_id = %s AND chunk.generation_id = %s
                      AND chunk.path = ANY(%s::text[])
                )
                SELECT path, chunk_id, start_line, end_line, text
                FROM ranked
                WHERE position <= %s
                ORDER BY path, start_line, end_line, chunk_id
                LIMIT %s
                """,
                (
                    str(authority.tenant_id),
                    generation_id,
                    list(paths),
                    per_file_chunk_limit,
                    total_chunk_limit,
                ),
            ).fetchall()

        hits_by_path: dict[str, list[CodeSearchHitV1]] = {path: [] for path in paths}
        for row in chunk_rows:
            path = str(row[0])
            hits_by_path[path].append(
                CodeSearchHitV1(
                    hit_kind="chunk",
                    node_key=str(row[1]),
                    generation_id=generation_id,
                    provider_repository_id=provider_repository_id,
                    repository_commit_sha=repository_commit_sha,
                    path=path,
                    start_line=int(row[2]),
                    end_line=int(row[3]),
                    qualified_name=None,
                    text=str(row[4]),
                )
            )
        contexts = []
        for row in file_rows:
            path = str(row[0])
            excluded = bool(row[4])
            if excluded and int(row[6]) != 0:
                raise CodeIndexIntegrityError("excluded code file unexpectedly contains chunks")
            chunks = tuple(hits_by_path[path])
            available = 0 if excluded else int(row[6])
            contexts.append(
                CodeFileContextV1(
                    generation_id=generation_id,
                    provider_repository_id=provider_repository_id,
                    repository_commit_sha=repository_commit_sha,
                    path=path,
                    blob_digest=str(row[1]),
                    language=None if row[2] is None else str(row[2]),
                    byte_size=int(row[3]),
                    excluded=excluded,
                    exclusion_reason=None if row[5] is None else str(row[5]),
                    available_chunk_count=available,
                    chunks=chunks,
                    chunks_truncated=len(chunks) < available,
                )
            )
        return tuple(contexts)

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
                  AND (
                    setweight(
                      to_tsvector('simple', translate(chunk.path, '/_.-', '    ')), 'A'
                    ) || setweight(to_tsvector('simple', chunk.text), 'B')
                  ) @@ plainto_tsquery('simple', %s)
                ORDER BY (
                    to_tsvector('simple', translate(chunk.path, '/_.-', '    '))
                    @@ plainto_tsquery('simple', %s)
                ) DESC,
                CASE
                  WHEN chunk.path LIKE 'src/%%' THEN 0
                  WHEN chunk.path LIKE 'scripts/%%' THEN 1
                  WHEN chunk.path LIKE 'tests/%%' THEN 2
                  WHEN chunk.path LIKE 'benchmarks/%%' THEN 3
                  ELSE 4
                END,
                ts_rank_cd(
                    setweight(
                      to_tsvector('simple', translate(chunk.path, '/_.-', '    ')), 'A'
                    ) || setweight(to_tsvector('simple', chunk.text), 'B'),
                    plainto_tsquery('simple', %s)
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

    def search_lexical_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        if not query.strip() or len(query) > 512 or not 1 <= limit <= 50:
            raise ValueError("explicit code snapshot query and limit must be bounded")
        for paths in (include_paths, exclude_paths):
            if (
                len(paths) > 3000
                or paths != tuple(sorted(set(paths)))
                or any(
                    not path
                    or path.startswith("/")
                    or "\\" in path
                    or any(part in {"", ".", ".."} for part in path.split("/"))
                    for path in paths
                )
            ):
                raise ValueError("explicit code snapshot paths must be bounded and canonical")
        if set(include_paths).intersection(exclude_paths):
            raise ValueError("explicit code snapshot path constraints cannot overlap")
        authority = _validated_authority(authority)
        if not authority.active or provider_repository_id not in authority.allowed_repository_ids:
            raise PermissionError("explicit code snapshot is not authorized")
        with self._connect() as connection:
            self._authorize_explicit_snapshot(
                connection,
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                include_paths=include_paths,
                exclude_paths=exclude_paths,
                authority=authority,
            )
            rows = connection.execute(
                """SELECT chunk.path, chunk.start_line, chunk.end_line,
                          left(chunk.text, 20000), chunk.chunk_id
                   FROM retrieval.code_chunks chunk
                   WHERE chunk.tenant_id=%s AND chunk.generation_id=%s
                     AND (%s::text[] = '{}'::text[] OR chunk.path=ANY(%s::text[]))
                     AND NOT (chunk.path=ANY(%s::text[]))
                     AND (setweight(
                            to_tsvector('simple', translate(chunk.path, '/_.-', '    ')), 'A')
                          || setweight(to_tsvector('simple', chunk.text), 'B'))
                         @@ plainto_tsquery('simple', %s)
                   ORDER BY (
                     to_tsvector('simple', translate(chunk.path, '/_.-', '    '))
                     @@ plainto_tsquery('simple', %s)
                   ) DESC,
                   CASE
                     WHEN chunk.path LIKE 'src/%%' THEN 0
                     WHEN chunk.path LIKE 'scripts/%%' THEN 1
                     WHEN chunk.path LIKE 'tests/%%' THEN 2
                     WHEN chunk.path LIKE 'benchmarks/%%' THEN 3
                     ELSE 4
                   END,
                   ts_rank_cd(
                     setweight(
                       to_tsvector('simple', translate(chunk.path, '/_.-', '    ')), 'A')
                       || setweight(to_tsvector('simple', chunk.text), 'B'),
                     plainto_tsquery('simple', %s)
                   ) DESC, chunk.path, chunk.start_line, chunk.chunk_id LIMIT %s""",
                (
                    str(authority.tenant_id),
                    generation_id,
                    list(include_paths),
                    list(include_paths),
                    list(exclude_paths),
                    query,
                    query,
                    query,
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeSearchHitV1(
                hit_kind="chunk",
                node_key=str(row[4]),
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                path=str(row[0]),
                start_line=int(row[1]),
                end_line=int(row[2]),
                qualified_name=None,
                text=str(row[3]),
            )
            for row in rows
        )

    @staticmethod
    def _authorize_explicit_snapshot(
        connection: Connection[Any],
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        authority: CodeIndexAuthorityV1,
    ) -> None:
        scope = (
            str(authority.tenant_id),
            str(authority.source_instance_id),
            authority.connector_installation_id,
            authority.installation_generation,
            provider_repository_id,
            generation_id,
            repository_commit_sha,
        )
        snapshot = connection.execute(
            """SELECT identity->>'branch_role',status FROM retrieval.code_index_generations
               WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                 AND installation_generation=%s AND provider_repository_id=%s
                 AND generation_id=%s AND repository_commit_sha=%s""",
            scope,
        ).fetchone()
        if snapshot is None:
            raise PermissionError("explicit code snapshot is not authorized")
        role, status = snapshot
        if role == "default" and status == "current":
            if include_paths:
                raise PermissionError("default snapshot cannot use overlay include paths")
            locked = connection.execute(
                """SELECT 1 FROM retrieval.code_repository_heads
                   WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                     AND installation_generation=%s AND provider_repository_id=%s
                     AND current_generation_id=%s AND visible FOR SHARE""",
                scope[:-1],
            ).fetchone()
        elif role == "pull_request_base" and status == "ready":
            if include_paths:
                raise PermissionError("pull base cannot use overlay include paths")
            locked = connection.execute(
                """SELECT 1 FROM retrieval.code_pull_overlays overlay
                   JOIN retrieval.code_index_generations head
                     ON head.tenant_id=overlay.tenant_id
                    AND head.generation_id=overlay.head_generation_id
                    AND head.source_instance_id=overlay.source_instance_id
                    AND head.connector_installation_id=overlay.connector_installation_id
                    AND head.installation_generation=overlay.installation_generation
                    AND head.provider_repository_id=overlay.provider_repository_id
                    AND head.repository_commit_sha=overlay.head_commit_sha
                    AND head.identity->>'branch_role'='pull_request_head_overlay'
                    AND head.status='ready'
                   WHERE overlay.tenant_id=%s AND overlay.source_instance_id=%s
                     AND overlay.connector_installation_id=%s AND overlay.installation_generation=%s
                     AND overlay.provider_repository_id=%s AND overlay.base_generation_id=%s
                     AND overlay.base_commit_sha=%s AND overlay.active
                   FOR SHARE OF overlay""",
                scope,
            ).fetchone()
        elif role == "pull_request_head_overlay" and status == "ready":
            overlay = connection.execute(
                """SELECT overlay.changed_paths FROM retrieval.code_pull_overlays overlay
                   JOIN retrieval.code_index_generations base
                     ON base.tenant_id=overlay.tenant_id
                    AND base.generation_id=overlay.base_generation_id
                    AND base.source_instance_id=overlay.source_instance_id
                    AND base.connector_installation_id=overlay.connector_installation_id
                    AND base.installation_generation=overlay.installation_generation
                    AND base.provider_repository_id=overlay.provider_repository_id
                    AND base.repository_commit_sha=overlay.base_commit_sha
                   WHERE overlay.tenant_id=%s AND overlay.source_instance_id=%s
                     AND overlay.connector_installation_id=%s AND overlay.installation_generation=%s
                     AND overlay.provider_repository_id=%s AND overlay.head_generation_id=%s
                     AND overlay.head_commit_sha=%s AND overlay.active
                     AND ((base.status='ready'
                           AND base.identity->>'branch_role'='pull_request_base') OR
                          (base.status='current' AND base.identity->>'branch_role'='default'
                           AND EXISTS (SELECT 1 FROM retrieval.code_repository_heads h
                             WHERE h.tenant_id=base.tenant_id
                               AND h.source_instance_id=base.source_instance_id
                               AND h.connector_installation_id=base.connector_installation_id
                               AND h.installation_generation=base.installation_generation
                               AND h.provider_repository_id=base.provider_repository_id
                               AND h.current_generation_id=base.generation_id AND h.visible)))
                   FOR SHARE OF overlay""",
                scope,
            ).fetchone()
            if overlay is None:
                raise PermissionError("explicit code snapshot is not authorized")
            if not include_paths or exclude_paths or not set(include_paths).issubset(overlay[0]):
                raise PermissionError("overlay snapshot paths exceed active registration")
            locked = overlay
        else:
            locked = None
        if locked is None:
            raise PermissionError("explicit code snapshot is not authorized")

    def search_exact_symbol_chunks_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        if not query.strip() or len(query) > 512 or not 1 <= limit <= 50:
            raise ValueError("explicit symbol query and limit must be bounded")
        for paths in (include_paths, exclude_paths):
            if (
                len(paths) > 3000
                or paths != tuple(sorted(set(paths)))
                or any(
                    not path
                    or path.startswith("/")
                    or "\\" in path
                    or any(part in {"", ".", ".."} for part in path.split("/"))
                    for path in paths
                )
            ):
                raise ValueError("explicit symbol paths must be bounded and canonical")
        if set(include_paths).intersection(exclude_paths):
            raise ValueError("explicit symbol path constraints cannot overlap")
        authority = _validated_authority(authority)
        if not authority.active or provider_repository_id not in authority.allowed_repository_ids:
            raise PermissionError("explicit code snapshot is not authorized")
        with self._connect() as connection:
            self._authorize_explicit_snapshot(
                connection,
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                include_paths=include_paths,
                exclude_paths=exclude_paths,
                authority=authority,
            )
            rows = connection.execute(
                """SELECT DISTINCT chunk.path, chunk.start_line, chunk.end_line,
                          left(chunk.text, 20000), chunk.chunk_id
                   FROM retrieval.code_symbols symbol
                   JOIN retrieval.code_chunks chunk
                     ON chunk.tenant_id=symbol.tenant_id
                    AND chunk.generation_id=symbol.generation_id
                    AND chunk.path=symbol.path
                    AND chunk.start_line <= symbol.end_line
                    AND chunk.end_line >= symbol.start_line
                   WHERE symbol.tenant_id=%s AND symbol.generation_id=%s
                     AND (%s::text[] = '{}'::text[] OR symbol.path=ANY(%s::text[]))
                     AND NOT (symbol.path=ANY(%s::text[]))
                     AND (
                       symbol.qualified_name=%s
                       OR right(symbol.qualified_name, length(%s) + 1)='.' || %s
                       OR right(symbol.qualified_name, length(%s) + 2)='::' || %s)
                   ORDER BY chunk.path, chunk.start_line, chunk.end_line, chunk.chunk_id
                   LIMIT %s""",
                (
                    str(authority.tenant_id),
                    generation_id,
                    list(include_paths),
                    list(include_paths),
                    list(exclude_paths),
                    query,
                    query,
                    query,
                    query,
                    query,
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeSearchHitV1(
                hit_kind="chunk",
                node_key=str(row[4]),
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                path=str(row[0]),
                start_line=int(row[1]),
                end_line=int(row[2]),
                qualified_name=None,
                text=str(row[3]),
            )
            for row in rows
        )

    def expand_structural_snapshot(
        self,
        node: CodeNodeReferenceV1,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeEdgeV1, ...]:
        """Expand one node in an exact authorized default or PR-head snapshot."""
        if type(node) is not CodeNodeReferenceV1:
            raise TypeError("explicit graph expansion requires an exact node reference")
        node = CodeNodeReferenceV1.model_validate(node.model_dump(mode="python"), strict=True)
        if node.node_kind is not CodeNodeKindV1.CHUNK:
            raise ValueError("explicit structural expansion requires a chunk node")
        if not 1 <= limit <= 100:
            raise ValueError("explicit graph expansion limit must be bounded")
        self._validate_explicit_paths(include_paths, exclude_paths)
        authority = _validated_authority(authority)
        if not authority.active or provider_repository_id not in authority.allowed_repository_ids:
            raise PermissionError("explicit code snapshot is not authorized")
        with self._connect() as connection:
            self._authorize_explicit_snapshot(
                connection,
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                include_paths=include_paths,
                exclude_paths=exclude_paths,
                authority=authority,
            )
            seed = connection.execute(
                """SELECT 1 FROM retrieval.code_chunks
                     WHERE tenant_id=%s AND generation_id=%s AND chunk_id=%s
                       AND (%s::text[] = '{}'::text[] OR path=ANY(%s::text[]))
                       AND NOT (path=ANY(%s::text[]))""",
                (
                    str(authority.tenant_id),
                    generation_id,
                    node.node_key,
                    list(include_paths),
                    list(include_paths),
                    list(exclude_paths),
                ),
            ).fetchone()
            if seed is None:
                raise PermissionError("structural seed does not belong to explicit snapshot view")
            rows = connection.execute(
                """SELECT edge.edge_id, edge.source_kind, edge.source_key,
                          edge.relationship, edge.target_kind, edge.target_key,
                          edge.unresolved_target_locator, edge.authority,
                          edge.producer, edge.producer_version
                   FROM retrieval.code_edges edge
                   JOIN retrieval.code_chunks related
                     ON related.tenant_id=edge.tenant_id
                    AND related.generation_id=edge.generation_id
                    AND (
                      (edge.source_kind=%s AND edge.source_key=%s
                       AND edge.target_kind='chunk' AND related.chunk_id=edge.target_key)
                      OR
                      (edge.target_kind=%s AND edge.target_key=%s
                       AND edge.source_kind='chunk' AND related.chunk_id=edge.source_key))
                   WHERE edge.tenant_id=%s AND edge.generation_id=%s
                     AND (%s::text[] = '{}'::text[] OR related.path=ANY(%s::text[]))
                     AND NOT (related.path=ANY(%s::text[]))
                   ORDER BY edge.relationship, edge.edge_id LIMIT %s""",
                (
                    node.node_kind.value,
                    node.node_key,
                    node.node_kind.value,
                    node.node_key,
                    str(authority.tenant_id),
                    generation_id,
                    list(include_paths),
                    list(include_paths),
                    list(exclude_paths),
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeEdgeV1(
                generation_id=generation_id,
                edge_id=str(row[0]),
                source=CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1(str(row[1])), node_key=str(row[2])
                ),
                relationship=CodeEdgeRelationshipV1(str(row[3])),
                target=(
                    None
                    if row[5] is None
                    else CodeNodeReferenceV1(
                        node_kind=CodeNodeKindV1(str(row[4])), node_key=str(row[5])
                    )
                ),
                unresolved_target_locator=None if row[6] is None else str(row[6]),
                authority=CodeEdgeAuthorityV1(str(row[7])),
                producer=str(row[8]),
                producer_version=str(row[9]),
            )
            for row in rows
        )

    def hydrate_nodes_snapshot(
        self,
        nodes: tuple[CodeNodeReferenceV1, ...],
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        """Hydrate related nodes without leaving one explicit effective-view side."""
        if not 1 <= len(nodes) <= 24 or not 1 <= limit <= 24:
            raise ValueError("explicit node hydration inputs and limit must be bounded")
        if any(type(item) is not CodeNodeReferenceV1 for item in nodes):
            raise TypeError("explicit node hydration requires exact node references")
        nodes = tuple(
            CodeNodeReferenceV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in nodes
        )
        keys = tuple((item.node_kind.value, item.node_key) for item in nodes)
        if len(keys) != len(set(keys)) or any(
            item.node_kind not in {CodeNodeKindV1.CHUNK, CodeNodeKindV1.SYMBOL} for item in nodes
        ):
            raise ValueError("explicit node hydration requires unique chunk or symbol nodes")
        self._validate_explicit_paths(include_paths, exclude_paths)
        authority = _validated_authority(authority)
        if not authority.active or provider_repository_id not in authority.allowed_repository_ids:
            raise PermissionError("explicit code snapshot is not authorized")
        chunk_ids = [item.node_key for item in nodes if item.node_kind is CodeNodeKindV1.CHUNK]
        symbol_ids = [item.node_key for item in nodes if item.node_kind is CodeNodeKindV1.SYMBOL]
        with self._connect() as connection:
            self._authorize_explicit_snapshot(
                connection,
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                include_paths=include_paths,
                exclude_paths=exclude_paths,
                authority=authority,
            )
            rows = connection.execute(
                """WITH candidates AS (
                     SELECT chunk.path, chunk.start_line, chunk.end_line,
                            left(chunk.text, 20000) AS text, chunk.chunk_id, 0 AS priority
                     FROM retrieval.code_chunks chunk
                     WHERE chunk.tenant_id=%s AND chunk.generation_id=%s
                       AND chunk.chunk_id=ANY(%s::text[])
                     UNION ALL
                     SELECT chunk.path, chunk.start_line, chunk.end_line,
                            left(chunk.text, 20000), chunk.chunk_id, 1
                     FROM retrieval.code_symbols symbol
                     JOIN retrieval.code_chunks chunk
                       ON chunk.tenant_id=symbol.tenant_id
                      AND chunk.generation_id=symbol.generation_id
                      AND chunk.path=symbol.path
                      AND chunk.start_line <= symbol.end_line
                      AND chunk.end_line >= symbol.start_line
                     WHERE symbol.tenant_id=%s AND symbol.generation_id=%s
                       AND symbol.symbol_id=ANY(%s::text[])
                   ), unique_hits AS (
                     SELECT DISTINCT ON (chunk_id) path, start_line, end_line, text, chunk_id
                     FROM candidates
                     WHERE (%s::text[] = '{}'::text[] OR path=ANY(%s::text[]))
                       AND NOT (path=ANY(%s::text[]))
                     ORDER BY chunk_id, priority
                   )
                   SELECT path, start_line, end_line, text, chunk_id FROM unique_hits
                   ORDER BY path, start_line, end_line, chunk_id LIMIT %s""",
                (
                    str(authority.tenant_id),
                    generation_id,
                    chunk_ids,
                    str(authority.tenant_id),
                    generation_id,
                    symbol_ids,
                    list(include_paths),
                    list(include_paths),
                    list(exclude_paths),
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeSearchHitV1(
                hit_kind="chunk",
                node_key=str(row[4]),
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                path=str(row[0]),
                start_line=int(row[1]),
                end_line=int(row[2]),
                qualified_name=None,
                text=str(row[3]),
            )
            for row in rows
        )

    @staticmethod
    def _validate_explicit_paths(
        include_paths: tuple[str, ...], exclude_paths: tuple[str, ...]
    ) -> None:
        for paths in (include_paths, exclude_paths):
            if (
                len(paths) > 3000
                or paths != tuple(sorted(set(paths)))
                or any(
                    not path
                    or path.startswith("/")
                    or "\\" in path
                    or any(part in {"", ".", ".."} for part in path.split("/"))
                    for path in paths
                )
            ):
                raise ValueError("explicit code snapshot paths must be bounded and canonical")
        if set(include_paths).intersection(exclude_paths):
            raise ValueError("explicit code snapshot path constraints cannot overlap")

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
                    OR right(symbol.qualified_name, length(%s) + 2) = '::' || %s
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

    def hydrate_symbols(
        self,
        symbols: tuple[CodeSearchHitV1, ...],
        *,
        authority: CodeIndexAuthorityV1,
        per_symbol_chunk_limit: int,
        total_chunk_limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        """Return actual overlapping source chunks for exact current symbol hits."""
        if (
            not 1 <= len(symbols) <= 24
            or not 1 <= per_symbol_chunk_limit <= 4
            or not 1 <= total_chunk_limit <= 48
        ):
            raise ValueError("code symbol hydration inputs and limits must be bounded")
        if any(type(item) is not CodeSearchHitV1 or item.hit_kind != "symbol" for item in symbols):
            raise TypeError("code symbol hydration requires exact symbol hits")
        keys = tuple((item.generation_id, item.node_key) for item in symbols)
        if len(keys) != len(set(keys)):
            raise ValueError("code symbol hydration inputs must be unique")
        authority = _validated_authority(authority)
        if not authority.active:
            return ()
        symbol_ids = [item.node_key for item in symbols]
        with self._connect() as connection:
            authorized_rows = connection.execute(
                """
                SELECT symbol.symbol_id, generation.generation_id,
                       generation.provider_repository_id, generation.repository_commit_sha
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
                  AND symbol.symbol_id = ANY(%s::text[])
                ORDER BY symbol.symbol_id
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    symbol_ids,
                ),
            ).fetchall()
            authorized = {
                (str(row[1]), str(row[0])): (int(row[2]), str(row[3])) for row in authorized_rows
            }
            expected = {
                (item.generation_id, item.node_key): (
                    item.provider_repository_id,
                    item.repository_commit_sha,
                )
                for item in symbols
            }
            if authorized != expected:
                raise PermissionError(
                    "code symbols are not in exact current authorized generations"
                )
            rows = connection.execute(
                """
                WITH ranked AS (
                    SELECT generation.generation_id,
                           generation.provider_repository_id,
                           generation.repository_commit_sha,
                           chunk.path, chunk.start_line, chunk.end_line,
                           left(chunk.text, 20000) AS text, chunk.chunk_id,
                           symbol.symbol_id,
                           row_number() OVER (
                               PARTITION BY symbol.symbol_id
                               ORDER BY chunk.start_line, chunk.end_line, chunk.chunk_id
                           ) AS position
                    FROM retrieval.code_repository_heads AS head
                    JOIN retrieval.code_index_generations AS generation
                      ON generation.tenant_id = head.tenant_id
                     AND generation.generation_id = head.current_generation_id
                    JOIN retrieval.code_symbols AS symbol
                      ON symbol.tenant_id = generation.tenant_id
                     AND symbol.generation_id = generation.generation_id
                    JOIN retrieval.code_chunks AS chunk
                      ON chunk.tenant_id = symbol.tenant_id
                     AND chunk.generation_id = symbol.generation_id
                     AND chunk.path = symbol.path
                     AND chunk.start_line <= symbol.end_line
                     AND chunk.end_line >= symbol.start_line
                    WHERE head.tenant_id = %s AND head.source_instance_id = %s
                      AND head.visible
                      AND head.connector_installation_id = %s
                      AND head.installation_generation = %s
                      AND head.provider_repository_id = ANY(%s::bigint[])
                      AND generation.status = 'current'
                      AND symbol.symbol_id = ANY(%s::text[])
                )
                SELECT generation_id, provider_repository_id, repository_commit_sha,
                       path, start_line, end_line, text, chunk_id, symbol_id
                FROM ranked
                WHERE position <= %s
                ORDER BY symbol_id, path, start_line, chunk_id
                LIMIT %s
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    symbol_ids,
                    per_symbol_chunk_limit,
                    total_chunk_limit,
                ),
            ).fetchall()
        unique: dict[tuple[str, str], CodeSearchHitV1] = {}
        for row in rows:
            hit = CodeSearchHitV1(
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
            unique.setdefault((hit.generation_id, hit.node_key), hit)
        return tuple(unique.values())

    def hydrate_nodes(
        self,
        nodes: tuple[CodeNodeReferenceV1, ...],
        *,
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        """Hydrate exact current chunk/symbol graph nodes into actual source chunks."""
        if not 1 <= len(nodes) <= 24 or not 1 <= limit <= 24:
            raise ValueError("code node hydration inputs and limit must be bounded")
        if any(type(item) is not CodeNodeReferenceV1 for item in nodes):
            raise TypeError("code node hydration requires exact node references")
        nodes = tuple(
            CodeNodeReferenceV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in nodes
        )
        keys = tuple((item.node_kind.value, item.node_key) for item in nodes)
        if len(keys) != len(set(keys)) or any(
            item.node_kind not in {CodeNodeKindV1.CHUNK, CodeNodeKindV1.SYMBOL} for item in nodes
        ):
            raise ValueError("code node hydration requires unique chunk or symbol nodes")
        authority = _validated_authority(authority)
        if not authority.active:
            return ()
        chunk_ids = [item.node_key for item in nodes if item.node_kind is CodeNodeKindV1.CHUNK]
        symbol_ids = [item.node_key for item in nodes if item.node_kind is CodeNodeKindV1.SYMBOL]
        chunk_hits: list[CodeSearchHitV1] = []
        symbol_hits: list[CodeSearchHitV1] = []
        with self._connect() as connection:
            if chunk_ids:
                rows = connection.execute(
                    """
                    SELECT generation.generation_id, generation.provider_repository_id,
                           generation.repository_commit_sha, chunk.path,
                           chunk.start_line, chunk.end_line, left(chunk.text, 20000),
                           chunk.chunk_id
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
                      AND chunk.chunk_id = ANY(%s::text[])
                    ORDER BY chunk.path, chunk.start_line, chunk.chunk_id
                    """,
                    (
                        str(authority.tenant_id),
                        str(authority.source_instance_id),
                        authority.connector_installation_id,
                        authority.installation_generation,
                        list(authority.allowed_repository_ids),
                        chunk_ids,
                    ),
                ).fetchall()
                chunk_hits = [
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
                ]
            if symbol_ids:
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
                      AND symbol.symbol_id = ANY(%s::text[])
                    ORDER BY symbol.path, symbol.start_line, symbol.symbol_id
                    """,
                    (
                        str(authority.tenant_id),
                        str(authority.source_instance_id),
                        authority.connector_installation_id,
                        authority.installation_generation,
                        list(authority.allowed_repository_ids),
                        symbol_ids,
                    ),
                ).fetchall()
                symbol_hits = [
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
                ]
        found = {(CodeNodeKindV1.CHUNK.value, item.node_key) for item in chunk_hits} | {
            (CodeNodeKindV1.SYMBOL.value, item.node_key) for item in symbol_hits
        }
        if found != set(keys):
            raise PermissionError(
                "code graph nodes are not in exact current authorized generations"
            )
        hydrated_symbols = (
            self.hydrate_symbols(
                tuple(symbol_hits),
                authority=authority,
                per_symbol_chunk_limit=2,
                total_chunk_limit=limit,
            )
            if symbol_hits
            else ()
        )
        unique: dict[tuple[str, str], CodeSearchHitV1] = {}
        for item in (*chunk_hits, *hydrated_symbols):
            unique.setdefault((item.generation_id, item.node_key), item)
            if len(unique) >= limit:
                break
        return tuple(unique.values())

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
                WITH query_vector AS (SELECT %s::public.vector(768) AS embedding)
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
                ORDER BY candidate.embedding OPERATOR(public.<=>) query_vector.embedding,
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

    def search_semantic_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        authority: CodeIndexAuthorityV1,
        embedding_model: CodeEmbeddingModelV1,
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]:
        """Search one authorized default or PR-overlay generation semantically."""

        if not query.strip() or len(query) > 2_000 or not 1 <= limit <= 50:
            raise ValueError("explicit semantic code query and limit must be bounded")
        for paths in (include_paths, exclude_paths):
            if (
                len(paths) > 3000
                or paths != tuple(sorted(set(paths)))
                or any(
                    not path
                    or path.startswith("/")
                    or "\\" in path
                    or any(part in {"", ".", ".."} for part in path.split("/"))
                    for path in paths
                )
            ):
                raise ValueError("explicit semantic snapshot paths must be bounded and canonical")
        if set(include_paths).intersection(exclude_paths):
            raise ValueError("explicit semantic snapshot path constraints cannot overlap")
        if (
            embedding_model.model_digest != JINA_CODE_MODEL_DIGEST_V1
            or embedding_model.dimensions != JINA_CODE_MODEL_DIMENSIONS_V1
        ):
            raise ValueError("code semantic query requires the pinned embedding model identity")
        authority = _validated_authority(authority)
        if not authority.active or provider_repository_id not in authority.allowed_repository_ids:
            raise PermissionError("explicit code snapshot is not authorized")

        # Prove access and vector availability before allowing even local embedding work.
        with self._connect() as connection:
            self._authorize_explicit_snapshot(
                connection,
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                include_paths=include_paths,
                exclude_paths=exclude_paths,
                authority=authority,
            )
            ready = connection.execute(
                """SELECT EXISTS (
                       SELECT 1
                       FROM retrieval.code_index_generations generation
                       JOIN retrieval.code_chunk_embeddings candidate
                         ON candidate.tenant_id=generation.tenant_id
                        AND candidate.generation_id=generation.generation_id
                       WHERE generation.tenant_id=%s AND generation.generation_id=%s
                         AND generation.identity->>'embedding_model_digest'=%s
                         AND (generation.identity->>'embedding_dimensions')::integer=%s
                         AND candidate.embedding_model_digest=%s)""",
                (
                    str(authority.tenant_id),
                    generation_id,
                    embedding_model.model_digest,
                    embedding_model.dimensions,
                    embedding_model.model_digest,
                ),
            ).fetchone()
        if ready is None or not bool(ready[0]):
            return ()

        query_vector = _validated_embedding_vectors(embedding_model, (query,))[0]
        with self._connect() as connection:
            # Recheck and lock the selected view after embedding so an intervening access or
            # overlay change cannot release source text.
            self._authorize_explicit_snapshot(
                connection,
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                include_paths=include_paths,
                exclude_paths=exclude_paths,
                authority=authority,
            )
            rows = connection.execute(
                """WITH query_vector AS (SELECT %s::public.vector(768) AS embedding)
                   SELECT chunk.path, chunk.start_line, chunk.end_line,
                          left(chunk.text, 20000), chunk.chunk_id
                   FROM retrieval.code_index_generations generation
                   JOIN retrieval.code_chunks chunk
                     ON chunk.tenant_id=generation.tenant_id
                    AND chunk.generation_id=generation.generation_id
                   JOIN retrieval.code_chunk_embeddings candidate
                     ON candidate.tenant_id=chunk.tenant_id
                    AND candidate.generation_id=chunk.generation_id
                    AND candidate.chunk_id=chunk.chunk_id
                   CROSS JOIN query_vector
                   WHERE generation.tenant_id=%s AND generation.generation_id=%s
                     AND generation.provider_repository_id=%s
                     AND generation.repository_commit_sha=%s
                     AND generation.identity->>'embedding_model_digest'=%s
                     AND (generation.identity->>'embedding_dimensions')::integer=%s
                     AND candidate.embedding_model_digest=%s
                     AND (%s::text[] = '{}'::text[] OR chunk.path=ANY(%s::text[]))
                     AND NOT (chunk.path=ANY(%s::text[]))
                   ORDER BY candidate.embedding OPERATOR(public.<=>) query_vector.embedding,
                            chunk.path, chunk.start_line, chunk.chunk_id
                   LIMIT %s""",
                (
                    _vector_literal(query_vector),
                    str(authority.tenant_id),
                    generation_id,
                    provider_repository_id,
                    repository_commit_sha,
                    embedding_model.model_digest,
                    embedding_model.dimensions,
                    embedding_model.model_digest,
                    list(include_paths),
                    list(include_paths),
                    list(exclude_paths),
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeSearchHitV1(
                hit_kind="chunk",
                node_key=str(row[4]),
                generation_id=generation_id,
                provider_repository_id=provider_repository_id,
                repository_commit_sha=repository_commit_sha,
                path=str(row[0]),
                start_line=int(row[1]),
                end_line=int(row[2]),
                qualified_name=None,
                text=str(row[3]),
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

    def repository_dependencies(
        self,
        provider_repository_id: int,
        *,
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeRepositoryDependencyV1, ...]:
        if type(provider_repository_id) is not int or provider_repository_id < 1:
            raise ValueError("dependency lookup requires a positive Repository ID")
        if not 1 <= limit <= 100:
            raise ValueError("dependency lookup limit must be bounded")
        authority = _validated_authority(authority)
        if not authority.active or provider_repository_id not in authority.allowed_repository_ids:
            return ()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT source_generation.generation_id, source_head.provider_repository_id,
                       declaration.source_key, declaration.target_key,
                       target_generation.generation_id, target_head.provider_repository_id,
                       target_generation.repository_commit_sha, mapping.producer_version
                FROM retrieval.code_repository_heads AS source_head
                JOIN retrieval.code_index_generations AS source_generation
                  ON source_generation.tenant_id = source_head.tenant_id
                 AND source_generation.generation_id = source_head.current_generation_id
                JOIN retrieval.code_edges AS declaration
                  ON declaration.tenant_id = source_generation.tenant_id
                 AND declaration.generation_id = source_generation.generation_id
                 AND declaration.relationship = 'declares_dependency'
                 AND declaration.authority = 'manifest_declared'
                 AND declaration.source_kind = 'file'
                 AND declaration.target_kind = 'external_package'
                JOIN retrieval.code_edges AS mapping
                  ON mapping.tenant_id = declaration.tenant_id
                 AND mapping.generation_id = declaration.generation_id
                 AND mapping.source_kind = 'external_package'
                 AND mapping.source_key = declaration.target_key
                 AND mapping.relationship = 'references'
                 AND mapping.authority = 'catalog_approved'
                 AND mapping.target_kind = 'repository'
                JOIN retrieval.code_repository_heads AS target_head
                  ON target_head.tenant_id = source_head.tenant_id
                 AND target_head.source_instance_id = source_head.source_instance_id
                 AND mapping.target_key =
                     'github_repository_id:' || target_head.provider_repository_id::text
                JOIN retrieval.code_index_generations AS target_generation
                  ON target_generation.tenant_id = target_head.tenant_id
                 AND target_generation.generation_id = target_head.current_generation_id
                WHERE source_head.tenant_id = %s
                  AND source_head.source_instance_id = %s
                  AND source_head.provider_repository_id = %s
                  AND source_head.visible AND target_head.visible
                  AND source_head.connector_installation_id = %s
                  AND target_head.connector_installation_id = %s
                  AND source_head.installation_generation = %s
                  AND target_head.installation_generation = %s
                  AND source_head.provider_repository_id = ANY(%s::bigint[])
                  AND target_head.provider_repository_id = ANY(%s::bigint[])
                  AND source_generation.status = 'current'
                  AND target_generation.status = 'current'
                ORDER BY declaration.source_key, declaration.target_key,
                         target_head.provider_repository_id
                LIMIT %s
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    provider_repository_id,
                    authority.connector_installation_id,
                    authority.connector_installation_id,
                    authority.installation_generation,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    list(authority.allowed_repository_ids),
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeRepositoryDependencyV1(
                source_generation_id=str(row[0]),
                source_provider_repository_id=int(row[1]),
                declaration_path=str(row[2]),
                external_locator=str(row[3]),
                target_generation_id=str(row[4]),
                target_provider_repository_id=int(row[5]),
                target_repository_commit_sha=str(row[6]),
                approval_reference=str(row[7]),
            )
            for row in rows
        )

    def references_to(
        self,
        target: CodeNodeReferenceV1,
        *,
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeReferenceV1, ...]:
        if type(target) is not CodeNodeReferenceV1:
            raise TypeError("code reference lookup requires exact CodeNodeReferenceV1")
        target = CodeNodeReferenceV1.model_validate(target.model_dump(mode="python"), strict=True)
        if not 1 <= limit <= 100:
            raise ValueError("code reference lookup limit must be bounded")
        authority = _validated_authority(authority)
        if not authority.active:
            return ()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT reference.reference_id, reference.generation_id, reference.path,
                       reference.start_line, reference.start_character,
                       reference.end_line, reference.end_character,
                       reference.position_encoding, reference.symbol_locator,
                       reference.source_kind, reference.source_key,
                       reference.producer, reference.producer_version
                FROM retrieval.code_repository_heads AS head
                JOIN retrieval.code_index_generations AS generation
                  ON generation.tenant_id = head.tenant_id
                 AND generation.generation_id = head.current_generation_id
                JOIN retrieval.code_references AS reference
                  ON reference.tenant_id = generation.tenant_id
                 AND reference.generation_id = generation.generation_id
                WHERE head.tenant_id = %s AND head.source_instance_id = %s
                  AND head.visible
                  AND head.connector_installation_id = %s
                  AND head.installation_generation = %s
                  AND head.provider_repository_id = ANY(%s::bigint[])
                  AND generation.status = 'current'
                  AND reference.target_kind = %s AND reference.target_key = %s
                ORDER BY reference.path, reference.start_line,
                         reference.start_character, reference.reference_id
                LIMIT %s
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    target.node_kind.value,
                    target.node_key,
                    limit,
                ),
            ).fetchall()
        return tuple(
            CodeReferenceV1(
                reference_id=str(row[0]),
                generation_id=str(row[1]),
                path=str(row[2]),
                start_line=int(row[3]),
                start_character=int(row[4]),
                end_line=int(row[5]),
                end_character=int(row[6]),
                position_encoding=cast(Literal["utf8_code_unit", "utf16_code_unit"], str(row[7])),
                symbol_locator=str(row[8]),
                source=CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1(str(row[9])), node_key=str(row[10])
                ),
                target=target,
                unresolved_target_locator=None,
                authority=CodeEdgeAuthorityV1.SCIP_EXACT,
                producer=str(row[11]),
                producer_version=str(row[12]),
            )
            for row in rows
        )

    def resolve_symbol(
        self,
        node: CodeNodeReferenceV1,
        *,
        authority: CodeIndexAuthorityV1,
    ) -> CodeSearchHitV1 | None:
        if type(node) is not CodeNodeReferenceV1:
            raise TypeError("symbol resolution requires exact CodeNodeReferenceV1")
        node = CodeNodeReferenceV1.model_validate(node.model_dump(mode="python"), strict=True)
        if node.node_kind is not CodeNodeKindV1.SYMBOL:
            raise ValueError("symbol resolution requires a symbol node")
        authority = _validated_authority(authority)
        if not authority.active:
            return None
        with self._connect() as connection:
            row = connection.execute(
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
                  AND symbol.symbol_id = %s
                """,
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    authority.connector_installation_id,
                    authority.installation_generation,
                    list(authority.allowed_repository_ids),
                    node.node_key,
                ),
            ).fetchone()
        if row is None:
            return None
        return CodeSearchHitV1(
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
