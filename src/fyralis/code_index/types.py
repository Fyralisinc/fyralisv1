import hashlib
import json
import re
import unicodedata
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract, SourceInstanceId, TenantId

NonBlank = Annotated[str, Field(min_length=1, pattern=r"\S")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
ChunkId = Annotated[str, Field(pattern=r"^chunk_v1_[a-f0-9]{64}$")]
SymbolId = Annotated[str, Field(pattern=r"^symbol_v1_[a-f0-9]{64}$")]
EdgeId = Annotated[str, Field(pattern=r"^edge_v1_[a-f0-9]{64}$")]
ReferenceId = Annotated[str, Field(pattern=r"^reference_v1_[a-f0-9]{64}$")]
NonNegativeInteger = Annotated[int, Field(ge=0)]
PositiveInteger = Annotated[int, Field(ge=1)]


class CodeIndexGenerationStatusV1(StrEnum):
    BUILDING = "building"
    READY = "ready"
    CURRENT = "current"
    FAILED = "failed"
    RETIRED = "retired"


class CodeEdgeAuthorityV1(StrEnum):
    STRUCTURAL_EXACT = "structural_exact"
    SCIP_EXACT = "scip_exact"
    MANIFEST_DECLARED = "manifest_declared"
    CATALOG_APPROVED = "catalog_approved"
    SYNTACTIC_CANDIDATE = "syntactic_candidate"
    SEMANTIC_CANDIDATE = "semantic_candidate"


class CodeEdgeRelationshipV1(StrEnum):
    CONTAINS = "contains"
    DECLARES = "declares"
    REFERENCES = "references"
    IMPLEMENTS = "implements"
    DECLARES_DEPENDENCY = "declares_dependency"
    PARENT = "parent"
    CHILD = "child"
    PREVIOUS = "previous"
    NEXT = "next"
    POSSIBLE_CALL = "possible_call"
    SEMANTICALLY_RELATED = "semantically_related"


class CodeNodeKindV1(StrEnum):
    REPOSITORY = "repository"
    FILE = "file"
    CHUNK = "chunk"
    SYMBOL = "symbol"
    EXTERNAL_PACKAGE = "external_package"
    WORKFLOW = "workflow"


class CodeNodeReferenceV1(Contract):
    node_kind: CodeNodeKindV1
    node_key: NonBlank


class CodeRepositoryMappingV1(Contract):
    external_locator: NonBlank
    target_provider_repository_id: PositiveInteger
    approval_reference: NonBlank

    @field_validator("external_locator")
    @classmethod
    def locator_is_exact_and_canonical(cls, value: str) -> str:
        patterns = (
            r"pypi:[a-z0-9]+(?:-[a-z0-9]+)*",
            r"npm:(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*",
            r"github:[a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*",
        )
        if not any(re.fullmatch(pattern, value) for pattern in patterns):
            raise ValueError("repository mapping external locator must be canonical")
        return value


def _validate_repository_relative_path(value: str) -> str:
    segments = value.split("/")
    if (
        value.startswith("/")
        or "\\" in value
        or "\x00" in value
        or any(segment in {"", ".", ".."} for segment in segments)
    ):
        raise ValueError("code path must be a normalized repository-relative path")
    return value


class CodeIndexGenerationIdentityV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    installation_generation: PositiveInteger
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    branch_role: Literal["default", "pull_request_head_overlay"]
    file_selection_policy_digest: Sha256Hex
    tree_sitter_grammar_bundle_digest: Sha256Hex
    tree_sitter_grammars: Annotated[tuple[NonBlank, ...], Field(min_length=1)]
    chunking_policy_digest: Sha256Hex
    scip_indexer_matrix_digest: Sha256Hex | None
    dependency_resolver_policy_digest: Sha256Hex
    embedding_model_digest: Sha256Hex | None
    embedding_dimensions: PositiveInteger | None
    graph_schema_version: Literal[1]

    @field_validator("tenant_id", "source_instance_id")
    @classmethod
    def normalize_authority_identity(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("code-index authority identity cannot be blank")
        return normalized

    @field_validator("tree_sitter_grammars", mode="before")
    @classmethod
    def grammars_are_unique_and_sorted(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
            normalized = [unicodedata.normalize("NFC", item) for item in value]
            if len(normalized) != len(set(normalized)):
                raise ValueError("Tree-sitter grammars must be unique")
            return tuple(sorted(normalized))
        return value

    @model_validator(mode="after")
    def embedding_fields_are_correlated(self) -> "CodeIndexGenerationIdentityV1":
        if (self.embedding_model_digest is None) != (self.embedding_dimensions is None):
            raise ValueError("embedding model and dimensions must be configured together")
        return self


_GENERATION_ID_DOMAIN_V1 = b"fyralis-code-index-generation-v1\x00"


def canonical_code_index_generation_identity_bytes_v1(
    identity: CodeIndexGenerationIdentityV1,
) -> bytes:
    if type(identity) is not CodeIndexGenerationIdentityV1:
        raise TypeError(
            "generation identity serializer requires exact CodeIndexGenerationIdentityV1"
        )
    validated = CodeIndexGenerationIdentityV1.model_validate(
        identity.model_dump(mode="python"), strict=True
    )
    value = validated.model_dump(mode="json")
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def derive_code_index_generation_id_v1(identity: CodeIndexGenerationIdentityV1) -> str:
    digest = hashlib.sha256(
        _GENERATION_ID_DOMAIN_V1 + canonical_code_index_generation_identity_bytes_v1(identity)
    ).hexdigest()
    return f"gix_v1_{digest}"


class CodeIndexGenerationV1(Contract):
    schema_version: Literal[1] = 1
    generation_id: GenerationId
    identity: CodeIndexGenerationIdentityV1
    status: CodeIndexGenerationStatusV1

    @model_validator(mode="after")
    def generation_id_matches_identity(self) -> "CodeIndexGenerationV1":
        if self.generation_id != derive_code_index_generation_id_v1(self.identity):
            raise ValueError("code-index generation ID does not match its identity")
        return self


class CodeFileV1(Contract):
    generation_id: GenerationId
    path: NonBlank
    blob_digest: Sha256Hex
    language: NonBlank | None
    byte_size: NonNegativeInteger
    excluded: bool
    exclusion_reason: NonBlank | None

    @field_validator("path")
    @classmethod
    def path_is_repository_relative(cls, value: str) -> str:
        return _validate_repository_relative_path(value)

    @model_validator(mode="after")
    def exclusion_is_explained(self) -> "CodeFileV1":
        if self.excluded != (self.exclusion_reason is not None):
            raise ValueError("excluded code file and exclusion reason must agree")
        return self


class _CodeSpanV1(Contract):
    path: NonBlank
    start_line: PositiveInteger
    end_line: PositiveInteger

    @field_validator("path")
    @classmethod
    def path_is_repository_relative(cls, value: str) -> str:
        return _validate_repository_relative_path(value)

    @model_validator(mode="after")
    def line_span_is_ordered(self) -> "_CodeSpanV1":
        if self.end_line < self.start_line:
            raise ValueError("code span end line must not precede its start line")
        return self


class CodeChunkV1(_CodeSpanV1):
    chunk_id: ChunkId
    generation_id: GenerationId
    structural_path: tuple[NonBlank, ...]
    content_digest: Sha256Hex
    text: NonBlank


class CodeSymbolV1(_CodeSpanV1):
    symbol_id: SymbolId
    generation_id: GenerationId
    language: NonBlank
    qualified_name: NonBlank
    symbol_kind: NonBlank


class CodeEdgeV1(Contract):
    edge_id: EdgeId
    generation_id: GenerationId
    source: CodeNodeReferenceV1
    relationship: CodeEdgeRelationshipV1
    target: CodeNodeReferenceV1 | None
    unresolved_target_locator: NonBlank | None
    authority: CodeEdgeAuthorityV1
    producer: NonBlank
    producer_version: NonBlank

    @model_validator(mode="after")
    def target_and_authority_are_coherent(self) -> "CodeEdgeV1":
        if (self.target is None) == (self.unresolved_target_locator is None):
            raise ValueError("code edge requires exactly one target")
        candidate_relationships = {
            CodeEdgeRelationshipV1.POSSIBLE_CALL,
            CodeEdgeRelationshipV1.SEMANTICALLY_RELATED,
        }
        candidate_authorities = {
            CodeEdgeAuthorityV1.SYNTACTIC_CANDIDATE,
            CodeEdgeAuthorityV1.SEMANTIC_CANDIDATE,
        }
        if (
            self.relationship is CodeEdgeRelationshipV1.POSSIBLE_CALL
            and self.authority is not CodeEdgeAuthorityV1.SYNTACTIC_CANDIDATE
        ):
            raise ValueError("possible-call relationship requires syntactic-candidate authority")
        if (
            self.relationship is CodeEdgeRelationshipV1.SEMANTICALLY_RELATED
            and self.authority is not CodeEdgeAuthorityV1.SEMANTIC_CANDIDATE
        ):
            raise ValueError("semantic relationship requires semantic-candidate authority")
        if (
            self.relationship not in candidate_relationships
            and self.authority in candidate_authorities
        ):
            raise ValueError("exact relationship cannot use candidate authority")
        return self


class CodeReferenceV1(Contract):
    reference_id: ReferenceId
    generation_id: GenerationId
    path: NonBlank
    start_line: PositiveInteger
    start_character: NonNegativeInteger
    end_line: PositiveInteger
    end_character: NonNegativeInteger
    position_encoding: Literal["utf16_code_unit"]
    symbol_locator: NonBlank
    source: CodeNodeReferenceV1
    target: CodeNodeReferenceV1 | None
    unresolved_target_locator: NonBlank | None
    authority: Literal[CodeEdgeAuthorityV1.SCIP_EXACT]
    producer: NonBlank
    producer_version: NonBlank

    @field_validator("path")
    @classmethod
    def path_is_repository_relative(cls, value: str) -> str:
        return _validate_repository_relative_path(value)

    @model_validator(mode="after")
    def target_and_range_are_coherent(self) -> "CodeReferenceV1":
        if (self.target is None) == (self.unresolved_target_locator is None):
            raise ValueError("code reference requires exactly one target")
        if (self.end_line, self.end_character) < (self.start_line, self.start_character):
            raise ValueError("code reference range is not ordered")
        return self


class CodeGraphCoverageV1(Contract):
    generation_id: GenerationId
    total_files: NonNegativeInteger
    selected_files: NonNegativeInteger
    parsed_files: NonNegativeInteger
    excluded_files: NonNegativeInteger
    failed_files: NonNegativeInteger
    unresolved_references: NonNegativeInteger
    tree_sitter_complete: bool
    scip_enabled: bool
    scip_complete: bool
    embedding_enabled: bool
    embedding_complete: bool
    error_digests: tuple[Sha256Hex, ...]

    @model_validator(mode="after")
    def coverage_counts_and_capabilities_are_coherent(self) -> "CodeGraphCoverageV1":
        if self.selected_files + self.excluded_files != self.total_files:
            raise ValueError("code graph file counts must partition the inventory")
        if self.parsed_files + self.failed_files != self.selected_files:
            raise ValueError("code graph parsed and failed file counts must cover selected files")
        expected_tree_complete = self.failed_files == 0 and self.parsed_files == self.selected_files
        if self.tree_sitter_complete != expected_tree_complete:
            raise ValueError("Tree-sitter completeness must match file counts")
        if self.scip_complete and not self.scip_enabled:
            raise ValueError("SCIP cannot be complete when it is disabled")
        if self.embedding_complete and not self.embedding_enabled:
            raise ValueError("embedding cannot be complete when it is disabled")
        if len(self.error_digests) != len(set(self.error_digests)):
            raise ValueError("coverage error digests must be unique")
        return self


class CodeIndexAuthorityV1(Contract):
    """Current trusted installation scope for build and query operations."""

    active: bool
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    allowed_repository_ids: tuple[PositiveInteger, ...]

    @field_validator("tenant_id", "source_instance_id")
    @classmethod
    def authority_identity_is_not_blank(cls, value: str) -> str:
        normalized = unicodedata.normalize("NFC", value)
        if not normalized.strip():
            raise ValueError("code-index authority identity cannot be blank")
        return normalized

    @field_validator("allowed_repository_ids", mode="before")
    @classmethod
    def repository_ids_are_unique_and_sorted(cls, value: object) -> object:
        if isinstance(value, (list, tuple)) and all(type(item) is int for item in value):
            if len(value) != len(set(value)):
                raise ValueError("code-index Repository IDs must be unique")
            return tuple(sorted(value))
        return value


class CodeIndexBuildReceiptV1(Contract):
    schema_version: Literal["code-index-build-v1"] = "code-index-build-v1"
    generation_id: GenerationId
    status: Literal["current", "ready"]
    graph_digest: Sha256Hex
    total_files: NonNegativeInteger
    selected_files: NonNegativeInteger
    parsed_files: NonNegativeInteger
    excluded_files: NonNegativeInteger
    failed_files: NonNegativeInteger
    reused_blob_analyses: NonNegativeInteger
    analyzed_blobs: NonNegativeInteger
    chunk_count: NonNegativeInteger
    symbol_count: NonNegativeInteger
    edge_count: NonNegativeInteger
    tree_sitter_complete: bool
    scip_enabled: bool = False
    scip_complete: bool = False
    scip_lint_clean: bool = False
    scip_index_digest: Sha256Hex | None = None
    scip_document_count: NonNegativeInteger = 0
    scip_definition_count: NonNegativeInteger = 0
    scip_mapped_definitions: NonNegativeInteger = 0
    scip_reference_count: NonNegativeInteger = 0
    scip_resolved_references: NonNegativeInteger = 0
    scip_unresolved_references: NonNegativeInteger = 0
    dependency_enabled: bool = False
    dependency_complete: bool = False
    dependency_document_count: NonNegativeInteger = 0
    dependency_declaration_count: NonNegativeInteger = 0
    dependency_mapped_declarations: NonNegativeInteger = 0
    dependency_unmapped_declarations: NonNegativeInteger = 0
    dependency_ignored_references: NonNegativeInteger = 0
    embedding_enabled: bool = False
    embedding_complete: bool = False
    embedded_chunks: NonNegativeInteger = 0
    reused_chunk_embeddings: NonNegativeInteger = 0
    error_digests: tuple[Sha256Hex, ...]

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "CodeIndexBuildReceiptV1":
        if self.selected_files + self.excluded_files != self.total_files:
            raise ValueError("code-index receipt file counts do not partition inventory")
        if self.parsed_files + self.failed_files != self.selected_files:
            raise ValueError("code-index receipt parse counts do not cover selection")
        if self.reused_blob_analyses + self.analyzed_blobs != self.selected_files:
            raise ValueError("code-index receipt analysis counts do not cover selection")
        if self.tree_sitter_complete != (self.failed_files == 0):
            raise ValueError("code-index receipt completeness does not match failures")
        if self.scip_complete and not self.scip_enabled:
            raise ValueError("SCIP cannot be complete when it is disabled")
        if not self.scip_enabled and (
            self.scip_index_digest is not None
            or self.scip_lint_clean
            or self.scip_document_count != 0
            or self.scip_definition_count != 0
            or self.scip_mapped_definitions != 0
            or self.scip_reference_count != 0
            or self.scip_resolved_references != 0
            or self.scip_unresolved_references != 0
        ):
            raise ValueError("disabled SCIP cannot report imported coverage")
        if self.scip_enabled and self.scip_index_digest is None:
            raise ValueError("enabled SCIP requires an index digest")
        if self.scip_complete and not self.scip_lint_clean:
            raise ValueError("complete SCIP requires a clean lint result")
        if self.scip_mapped_definitions > self.scip_definition_count:
            raise ValueError("SCIP mapped definitions cannot exceed observed definitions")
        if self.scip_resolved_references + self.scip_unresolved_references != (
            self.scip_reference_count
        ):
            raise ValueError("SCIP reference counts must cover every imported reference")
        dependency_counts = (
            self.dependency_document_count,
            self.dependency_declaration_count,
            self.dependency_mapped_declarations,
            self.dependency_unmapped_declarations,
            self.dependency_ignored_references,
        )
        if self.dependency_complete and not self.dependency_enabled:
            raise ValueError("dependency analysis cannot be complete when it is disabled")
        if not self.dependency_enabled and any(dependency_counts):
            raise ValueError("disabled dependency analysis cannot report coverage")
        if self.dependency_mapped_declarations + self.dependency_unmapped_declarations != (
            self.dependency_declaration_count
        ):
            raise ValueError("dependency mapping counts must cover every declaration")
        if self.embedding_complete and not self.embedding_enabled:
            raise ValueError("embedding cannot be complete when it is disabled")
        if not self.embedding_enabled and (
            self.embedded_chunks != 0 or self.reused_chunk_embeddings != 0
        ):
            raise ValueError("disabled embedding cannot report embedded chunks")
        if self.embedding_enabled and (
            self.embedded_chunks + self.reused_chunk_embeddings != self.chunk_count
        ):
            raise ValueError("embedding counts must cover every code chunk")
        if len(self.error_digests) != len(set(self.error_digests)):
            raise ValueError("code-index receipt error digests must be unique")
        return self


class CodeSearchHitV1(Contract):
    hit_kind: Literal["chunk", "symbol"]
    node_key: NonBlank
    generation_id: GenerationId
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    path: NonBlank
    start_line: PositiveInteger
    end_line: PositiveInteger
    qualified_name: NonBlank | None
    text: NonBlank | None

    @model_validator(mode="after")
    def payload_matches_hit_kind(self) -> "CodeSearchHitV1":
        if self.hit_kind == "symbol" and (self.qualified_name is None or self.text is not None):
            raise ValueError("symbol hit requires only a qualified name")
        if self.hit_kind == "chunk" and (self.text is None or self.qualified_name is not None):
            raise ValueError("chunk hit requires only source text")
        return self


class CodeFileContextV1(Contract):
    generation_id: GenerationId
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    path: NonBlank
    blob_digest: Sha256Hex
    language: NonBlank | None
    byte_size: NonNegativeInteger
    excluded: bool
    exclusion_reason: NonBlank | None
    available_chunk_count: NonNegativeInteger
    chunks: tuple[CodeSearchHitV1, ...]
    chunks_truncated: bool

    @field_validator("path")
    @classmethod
    def path_is_repository_relative(cls, value: str) -> str:
        return _validate_repository_relative_path(value)

    @model_validator(mode="after")
    def inventory_and_chunks_are_coherent(self) -> "CodeFileContextV1":
        if self.excluded != (self.exclusion_reason is not None):
            raise ValueError("excluded code file and exclusion reason must agree")
        if self.excluded and (self.available_chunk_count != 0 or self.chunks):
            raise ValueError("excluded code file cannot expose chunks")
        if len(self.chunks) > self.available_chunk_count:
            raise ValueError("returned code chunks exceed the available count")
        if self.chunks_truncated != (len(self.chunks) < self.available_chunk_count):
            raise ValueError("code file chunk truncation flag does not match counts")
        keys: list[tuple[int, int, str]] = []
        for chunk in self.chunks:
            if (
                chunk.hit_kind != "chunk"
                or chunk.generation_id != self.generation_id
                or chunk.provider_repository_id != self.provider_repository_id
                or chunk.repository_commit_sha != self.repository_commit_sha
                or chunk.path != self.path
            ):
                raise ValueError("code file chunk identity does not match its inventory row")
            keys.append((chunk.start_line, chunk.end_line, chunk.node_key))
        if keys != sorted(keys) or len(keys) != len(set(keys)):
            raise ValueError("code file chunks must be unique and ordered")
        return self


class CodeRepositoryDependencyV1(Contract):
    source_generation_id: GenerationId
    source_provider_repository_id: PositiveInteger
    declaration_path: NonBlank
    external_locator: NonBlank
    target_generation_id: GenerationId
    target_provider_repository_id: PositiveInteger
    target_repository_commit_sha: CommitSha
    approval_reference: NonBlank

    @field_validator("declaration_path")
    @classmethod
    def declaration_path_is_repository_relative(cls, value: str) -> str:
        return _validate_repository_relative_path(value)
