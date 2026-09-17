import pytest

from fyralis.app.github_effective_overlay import GitHubEffectiveOverlaySearchV1
from fyralis.code_index import CodeSearchHitV1
from fyralis.foundation import EvidenceId
from fyralis.semantic_loop import InlineCodeSearchNeedV2, InlineCodeSearchRequestV2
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
            if self.violate == "deleted_path":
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


def test_default_selection_queries_only_the_exact_default_snapshot() -> None:
    request = _request("Where is retry handled?", "ev_default")
    selection = _selector(_overlay()).select(request)
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).search(request, selection, limit_per_need=8)

    assert len(reader.calls) == 1
    assert reader.calls[0]["generation_id"] == "gix_v1_" + "a" * 64
    assert reader.calls[0]["include_paths"] == ()
    assert reader.calls[0]["exclude_paths"] == ()
    assert result.needs[0].snapshot_kind == "default_branch"
    assert result.needs[0].unmerged is False
    assert [item.path for item in result.needs[0].hits] == ["src/stable.py"]


def test_overlay_replaces_changed_paths_and_preserves_unchanged_base() -> None:
    request = _request("Where is MCP search implemented?", "ev_pr_94")
    selection = _selector(_overlay()).select(request)
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).search(request, selection, limit_per_need=8)

    assert len(reader.calls) == 2
    base, head = reader.calls
    assert base["generation_id"] == "gix_v1_" + "a" * 64
    assert base["exclude_paths"] == ("src/provider.py",)
    assert head["generation_id"] == "gix_v1_" + "4" * 64
    assert head["include_paths"] == ("src/provider.py",)
    assert [item.path for item in result.needs[0].hits] == [
        "src/provider.py",
        "src/stable.py",
    ]
    assert result.needs[0].unmerged is True
    assert result.needs[0].pull_number == 94


def test_exact_symbol_chunks_use_the_same_effective_overlay_boundaries() -> None:
    request = _request("ProviderClient.fetch", "ev_pr_94")
    selection = _selector(_overlay()).select(request)
    reader = _Reader()

    result = GitHubEffectiveOverlaySearchV1(reader).search_exact_symbols(
        request, selection, limit_per_need=8
    )

    assert len(reader.calls) == 2
    assert [item.path for item in result.needs[0].hits] == [
        "src/provider.py",
        "src/stable.py",
    ]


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
