import json
import shutil
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from psycopg import Connection

from fyralis.app.github_code_context import (
    GitHubCodeContextCoordinatorV1,
    GitHubCodeContextQuestionsV1,
)
from fyralis.app.github_repository_composition import (
    GitHubMultiRepositoryCompositionReceiptV1,
    GitHubRepositoryCodeCompositionV1,
    GitHubRepositoryCompositionReceiptV1,
)
from fyralis.code_index import (
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeIndexAuthorityV1,
    CodeIndexServiceV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSearchHitV1,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext
from fyralis.ingestion import TrustedGitHubAuthorityV1, TrustedGitHubRepositoryAccessV1
from tests.code_index.test_postgres_runtime import _authority, _identity, _repository
from tests.connectors.test_github_normalization_adapter import trusted


def _code_authority(repositories: tuple[int, ...] = (501, 777)) -> CodeIndexAuthorityV1:
    return CodeIndexAuthorityV1(
        active=True,
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        allowed_repository_ids=repositories,
    )


def _composition(
    repository: int, generation: str, commit: str, *, installation_generation: int = 7
) -> GitHubRepositoryCompositionReceiptV1:
    return GitHubRepositoryCompositionReceiptV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=installation_generation,
        provider_repository_id=repository,
        repository_commit_sha=commit,
        work_receipt_digest="1" * 64,
        work_corpus_digest="2" * 64,
        work_evidence_count=2,
        work_ready_routes=2,
        code_receipt_digest="3" * 64,
        code_generation_id=generation,
        code_graph_digest="4" * 64,
        code_total_files=1,
        code_selected_files=1,
        code_parsed_files=1,
        code_excluded_files=0,
        code_failed_files=0,
        code_chunk_count=1,
        code_symbol_count=1,
        code_edge_count=1,
        code_tree_sitter_complete=True,
    )


def _hit(repository: int, generation: str, commit: str, *, text: str) -> CodeSearchHitV1:
    return CodeSearchHitV1(
        hit_kind="chunk",
        node_key=f"chunk-{repository}",
        generation_id=generation,
        provider_repository_id=repository,
        repository_commit_sha=commit,
        path="src/checkpoint.rs" if repository == 501 else "internal/retry.go",
        start_line=10,
        end_line=18,
        qualified_name=None,
        text=text,
    )


class _Reader:
    def __init__(self, hits: tuple[CodeSearchHitV1, ...]) -> None:
        self.hits = hits
        self.authorities: list[CodeIndexAuthorityV1] = []
        self.queries: list[str] = []

    def search_lexical(self, query: str, *, authority: CodeIndexAuthorityV1, limit: int):
        self.authorities.append(authority)
        self.queries.append(query)
        if "checkpoint" not in query.casefold():
            return ()
        return tuple(
            item
            for item in self.hits
            if item.provider_repository_id in authority.allowed_repository_ids
        )[:limit]

    def search_exact_symbol(self, query: str, *, authority: CodeIndexAuthorityV1, limit: int):
        self.authorities.append(authority)
        return ()

    def hydrate_symbols(self, symbols, *, authority, per_symbol_chunk_limit, total_chunk_limit):
        del symbols, authority, per_symbol_chunk_limit, total_chunk_limit
        return ()

    def expand_structural(self, node, *, authority: CodeIndexAuthorityV1, limit: int):
        self.authorities.append(authority)
        if node.node_key != "chunk-501":
            return ()
        return (
            CodeEdgeV1(
                edge_id="edge_v1_" + "5" * 64,
                generation_id="gix_v1_" + "a" * 64,
                source=node,
                relationship=CodeEdgeRelationshipV1.NEXT,
                target=CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1.CHUNK,
                    node_key="chunk-related",
                ),
                unresolved_target_locator=None,
                authority=CodeEdgeAuthorityV1.STRUCTURAL_EXACT,
                producer="tree-sitter",
                producer_version="v1",
            ),
        )[:limit]

    def hydrate_nodes(self, nodes, *, authority: CodeIndexAuthorityV1, limit: int):
        self.authorities.append(authority)
        if not any(item.node_key == "chunk-related" for item in nodes):
            return ()
        seed = next(item for item in self.hits if item.provider_repository_id == 501)
        return (
            seed.model_copy(
                update={
                    "node_key": "chunk-related",
                    "path": "src/checkpoint_store.rs",
                    "start_line": 2,
                    "end_line": 8,
                    "text": "fn persist_checkpoint() {}",
                }
            ),
        )[:limit]


def _github_authority() -> TrustedGitHubAuthorityV1:
    authority = trusted()
    return authority.model_copy(
        update={
            "allowed_repository_ids": (501, 777),
            "accepted_repository_access": (
                TrustedGitHubRepositoryAccessV1(
                    repository_id=501,
                    access=AccessLabel(
                        tenant_id="tenant-synthetic",
                        required_compartments=frozenset({"github.repository:501"}),
                    ),
                ),
                TrustedGitHubRepositoryAccessV1(
                    repository_id=777,
                    access=AccessLabel(
                        tenant_id="tenant-synthetic",
                        required_compartments=frozenset({"github.repository:777"}),
                    ),
                ),
            ),
        }
    )


def _principal(*repositories: int) -> PrincipalContext:
    return PrincipalContext(
        tenant_id="tenant-synthetic",
        principal_id="think-test",
        compartments=frozenset(f"github.repository:{item}" for item in repositories),
        policy_version=1,
    )


def test_context_search_selects_only_accessible_exact_repository_generations() -> None:
    first_generation = "gix_v1_" + "a" * 64
    second_generation = "gix_v1_" + "b" * 64
    first_commit = "1" * 40
    second_commit = "2" * 40
    reader = _Reader(
        (
            _hit(501, first_generation, first_commit, text="fn restore_checkpoint() {}"),
            _hit(777, second_generation, second_commit, text="func RetryCheckpoint() {}"),
        )
    )
    receipts: list[object] = []
    coordinator = GitHubCodeContextCoordinatorV1(
        reader,
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=(
            _composition(501, first_generation, first_commit),
            _composition(777, second_generation, second_commit),
        ),
        principal=_principal(501),
        receipt_sink=receipts.append,
    )

    result = coordinator.search(
        GitHubCodeContextQuestionsV1(questions=("Where is the checkpoint restored?",))
    )

    assert result.repository_ids_searched == (501,)
    assert {
        (item.provider_repository_id, item.repository_commit_sha) for item in result.excerpts
    } == {(501, first_commit)}
    assert {item.text for item in result.excerpts} == {
        "fn restore_checkpoint() {}",
        "fn persist_checkpoint() {}",
    }
    seed = next(item for item in result.excerpts if item.text.startswith("fn restore"))
    related = next(item for item in result.excerpts if item.text.startswith("fn persist"))
    assert seed.relationships[0].relationship == "next"
    assert related.retrieval_routes == ("structural_graph",)
    assert reader.authorities
    assert all(item.allowed_repository_ids == (501,) for item in reader.authorities)
    rendered_receipt = json.dumps(receipts[0].model_dump(mode="json"))
    assert "restore_checkpoint" not in rendered_receipt
    assert "src/checkpoint.rs" in rendered_receipt


def test_context_search_accepts_one_multi_repository_composition_receipt() -> None:
    first = _composition(501, "gix_v1_" + "a" * 64, "1" * 40)
    second = _composition(777, "gix_v1_" + "b" * 64, "2" * 40)
    aggregate = GitHubMultiRepositoryCompositionReceiptV1(
        tenant_id="tenant-synthetic",
        source_instance_id="github:synthetic",
        connector_installation_id="installation-synthetic",
        installation_generation=7,
        repository_ids=(501, 777),
        work_receipt_digest="5" * 64,
        work_corpus_digest="6" * 64,
        work_evidence_count=4,
        work_ready_routes=4,
        repositories=tuple(
            GitHubRepositoryCodeCompositionV1(
                **{
                    key: value
                    for key, value in item.model_dump(mode="python").items()
                    if key.startswith("code_")
                    or key in {"provider_repository_id", "repository_commit_sha"}
                }
            )
            for item in (first, second)
        ),
    )
    coordinator = GitHubCodeContextCoordinatorV1(
        _Reader(
            (
                _hit(501, first.code_generation_id, first.repository_commit_sha, text="checkpoint"),
                _hit(
                    777, second.code_generation_id, second.repository_commit_sha, text="checkpoint"
                ),
            )
        ),
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=aggregate,
        principal=_principal(501, 777),
    )

    result = coordinator.search(GitHubCodeContextQuestionsV1(questions=("checkpoint",)))

    assert result.repository_ids_searched == (501, 777)
    assert {item.provider_repository_id for item in result.excerpts} == {501, 777}


def test_context_search_rejects_hits_from_unregistered_commit_or_generation() -> None:
    generation = "gix_v1_" + "a" * 64
    reader = _Reader((_hit(501, generation, "9" * 40, text="stale secret code"),))
    coordinator = GitHubCodeContextCoordinatorV1(
        reader,
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=(_composition(501, generation, "1" * 40),),
        principal=_principal(501),
    )

    with pytest.raises(PermissionError, match="exact registered code snapshot"):
        coordinator.search(GitHubCodeContextQuestionsV1(questions=("checkpoint",)))


def test_context_search_fails_closed_when_no_repository_is_readable() -> None:
    generation = "gix_v1_" + "a" * 64
    coordinator = GitHubCodeContextCoordinatorV1(
        _Reader(()),
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=(_composition(501, generation, "1" * 40),),
        principal=_principal(),
    )

    with pytest.raises(PermissionError, match="no readable registered Repository"):
        coordinator.search(GitHubCodeContextQuestionsV1(questions=("checkpoint",)))


def test_context_search_fails_closed_when_authority_changes_during_retrieval() -> None:
    generation = "gix_v1_" + "a" * 64
    commit = "1" * 40
    initial = _code_authority()
    changed = initial.model_copy(update={"installation_generation": 8})
    authorities = iter((initial, changed))
    coordinator = GitHubCodeContextCoordinatorV1(
        _Reader((_hit(501, generation, commit, text="fn restore_checkpoint() {}"),)),
        github_authority_reader=_github_authority,
        code_authority_reader=lambda: next(authorities),
        compositions=(_composition(501, generation, commit),),
        principal=_principal(501),
    )

    with pytest.raises(PermissionError, match="authority changed during retrieval"):
        coordinator.search(GitHubCodeContextQuestionsV1(questions=("checkpoint",)))


def test_context_request_is_bounded_and_deterministic() -> None:
    with pytest.raises(ValueError):
        GitHubCodeContextQuestionsV1(questions=tuple(f"question {item}" for item in range(5)))
    with pytest.raises(ValueError, match="unique"):
        GitHubCodeContextQuestionsV1(questions=("Checkpoint state", " checkpoint   STATE "))
    with pytest.raises(ValueError):
        GitHubCodeContextQuestionsV1(questions=("x" * 513,))


def test_context_search_prioritizes_specific_term_pairs_over_full_question() -> None:
    generation = "gix_v1_" + "a" * 64
    reader = _Reader(())
    coordinator = GitHubCodeContextCoordinatorV1(
        reader,
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=(_composition(501, generation, "1" * 40),),
        principal=_principal(501),
    )

    coordinator.search(
        GitHubCodeContextQuestionsV1(
            questions=("Where is GitHub qualification authority validated?",)
        )
    )

    assert reader.queries[0] == "qualification"
    assert reader.queries == ["qualification", "authority", "qualification authority"]


def test_context_search_keeps_the_specific_leading_subject_as_a_query() -> None:
    generation = "gix_v1_" + "a" * 64
    reader = _Reader(())
    coordinator = GitHubCodeContextCoordinatorV1(
        reader,
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=(_composition(501, generation, "1" * 40),),
        principal=_principal(501),
    )

    coordinator.search(
        GitHubCodeContextQuestionsV1(
            questions=(
                "Where is Codex CLI in-session Fyralis Search through a private loopback MCP "
                "server implemented?",
            )
        )
    )

    assert reader.queries[0] == "Codex"
    assert reader.queries == ["Codex", "loopback", "Codex session"]


def test_context_budget_is_shared_across_questions_and_bounds_each_excerpt() -> None:
    generation = "gix_v1_" + "a" * 64
    commit = "1" * 40
    alpha = _hit(501, generation, commit, text="alpha " * 4_000).model_copy(
        update={"node_key": "alpha", "path": "src/alpha.py"}
    )
    alpha_second = alpha.model_copy(
        update={"node_key": "alpha-second", "path": "src/alpha_second.py"}
    )
    beta = _hit(501, generation, commit, text="beta " * 4_000).model_copy(
        update={"node_key": "beta", "path": "src/beta.py"}
    )

    class QuestionReader(_Reader):
        def search_lexical(self, query, *, authority, limit):  # type: ignore[no-untyped-def]
            self.authorities.append(authority)
            if "alphaonly" in query.casefold():
                return (alpha, alpha_second)
            if "betaonly" in query.casefold():
                return (beta,)
            return ()

        def expand_structural(self, node, *, authority, limit):  # type: ignore[no-untyped-def]
            del node, limit
            self.authorities.append(authority)
            return ()

    coordinator = GitHubCodeContextCoordinatorV1(
        QuestionReader((alpha, alpha_second, beta)),
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=(_composition(501, generation, commit),),
        principal=_principal(501),
    )

    result = coordinator.search(GitHubCodeContextQuestionsV1(questions=("alphaonly", "betaonly")))

    assert all(item.excerpt_count >= 1 for item in result.coverage)
    assert "src/beta.py" in {item.path for item in result.excerpts}
    assert all(len(item.text) <= 6_000 and item.truncated for item in result.excerpts)


def test_context_search_drops_overlapping_spans_without_dropping_distinct_code() -> None:
    generation = "gix_v1_" + "a" * 64
    commit = "1" * 40
    broad = _hit(501, generation, commit, text="checkpoint broad\n" * 1_000).model_copy(
        update={
            "node_key": "broad",
            "path": "src/admission.py",
            "start_line": 1,
            "end_line": 1_500,
        }
    )
    nested = broad.model_copy(
        update={
            "node_key": "nested",
            "start_line": 400,
            "end_line": 900,
            "text": "checkpoint nested\n" * 500,
        }
    )
    separate = broad.model_copy(
        update={
            "node_key": "separate",
            "path": "src/resolution.py",
            "start_line": 20,
            "end_line": 80,
            "text": "checkpoint resolution\n" * 200,
        }
    )
    nonoverlapping = broad.model_copy(
        update={
            "node_key": "nonoverlapping",
            "start_line": 1_600,
            "end_line": 1_650,
            "text": "checkpoint later section\n" * 100,
        }
    )

    class OverlapReader(_Reader):
        def search_lexical(self, query, *, authority, limit):  # type: ignore[no-untyped-def]
            self.authorities.append(authority)
            self.queries.append(query)
            return (broad, nested, separate, nonoverlapping)[:limit]

        def expand_structural(self, node, *, authority, limit):  # type: ignore[no-untyped-def]
            del node, limit
            self.authorities.append(authority)
            return ()

    coordinator = GitHubCodeContextCoordinatorV1(
        OverlapReader((broad, nested, separate, nonoverlapping)),
        github_authority_reader=_github_authority,
        code_authority_reader=_code_authority,
        compositions=(_composition(501, generation, commit),),
        principal=_principal(501),
    )

    result = coordinator.search(GitHubCodeContextQuestionsV1(questions=("checkpoint resolution",)))

    admission = [item for item in result.excerpts if item.path == "src/admission.py"]
    assert len(admission) == 2
    assert {(item.start_line, item.end_line) for item in admission} == {
        (1, 1_500),
        (1_600, 1_650),
    }
    assert {item.path for item in result.excerpts} == {
        "src/admission.py",
        "src/resolution.py",
    }
    assert result.coverage[0].truncated is True


def test_postgres_context_search_returns_actual_exact_commit_code_and_graph_neighbors(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    _repository(root)
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    identity = _identity(generation=3)
    build = service.build(root, identity=identity, authority=_authority(generation=3))
    github = trusted(generation=3)
    composition = _composition(
        501,
        build.generation_id,
        identity.repository_commit_sha,
        installation_generation=3,
    )
    coordinator = GitHubCodeContextCoordinatorV1(
        service,
        github_authority_reader=lambda: github,
        code_authority_reader=lambda: _authority(generation=3),
        compositions=(composition,),
        principal=PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id="think-postgres",
            compartments=frozenset({"github.repository:501"}),
            policy_version=1,
        ),
    )

    result = coordinator.search(
        GitHubCodeContextQuestionsV1(
            questions=("Where is RateLimiter checkpoint recovery implemented?",)
        )
    )

    assert result.excerpts
    assert all(item.repository_commit_sha == "a" * 40 for item in result.excerpts)
    assert any("def resume" in item.text for item in result.excerpts)
    assert any(item.relationships for item in result.excerpts)


def test_provider_free_rust_go_code_context_evaluation_has_exact_cited_paths(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    code_fixture = Path(__file__).parents[1] / "code_index" / "fixtures" / "rust_go_v1"
    shutil.copyfile(code_fixture / "consensus.rs", root / "consensus.rs")
    shutil.copyfile(code_fixture / "verifier.go", root / "verifier.go")
    service = CodeIndexServiceV1(connection_factory, clock=FrozenClock(instant))
    identity = _identity(generation=3, multi_language=True)
    build = service.build(root, identity=identity, authority=_authority(generation=3))
    github = trusted(generation=3)
    composition = _composition(
        501,
        build.generation_id,
        identity.repository_commit_sha,
        installation_generation=3,
    )
    coordinator = GitHubCodeContextCoordinatorV1(
        service,
        github_authority_reader=lambda: github,
        code_authority_reader=lambda: _authority(generation=3),
        compositions=(composition,),
        principal=PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id="think-evaluation",
            compartments=frozenset({"github.repository:501"}),
            policy_version=1,
        ),
    )
    fixture = json.loads(
        (
            Path(__file__).parents[1] / "evaluation" / "fixtures" / "github_code_context_v1.json"
        ).read_text(encoding="utf-8")
    )

    for case in fixture["cases"]:
        result = coordinator.search(GitHubCodeContextQuestionsV1(questions=(case["question"],)))
        returned_paths = {item.path for item in result.excerpts}
        assert set(case["required_paths"]) <= returned_paths
        assert all(item.repository_commit_sha == "a" * 40 for item in result.excerpts)
