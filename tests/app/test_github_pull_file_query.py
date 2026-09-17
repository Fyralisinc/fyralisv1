import hashlib
import json
from pathlib import Path

import pytest

from fyralis.app.github_pull_file_query import (
    GitHubPullFileCommitSideV1,
    GitHubPullFileQueryError,
    query_github_pull_file_code_v1,
    query_github_pull_files_v1,
)
from fyralis.app.github_repository_composition import GitHubRepositoryCompositionReceiptV1
from fyralis.code_index import CodeFileContextV1, CodeIndexAuthorityV1, CodeSearchHitV1
from fyralis.connectors.github import (
    GitHubPullCodeContextInspectionV1,
    normalize_github_pull_code_context_responses_v1,
    seal_github_pull_code_context_v1,
)
from fyralis.connectors.runtime import TrialFileCustody
from fyralis.foundation import AccessPolicyVersion, PrincipalContext, PrincipalId, TenantId
from tests.connectors.test_github_acquisition_runtime import authority
from tests.connectors.test_github_normalization_adapter import trusted

FIXTURES = Path(__file__).parents[1] / "connectors" / "fixtures" / "github" / "pull_code_context_v1"


def _raw(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def _sealed(tmp_path: Path, *, head_repository_id: int = 777, include_additions: bool = False):
    detail = json.loads(_raw("pull_request.json"))
    detail["head"]["repo"]["id"] = head_repository_id
    first_files = json.loads(_raw("pull_files_page_1.json"))
    if include_additions:
        detail["changed_files"] = 5
        first_files.extend(
            (
                {
                    "additions": 1,
                    "changes": 1,
                    "deletions": 0,
                    "filename": "src/new.go",
                    "sha": "1" * 40,
                    "status": "added",
                },
                {
                    "additions": 1,
                    "changes": 1,
                    "deletions": 0,
                    "filename": "src/copied.go",
                    "sha": "2" * 40,
                    "status": "copied",
                },
            )
        )
    raw_pull = json.dumps(detail, ensure_ascii=False, sort_keys=True).encode()
    raw_files = (json.dumps(first_files).encode(), _raw("pull_files_page_2.json"))
    context = normalize_github_pull_code_context_responses_v1(
        authority(),
        repository_id=501,
        pull_number=94,
        raw_pull_response=raw_pull,
        raw_file_responses=raw_files,
    )
    inspection = GitHubPullCodeContextInspectionV1(
        context=context,
        raw_pull_response=raw_pull,
        raw_pull_digest=hashlib.sha256(raw_pull).hexdigest(),
        raw_file_responses=raw_files,
        raw_file_digests=tuple(hashlib.sha256(item).hexdigest() for item in raw_files),
    )
    custody = TrialFileCustody(tmp_path / f"capture-{head_repository_id}")
    receipt = seal_github_pull_code_context_v1(
        custody, authority=authority(), inspection=inspection
    )
    return custody, receipt


def _code_authority(**changes: object) -> CodeIndexAuthorityV1:
    values: dict[str, object] = {
        "active": True,
        "tenant_id": "tenant-synthetic",
        "source_instance_id": "github:synthetic",
        "connector_installation_id": "installation-synthetic",
        "installation_generation": 7,
        "allowed_repository_ids": (501,),
    }
    values.update(changes)
    return CodeIndexAuthorityV1(**values)


def _composition(commit: str) -> GitHubRepositoryCompositionReceiptV1:
    return GitHubRepositoryCompositionReceiptV1(
        tenant_id=TenantId("tenant-synthetic"),
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        provider_repository_id=501,
        repository_commit_sha=commit,
        work_receipt_digest="1" * 64,
        work_corpus_digest="2" * 64,
        work_evidence_count=3,
        work_ready_routes=3,
        code_receipt_digest="3" * 64,
        code_generation_id=f"gix_v1_{'4' * 64}",
        code_graph_digest="5" * 64,
        code_total_files=3,
        code_selected_files=3,
        code_parsed_files=3,
        code_excluded_files=0,
        code_failed_files=0,
        code_chunk_count=4,
        code_symbol_count=2,
        code_edge_count=2,
        code_tree_sitter_complete=True,
    )


def _principal(*, allowed: bool = True) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=TenantId("tenant-synthetic"),
        principal_id=PrincipalId("principal-synthetic"),
        compartments=(frozenset({"github.repository:501"}) if allowed else frozenset()),
        policy_version=AccessPolicyVersion(1),
    )


def test_base_commit_query_returns_only_exact_base_paths(tmp_path: Path) -> None:
    custody, receipt = _sealed(tmp_path, include_additions=True)
    current_github = trusted()
    current_code = _code_authority()

    result = query_github_pull_files_v1(
        custody,
        receipt=receipt,
        acquisition_authority=authority(),
        github_authority_reader=lambda: current_github,
        code_authority_reader=lambda: current_code,
        composition_receipt=_composition("a" * 40),
        principal=_principal(),
    )

    assert result.commit_side is GitHubPullFileCommitSideV1.BASE
    assert [item.path for item in result.files] == [
        "docs/obsolete.md",
        "src/café_policy.go",
        "src/old_name.go",
    ]
    assert all(item.link_authority == "github_pr_changed_file_exact" for item in result.files)
    assert result.code_generation_id == f"gix_v1_{'4' * 64}"


def test_head_commit_query_uses_current_paths_and_omits_removed_files(tmp_path: Path) -> None:
    custody, receipt = _sealed(tmp_path, head_repository_id=501, include_additions=True)
    result = query_github_pull_files_v1(
        custody,
        receipt=receipt,
        acquisition_authority=authority(),
        github_authority_reader=trusted,
        code_authority_reader=_code_authority,
        composition_receipt=_composition("b" * 40),
        principal=_principal(),
    )

    assert result.commit_side is GitHubPullFileCommitSideV1.HEAD
    assert [item.path for item in result.files] == [
        "src/café_policy.go",
        "src/copied.go",
        "src/new.go",
        "src/new_name.go",
    ]


def test_query_rejects_fork_head_unmatched_commit_and_principal_denial(tmp_path: Path) -> None:
    custody, receipt = _sealed(tmp_path)
    arguments = {
        "receipt": receipt,
        "acquisition_authority": authority(),
        "github_authority_reader": trusted,
        "code_authority_reader": _code_authority,
        "composition_receipt": _composition("b" * 40),
        "principal": _principal(),
    }
    with pytest.raises(GitHubPullFileQueryError, match="fork head"):
        query_github_pull_files_v1(custody, **arguments)

    with pytest.raises(GitHubPullFileQueryError, match="exact base or authorized head"):
        query_github_pull_files_v1(
            custody, **{**arguments, "composition_receipt": _composition("f" * 40)}
        )

    with pytest.raises(PermissionError, match="principal"):
        query_github_pull_files_v1(
            custody,
            **{
                **arguments,
                "composition_receipt": _composition("a" * 40),
                "principal": _principal(allowed=False),
            },
        )


def test_query_fails_closed_when_authority_is_revoked_during_replay(tmp_path: Path) -> None:
    custody, receipt = _sealed(tmp_path)
    initial = trusted()
    revoked = initial.model_copy(
        update={"installation": initial.installation.model_copy(update={"active": False})}
    )
    calls = 0

    def github_reader():
        nonlocal calls
        calls += 1
        return initial if calls == 1 else revoked

    with pytest.raises(PermissionError, match="changed during query"):
        query_github_pull_files_v1(
            custody,
            receipt=receipt,
            acquisition_authority=authority(),
            github_authority_reader=github_reader,
            code_authority_reader=_code_authority,
            composition_receipt=_composition("a" * 40),
            principal=_principal(),
        )


def test_query_rejects_code_authority_generation_or_repository_narrowing(tmp_path: Path) -> None:
    custody, receipt = _sealed(tmp_path)
    for narrowed in (
        _code_authority(installation_generation=8),
        _code_authority(allowed_repository_ids=(902,)),
        _code_authority(active=False),
    ):
        with pytest.raises(PermissionError, match="code authority"):
            query_github_pull_files_v1(
                custody,
                receipt=receipt,
                acquisition_authority=authority(),
                github_authority_reader=trusted,
                code_authority_reader=lambda value=narrowed: value,
                composition_receipt=_composition("a" * 40),
                principal=_principal(),
            )


class _FileReader:
    def __init__(self, *, mutate: str | None = None) -> None:
        self.mutate = mutate
        self.calls: list[dict[str, object]] = []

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
        self.calls.append(
            {
                "generation_id": generation_id,
                "repository_id": provider_repository_id,
                "commit": repository_commit_sha,
                "paths": paths,
                "authority": authority,
                "per_file_chunk_limit": per_file_chunk_limit,
                "total_chunk_limit": total_chunk_limit,
            }
        )
        contexts = []
        for index, path in enumerate(paths):
            excluded = path.endswith(".md")
            chunks = (
                ()
                if excluded
                else (
                    CodeSearchHitV1(
                        hit_kind="chunk",
                        node_key=f"chunk_v1_{index:064x}",
                        generation_id=generation_id,
                        provider_repository_id=provider_repository_id,
                        repository_commit_sha=repository_commit_sha,
                        path=path,
                        start_line=1,
                        end_line=2,
                        qualified_name=None,
                        text=f"source for {path}",
                    ),
                )
            )
            contexts.append(
                CodeFileContextV1(
                    generation_id=generation_id,
                    provider_repository_id=provider_repository_id,
                    repository_commit_sha=repository_commit_sha,
                    path=path,
                    blob_digest=f"{index + 1:064x}",
                    language=None if excluded else "go",
                    byte_size=100,
                    excluded=excluded,
                    exclusion_reason="unsupported_extension" if excluded else None,
                    available_chunk_count=len(chunks),
                    chunks=chunks,
                    chunks_truncated=False,
                )
            )
        if self.mutate == "missing":
            contexts.pop()
        elif self.mutate == "generation":
            contexts[0] = contexts[0].model_copy(update={"generation_id": f"gix_v1_{'9' * 64}"})
        elif self.mutate == "unrequested":
            contexts[0] = contexts[0].model_copy(update={"path": "src/unrequested.go"})
        elif self.mutate == "chunk_path":
            context = contexts[1]
            contexts[1] = context.model_copy(
                update={
                    "chunks": (context.chunks[0].model_copy(update={"path": "src/substituted.go"}),)
                }
            )
        return tuple(contexts)


def _query_code(tmp_path: Path, reader: _FileReader, **changes: object):
    custody, receipt = _sealed(tmp_path, include_additions=True)
    arguments: dict[str, object] = {
        "receipt": receipt,
        "acquisition_authority": authority(),
        "github_authority_reader": trusted,
        "code_authority_reader": _code_authority,
        "composition_receipt": _composition("a" * 40),
        "principal": _principal(),
        "code_file_reader": reader,
        "per_file_chunk_limit": 2,
        "total_chunk_limit": 4,
    }
    arguments.update(changes)
    return query_github_pull_file_code_v1(custody, **arguments)


def test_code_query_proves_every_locator_in_exact_generation_and_preserves_exclusions(
    tmp_path: Path,
) -> None:
    reader = _FileReader()

    result = _query_code(tmp_path, reader)

    assert result.retrieval_authority == "github_pr_file_generation_exact"
    assert [item.path for item in result.code_files] == [
        "docs/obsolete.md",
        "src/café_policy.go",
        "src/old_name.go",
    ]
    assert result.code_files[0].excluded is True
    assert result.code_files[0].chunks == ()
    assert all(
        item.generation_id == result.file_query.code_generation_id
        and item.repository_commit_sha == result.file_query.repository_commit_sha
        for item in result.code_files
    )
    assert reader.calls == [
        {
            "generation_id": f"gix_v1_{'4' * 64}",
            "repository_id": 501,
            "commit": "a" * 40,
            "paths": ("docs/obsolete.md", "src/café_policy.go", "src/old_name.go"),
            "authority": _code_authority(),
            "per_file_chunk_limit": 2,
            "total_chunk_limit": 4,
        }
    ]


@pytest.mark.parametrize("mutation", ["missing", "generation", "unrequested", "chunk_path"])
def test_code_query_rejects_incomplete_or_substituted_generation_results(
    tmp_path: Path, mutation: str
) -> None:
    with pytest.raises(GitHubPullFileQueryError, match="exact file inventory"):
        _query_code(tmp_path, _FileReader(mutate=mutation))


def test_code_query_fails_closed_when_authority_changes_during_file_read(tmp_path: Path) -> None:
    current = _code_authority()
    revoked = _code_authority(active=False)
    calls = 0

    def code_reader() -> CodeIndexAuthorityV1:
        nonlocal calls
        calls += 1
        return current if calls < 4 else revoked

    with pytest.raises(PermissionError, match="changed during code retrieval"):
        _query_code(tmp_path, _FileReader(), code_authority_reader=code_reader)


@pytest.mark.parametrize(
    ("per_file", "total"),
    [(0, 4), (11, 4), (2, 0), (2, 101)],
)
def test_code_query_rejects_unbounded_chunk_limits(
    tmp_path: Path, per_file: int, total: int
) -> None:
    with pytest.raises(ValueError, match="bounded"):
        _query_code(
            tmp_path,
            _FileReader(),
            per_file_chunk_limit=per_file,
            total_chunk_limit=total,
        )
