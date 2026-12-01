"""Provider-free selection of exact unmerged GitHub pull-request code overlays."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.app.github_repository_composition import (
    GitHubMultiRepositoryCompositionReceiptV1,
    GitHubRepositoryCompositionReceiptV1,
)
from fyralis.code_index import (
    CodeIndexAuthorityV1,
    CodeIndexGenerationIdentityV1,
    derive_code_index_generation_id_v1,
)
from fyralis.foundation import Contract, EvidenceId, PrincipalContext, TenantId, can_read
from fyralis.ingestion import TrustedGitHubAuthorityV1
from fyralis.semantic_loop import InlineCodeSearchRequestV2

PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]


@dataclass(frozen=True)
class _DefaultCodeSnapshot:
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int
    provider_repository_id: int
    repository_commit_sha: str
    code_generation_id: str


class GitHubPullCodeOverlayV1(Contract):
    """Exact changed-file head snapshot linked to issued PR Evidence; always unmerged."""

    schema_version: Literal["github-pull-code-overlay-v1"] = "github-pull-code-overlay-v1"
    tenant_id: TenantId
    source_instance_id: str
    connector_installation_id: str
    installation_generation: PositiveInteger
    provider_repository_id: PositiveInteger
    pull_number: PositiveInteger
    provider_pull_request_id: PositiveInteger
    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=8)]
    base_commit_sha: CommitSha
    base_generation_id: GenerationId
    head_commit_sha: CommitSha
    head_generation_id: GenerationId
    relationship_digest: Sha256Hex
    capture_digest: Sha256Hex
    changed_paths: Annotated[tuple[str, ...], Field(min_length=1, max_length=3000)]
    snapshot_kind: Literal["pull_request_head_overlay"] = "pull_request_head_overlay"
    unmerged: Literal[True] = True
    link_authority: Literal["github_pr_head_overlay_exact"] = "github_pr_head_overlay_exact"

    @field_validator("evidence_ids")
    @classmethod
    def evidence_is_canonical(cls, value: tuple[EvidenceId, ...]) -> tuple[EvidenceId, ...]:
        if any(not str(item).strip() for item in value) or len(value) != len(set(value)):
            raise ValueError("GitHub pull overlay values must be unique")
        return tuple(sorted(value))

    @field_validator("changed_paths")
    @classmethod
    def paths_are_sorted(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if value != tuple(sorted(value)) or len(value) != len(set(value)):
            raise ValueError("GitHub pull overlay paths must be sorted")
        if any(
            not item
            or item.startswith("/")
            or "\\" in item
            or "//" in item
            or any(part in {"", ".", ".."} for part in item.split("/"))
            for item in value
        ):
            raise ValueError("GitHub pull overlay paths must be repository-relative")
        return value

    @model_validator(mode="after")
    def head_is_distinct(self) -> "GitHubPullCodeOverlayV1":
        if self.base_commit_sha == self.head_commit_sha:
            raise ValueError("GitHub pull overlay head must differ from its base")
        if self.base_generation_id == self.head_generation_id:
            raise ValueError("GitHub pull overlay generations must be distinct")
        return self


class GitHubCodeSnapshotSelectionV1(Contract):
    need_ordinal: PositiveInteger
    evidence_ids: tuple[EvidenceId, ...]
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    code_generation_id: GenerationId
    base_repository_commit_sha: CommitSha | None
    base_code_generation_id: GenerationId | None
    snapshot_kind: Literal["default_branch", "pull_request_head_overlay"]
    pull_number: PositiveInteger | None
    unmerged: bool
    changed_paths: tuple[str, ...]

    @model_validator(mode="after")
    def kind_is_coherent(self) -> "GitHubCodeSnapshotSelectionV1":
        overlay = self.snapshot_kind == "pull_request_head_overlay"
        if overlay != self.unmerged or overlay != (self.pull_number is not None):
            raise ValueError("GitHub code snapshot selection kind is inconsistent")
        if overlay != (self.base_repository_commit_sha is not None) or overlay != (
            self.base_code_generation_id is not None
        ):
            raise ValueError("GitHub code snapshot selection base identity is inconsistent")
        if not overlay and self.changed_paths:
            raise ValueError("default code snapshot cannot carry PR changed paths")
        return self


class GitHubPullOverlaySelectionResultV1(Contract):
    schema_version: Literal["github-pull-overlay-selection-v1"] = "github-pull-overlay-selection-v1"
    selections: Annotated[tuple[GitHubCodeSnapshotSelectionV1, ...], Field(min_length=1)]


class GitHubPullOverlaySelectorV1:
    """Select one trusted default or PR-head snapshot for each Evidence-scoped question."""

    def __init__(
        self,
        *,
        github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
        code_authority_reader: Callable[[], CodeIndexAuthorityV1],
        principal: PrincipalContext,
        evidence_repository_ids: Mapping[EvidenceId, int],
        default_compositions: tuple[GitHubRepositoryCompositionReceiptV1, ...]
        | GitHubMultiRepositoryCompositionReceiptV1,
        overlays: tuple[GitHubPullCodeOverlayV1, ...],
        pull_base_identities: tuple[CodeIndexGenerationIdentityV1, ...] = (),
    ) -> None:
        if isinstance(default_compositions, GitHubMultiRepositoryCompositionReceiptV1):
            multi = GitHubMultiRepositoryCompositionReceiptV1.model_validate(
                default_compositions.model_dump(mode="python"), strict=True
            )
            validated_defaults = tuple(
                _DefaultCodeSnapshot(
                    tenant_id=multi.tenant_id,
                    source_instance_id=multi.source_instance_id,
                    connector_installation_id=multi.connector_installation_id,
                    installation_generation=multi.installation_generation,
                    provider_repository_id=item.provider_repository_id,
                    repository_commit_sha=item.repository_commit_sha,
                    code_generation_id=item.code_generation_id,
                )
                for item in multi.repositories
            )
        else:
            validated_defaults = tuple(
                _DefaultCodeSnapshot(
                    tenant_id=item.tenant_id,
                    source_instance_id=item.source_instance_id,
                    connector_installation_id=item.connector_installation_id,
                    installation_generation=item.installation_generation,
                    provider_repository_id=item.provider_repository_id,
                    repository_commit_sha=item.repository_commit_sha,
                    code_generation_id=item.code_generation_id,
                )
                for supplied in default_compositions
                for item in (
                    GitHubRepositoryCompositionReceiptV1.model_validate(
                        supplied.model_dump(mode="python"), strict=True
                    ),
                )
            )
        defaults = {item.provider_repository_id: item for item in validated_defaults}
        if not defaults or len(defaults) != len(validated_defaults):
            raise ValueError("GitHub pull overlays require unique default snapshots")
        evidence_map = dict(evidence_repository_ids)
        if not evidence_map or any(
            repository not in defaults for repository in evidence_map.values()
        ):
            raise ValueError("issued Evidence must map to a registered default Repository")
        overlay_by_evidence: dict[EvidenceId, GitHubPullCodeOverlayV1] = {}
        pull_bases = {}
        for supplied in pull_base_identities:
            identity = CodeIndexGenerationIdentityV1.model_validate(
                supplied.model_dump(mode="python"), strict=True
            )
            if identity.branch_role != "pull_request_base":
                raise ValueError("pull base witness must identify an exact PR base snapshot")
            pull_bases[derive_code_index_generation_id_v1(identity)] = identity
        for supplied_overlay in overlays:
            overlay = GitHubPullCodeOverlayV1.model_validate(
                supplied_overlay.model_dump(mode="python"), strict=True
            )
            base = defaults.get(overlay.provider_repository_id)
            if (
                base is None
                or overlay.tenant_id != base.tenant_id
                or overlay.source_instance_id != base.source_instance_id
                or overlay.connector_installation_id != base.connector_installation_id
                or overlay.installation_generation != base.installation_generation
            ):
                raise ValueError(
                    "GitHub pull overlay authority does not match its default snapshot"
                )
            if (overlay.base_commit_sha, overlay.base_generation_id) != (
                base.repository_commit_sha,
                base.code_generation_id,
            ):
                witness = pull_bases.get(overlay.base_generation_id)
                if witness is None or (
                    witness.tenant_id,
                    witness.source_instance_id,
                    witness.installation_generation,
                    witness.provider_repository_id,
                    witness.repository_commit_sha,
                ) != (
                    overlay.tenant_id,
                    overlay.source_instance_id,
                    overlay.installation_generation,
                    overlay.provider_repository_id,
                    overlay.base_commit_sha,
                ):
                    raise ValueError("GitHub pull overlay does not match its exact base snapshot")
            for evidence_id in overlay.evidence_ids:
                if evidence_map.get(evidence_id) != overlay.provider_repository_id:
                    raise ValueError("GitHub pull overlay Evidence does not match its Repository")
                if evidence_id in overlay_by_evidence:
                    raise ValueError("GitHub pull Evidence maps to several overlays")
                overlay_by_evidence[evidence_id] = overlay
        self._github_authority_reader = github_authority_reader
        self._code_authority_reader = code_authority_reader
        self._principal = principal
        self._evidence_repository_ids = evidence_map
        self._defaults = defaults
        self._overlay_by_evidence = overlay_by_evidence

    def select(self, request: InlineCodeSearchRequestV2) -> GitHubPullOverlaySelectionResultV1:
        request = InlineCodeSearchRequestV2.model_validate(
            request.model_dump(mode="python"), strict=True
        )
        github = self._github_authority_reader()
        code = self._code_authority_reader()
        selections = []
        for ordinal, need in enumerate(request.needs, 1):
            try:
                repositories = {self._evidence_repository_ids[item] for item in need.evidence_ids}
            except KeyError as error:
                raise PermissionError(
                    "code question cited Evidence not issued to this turn"
                ) from error
            if len(repositories) != 1:
                raise PermissionError("code question must cite Evidence from one Repository")
            repository_id = next(iter(repositories))
            self._check_access(github, code, repository_id)
            overlays = {
                self._overlay_by_evidence[item]
                for item in need.evidence_ids
                if item in self._overlay_by_evidence
            }
            if len(overlays) > 1:
                raise PermissionError("code question must identify exactly one pull request")
            if overlays:
                overlay = next(iter(overlays))
                selection = GitHubCodeSnapshotSelectionV1(
                    need_ordinal=ordinal,
                    evidence_ids=need.evidence_ids,
                    provider_repository_id=repository_id,
                    repository_commit_sha=overlay.head_commit_sha,
                    code_generation_id=overlay.head_generation_id,
                    base_repository_commit_sha=overlay.base_commit_sha,
                    base_code_generation_id=overlay.base_generation_id,
                    snapshot_kind="pull_request_head_overlay",
                    pull_number=overlay.pull_number,
                    unmerged=True,
                    changed_paths=overlay.changed_paths,
                )
            else:
                default = self._defaults[repository_id]
                selection = GitHubCodeSnapshotSelectionV1(
                    need_ordinal=ordinal,
                    evidence_ids=need.evidence_ids,
                    provider_repository_id=repository_id,
                    repository_commit_sha=default.repository_commit_sha,
                    code_generation_id=default.code_generation_id,
                    base_repository_commit_sha=None,
                    base_code_generation_id=None,
                    snapshot_kind="default_branch",
                    pull_number=None,
                    unmerged=False,
                    changed_paths=(),
                )
            selections.append(selection)
        if self._github_authority_reader() != github or self._code_authority_reader() != code:
            raise PermissionError("GitHub pull overlay authority changed during selection")
        return GitHubPullOverlaySelectionResultV1(selections=tuple(selections))

    def _check_access(
        self,
        github: TrustedGitHubAuthorityV1,
        code: CodeIndexAuthorityV1,
        repository_id: int,
    ) -> None:
        installation = github.installation
        default = self._defaults[repository_id]
        if (
            not installation.active
            or self._principal.tenant_id != installation.tenant_id
            or repository_id not in github.allowed_repository_ids
        ):
            raise PermissionError("GitHub pull overlay is outside current authority")
        if (
            default.tenant_id != installation.tenant_id
            or default.source_instance_id != installation.source_instance_id
            or default.connector_installation_id != installation.connector_installation_id
            or default.installation_generation != installation.installation_generation
        ):
            raise PermissionError("GitHub pull overlay snapshot authority is stale")
        access = next(
            (
                item.access
                for item in github.accepted_repository_access
                if item.repository_id == repository_id
            ),
            None,
        )
        if access is None or not can_read(access, self._principal):
            raise PermissionError("principal cannot read the GitHub pull overlay")
        if (
            not code.active
            or code.tenant_id != installation.tenant_id
            or code.source_instance_id != installation.source_instance_id
            or code.connector_installation_id != installation.connector_installation_id
            or code.installation_generation != installation.installation_generation
            or repository_id not in code.allowed_repository_ids
        ):
            raise PermissionError("GitHub pull overlay code authority does not match")
