"""Disabled local composition of GitHub work Evidence and one exact code generation."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.app.source_trial import (
    TrialCanonicalImportReceiptV4,
    TrialImportLimitsV1,
    _atomic_receipt,
)
from fyralis.code_index import (
    COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
    JINA_CODE_MODEL_DIGEST_V1,
    JINA_CODE_MODEL_DIMENSIONS_V1,
    CodeIndexAuthorityV1,
    CodeIndexBuildReceiptV1,
    CodeIndexGenerationIdentityV1,
    canonical_code_index_generation_identity_bytes_v1,
    derive_code_index_generation_id_v1,
)
from fyralis.connectors import NormalizationOutputKindV1, NormalizationOutputV1
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import Contract, TenantId
from fyralis.ingestion import (
    EvidenceSnapshotEnvelopeV1,
    TrustedGitHubAuthorityV1,
    deserialize_normalized_envelope,
)

PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]


class GitHubRepositoryCompositionError(RuntimeError):
    pass


class GitHubWorkImporterV1(Protocol):
    def run(
        self,
        outputs: tuple[NormalizationOutputV1, ...],
        *,
        authority: TrustedGitHubAuthorityV1,
        active_descriptor: SourceDescriptor,
        receipt_path: Path,
        limits: TrialImportLimitsV1 | None = None,
    ) -> TrialCanonicalImportReceiptV4: ...


class GitHubCodeIndexBuilderV1(Protocol):
    def build(
        self,
        root: Path,
        *,
        identity: CodeIndexGenerationIdentityV1,
        authority: CodeIndexAuthorityV1,
        promote_default: bool = True,
    ) -> CodeIndexBuildReceiptV1: ...

    def promote_default_generations(
        self,
        identities: tuple[CodeIndexGenerationIdentityV1, ...],
        *,
        authority: CodeIndexAuthorityV1,
    ) -> None: ...


def _validate_enrichment_coverage(
    *,
    profile: str,
    selected_files: int,
    eligible_files: int | None,
    completed_files: int | None,
    failed_files: int | None,
) -> None:
    values = (eligible_files, completed_files, failed_files)
    if any(value is None for value in values):
        if not all(value is None for value in values):
            raise ValueError("GitHub symbol enrichment counts must be wholly present or absent")
        return
    assert eligible_files is not None and completed_files is not None and failed_files is not None
    if profile != "cocoindex_core_v1":
        raise ValueError("GitHub symbol enrichment coverage requires the CocoIndex profile")
    if eligible_files != completed_files + failed_files or eligible_files > selected_files:
        raise ValueError("GitHub symbol enrichment counts are incoherent")


def _validate_embedding_coverage(
    *,
    chunk_count: int,
    enabled: bool,
    complete: bool,
    embedded_chunks: int,
    reused_chunk_embeddings: int,
) -> None:
    if complete and not enabled:
        raise ValueError("complete GitHub embeddings require an enabled generation")
    if not enabled and (embedded_chunks or reused_chunk_embeddings):
        raise ValueError("disabled GitHub embeddings cannot report vector coverage")
    if enabled and (not complete or embedded_chunks + reused_chunk_embeddings != chunk_count):
        raise ValueError("GitHub embedding coverage must include every code chunk")


def _validate_embedding_identity(
    identity: CodeIndexGenerationIdentityV1,
    receipt: CodeIndexBuildReceiptV1,
) -> None:
    expected = identity.embedding_model_digest is not None
    if receipt.embedding_enabled != expected or receipt.embedding_complete != expected:
        raise GitHubRepositoryCompositionError(
            "GitHub composition embedding coverage does not match the exact generation"
        )


class GitHubRepositoryCompositionReceiptV1(Contract):
    """Content-free proof of two aligned products, not a PR-to-code relationship."""

    schema_version: Literal["github-repository-composition-v1"] = "github-repository-composition-v1"
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: PositiveInteger
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    work_receipt_digest: Sha256Hex
    work_corpus_digest: Sha256Hex
    work_evidence_count: PositiveInteger
    work_ready_routes: PositiveInteger
    code_receipt_digest: Sha256Hex
    code_generation_id: GenerationId
    code_graph_digest: Sha256Hex
    code_total_files: NonNegativeInteger
    code_selected_files: NonNegativeInteger
    code_parsed_files: NonNegativeInteger
    code_excluded_files: NonNegativeInteger
    code_failed_files: NonNegativeInteger
    code_chunk_count: NonNegativeInteger
    code_symbol_count: NonNegativeInteger
    code_edge_count: NonNegativeInteger
    code_extraction_profile: Literal["owned_tree_sitter_v1", "cocoindex_core_v1"] = (
        "owned_tree_sitter_v1"
    )
    code_syntax_diagnostics_available: bool = True
    code_symbol_enrichment_eligible_files: NonNegativeInteger | None = None
    code_symbol_enrichment_completed_files: NonNegativeInteger | None = None
    code_symbol_enrichment_failed_files: NonNegativeInteger | None = None
    code_tree_sitter_complete: bool
    code_embedding_enabled: bool = False
    code_embedding_complete: bool = False
    code_embedded_chunks: NonNegativeInteger = 0
    code_reused_chunk_embeddings: NonNegativeInteger = 0
    link_authority: Literal["repository_scope_only"] = "repository_scope_only"

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "GitHubRepositoryCompositionReceiptV1":
        if self.work_ready_routes != self.work_evidence_count:
            raise ValueError("GitHub composition requires every work item to be ready")
        if self.code_selected_files + self.code_excluded_files != self.code_total_files:
            raise ValueError("GitHub composition code files do not partition the inventory")
        if self.code_parsed_files + self.code_failed_files != self.code_selected_files:
            raise ValueError("GitHub composition parse counts do not cover selected files")
        if self.code_tree_sitter_complete != (self.code_failed_files == 0):
            raise ValueError("GitHub composition Tree-sitter completeness does not match failures")
        if self.code_extraction_profile == "owned_tree_sitter_v1" and not (
            self.code_syntax_diagnostics_available
        ):
            raise ValueError("owned GitHub composition requires syntax diagnostics")
        if (
            self.code_extraction_profile == "cocoindex_core_v1"
            and self.code_syntax_diagnostics_available
        ):
            raise ValueError("CocoIndex GitHub composition does not expose syntax diagnostics")
        _validate_enrichment_coverage(
            profile=self.code_extraction_profile,
            selected_files=self.code_selected_files,
            eligible_files=self.code_symbol_enrichment_eligible_files,
            completed_files=self.code_symbol_enrichment_completed_files,
            failed_files=self.code_symbol_enrichment_failed_files,
        )
        _validate_embedding_coverage(
            chunk_count=self.code_chunk_count,
            enabled=self.code_embedding_enabled,
            complete=self.code_embedding_complete,
            embedded_chunks=self.code_embedded_chunks,
            reused_chunk_embeddings=self.code_reused_chunk_embeddings,
        )
        return self


@dataclass(frozen=True)
class GitHubRepositoryCompositionInputV1:
    repository_root: Path
    identity: CodeIndexGenerationIdentityV1


class GitHubRepositoryCodeCompositionV1(Contract):
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    code_receipt_digest: Sha256Hex
    code_generation_id: GenerationId
    code_graph_digest: Sha256Hex
    code_total_files: NonNegativeInteger
    code_selected_files: NonNegativeInteger
    code_parsed_files: NonNegativeInteger
    code_excluded_files: NonNegativeInteger
    code_failed_files: NonNegativeInteger
    code_chunk_count: NonNegativeInteger
    code_symbol_count: NonNegativeInteger
    code_edge_count: NonNegativeInteger
    code_extraction_profile: Literal["owned_tree_sitter_v1", "cocoindex_core_v1"] = (
        "owned_tree_sitter_v1"
    )
    code_syntax_diagnostics_available: bool = True
    code_symbol_enrichment_eligible_files: NonNegativeInteger | None = None
    code_symbol_enrichment_completed_files: NonNegativeInteger | None = None
    code_symbol_enrichment_failed_files: NonNegativeInteger | None = None
    code_tree_sitter_complete: bool
    code_embedding_enabled: bool = False
    code_embedding_complete: bool = False
    code_embedded_chunks: NonNegativeInteger = 0
    code_reused_chunk_embeddings: NonNegativeInteger = 0

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "GitHubRepositoryCodeCompositionV1":
        if self.code_selected_files + self.code_excluded_files != self.code_total_files:
            raise ValueError("GitHub code files do not partition the inventory")
        if self.code_parsed_files + self.code_failed_files != self.code_selected_files:
            raise ValueError("GitHub code parse counts do not cover selected files")
        if self.code_tree_sitter_complete != (self.code_failed_files == 0):
            raise ValueError("GitHub Tree-sitter completeness does not match failures")
        if self.code_extraction_profile == "owned_tree_sitter_v1" and not (
            self.code_syntax_diagnostics_available
        ):
            raise ValueError("owned GitHub code product requires syntax diagnostics")
        if (
            self.code_extraction_profile == "cocoindex_core_v1"
            and self.code_syntax_diagnostics_available
        ):
            raise ValueError("CocoIndex GitHub code product does not expose syntax diagnostics")
        _validate_enrichment_coverage(
            profile=self.code_extraction_profile,
            selected_files=self.code_selected_files,
            eligible_files=self.code_symbol_enrichment_eligible_files,
            completed_files=self.code_symbol_enrichment_completed_files,
            failed_files=self.code_symbol_enrichment_failed_files,
        )
        _validate_embedding_coverage(
            chunk_count=self.code_chunk_count,
            enabled=self.code_embedding_enabled,
            complete=self.code_embedding_complete,
            embedded_chunks=self.code_embedded_chunks,
            reused_chunk_embeddings=self.code_reused_chunk_embeddings,
        )
        return self


class GitHubMultiRepositoryCompositionReceiptV1(Contract):
    schema_version: Literal["github-multi-repository-composition-v1"] = (
        "github-multi-repository-composition-v1"
    )
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: PositiveInteger
    repository_ids: tuple[PositiveInteger, ...]
    work_receipt_digest: Sha256Hex
    work_corpus_digest: Sha256Hex
    work_evidence_count: PositiveInteger
    work_ready_routes: PositiveInteger
    repositories: tuple[GitHubRepositoryCodeCompositionV1, ...]
    link_authority: Literal["repository_scope_only"] = "repository_scope_only"

    @model_validator(mode="after")
    def inventory_is_coherent(self) -> "GitHubMultiRepositoryCompositionReceiptV1":
        ids = tuple(item.provider_repository_id for item in self.repositories)
        if not ids or ids != tuple(sorted(set(ids))) or self.repository_ids != ids:
            raise ValueError("GitHub multi-Repository inventory must be unique and sorted")
        if self.work_ready_routes != self.work_evidence_count:
            raise ValueError("GitHub multi-Repository composition requires every work item ready")
        return self


class GitHubMultiRepositoryCompositionServiceV1:
    """Compose one installation-scoped work import with exact per-Repository code graphs."""

    def __init__(
        self,
        work_importer: GitHubWorkImporterV1,
        code_index_builder: GitHubCodeIndexBuilderV1,
    ) -> None:
        self._work_importer = work_importer
        self._code_index_builder = code_index_builder

    def run(
        self,
        outputs: tuple[NormalizationOutputV1, ...],
        *,
        repositories: tuple[GitHubRepositoryCompositionInputV1, ...],
        authority: TrustedGitHubAuthorityV1,
        code_authority: CodeIndexAuthorityV1,
        active_descriptor: SourceDescriptor,
        work_receipt_path: Path,
        composition_receipt_path: Path,
        limits: TrialImportLimitsV1 | None = None,
    ) -> GitHubMultiRepositoryCompositionReceiptV1:
        authority = _validated_github_authority(authority)
        code_authority = _validated_code_authority(code_authority)
        active_descriptor = _validated_descriptor(active_descriptor)
        if work_receipt_path.absolute() == composition_receipt_path.absolute():
            raise ValueError("work and composition receipts require distinct paths")
        identities = tuple(_validated_identity(item.identity) for item in repositories)
        repository_ids = tuple(item.provider_repository_id for item in identities)
        if not identities or repository_ids != tuple(sorted(set(repository_ids))):
            raise ValueError("GitHub multi-Repository inputs must be unique and sorted")
        for item, identity in zip(repositories, identities, strict=True):
            if not item.repository_root.is_absolute() or not item.repository_root.is_dir():
                raise ValueError("GitHub composition repository root must be an absolute directory")
            if item.repository_root.is_symlink():
                raise ValueError("GitHub composition repository root cannot be a symbolic link")
            GitHubRepositoryCompositionServiceV1._validate_authority_alignment(
                authority,
                code_authority=code_authority,
                descriptor=active_descriptor,
                identity=identity,
            )
        self._validate_outputs(outputs, authority=authority, identities=identities)

        work_receipt = _validated_work_receipt(
            self._work_importer.run(
                outputs,
                authority=authority,
                active_descriptor=active_descriptor,
                receipt_path=work_receipt_path,
                limits=limits,
            )
        )
        if work_receipt.repository_ids != repository_ids:
            raise GitHubRepositoryCompositionError(
                "GitHub multi-Repository work receipt changed the Repository inventory"
            )
        installation = authority.installation
        if (
            work_receipt.tenant_id != installation.tenant_id
            or work_receipt.source_instance_id != str(installation.source_instance_id)
            or work_receipt.connector_installation_id != installation.connector_installation_id
            or work_receipt.installation_generation != installation.installation_generation
        ):
            raise GitHubRepositoryCompositionError(
                "GitHub multi-Repository work receipt changed the trusted authority"
            )

        code_products: list[GitHubRepositoryCodeCompositionV1] = []
        for item, identity in zip(repositories, identities, strict=True):
            code_receipt = _validated_code_receipt(
                self._code_index_builder.build(
                    item.repository_root,
                    identity=identity,
                    authority=code_authority,
                    promote_default=False,
                ),
                required_status="ready",
            )
            if code_receipt.generation_id != derive_code_index_generation_id_v1(identity):
                raise GitHubRepositoryCompositionError(
                    "GitHub multi-Repository code receipt does not match the exact generation"
                )
            _validate_embedding_identity(identity, code_receipt)
            expected_profile = (
                "cocoindex_core_v1"
                if identity.file_selection_policy_digest
                == COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1
                else "owned_tree_sitter_v1"
            )
            if code_receipt.extraction_profile != expected_profile:
                raise GitHubRepositoryCompositionError(
                    "GitHub multi-Repository code receipt profile does not match "
                    "the exact generation"
                )
            code_products.append(
                GitHubRepositoryCodeCompositionV1(
                    provider_repository_id=identity.provider_repository_id,
                    repository_commit_sha=identity.repository_commit_sha,
                    code_receipt_digest=_contract_digest(code_receipt.model_dump(mode="json")),
                    code_generation_id=code_receipt.generation_id,
                    code_graph_digest=code_receipt.graph_digest,
                    code_total_files=code_receipt.total_files,
                    code_selected_files=code_receipt.selected_files,
                    code_parsed_files=code_receipt.parsed_files,
                    code_excluded_files=code_receipt.excluded_files,
                    code_failed_files=code_receipt.failed_files,
                    code_chunk_count=code_receipt.chunk_count,
                    code_symbol_count=code_receipt.symbol_count,
                    code_edge_count=code_receipt.edge_count,
                    code_extraction_profile=code_receipt.extraction_profile,
                    code_syntax_diagnostics_available=(code_receipt.syntax_diagnostics_available),
                    code_symbol_enrichment_eligible_files=(
                        code_receipt.symbol_enrichment_eligible_files
                    ),
                    code_symbol_enrichment_completed_files=(
                        code_receipt.symbol_enrichment_completed_files
                    ),
                    code_symbol_enrichment_failed_files=(
                        code_receipt.symbol_enrichment_failed_files
                    ),
                    code_tree_sitter_complete=code_receipt.tree_sitter_complete,
                    code_embedding_enabled=code_receipt.embedding_enabled,
                    code_embedding_complete=code_receipt.embedding_complete,
                    code_embedded_chunks=code_receipt.embedded_chunks,
                    code_reused_chunk_embeddings=code_receipt.reused_chunk_embeddings,
                )
            )
        receipt = GitHubMultiRepositoryCompositionReceiptV1(
            tenant_id=work_receipt.tenant_id,
            source_instance_id=work_receipt.source_instance_id,
            connector_installation_id=work_receipt.connector_installation_id,
            installation_generation=work_receipt.installation_generation,
            repository_ids=repository_ids,
            work_receipt_digest=_contract_digest(work_receipt.model_dump(mode="json")),
            work_corpus_digest=work_receipt.corpus_digest,
            work_evidence_count=work_receipt.evidence_count,
            work_ready_routes=work_receipt.ready_routes,
            repositories=tuple(code_products),
        )
        _atomic_receipt(composition_receipt_path, receipt)
        self._code_index_builder.promote_default_generations(identities, authority=code_authority)
        return receipt

    @staticmethod
    def _validate_outputs(
        outputs: tuple[NormalizationOutputV1, ...],
        *,
        authority: TrustedGitHubAuthorityV1,
        identities: tuple[CodeIndexGenerationIdentityV1, ...],
    ) -> None:
        by_repository = {item.provider_repository_id: item for item in identities}
        seen: set[int] = set()
        if type(outputs) is not tuple or not outputs:
            raise TypeError("GitHub composition requires a nonempty exact output tuple")
        for output in outputs:
            if type(output) is not NormalizationOutputV1:
                raise TypeError("GitHub composition requires exact normalization outputs")
            if output.kind is not NormalizationOutputKindV1.NORMALIZED_ENVELOPE:
                raise ValueError("GitHub composition accepts only normalized envelopes")
            envelope = deserialize_normalized_envelope(output.payload)
            if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
                raise ValueError("GitHub composition accepts only Evidence snapshots")
            claim = envelope.root.payload.primary_object_claim
            if claim.reference_namespace != "github.repository.id":
                raise PermissionError("normalized work lacks an exact GitHub Repository")
            try:
                repository_id = int(claim.reference_value)
                identity = by_repository[repository_id]
            except (ValueError, KeyError) as error:
                raise PermissionError(
                    "normalized work Repository is outside the composition"
                ) from error
            GitHubRepositoryCompositionServiceV1._validate_normalized_work(
                (output,), authority=authority, identity=identity
            )
            seen.add(repository_id)
        if seen != set(by_repository):
            raise GitHubRepositoryCompositionError(
                "GitHub multi-Repository composition requires work for every Repository"
            )


class GitHubRepositoryCompositionServiceV1:
    """Run existing local work and code paths under one exact Repository authority boundary."""

    def __init__(
        self,
        work_importer: GitHubWorkImporterV1,
        code_index_builder: GitHubCodeIndexBuilderV1,
    ) -> None:
        self._work_importer = work_importer
        self._code_index_builder = code_index_builder

    def run(
        self,
        outputs: tuple[NormalizationOutputV1, ...],
        *,
        repository_root: Path,
        authority: TrustedGitHubAuthorityV1,
        code_authority: CodeIndexAuthorityV1,
        active_descriptor: SourceDescriptor,
        identity: CodeIndexGenerationIdentityV1,
        work_receipt_path: Path,
        composition_receipt_path: Path,
        limits: TrialImportLimitsV1 | None = None,
    ) -> GitHubRepositoryCompositionReceiptV1:
        authority = _validated_github_authority(authority)
        code_authority = _validated_code_authority(code_authority)
        active_descriptor = _validated_descriptor(active_descriptor)
        identity = _validated_identity(identity)
        if not repository_root.is_absolute() or not repository_root.is_dir():
            raise ValueError("GitHub composition repository root must be an absolute directory")
        if repository_root.is_symlink():
            raise ValueError("GitHub composition repository root cannot be a symbolic link")
        if work_receipt_path.absolute() == composition_receipt_path.absolute():
            raise ValueError("work and composition receipts require distinct paths")
        self._validate_authority_alignment(
            authority,
            code_authority=code_authority,
            descriptor=active_descriptor,
            identity=identity,
        )
        self._validate_normalized_work(outputs, authority=authority, identity=identity)

        work_receipt = self._work_importer.run(
            outputs,
            authority=authority,
            active_descriptor=active_descriptor,
            receipt_path=work_receipt_path,
            limits=limits,
        )
        work_receipt = _validated_work_receipt(work_receipt)
        if work_receipt.repository_ids != (identity.provider_repository_id,):
            raise GitHubRepositoryCompositionError(
                "GitHub composition work receipt must cover exactly one Repository"
            )
        if (
            work_receipt.tenant_id != identity.tenant_id
            or work_receipt.source_instance_id != identity.source_instance_id
            or work_receipt.connector_installation_id != code_authority.connector_installation_id
            or work_receipt.installation_generation != identity.installation_generation
        ):
            raise GitHubRepositoryCompositionError(
                "GitHub composition work receipt changed the trusted authority"
            )

        code_receipt = self._code_index_builder.build(
            repository_root,
            identity=identity,
            authority=code_authority,
            promote_default=False,
        )
        code_receipt = _validated_code_receipt(code_receipt, required_status="ready")
        expected_generation = derive_code_index_generation_id_v1(identity)
        if code_receipt.generation_id != expected_generation:
            raise GitHubRepositoryCompositionError(
                "GitHub composition code receipt does not match the exact generation"
            )
        _validate_embedding_identity(identity, code_receipt)
        expected_profile = (
            "cocoindex_core_v1"
            if identity.file_selection_policy_digest
            == COCOINDEX_CODE_FILE_SELECTION_POLICY_DIGEST_V1
            else "owned_tree_sitter_v1"
        )
        if code_receipt.extraction_profile != expected_profile:
            raise GitHubRepositoryCompositionError(
                "GitHub composition code receipt profile does not match the exact generation"
            )

        receipt = GitHubRepositoryCompositionReceiptV1(
            tenant_id=identity.tenant_id,
            source_instance_id=str(identity.source_instance_id),
            connector_installation_id=code_authority.connector_installation_id,
            installation_generation=identity.installation_generation,
            provider_repository_id=identity.provider_repository_id,
            repository_commit_sha=identity.repository_commit_sha,
            work_receipt_digest=_contract_digest(work_receipt.model_dump(mode="json")),
            work_corpus_digest=work_receipt.corpus_digest,
            work_evidence_count=work_receipt.evidence_count,
            work_ready_routes=work_receipt.ready_routes,
            code_receipt_digest=_contract_digest(code_receipt.model_dump(mode="json")),
            code_generation_id=code_receipt.generation_id,
            code_graph_digest=code_receipt.graph_digest,
            code_total_files=code_receipt.total_files,
            code_selected_files=code_receipt.selected_files,
            code_parsed_files=code_receipt.parsed_files,
            code_excluded_files=code_receipt.excluded_files,
            code_failed_files=code_receipt.failed_files,
            code_chunk_count=code_receipt.chunk_count,
            code_symbol_count=code_receipt.symbol_count,
            code_edge_count=code_receipt.edge_count,
            code_extraction_profile=code_receipt.extraction_profile,
            code_syntax_diagnostics_available=code_receipt.syntax_diagnostics_available,
            code_symbol_enrichment_eligible_files=(code_receipt.symbol_enrichment_eligible_files),
            code_symbol_enrichment_completed_files=(code_receipt.symbol_enrichment_completed_files),
            code_symbol_enrichment_failed_files=code_receipt.symbol_enrichment_failed_files,
            code_tree_sitter_complete=code_receipt.tree_sitter_complete,
            code_embedding_enabled=code_receipt.embedding_enabled,
            code_embedding_complete=code_receipt.embedding_complete,
            code_embedded_chunks=code_receipt.embedded_chunks,
            code_reused_chunk_embeddings=code_receipt.reused_chunk_embeddings,
        )
        _atomic_receipt(composition_receipt_path, receipt)
        self._code_index_builder.promote_default_generations((identity,), authority=code_authority)
        return receipt

    @staticmethod
    def _validate_authority_alignment(
        authority: TrustedGitHubAuthorityV1,
        *,
        code_authority: CodeIndexAuthorityV1,
        descriptor: SourceDescriptor,
        identity: CodeIndexGenerationIdentityV1,
    ) -> None:
        installation = authority.installation
        if not installation.active or not code_authority.active:
            raise PermissionError("GitHub composition requires active authorities")
        if identity.tenant_id != installation.tenant_id:
            raise ValueError("GitHub composition identity tenant does not match authority")
        if identity.branch_role != "default":
            raise ValueError("GitHub composition requires the default-branch graph role")
        if (
            code_authority.tenant_id != installation.tenant_id
            or code_authority.source_instance_id != installation.source_instance_id
            or code_authority.connector_installation_id != installation.connector_installation_id
            or code_authority.installation_generation != installation.installation_generation
        ):
            raise PermissionError("GitHub composition authority identities do not match")
        if (
            identity.source_instance_id != installation.source_instance_id
            or identity.installation_generation != installation.installation_generation
        ):
            raise ValueError("GitHub composition generation authority does not match installation")
        repository_id = identity.provider_repository_id
        if (
            repository_id not in authority.allowed_repository_ids
            or repository_id not in code_authority.allowed_repository_ids
            or not any(
                item.repository_id == repository_id for item in authority.accepted_repository_access
            )
        ):
            raise PermissionError("GitHub composition Repository is outside current authority")
        if (
            descriptor.tenant_id != installation.tenant_id
            or descriptor.source_instance_id != installation.source_instance_id
            or descriptor.source_type != "github"
            or descriptor.revision_capability is not RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
        ):
            raise ValueError("GitHub composition source descriptor does not match authority")
        if identity.dependency_resolver_policy_digest != DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1:
            raise ValueError("GitHub local composition requires disabled dependency resolution")
        if identity.scip_indexer_matrix_digest is not None:
            raise ValueError("GitHub local composition does not accept SCIP generation authority")
        if identity.embedding_model_digest is not None and (
            identity.embedding_model_digest != JINA_CODE_MODEL_DIGEST_V1
            or identity.embedding_dimensions != JINA_CODE_MODEL_DIMENSIONS_V1
        ):
            raise ValueError("GitHub local composition requires the pinned code embedding identity")

    @staticmethod
    def _validate_normalized_work(
        outputs: tuple[NormalizationOutputV1, ...],
        *,
        authority: TrustedGitHubAuthorityV1,
        identity: CodeIndexGenerationIdentityV1,
    ) -> None:
        if type(outputs) is not tuple or not outputs:
            raise TypeError("GitHub composition requires a nonempty exact output tuple")
        installation = authority.installation
        for output in outputs:
            if type(output) is not NormalizationOutputV1:
                raise TypeError("GitHub composition requires exact normalization outputs")
            if output.kind is not NormalizationOutputKindV1.NORMALIZED_ENVELOPE:
                raise ValueError("GitHub composition accepts only normalized envelopes")
            envelope = deserialize_normalized_envelope(output.payload)
            if not isinstance(envelope.root, EvidenceSnapshotEnvelopeV1):
                raise ValueError("GitHub composition accepts only Evidence snapshots")
            assertion = envelope.root.authority_assertion
            claim = envelope.root.payload.primary_object_claim
            if (
                assertion.tenant_id != installation.tenant_id
                or assertion.source_instance_id != installation.source_instance_id
                or assertion.connector_installation_id != installation.connector_installation_id
                or assertion.installation_generation != installation.installation_generation
                or assertion.source_type != "github"
            ):
                raise PermissionError("normalized work authority does not match composition")
            if claim.reference_namespace != "github.repository.id" or claim.reference_value != str(
                identity.provider_repository_id
            ):
                raise PermissionError("normalized work Repository does not match code generation")


def _validated_github_authority(value: TrustedGitHubAuthorityV1) -> TrustedGitHubAuthorityV1:
    if type(value) is not TrustedGitHubAuthorityV1:
        raise TypeError("GitHub composition requires exact trusted GitHub authority")
    return TrustedGitHubAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_code_authority(value: CodeIndexAuthorityV1) -> CodeIndexAuthorityV1:
    if type(value) is not CodeIndexAuthorityV1:
        raise TypeError("GitHub composition requires exact code-index authority")
    return CodeIndexAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_descriptor(value: SourceDescriptor) -> SourceDescriptor:
    if type(value) is not SourceDescriptor:
        raise TypeError("GitHub composition requires exact source descriptor")
    return SourceDescriptor.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_identity(value: CodeIndexGenerationIdentityV1) -> CodeIndexGenerationIdentityV1:
    canonical_code_index_generation_identity_bytes_v1(value)
    return CodeIndexGenerationIdentityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _validated_work_receipt(value: TrialCanonicalImportReceiptV4) -> TrialCanonicalImportReceiptV4:
    if type(value) is not TrialCanonicalImportReceiptV4:
        raise TypeError("GitHub composition requires exact work import receipt")
    return TrialCanonicalImportReceiptV4.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _validated_code_receipt(
    value: CodeIndexBuildReceiptV1, *, required_status: Literal["current", "ready"] = "current"
) -> CodeIndexBuildReceiptV1:
    if type(value) is not CodeIndexBuildReceiptV1:
        raise TypeError("GitHub composition requires exact code-index receipt")
    validated = CodeIndexBuildReceiptV1.model_validate(value.model_dump(mode="python"), strict=True)
    if validated.status != required_status:
        raise ValueError(f"GitHub composition requires a {required_status} default code graph")
    return validated


def _contract_digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
