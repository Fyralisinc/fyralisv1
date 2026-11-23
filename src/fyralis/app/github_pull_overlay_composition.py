"""Provider-free composition of a sealed GitHub PR into one registered code overlay."""

import shutil
import stat
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.app.github_overlay_registry import GitHubPullOverlayRegistryV1
from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
from fyralis.app.github_repository_composition import GitHubRepositoryCompositionReceiptV1
from fyralis.app.source_trial import _atomic_receipt
from fyralis.code_index import (
    CodeIndexAuthorityV1,
    CodeIndexBuildReceiptV1,
    CodeIndexGenerationIdentityV1,
    canonical_code_index_generation_identity_bytes_v1,
    derive_code_index_generation_id_v1,
)
from fyralis.connectors import (
    GitHubInstallationAuthorityV1,
    GitHubPullCodeContextCustodyReceiptV1,
    GitHubPullFileStatusV1,
    TrialFileCustody,
    replay_github_pull_code_context_v1,
)
from fyralis.foundation import Contract, EvidenceId, SourceInstanceId, TenantId
from fyralis.ingestion import TrustedGitHubAuthorityV1

ConnectionFactory = Callable[[], Connection[Any]]
PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]


class GitHubPullOverlayCompositionError(RuntimeError):
    pass


class GitHubExactCheckoutVerifierV1(Protocol):
    def verify(self, root: Path, expected_commit: str) -> str: ...


class GitHubOverlayIndexBuilderV1(Protocol):
    def build(
        self,
        root: Path,
        *,
        identity: CodeIndexGenerationIdentityV1,
        authority: CodeIndexAuthorityV1,
    ) -> CodeIndexBuildReceiptV1: ...


class GitHubPullEvidenceResolverV1(Protocol):
    def resolve(
        self,
        *,
        authority: TrustedGitHubAuthorityV1,
        repository_id: int,
        pull_number: int,
        provider_pull_request_id: int,
    ) -> tuple[EvidenceId, ...]: ...


class GitHubPullOverlayCompositionReceiptV1(Contract):
    schema_version: Literal["github-pull-overlay-composition-v1"] = (
        "github-pull-overlay-composition-v1"
    )
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: str
    installation_generation: PositiveInteger
    provider_repository_id: PositiveInteger
    pull_number: PositiveInteger
    provider_pull_request_id: PositiveInteger
    base_commit_sha: CommitSha
    base_generation_id: GenerationId
    head_commit_sha: CommitSha
    head_generation_id: GenerationId
    relationship_digest: Sha256Hex
    capture_digest: Sha256Hex
    changed_paths: tuple[str, ...]
    indexed_head_paths: tuple[str, ...]
    evidence_count: PositiveInteger
    graph_digest: Sha256Hex
    total_files: NonNegativeInteger
    selected_files: NonNegativeInteger
    parsed_files: NonNegativeInteger
    excluded_files: NonNegativeInteger
    failed_files: NonNegativeInteger
    chunk_count: NonNegativeInteger
    symbol_count: NonNegativeInteger
    edge_count: NonNegativeInteger
    embedding_enabled: bool = False
    embedding_complete: bool = False
    embedded_chunks: NonNegativeInteger = 0
    reused_chunk_embeddings: NonNegativeInteger = 0
    extraction_profile: Literal["owned_tree_sitter_v1", "cocoindex_core_v1"] = (
        "owned_tree_sitter_v1"
    )
    syntax_diagnostics_available: bool = True
    symbol_enrichment_eligible_files: NonNegativeInteger | None = None
    symbol_enrichment_completed_files: NonNegativeInteger | None = None
    symbol_enrichment_failed_files: NonNegativeInteger | None = None
    tree_sitter_complete: bool
    status: Literal["ready_registered"] = "ready_registered"
    model_calls_external: Literal[0] = 0
    think_runs: Literal[0] = 0

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "GitHubPullOverlayCompositionReceiptV1":
        if self.selected_files + self.excluded_files != self.total_files:
            raise ValueError("GitHub overlay files do not partition the inventory")
        if self.parsed_files + self.failed_files != self.selected_files:
            raise ValueError("GitHub overlay parse counts do not cover selected files")
        if self.tree_sitter_complete != (self.failed_files == 0):
            raise ValueError("GitHub overlay Tree-sitter completeness does not match failures")
        if self.embedding_complete and not self.embedding_enabled:
            raise ValueError("complete GitHub overlay embeddings require an enabled generation")
        if not self.embedding_enabled and (
            self.embedded_chunks or self.reused_chunk_embeddings
        ):
            raise ValueError("disabled GitHub overlay embeddings cannot report vector coverage")
        if self.embedding_enabled and (
            not self.embedding_complete
            or self.embedded_chunks + self.reused_chunk_embeddings != self.chunk_count
        ):
            raise ValueError("GitHub overlay embedding coverage must include every code chunk")
        if not set(self.indexed_head_paths).issubset(self.changed_paths):
            raise ValueError("GitHub overlay indexed paths must be changed paths")
        if self.extraction_profile == "owned_tree_sitter_v1" and not (
            self.syntax_diagnostics_available
        ):
            raise ValueError("owned GitHub overlay requires syntax diagnostics")
        if self.extraction_profile == "cocoindex_core_v1" and self.syntax_diagnostics_available:
            raise ValueError("CocoIndex GitHub overlay does not expose syntax diagnostics")
        enrichment_counts = (
            self.symbol_enrichment_eligible_files,
            self.symbol_enrichment_completed_files,
            self.symbol_enrichment_failed_files,
        )
        if any(value is None for value in enrichment_counts):
            if not all(value is None for value in enrichment_counts):
                raise ValueError(
                    "GitHub overlay symbol enrichment counts must be wholly present or absent"
                )
        else:
            eligible, completed, failed = enrichment_counts
            assert eligible is not None and completed is not None and failed is not None
            if self.extraction_profile != "cocoindex_core_v1":
                raise ValueError("GitHub overlay enrichment coverage requires CocoIndex")
            if eligible != completed + failed or eligible > self.selected_files:
                raise ValueError("GitHub overlay symbol enrichment counts are incoherent")
        return self


class LocalGitExactCheckoutVerifierV1:
    """Verify a local checkout without fetching or modifying it."""

    def verify(self, root: Path, expected_commit: str) -> str:
        if not root.is_absolute() or root.is_symlink() or not root.is_dir():
            raise ValueError("GitHub checkout root must be an absolute nonsymlink directory")

        def git(*arguments: str) -> str:
            try:
                result = subprocess.run(
                    ("git", "-C", str(root), *arguments),
                    check=True,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
            except (OSError, subprocess.SubprocessError) as error:
                raise ValueError("GitHub checkout could not be verified") from error
            return result.stdout.strip()

        if Path(git("rev-parse", "--show-toplevel")).resolve() != root.resolve():
            raise ValueError("GitHub checkout root is not the Repository root")
        head = git("rev-parse", "--verify", "HEAD")
        if head != expected_commit:
            raise ValueError("GitHub checkout is not at the exact expected commit")
        if git("status", "--porcelain=v1", "--untracked-files=all"):
            raise ValueError("GitHub overlay composition requires a clean checkout")
        return head


class PostgresGitHubPullEvidenceResolverV1:
    """Resolve the current ready authored PR Evidence from canonical storage."""

    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def resolve(
        self,
        *,
        authority: TrustedGitHubAuthorityV1,
        repository_id: int,
        pull_number: int,
        provider_pull_request_id: int,
    ) -> tuple[EvidenceId, ...]:
        installation = authority.installation
        if provider_pull_request_id < 1:
            raise GitHubPullOverlayCompositionError("GitHub pull provider identity is invalid")
        source_locator = f"github:repository:{repository_id}:pull:{pull_number}"
        with self._connect() as connection, connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            rows = connection.execute(
                """
                SELECT source_item.source_item_key, item.evidence_id,
                       item.source_locator, item.attributes
                FROM evidence.source_items AS source_item
                JOIN evidence.items AS item
                  ON item.tenant_id=source_item.tenant_id
                 AND item.evidence_id=source_item.current_head_evidence_id
                WHERE source_item.tenant_id=%s AND source_item.source_instance_id=%s
                  AND item.source_locator=%s
                  AND EXISTS (
                    SELECT 1 FROM evidence.route_outbox AS route
                    JOIN evidence.route_readiness AS readiness
                      ON readiness.tenant_id=route.tenant_id
                     AND readiness.route_event_id=route.event_id
                    WHERE route.tenant_id=item.tenant_id
                      AND route.evidence_id=item.evidence_id
                      AND readiness.current_decision='READY_FOR_THINK'
                  )
                """,
                (
                    str(installation.tenant_id),
                    str(installation.source_instance_id),
                    source_locator,
                ),
            ).fetchall()
        by_signal_type: dict[str, tuple[Any, ...]] = {}
        for row in rows:
            try:
                attributes = {str(item[0]): str(item[1]) for item in row[3]}
            except (TypeError, ValueError, IndexError) as error:
                raise GitHubPullOverlayCompositionError(
                    "GitHub pull Evidence attributes are invalid"
                ) from error
            signal_type = attributes.get("native_signal_type")
            if signal_type not in {
                "github.pull_request.authored_content",
                "github.pull_request.provider_lifecycle",
            }:
                continue
            if signal_type in by_signal_type:
                raise GitHubPullOverlayCompositionError(
                    "GitHub pull has ambiguous current Evidence"
                )
            by_signal_type[signal_type] = row
        if set(by_signal_type) != {
            "github.pull_request.authored_content",
            "github.pull_request.provider_lifecycle",
        }:
            raise GitHubPullOverlayCompositionError(
                "GitHub pull lacks current READY_FOR_THINK authored or lifecycle Evidence"
            )
        row = by_signal_type["github.pull_request.authored_content"]
        lifecycle_row = by_signal_type["github.pull_request.provider_lifecycle"]
        try:
            attributes = {str(item[0]): str(item[1]) for item in row[3]}
            lifecycle = {str(item[0]): str(item[1]) for item in lifecycle_row[3]}
        except (TypeError, ValueError, IndexError) as error:
            raise GitHubPullOverlayCompositionError(
                "GitHub pull Evidence attributes are invalid"
            ) from error
        expected = {
            "github_number": str(pull_number),
            "native_signal_type": "github.pull_request.authored_content",
            "source_primary_claim_kind": "source_grounded_primary_object",
            "source_primary_object_kind": "repository",
            "source_primary_reference_namespace": "github.repository.id",
            "source_primary_reference_value": str(repository_id),
            "source_primary_relationship": "pr_targets_repository",
        }
        if any(attributes.get(key) != value for key, value in expected.items()) or str(row[2]) != (
            f"github:repository:{repository_id}:pull:{pull_number}"
        ):
            raise GitHubPullOverlayCompositionError(
                "GitHub pull Evidence does not match the sealed PR relationship"
            )
        lifecycle_expected = {
            "github_number": str(pull_number),
            "github_state": "open",
            "native_signal_type": "github.pull_request.provider_lifecycle",
            "source_primary_claim_kind": "source_grounded_primary_object",
            "source_primary_object_kind": "repository",
            "source_primary_reference_namespace": "github.repository.id",
            "source_primary_reference_value": str(repository_id),
            "source_primary_relationship": "pr_targets_repository",
        }
        if any(lifecycle.get(key) != value for key, value in lifecycle_expected.items()) or str(
            lifecycle_row[2]
        ) != (f"github:repository:{repository_id}:pull:{pull_number}"):
            raise GitHubPullOverlayCompositionError(
                "GitHub pull lifecycle Evidence is not current and open"
            )
        return (EvidenceId(str(row[1])),)


class GitHubPullOverlayCompositionServiceV1:
    """Build and register one exact changed-file overlay; never promote it as default."""

    def __init__(
        self,
        *,
        index_builder: GitHubOverlayIndexBuilderV1,
        overlay_registry: GitHubPullOverlayRegistryV1,
        evidence_resolver: GitHubPullEvidenceResolverV1,
        checkout_verifier: GitHubExactCheckoutVerifierV1,
    ) -> None:
        self._index_builder = index_builder
        self._overlay_registry = overlay_registry
        self._evidence_resolver = evidence_resolver
        self._checkout_verifier = checkout_verifier

    def run(
        self,
        custody: TrialFileCustody,
        *,
        custody_receipt: GitHubPullCodeContextCustodyReceiptV1,
        acquisition_authority: GitHubInstallationAuthorityV1,
        github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
        code_authority_reader: Callable[[], CodeIndexAuthorityV1],
        default_composition: GitHubRepositoryCompositionReceiptV1,
        base_identity: CodeIndexGenerationIdentityV1,
        base_checkout_root: Path,
        head_checkout_root: Path,
        receipt_path: Path,
    ) -> GitHubPullOverlayCompositionReceiptV1:
        receipt = GitHubPullCodeContextCustodyReceiptV1.model_validate(
            custody_receipt.model_dump(mode="python"), strict=True
        )
        acquisition = GitHubInstallationAuthorityV1.model_validate(
            acquisition_authority.model_dump(mode="python"), strict=True
        )
        github = _validated_github_authority(github_authority_reader())
        code = _validated_code_authority(code_authority_reader())
        composition = GitHubRepositoryCompositionReceiptV1.model_validate(
            default_composition.model_dump(mode="python"), strict=True
        )
        base_identity = _validated_identity(base_identity)
        _validate_authority(
            acquisition,
            github=github,
            code=code,
            repository_id=receipt.repository_id,
        )
        _validate_base(composition, base_identity=base_identity, code=code)
        replay = replay_github_pull_code_context_v1(
            custody,
            authority=acquisition,
            repository_id=receipt.repository_id,
            pull_number=receipt.pull_number,
        )
        if replay.receipt != receipt:
            raise GitHubPullOverlayCompositionError(
                "GitHub pull custody receipt does not match its sealed replay"
            )
        context = replay.context
        if not context.head_is_target_repository:
            raise PermissionError("GitHub pull fork head is outside target-Repository authority")
        if context.base.commit_sha != composition.repository_commit_sha:
            raise GitHubPullOverlayCompositionError(
                "GitHub pull base does not match the current default composition"
            )
        if context.base.commit_sha == context.head.commit_sha or not context.changed_files:
            raise GitHubPullOverlayCompositionError("GitHub pull has no distinct changed head")

        changed_paths = tuple(
            sorted(
                {
                    path
                    for item in context.changed_files
                    for path in (item.path, item.previous_path)
                    if path is not None
                }
            )
        )
        head_paths = tuple(
            item.path
            for item in context.changed_files
            if item.status is not GitHubPullFileStatusV1.REMOVED
        )
        evidence_ids = self._evidence_resolver.resolve(
            authority=github,
            repository_id=context.target_repository_id,
            pull_number=context.pull_number,
            provider_pull_request_id=context.provider_pull_request_id,
        )
        if not evidence_ids:
            raise GitHubPullOverlayCompositionError("GitHub pull Evidence resolver returned empty")
        self._checkout_verifier.verify(base_checkout_root, context.base.commit_sha)
        self._checkout_verifier.verify(head_checkout_root, context.head.commit_sha)
        head_identity = base_identity.model_copy(
            update={
                "repository_commit_sha": context.head.commit_sha,
                "branch_role": "pull_request_head_overlay",
            }
        )
        head_identity = _validated_identity(head_identity)

        with tempfile.TemporaryDirectory(prefix="fyralis-github-pr-overlay-") as directory:
            staged_root = Path(directory)
            _stage_exact_head_paths(head_checkout_root, staged_root, head_paths)
            build = self._index_builder.build(
                staged_root,
                identity=head_identity,
                authority=code,
            )
        build = CodeIndexBuildReceiptV1.model_validate(build.model_dump(mode="python"), strict=True)
        if (
            build.status != "ready"
            or build.generation_id != derive_code_index_generation_id_v1(head_identity)
            or build.total_files != len(head_paths)
        ):
            raise GitHubPullOverlayCompositionError(
                "GitHub pull head build did not produce the exact ready inventory"
            )
        expected_embedding = head_identity.embedding_model_digest is not None
        if (
            build.embedding_enabled != expected_embedding
            or build.embedding_complete != expected_embedding
        ):
            raise GitHubPullOverlayCompositionError(
                "GitHub pull head embedding coverage does not match the exact generation"
            )

        current_github = _validated_github_authority(github_authority_reader())
        current_code = _validated_code_authority(code_authority_reader())
        if current_github != github or current_code != code:
            raise PermissionError("GitHub pull authority changed during overlay build")
        _validate_authority(
            acquisition,
            github=current_github,
            code=current_code,
            repository_id=context.target_repository_id,
        )
        self._checkout_verifier.verify(base_checkout_root, context.base.commit_sha)
        self._checkout_verifier.verify(head_checkout_root, context.head.commit_sha)
        if (
            self._evidence_resolver.resolve(
                authority=current_github,
                repository_id=context.target_repository_id,
                pull_number=context.pull_number,
                provider_pull_request_id=context.provider_pull_request_id,
            )
            != evidence_ids
        ):
            raise PermissionError("GitHub pull Evidence changed during overlay build")

        overlay = GitHubPullCodeOverlayV1(
            tenant_id=current_github.installation.tenant_id,
            source_instance_id=str(current_github.installation.source_instance_id),
            connector_installation_id=current_github.installation.connector_installation_id,
            installation_generation=current_github.installation.installation_generation,
            provider_repository_id=context.target_repository_id,
            pull_number=context.pull_number,
            provider_pull_request_id=context.provider_pull_request_id,
            evidence_ids=evidence_ids,
            base_commit_sha=context.base.commit_sha,
            base_generation_id=composition.code_generation_id,
            head_commit_sha=context.head.commit_sha,
            head_generation_id=build.generation_id,
            relationship_digest=receipt.relationship_digest,
            capture_digest=receipt.capture_digest,
            changed_paths=changed_paths,
        )
        self._overlay_registry.register(overlay, authority=current_code)
        result = GitHubPullOverlayCompositionReceiptV1(
            tenant_id=overlay.tenant_id,
            source_instance_id=SourceInstanceId(overlay.source_instance_id),
            connector_installation_id=overlay.connector_installation_id,
            installation_generation=overlay.installation_generation,
            provider_repository_id=overlay.provider_repository_id,
            pull_number=overlay.pull_number,
            provider_pull_request_id=overlay.provider_pull_request_id,
            base_commit_sha=overlay.base_commit_sha,
            base_generation_id=overlay.base_generation_id,
            head_commit_sha=overlay.head_commit_sha,
            head_generation_id=overlay.head_generation_id,
            relationship_digest=overlay.relationship_digest,
            capture_digest=overlay.capture_digest,
            changed_paths=overlay.changed_paths,
            indexed_head_paths=head_paths,
            evidence_count=len(evidence_ids),
            graph_digest=build.graph_digest,
            total_files=build.total_files,
            selected_files=build.selected_files,
            parsed_files=build.parsed_files,
            excluded_files=build.excluded_files,
            failed_files=build.failed_files,
            chunk_count=build.chunk_count,
            symbol_count=build.symbol_count,
            edge_count=build.edge_count,
            embedding_enabled=build.embedding_enabled,
            embedding_complete=build.embedding_complete,
            embedded_chunks=build.embedded_chunks,
            reused_chunk_embeddings=build.reused_chunk_embeddings,
            extraction_profile=build.extraction_profile,
            syntax_diagnostics_available=build.syntax_diagnostics_available,
            symbol_enrichment_eligible_files=build.symbol_enrichment_eligible_files,
            symbol_enrichment_completed_files=build.symbol_enrichment_completed_files,
            symbol_enrichment_failed_files=build.symbol_enrichment_failed_files,
            tree_sitter_complete=build.tree_sitter_complete,
        )
        _atomic_receipt(receipt_path, result)
        return result


def _validated_github_authority(value: TrustedGitHubAuthorityV1) -> TrustedGitHubAuthorityV1:
    if type(value) is not TrustedGitHubAuthorityV1:
        raise TypeError("GitHub overlay composition requires exact GitHub authority")
    return TrustedGitHubAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_code_authority(value: CodeIndexAuthorityV1) -> CodeIndexAuthorityV1:
    if type(value) is not CodeIndexAuthorityV1:
        raise TypeError("GitHub overlay composition requires exact code authority")
    return CodeIndexAuthorityV1.model_validate(value.model_dump(mode="python"), strict=True)


def _validated_identity(value: CodeIndexGenerationIdentityV1) -> CodeIndexGenerationIdentityV1:
    canonical_code_index_generation_identity_bytes_v1(value)
    return CodeIndexGenerationIdentityV1.model_validate(
        value.model_dump(mode="python"), strict=True
    )


def _validate_authority(
    acquisition: GitHubInstallationAuthorityV1,
    *,
    github: TrustedGitHubAuthorityV1,
    code: CodeIndexAuthorityV1,
    repository_id: int,
) -> None:
    installation = github.installation
    expected = (
        installation.tenant_id,
        installation.source_instance_id,
        installation.connector_installation_id,
        installation.installation_generation,
    )
    if (
        not installation.active
        or not acquisition.enabled
        or (
            acquisition.tenant_id,
            acquisition.source_instance_id,
            acquisition.connector_installation_id,
            acquisition.installation_generation,
        )
        != expected
        or repository_id not in acquisition.allowed_repository_ids
        or repository_id not in github.allowed_repository_ids
        or not any(
            item.repository_id == repository_id for item in github.accepted_repository_access
        )
    ):
        raise PermissionError("GitHub pull acquisition authority does not match current access")
    if (
        not code.active
        or (
            code.tenant_id,
            code.source_instance_id,
            code.connector_installation_id,
            code.installation_generation,
        )
        != expected
        or repository_id not in code.allowed_repository_ids
    ):
        raise PermissionError("GitHub pull code authority does not match current access")


def _validate_base(
    composition: GitHubRepositoryCompositionReceiptV1,
    *,
    base_identity: CodeIndexGenerationIdentityV1,
    code: CodeIndexAuthorityV1,
) -> None:
    expected_embedding = base_identity.embedding_model_digest is not None
    if (
        base_identity.branch_role not in {"default", "pull_request_base"}
        or derive_code_index_generation_id_v1(base_identity) != composition.code_generation_id
        or base_identity.tenant_id != composition.tenant_id
        or str(base_identity.source_instance_id) != composition.source_instance_id
        or base_identity.installation_generation != composition.installation_generation
        or base_identity.provider_repository_id != composition.provider_repository_id
        or base_identity.repository_commit_sha != composition.repository_commit_sha
        or code.connector_installation_id != composition.connector_installation_id
        or composition.code_embedding_enabled != expected_embedding
        or composition.code_embedding_complete != expected_embedding
    ):
        raise GitHubPullOverlayCompositionError(
            "GitHub pull base identity does not match the default composition"
        )


def _stage_exact_head_paths(source_root: Path, staged_root: Path, paths: tuple[str, ...]) -> None:
    resolved_source = source_root.resolve(strict=True)
    for relative in paths:
        source = source_root / relative
        try:
            metadata = source.lstat()
            resolved = source.resolve(strict=True)
        except FileNotFoundError as error:
            raise GitHubPullOverlayCompositionError(
                "GitHub pull changed head path is absent from the exact checkout"
            ) from error
        if not stat.S_ISREG(metadata.st_mode) or source.is_symlink():
            raise GitHubPullOverlayCompositionError(
                "GitHub pull changed head path must be a regular nonsymlink file"
            )
        if not resolved.is_relative_to(resolved_source):
            raise GitHubPullOverlayCompositionError(
                "GitHub pull changed head path escapes the exact checkout"
            )
        destination = staged_root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
