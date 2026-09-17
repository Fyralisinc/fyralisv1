"""Access-checked projection of custody-backed GitHub PR file relationships."""

from collections.abc import Callable
from enum import StrEnum
from typing import Annotated, Literal, Protocol

from pydantic import Field, field_validator

from fyralis.app.github_repository_composition import GitHubRepositoryCompositionReceiptV1
from fyralis.code_index import CodeFileContextV1, CodeIndexAuthorityV1
from fyralis.connectors import (
    GitHubInstallationAuthorityV1,
    GitHubPullCodeContextCustodyReceiptV1,
    GitHubPullFileStatusV1,
    TrialFileCustody,
    replay_github_pull_code_context_v1,
)
from fyralis.foundation import Contract, PrincipalContext, SourceInstanceId, TenantId, can_read
from fyralis.ingestion import TrustedGitHubAuthorityV1

PositiveInteger = Annotated[int, Field(ge=1)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
RepositoryPath = Annotated[str, Field(min_length=1, max_length=4096)]
NonBlank = Annotated[str, Field(min_length=1, max_length=1024)]


class GitHubPullFileQueryError(RuntimeError):
    pass


class GitHubPullFileCommitSideV1(StrEnum):
    BASE = "base"
    HEAD = "head"


class GitHubPullFileLinkV1(Contract):
    path: RepositoryPath
    change_status: GitHubPullFileStatusV1
    link_authority: Literal["github_pr_changed_file_exact"] = "github_pr_changed_file_exact"


class GitHubPullFileQueryResultV1(Contract):
    schema_version: Literal["github-pull-file-query-v1"] = "github-pull-file-query-v1"
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    repository_id: PositiveInteger
    pull_number: PositiveInteger
    provider_pull_request_id: PositiveInteger
    relationship_digest: Sha256Hex
    capture_digest: Sha256Hex
    code_generation_id: GenerationId
    repository_commit_sha: CommitSha
    commit_side: GitHubPullFileCommitSideV1
    files: tuple[GitHubPullFileLinkV1, ...]

    @field_validator("files")
    @classmethod
    def files_are_unique_and_sorted(
        cls, value: tuple[GitHubPullFileLinkV1, ...]
    ) -> tuple[GitHubPullFileLinkV1, ...]:
        paths = [item.path for item in value]
        if len(paths) != len(set(paths)):
            raise ValueError("GitHub pull file query paths must be unique")
        if paths != sorted(paths):
            raise ValueError("GitHub pull file query paths must be sorted")
        return value


class GitHubPullFileCodeReaderV1(Protocol):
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
    ) -> tuple[CodeFileContextV1, ...]: ...


class GitHubPullFileCodeQueryResultV1(Contract):
    schema_version: Literal["github-pull-file-code-query-v1"] = "github-pull-file-code-query-v1"
    retrieval_authority: Literal["github_pr_file_generation_exact"] = (
        "github_pr_file_generation_exact"
    )
    file_query: GitHubPullFileQueryResultV1
    code_files: tuple[CodeFileContextV1, ...]

    @field_validator("code_files")
    @classmethod
    def code_files_are_unique_and_sorted(
        cls, value: tuple[CodeFileContextV1, ...]
    ) -> tuple[CodeFileContextV1, ...]:
        paths = [item.path for item in value]
        if paths != sorted(paths) or len(paths) != len(set(paths)):
            raise ValueError("GitHub pull code files must be unique and sorted")
        return value


def _validate_current_authorities(
    acquisition: GitHubInstallationAuthorityV1,
    github: TrustedGitHubAuthorityV1,
    code: CodeIndexAuthorityV1,
    *,
    repository_id: int,
    principal: PrincipalContext,
) -> None:
    if type(acquisition) is not GitHubInstallationAuthorityV1:
        raise TypeError("GitHub pull query requires exact acquisition authority")
    if type(github) is not TrustedGitHubAuthorityV1:
        raise TypeError("GitHub pull query requires exact current GitHub authority")
    if type(code) is not CodeIndexAuthorityV1:
        raise TypeError("GitHub pull query requires exact current code authority")
    acquisition = GitHubInstallationAuthorityV1.model_validate(
        acquisition.model_dump(mode="python"), strict=True
    )
    github = TrustedGitHubAuthorityV1.model_validate(github.model_dump(mode="python"), strict=True)
    code = CodeIndexAuthorityV1.model_validate(code.model_dump(mode="python"), strict=True)
    if type(principal) is not PrincipalContext:
        raise TypeError("GitHub pull query requires an exact principal")
    principal = PrincipalContext.model_validate(principal.model_dump(mode="python"), strict=True)
    installation = github.installation
    identities = (
        acquisition.tenant_id,
        acquisition.source_instance_id,
        acquisition.connector_installation_id,
        acquisition.installation_generation,
    )
    if identities != (
        installation.tenant_id,
        installation.source_instance_id,
        installation.connector_installation_id,
        installation.installation_generation,
    ):
        raise PermissionError("GitHub pull acquisition and current authority do not match")
    if not installation.active or repository_id not in github.allowed_repository_ids:
        raise PermissionError("GitHub pull Repository is outside current authority")
    repository_access = next(
        (
            item.access
            for item in github.accepted_repository_access
            if item.repository_id == repository_id
        ),
        None,
    )
    if repository_access is None:
        raise PermissionError("GitHub pull Repository has no accepted current access")
    if not can_read(repository_access, principal):
        raise PermissionError("GitHub pull principal cannot read the Repository")
    if (
        not code.active
        or code.tenant_id != installation.tenant_id
        or code.source_instance_id != installation.source_instance_id
        or code.connector_installation_id != installation.connector_installation_id
        or code.installation_generation != installation.installation_generation
        or repository_id not in code.allowed_repository_ids
    ):
        raise PermissionError("GitHub pull code authority does not match current Repository access")


def _validate_composition(
    receipt: GitHubRepositoryCompositionReceiptV1,
    *,
    github: TrustedGitHubAuthorityV1,
    repository_id: int,
) -> GitHubRepositoryCompositionReceiptV1:
    if type(receipt) is not GitHubRepositoryCompositionReceiptV1:
        raise TypeError("GitHub pull query requires an exact composition receipt")
    receipt = GitHubRepositoryCompositionReceiptV1.model_validate(
        receipt.model_dump(mode="python"), strict=True
    )
    installation = github.installation
    if (
        receipt.tenant_id != installation.tenant_id
        or receipt.source_instance_id != installation.source_instance_id
        or receipt.connector_installation_id != installation.connector_installation_id
        or receipt.installation_generation != installation.installation_generation
        or receipt.provider_repository_id != repository_id
        or receipt.link_authority != "repository_scope_only"
    ):
        raise PermissionError("GitHub pull composition receipt does not match current authority")
    return receipt


def query_github_pull_files_v1(
    custody: TrialFileCustody,
    *,
    receipt: GitHubPullCodeContextCustodyReceiptV1,
    acquisition_authority: GitHubInstallationAuthorityV1,
    github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
    code_authority_reader: Callable[[], CodeIndexAuthorityV1],
    composition_receipt: GitHubRepositoryCompositionReceiptV1,
    principal: PrincipalContext,
) -> GitHubPullFileQueryResultV1:
    """Return only provider-proven file paths at the composition's exact code commit."""
    if type(receipt) is not GitHubPullCodeContextCustodyReceiptV1:
        raise TypeError("GitHub pull query requires an exact custody receipt")
    repository_id = receipt.repository_id
    initial_github = github_authority_reader()
    initial_code = code_authority_reader()
    _validate_current_authorities(
        acquisition_authority,
        initial_github,
        initial_code,
        repository_id=repository_id,
        principal=principal,
    )
    composition = _validate_composition(
        composition_receipt,
        github=initial_github,
        repository_id=repository_id,
    )
    replay = replay_github_pull_code_context_v1(
        custody,
        authority=acquisition_authority,
        repository_id=repository_id,
        pull_number=receipt.pull_number,
    )
    if replay.receipt != receipt:
        raise GitHubPullFileQueryError("GitHub pull custody receipt does not match replay")
    context = replay.context
    commit = composition.repository_commit_sha
    if commit == context.base.commit_sha:
        side = GitHubPullFileCommitSideV1.BASE
    elif commit == context.head.commit_sha:
        if not context.head_is_target_repository:
            raise GitHubPullFileQueryError(
                "GitHub pull fork head has no target-Repository code authority"
            )
        side = GitHubPullFileCommitSideV1.HEAD
    else:
        raise GitHubPullFileQueryError(
            "GitHub pull code generation is not the exact base or authorized head commit"
        )

    links: list[GitHubPullFileLinkV1] = []
    for changed in context.changed_files:
        if side is GitHubPullFileCommitSideV1.BASE:
            if changed.status in {GitHubPullFileStatusV1.ADDED, GitHubPullFileStatusV1.COPIED}:
                continue
            path = (
                changed.previous_path
                if changed.status is GitHubPullFileStatusV1.RENAMED
                else changed.path
            )
        else:
            if changed.status is GitHubPullFileStatusV1.REMOVED:
                continue
            path = changed.path
        if path is None:
            raise GitHubPullFileQueryError("GitHub renamed file lacks its exact base path")
        links.append(GitHubPullFileLinkV1(path=path, change_status=changed.status))
    links.sort(key=lambda item: item.path)

    current_github = github_authority_reader()
    current_code = code_authority_reader()
    if current_github != initial_github or current_code != initial_code:
        raise PermissionError("GitHub pull authority changed during query")
    _validate_current_authorities(
        acquisition_authority,
        current_github,
        current_code,
        repository_id=repository_id,
        principal=principal,
    )
    return GitHubPullFileQueryResultV1(
        tenant_id=initial_github.installation.tenant_id,
        source_instance_id=initial_github.installation.source_instance_id,
        connector_installation_id=initial_github.installation.connector_installation_id,
        installation_generation=initial_github.installation.installation_generation,
        repository_id=repository_id,
        pull_number=context.pull_number,
        provider_pull_request_id=context.provider_pull_request_id,
        relationship_digest=receipt.relationship_digest,
        capture_digest=receipt.capture_digest,
        code_generation_id=composition.code_generation_id,
        repository_commit_sha=commit,
        commit_side=side,
        files=tuple(links),
    )


def query_github_pull_file_code_v1(
    custody: TrialFileCustody,
    *,
    receipt: GitHubPullCodeContextCustodyReceiptV1,
    acquisition_authority: GitHubInstallationAuthorityV1,
    github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
    code_authority_reader: Callable[[], CodeIndexAuthorityV1],
    composition_receipt: GitHubRepositoryCompositionReceiptV1,
    principal: PrincipalContext,
    code_file_reader: GitHubPullFileCodeReaderV1,
    per_file_chunk_limit: int,
    total_chunk_limit: int,
) -> GitHubPullFileCodeQueryResultV1:
    """Resolve exact PR paths against one current code generation with bounded chunks."""
    if not 1 <= per_file_chunk_limit <= 10 or not 1 <= total_chunk_limit <= 100:
        raise ValueError("GitHub pull code chunk limits must be bounded")
    file_query = query_github_pull_files_v1(
        custody,
        receipt=receipt,
        acquisition_authority=acquisition_authority,
        github_authority_reader=github_authority_reader,
        code_authority_reader=code_authority_reader,
        composition_receipt=composition_receipt,
        principal=principal,
    )
    paths = tuple(item.path for item in file_query.files)
    if not paths or len(paths) > 100:
        raise GitHubPullFileQueryError("GitHub pull code file count must be bounded")
    retrieval_github = github_authority_reader()
    retrieval_code = code_authority_reader()
    _validate_current_authorities(
        acquisition_authority,
        retrieval_github,
        retrieval_code,
        repository_id=file_query.repository_id,
        principal=principal,
    )
    returned_code_files = code_file_reader.read_file_contexts(
        generation_id=file_query.code_generation_id,
        provider_repository_id=file_query.repository_id,
        repository_commit_sha=file_query.repository_commit_sha,
        paths=paths,
        authority=retrieval_code,
        per_file_chunk_limit=per_file_chunk_limit,
        total_chunk_limit=total_chunk_limit,
    )
    try:
        if type(returned_code_files) is not tuple or any(
            type(item) is not CodeFileContextV1 for item in returned_code_files
        ):
            raise TypeError("code file reader returned an unexpected contract")
        code_files = tuple(
            CodeFileContextV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in returned_code_files
        )
    except (AttributeError, TypeError, ValueError) as error:
        raise GitHubPullFileQueryError(
            "GitHub pull code results do not match the exact file inventory"
        ) from error
    expected_identity = (
        file_query.code_generation_id,
        file_query.repository_id,
        file_query.repository_commit_sha,
    )
    if tuple(item.path for item in code_files) != paths or any(
        (item.generation_id, item.provider_repository_id, item.repository_commit_sha)
        != expected_identity
        for item in code_files
    ):
        raise GitHubPullFileQueryError(
            "GitHub pull code results do not match the exact file inventory"
        )

    current_github = github_authority_reader()
    current_code = code_authority_reader()
    if current_github != retrieval_github or current_code != retrieval_code:
        raise PermissionError("GitHub pull authority changed during code retrieval")
    _validate_current_authorities(
        acquisition_authority,
        current_github,
        current_code,
        repository_id=file_query.repository_id,
        principal=principal,
    )
    return GitHubPullFileCodeQueryResultV1(file_query=file_query, code_files=code_files)
