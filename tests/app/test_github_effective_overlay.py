import pytest

from fyralis.app.github_effective_overlay import (
    GitHubEffectiveCodeContextToolV2,
    GitHubEffectiveCodeContextV2,
    GitHubEffectiveOverlaySearchV1,
    issued_evidence_ids_for_turn_v2,
)
from fyralis.code_index import (
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSearchHitV1,
)
from fyralis.foundation import EvidenceId, HandleKind, RunHandle
from fyralis.retrieval import ContextBundle, RetrievalSnapshot, make_run_handle
from fyralis.semantic_loop import (
    InlineCodeSearchNeedV2,
    InlineCodeSearchRequestV2,
    InlineCodeSearchToolNeedV2,
    InlineCodeSearchToolRequestV2,
    SemanticTurnRequest,
)
from tests.app.test_github_pull_overlay_selection import _overlay, _request, _selector


def _hit(generation: str, commit: str, path: str, marker: str) -> CodeSearchHitV1:
    return CodeSearchHitV1(
        hit_kind="chunk",
        node_key="chunk_v1_" + marker * 64,
        generation_id=generation,
        provider_repository_id=501,
        repository_commit_sha=commit,
        path=path,
        start_line=1,
        end_line=2,
        qualified_name=None,
        text=f"def {marker}():\n    return True",
    )


class _Reader:
    def __init__(self, *, violate: str | None = None) -> None:
        self.calls: list[dict[str, object]] = []
        self.violate = violate

    def search_lexical_snapshot(self, query, **arguments):
        self.calls.append({"query": query, **arguments})
        generation = arguments["generation_id"]
        commit = arguments["repository_commit_sha"]
        include = arguments["include_paths"]
        exclude = arguments["exclude_paths"]
        if self.violate == "wrong_generation":
            generation = "gix_v1_" + "9" * 64
        if include:
            if self.violate in {"deleted_path", "head_no_match", "base_changed_path"}:
                return ()
            path = include[0]
            if self.violate == "head_unchanged_path":
                path = "src/stable.py"
            result = (_hit(generation, commit, path, "b"),)
            return result * 9 if self.violate == "over_limit" else result
        path = "src/stable.py"
        if self.violate == "base_changed_path":
            path = exclude[0]
        return (_hit(generation, commit, path, "a"),)

    def search_exact_symbol_chunks_snapshot(self, query, **arguments):
        return self.search_lexical_snapshot(query, **arguments)

    def search_semantic_snapshot(self, query, **arguments):
        return self.search_lexical_snapshot(query, **arguments)

    def expand_structural_snapshot(self, node, **arguments):
        self.calls.append({"node": node, **arguments})
        generation = arguments["generation_id"]
        related = CodeNodeReferenceV1(
            node_kind=CodeNodeKindV1.CHUNK,
            node_key="chunk_v1_" + "c" * 64,
        )
        if self.violate == "wrong_edge_generation":
            generation = "gix_v1_" + "9" * 64
        if self.violate == "unrelated_edge":
            node = CodeNodeReferenceV1(
                node_kind=CodeNodeKindV1.CHUNK,
                node_key="chunk_v1_" + "d" * 64,
            )
        return (
            CodeEdgeV1(
                generation_id=generation,
                edge_id="edge_v1_" + "e" * 64,
                source=node,
                relationship=CodeEdgeRelationshipV1.NEXT,
                target=related,
                unresolved_target_locator=None,
                authority=CodeEdgeAuthorityV1.STRUCTURAL_EXACT,
                producer="synthetic",
                producer_version="1",
            ),
        )

    def hydrate_nodes_snapshot(self, nodes, **arguments):
        self.calls.append({"nodes": nodes, **arguments})
        path = arguments["include_paths"][0] if arguments["include_paths"] else "src/stable.py"
        if self.violate == "neighbor_wrong_path":
            path = "src/stable.py" if arguments["include_paths"] else "src/provider.py"
        marker = "d" if self.violate == "unrelated_hydration" else "c"
        return (
            _hit(
                arguments["generation_id"], arguments["repository_commit_sha"], path, marker
            ).model_copy(
                update={
                    "start_line": 4,
                    "end_line": 5,
                    "text": f"def {marker}_neighbor():\n    return True",
                }
            ),
        )


def test_default_selection_queries_only_the_exact_default_snapshot() -> None:
    request = _request("Where is retry handled?", "ev_default")
    selection = _selector(_overlay()).select(request)
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).search(request, selection, limit_per_need=8)

    assert len(reader.calls) == 3
    assert all(item["generation_id"] == "gix_v1_" + "a" * 64 for item in reader.calls)
    assert all(item["include_paths"] == () for item in reader.calls)
    assert all(item["exclude_paths"] == () for item in reader.calls)
    assert result.needs[0].snapshot_kind == "default_branch"
    assert result.needs[0].unmerged is False
    assert [item.path for item in result.needs[0].hits] == ["src/stable.py"]


def test_overlay_prefers_changed_head_matches_without_base_noise() -> None:
    request = _request("Where is MCP search implemented?", "ev_pr_94")
    selection = _selector(_overlay()).select(request)
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).search(request, selection, limit_per_need=8)

    assert len(reader.calls) == 3
    assert all(item["generation_id"] == "gix_v1_" + "4" * 64 for item in reader.calls)
    assert all(item["include_paths"] == ("src/provider.py",) for item in reader.calls)
    assert [item.path for item in result.needs[0].hits] == ["src/provider.py"]
    assert result.needs[0].unmerged is True
    assert result.needs[0].pull_number == 94


def test_overlay_falls_back_to_unchanged_base_when_changed_head_has_no_match() -> None:
    request = _request("Where is MCP search implemented?", "ev_pr_94")
    selection = _selector(_overlay()).select(request)
    reader = _Reader(violate="head_no_match")

    result = GitHubEffectiveOverlaySearchV1(reader).search(request, selection, limit_per_need=8)

    assert len(reader.calls) == 6
    head = reader.calls[:3]
    base = reader.calls[3:]
    assert all(item["generation_id"] == "gix_v1_" + "4" * 64 for item in head)
    assert all(item["include_paths"] == ("src/provider.py",) for item in head)
    assert all(item["generation_id"] == "gix_v1_" + "a" * 64 for item in base)
    assert all(item["exclude_paths"] == ("src/provider.py",) for item in base)
    assert [item.path for item in result.needs[0].hits] == ["src/stable.py"]


def test_exact_symbol_chunks_use_the_same_effective_overlay_boundaries() -> None:
    request = _request("ProviderClient.fetch", "ev_pr_94")
    selection = _selector(_overlay()).select(request)
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).search_exact_symbols(
        request, selection, limit_per_need=8
    )

    assert len(reader.calls) == 1
    assert [item.path for item in result.needs[0].hits] == ["src/provider.py"]


def test_semantic_search_uses_the_whole_question_and_exact_overlay_boundaries() -> None:
    request = _request("Which code controls recovery after throttling?", "ev_pr_94")
    selection = _selector(_overlay()).select(request)
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).search_semantic(
        request, selection, limit_per_need=8
    )

    assert len(reader.calls) == 1
    assert reader.calls[0]["query"] == "Which code controls recovery after throttling?"
    assert reader.calls[0]["generation_id"] == "gix_v1_" + "4" * 64
    assert reader.calls[0]["include_paths"] == ("src/provider.py",)
    assert reader.calls[0]["exclude_paths"] == ()
    assert [item.path for item in result.needs[0].hits] == ["src/provider.py"]


def test_overlay_deletion_removes_the_changed_path_without_hiding_unchanged_base() -> None:
    request = _request("Where was the removed provider?", "ev_pr_94")
    selection = _selector(_overlay()).select(request)

    result = GitHubEffectiveOverlaySearchV1(_Reader(violate="deleted_path")).search(
        request, selection, limit_per_need=8
    )

    assert [item.path for item in result.needs[0].hits] == ["src/stable.py"]


@pytest.mark.parametrize(
    "violation",
    ["wrong_generation", "base_changed_path", "head_unchanged_path", "over_limit"],
)
def test_effective_search_rejects_snapshot_reader_substitution(violation: str) -> None:
    request = _request("Where is MCP search implemented?", "ev_pr_94")
    selection = _selector(_overlay()).select(request)

    with pytest.raises(PermissionError, match=r"snapshot provenance|bounded"):
        GitHubEffectiveOverlaySearchV1(_Reader(violate=violation)).search(
            request, selection, limit_per_need=8
        )


def test_effective_search_rejects_request_selection_substitution() -> None:
    request = _request("Where is MCP search implemented?", "ev_pr_94")
    selection = _selector(_overlay()).select(request)
    substituted = InlineCodeSearchRequestV2(
        needs=(
            InlineCodeSearchNeedV2(
                question="Where is MCP search implemented?",
                evidence_ids=(EvidenceId("ev_default"),),
            ),
        )
    )

    with pytest.raises(PermissionError, match="does not match"):
        GitHubEffectiveOverlaySearchV1(_Reader()).search(substituted, selection, limit_per_need=8)


@pytest.mark.parametrize("seed_side", ["head", "base"])
def test_structural_expansion_stays_on_the_seed_snapshot_side(seed_side: str) -> None:
    selection = (
        _selector(_overlay())
        .select(_request("Where is MCP search implemented?", "ev_pr_94"))
        .selections[0]
    )
    seed = (
        _hit("gix_v1_" + "4" * 64, "4" * 40, "src/provider.py", "b")
        if seed_side == "head"
        else _hit("gix_v1_" + "a" * 64, "1" * 40, "src/stable.py", "a")
    )
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).expand_structural(
        seed, selection, edge_limit=6, hit_limit=4
    )

    edge_call, hydrate_call = reader.calls
    assert edge_call["generation_id"] == seed.generation_id
    assert hydrate_call["generation_id"] == seed.generation_id
    if seed_side == "head":
        assert edge_call["include_paths"] == ("src/provider.py",)
        assert edge_call["exclude_paths"] == ()
    else:
        assert edge_call["include_paths"] == ()
        assert edge_call["exclude_paths"] == ("src/provider.py",)
    assert result.seed == seed
    assert len(result.edges) == 1
    assert len(result.hits) == 1


@pytest.mark.parametrize(
    "violation",
    [
        "wrong_edge_generation",
        "unrelated_edge",
        "neighbor_wrong_path",
        "unrelated_hydration",
    ],
)
def test_structural_expansion_rejects_reader_substitution(violation: str) -> None:
    selection = (
        _selector(_overlay())
        .select(_request("Where is MCP search implemented?", "ev_pr_94"))
        .selections[0]
    )
    seed = _hit("gix_v1_" + "4" * 64, "4" * 40, "src/provider.py", "b")

    with pytest.raises(PermissionError, match=r"provenance|touch seed|related node"):
        GitHubEffectiveOverlaySearchV1(_Reader(violate=violation)).expand_structural(
            seed, selection, edge_limit=6, hit_limit=4
        )


def test_structural_expansion_rejects_forged_seed() -> None:
    selection = (
        _selector(_overlay())
        .select(_request("Where is MCP search implemented?", "ev_pr_94"))
        .selections[0]
    )
    forged = _hit("gix_v1_" + "a" * 64, "1" * 40, "src/provider.py", "a")

    with pytest.raises(PermissionError, match="seed"):
        GitHubEffectiveOverlaySearchV1(_Reader()).expand_structural(
            forged, selection, edge_limit=6, hit_limit=4
        )


def test_v2_context_composes_evidence_selection_search_symbols_and_neighbors() -> None:
    request = _request("Where is MCP search implemented?", "ev_pr_94")
    reader = _Reader()
    context = GitHubEffectiveCodeContextV2(
        selector=_selector(_overlay()),
        search=GitHubEffectiveOverlaySearchV1(reader),
        maximum_excerpts=8,
        maximum_excerpt_characters=20_000,
    )

    result = context.search(request)

    assert result.schema_version == "github-effective-code-context-v2"
    assert result.needs[0].evidence_count == 1
    assert result.needs[0].snapshot_kind == "pull_request_head_overlay"
    assert result.needs[0].unmerged is True
    assert {item.path for item in result.excerpts} == {"src/provider.py"}
    assert any("structural_graph" in item.retrieval_routes for item in result.excerpts)
    assert any(item.relationships for item in result.excerpts)
    assert result.total_excerpt_characters == sum(len(item.text) for item in result.excerpts)


def test_v2_context_semantic_route_recovers_a_concept_without_lexical_overlap() -> None:
    class _SemanticOnlyReader(_Reader):
        def search_lexical_snapshot(self, query, **arguments):
            self.calls.append({"route": "lexical", "query": query, **arguments})
            return ()

        def search_exact_symbol_chunks_snapshot(self, query, **arguments):
            self.calls.append({"route": "exact", "query": query, **arguments})
            return ()

        def search_semantic_snapshot(self, query, **arguments):
            self.calls.append({"route": "semantic", "query": query, **arguments})
            return (
                _hit(
                    arguments["generation_id"],
                    arguments["repository_commit_sha"],
                    "src/backoff.py",
                    "s",
                ),
            )

        def expand_structural_snapshot(self, node, **arguments):
            self.calls.append({"route": "graph", "node": node, **arguments})
            return ()

    reader = _SemanticOnlyReader()
    context = GitHubEffectiveCodeContextV2(
        selector=_selector(),
        search=GitHubEffectiveOverlaySearchV1(reader),
        semantic_search_enabled=True,
    )

    result = context.search(
        _request("Which code controls recovery after throttling?", "ev_default")
    )

    assert len(result.excerpts) == 1
    assert result.excerpts[0].path == "src/backoff.py"
    assert result.excerpts[0].retrieval_routes == ("semantic",)
    semantic_calls = [item for item in reader.calls if item.get("route") == "semantic"]
    assert len(semantic_calls) == 1
    assert semantic_calls[0]["query"] == "Which code controls recovery after throttling?"


def test_v2_context_does_not_execute_semantic_search_unless_enabled() -> None:
    class _RejectSemanticReader(_Reader):
        def search_semantic_snapshot(self, query, **arguments):
            raise AssertionError("semantic search must remain disabled by default")

    result = GitHubEffectiveCodeContextV2(
        selector=_selector(),
        search=GitHubEffectiveOverlaySearchV1(_RejectSemanticReader()),
    ).search(_request("Where is main implemented?", "ev_default"))

    assert result.excerpts
    assert all("semantic" not in item.retrieval_routes for item in result.excerpts)


def test_v2_context_fuses_routes_deterministically_and_preserves_route_provenance() -> None:
    class _FusionReader(_Reader):
        def search_lexical_snapshot(self, query, **arguments):
            return (
                _hit(
                    arguments["generation_id"],
                    arguments["repository_commit_sha"],
                    "src/shared.py",
                    "a",
                ),
            )

        def search_exact_symbol_chunks_snapshot(self, query, **arguments):
            return self.search_lexical_snapshot(query, **arguments)

        def search_semantic_snapshot(self, query, **arguments):
            return (
                _hit(
                    arguments["generation_id"],
                    arguments["repository_commit_sha"],
                    "src/concept.py",
                    "s",
                ),
            )

        def expand_structural_snapshot(self, node, **arguments):
            return ()

    context = GitHubEffectiveCodeContextV2(
        selector=_selector(),
        search=GitHubEffectiveOverlaySearchV1(_FusionReader()),
        semantic_search_enabled=True,
    )
    request = _request("Which code controls recovery after throttling?", "ev_default")

    first = context.search(request)
    second = context.search(request)

    assert first == second
    assert [item.path for item in first.excerpts] == ["src/shared.py", "src/concept.py"]
    assert first.excerpts[0].retrieval_routes == ("exact_symbol", "lexical")
    assert first.excerpts[1].retrieval_routes == ("semantic",)


def test_v2_context_rejects_conflicting_candidates_with_one_node_identity() -> None:
    class _ConflictingRouteReader(_Reader):
        def search_lexical_snapshot(self, query, **arguments):
            return (
                _hit(
                    arguments["generation_id"],
                    arguments["repository_commit_sha"],
                    "src/lexical.py",
                    "a",
                ),
            )

        def search_exact_symbol_chunks_snapshot(self, query, **arguments):
            return ()

        def search_semantic_snapshot(self, query, **arguments):
            lexical = self.search_lexical_snapshot(query, **arguments)[0]
            return (lexical.model_copy(update={"path": "src/semantic.py"}),)

    context = GitHubEffectiveCodeContextV2(
        selector=_selector(),
        search=GitHubEffectiveOverlaySearchV1(_ConflictingRouteReader()),
        semantic_search_enabled=True,
    )

    with pytest.raises(PermissionError, match="conflicting code candidate identity"):
        context.search(_request("Which code controls retry behavior?", "ev_default"))


def test_v2_context_does_not_merge_base_fallback_when_another_route_matches_head() -> None:
    class _SplitRouteReader(_Reader):
        def search_exact_symbol_chunks_snapshot(self, query, **arguments):
            self.calls.append({"query": query, **arguments})
            if arguments["include_paths"]:
                return ()
            return (
                _hit(
                    arguments["generation_id"],
                    arguments["repository_commit_sha"],
                    "src/stable.py",
                    "e",
                ),
            )

    request = _request("What retry defaults does this pull request implement?", "ev_pr_94")
    context = GitHubEffectiveCodeContextV2(
        selector=_selector(_overlay()),
        search=GitHubEffectiveOverlaySearchV1(_SplitRouteReader()),
        maximum_excerpts=8,
        maximum_excerpt_characters=20_000,
    )

    result = context.search(request)

    assert result.excerpts
    assert {item.path for item in result.excerpts} == {"src/provider.py"}
    assert all(item.repository_commit_sha == "4" * 40 for item in result.excerpts)


def test_v2_context_plans_bounded_queries_from_natural_language() -> None:
    class _NaturalLanguageReader(_Reader):
        def search_lexical_snapshot(self, query, **arguments):
            self.calls.append({"query": query, **arguments})
            if query != "main":
                return ()
            return (
                _hit(
                    arguments["generation_id"],
                    arguments["repository_commit_sha"],
                    "src/main.rs",
                    "a",
                ),
            )

        def search_exact_symbol_chunks_snapshot(self, query, **arguments):
            return self.search_lexical_snapshot(query, **arguments)

    reader = _NaturalLanguageReader()
    context = GitHubEffectiveCodeContextV2(
        selector=_selector(),
        search=GitHubEffectiveOverlaySearchV1(reader),
    )

    result = context.search(_request("Where is main implemented?", "ev_default"))

    assert result.excerpts
    queries = {str(item["query"]) for item in reader.calls if "query" in item}
    assert "main" in queries
    assert "Where is main implemented?" not in queries


def test_v2_context_rechecks_selection_after_retrieval() -> None:
    request = _request("Where is MCP search implemented?", "ev_pr_94")
    initial = _selector(_overlay()).select(request)

    class _ChangingSelector:
        def __init__(self) -> None:
            self.calls = 0

        def select(self, value):
            self.calls += 1
            if self.calls == 1:
                return initial
            return initial.model_copy(
                update={
                    "selections": (
                        initial.selections[0].model_copy(
                            update={"repository_commit_sha": "5" * 40}
                        ),
                    )
                }
            )

    with pytest.raises(PermissionError, match="changed during retrieval"):
        GitHubEffectiveCodeContextV2(
            selector=_ChangingSelector(),  # type: ignore[arg-type]
            search=GitHubEffectiveOverlaySearchV1(_Reader()),
        ).search(request)


def test_v2_tool_resolves_only_turn_issued_evidence_handles() -> None:
    context = GitHubEffectiveCodeContextV2(
        selector=_selector(_overlay()),
        search=GitHubEffectiveOverlaySearchV1(_Reader()),
    )
    tool = GitHubEffectiveCodeContextToolV2(
        context,
        issued_evidence_ids={"e_pr": EvidenceId("ev_pr_94")},
    )

    result = tool.search(
        InlineCodeSearchToolRequestV2(
            needs=(
                InlineCodeSearchToolNeedV2(
                    question="Where is MCP search implemented?",
                    evidence_handles=("e_pr",),
                ),
            )
        )
    )

    assert result.needs[0].evidence_count == 1
    assert "ev_pr_94" not in result.model_dump_json()
    with pytest.raises(PermissionError, match="not issued"):
        tool.search(
            InlineCodeSearchToolRequestV2(
                needs=(
                    InlineCodeSearchToolNeedV2(
                        question="Where is MCP search implemented?",
                        evidence_handles=("invented",),
                    ),
                )
            )
        )


def test_v2_turn_scope_binds_only_exact_visible_handles() -> None:
    snapshot = RetrievalSnapshot.model_construct(
        scope_id="scope-synthetic",
        access_scope_digest="a" * 64,
    )
    visible_id = EvidenceId("ev_visible")
    hidden_id = EvidenceId("ev_hidden")
    visible = make_run_handle("tenant-synthetic", snapshot, HandleKind.EVIDENCE, str(visible_id))
    turn = SemanticTurnRequest.model_construct(
        context=ContextBundle.model_construct(
            tenant_id="tenant-synthetic",
            snapshot=snapshot,
        ),
        model_evidence_handles=(visible,),
        object_local_states=(),
    )

    assert issued_evidence_ids_for_turn_v2(turn, (visible_id, hidden_id)) == {
        visible.token: visible_id
    }

    invented = RunHandle(kind=HandleKind.EVIDENCE, token="h_invented")
    mixed = turn.model_copy(update={"model_evidence_handles": (visible, invented)})
    assert issued_evidence_ids_for_turn_v2(mixed, (visible_id, hidden_id)) == {
        visible.token: visible_id
    }
    unresolvable = turn.model_copy(update={"model_evidence_handles": (invented,)})
    with pytest.raises(PermissionError, match="no issued GitHub Evidence handle"):
        issued_evidence_ids_for_turn_v2(unresolvable, (visible_id, hidden_id))
