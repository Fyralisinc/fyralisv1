"""Provider-free effective search over default code plus one exact PR overlay."""

from collections.abc import Sequence
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.app.github_pull_overlay import (
    GitHubCodeSnapshotSelectionV1,
    GitHubPullOverlaySelectionResultV1,
)
from fyralis.code_index import (
    CodeEdgeV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSearchHitV1,
)
from fyralis.foundation import Contract
from fyralis.semantic_loop import InlineCodeSearchRequestV2

PositiveInteger = Annotated[int, Field(ge=1)]


class GitHubSnapshotSearchReaderV1(Protocol):
    """Search one exact already-authorized snapshot with path constraints."""

    def search_lexical_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> Sequence[CodeSearchHitV1]: ...

    def search_exact_symbol_chunks_snapshot(
        self,
        query: str,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> Sequence[CodeSearchHitV1]: ...

    def expand_structural_snapshot(
        self,
        node: CodeNodeReferenceV1,
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> Sequence[CodeEdgeV1]: ...

    def hydrate_nodes_snapshot(
        self,
        nodes: tuple[CodeNodeReferenceV1, ...],
        *,
        generation_id: str,
        provider_repository_id: int,
        repository_commit_sha: str,
        include_paths: tuple[str, ...],
        exclude_paths: tuple[str, ...],
        limit: int,
    ) -> Sequence[CodeSearchHitV1]: ...


class GitHubEffectiveCodeNeedResultV1(Contract):
    need_ordinal: PositiveInteger
    snapshot_kind: Literal["default_branch", "pull_request_head_overlay"]
    pull_number: PositiveInteger | None
    unmerged: bool
    hits: tuple[CodeSearchHitV1, ...]

    @model_validator(mode="after")
    def snapshot_label_is_coherent(self) -> "GitHubEffectiveCodeNeedResultV1":
        overlay = self.snapshot_kind == "pull_request_head_overlay"
        if overlay != self.unmerged or overlay != (self.pull_number is not None):
            raise ValueError("effective code result snapshot label is inconsistent")
        return self


class GitHubEffectiveOverlaySearchResultV1(Contract):
    schema_version: Literal["github-effective-overlay-search-v1"] = (
        "github-effective-overlay-search-v1"
    )
    needs: Annotated[tuple[GitHubEffectiveCodeNeedResultV1, ...], Field(min_length=1)]


class GitHubEffectiveStructuralExpansionV1(Contract):
    schema_version: Literal["github-effective-structural-expansion-v1"] = (
        "github-effective-structural-expansion-v1"
    )
    snapshot_kind: Literal["default_branch", "pull_request_head_overlay"]
    pull_number: PositiveInteger | None
    unmerged: bool
    seed: CodeSearchHitV1
    edges: tuple[CodeEdgeV1, ...]
    hits: tuple[CodeSearchHitV1, ...]

    @model_validator(mode="after")
    def snapshot_label_is_coherent(self) -> "GitHubEffectiveStructuralExpansionV1":
        overlay = self.snapshot_kind == "pull_request_head_overlay"
        if overlay != self.unmerged or overlay != (self.pull_number is not None):
            raise ValueError("effective structural result snapshot label is inconsistent")
        return self


class GitHubEffectiveOverlaySearchV1:
    """Compose base-minus-changed plus exact head-changed results without mixing worlds."""

    def __init__(self, reader: GitHubSnapshotSearchReaderV1) -> None:
        self._reader = reader

    def search(
        self,
        request: InlineCodeSearchRequestV2,
        selections: GitHubPullOverlaySelectionResultV1,
        *,
        limit_per_need: int,
    ) -> GitHubEffectiveOverlaySearchResultV1:
        return self._search(request, selections, limit_per_need=limit_per_need, exact=False)

    def search_exact_symbols(
        self,
        request: InlineCodeSearchRequestV2,
        selections: GitHubPullOverlaySelectionResultV1,
        *,
        limit_per_need: int,
    ) -> GitHubEffectiveOverlaySearchResultV1:
        return self._search(request, selections, limit_per_need=limit_per_need, exact=True)

    def expand_structural(
        self,
        seed: CodeSearchHitV1,
        selection: GitHubCodeSnapshotSelectionV1,
        *,
        edge_limit: int,
        hit_limit: int,
    ) -> GitHubEffectiveStructuralExpansionV1:
        if not 1 <= edge_limit <= 100 or not 1 <= hit_limit <= 24:
            raise ValueError("effective structural expansion limits must be bounded")
        seed = CodeSearchHitV1.model_validate(seed.model_dump(mode="python"), strict=True)
        if seed.hit_kind != "chunk" or seed.text is None:
            raise PermissionError("structural seed must be a hydrated source chunk")
        selection = GitHubCodeSnapshotSelectionV1.model_validate(
            selection.model_dump(mode="python"), strict=True
        )
        generation, commit, include, exclude = self._seed_snapshot(seed, selection)
        node = CodeNodeReferenceV1(node_kind=CodeNodeKindV1.CHUNK, node_key=seed.node_key)
        edge_values = self._reader.expand_structural_snapshot(
            node,
            generation_id=generation,
            provider_repository_id=selection.provider_repository_id,
            repository_commit_sha=commit,
            include_paths=include,
            exclude_paths=exclude,
            limit=edge_limit,
        )
        if len(edge_values) > edge_limit:
            raise PermissionError("code snapshot reader exceeded its bounded edge limit")
        edges = tuple(
            CodeEdgeV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in edge_values
        )
        related: dict[tuple[str, str], CodeNodeReferenceV1] = {}
        for edge in edges:
            if edge.generation_id != generation:
                raise PermissionError("structural edge provenance does not match selection")
            if edge.source == node:
                candidate = edge.target
            elif edge.target == node:
                candidate = edge.source
            else:
                raise PermissionError("structural edge does not touch seed")
            if candidate is not None and candidate.node_kind is CodeNodeKindV1.CHUNK:
                related[(candidate.node_kind.value, candidate.node_key)] = candidate
        hits: tuple[CodeSearchHitV1, ...] = ()
        if related:
            hit_values = self._reader.hydrate_nodes_snapshot(
                tuple(related.values()),
                generation_id=generation,
                provider_repository_id=selection.provider_repository_id,
                repository_commit_sha=commit,
                include_paths=include,
                exclude_paths=exclude,
                limit=hit_limit,
            )
            hits = self._validated_hits(hit_values, limit=hit_limit)
            self._verify_hits(
                hits,
                selection,
                head=generation == selection.code_generation_id,
                constrained_paths=selection.changed_paths if selection.unmerged else (),
            )
            related_chunk_ids = {item.node_key for item in related.values()}
            if any(hit.node_key not in related_chunk_ids for hit in hits):
                raise PermissionError("hydrated structural hit does not match a related node")
        return GitHubEffectiveStructuralExpansionV1(
            snapshot_kind=selection.snapshot_kind,
            pull_number=selection.pull_number,
            unmerged=selection.unmerged,
            seed=seed,
            edges=edges,
            hits=hits,
        )

    @staticmethod
    def _seed_snapshot(
        seed: CodeSearchHitV1, selection: GitHubCodeSnapshotSelectionV1
    ) -> tuple[str, str, tuple[str, ...], tuple[str, ...]]:
        if (
            seed.provider_repository_id == selection.provider_repository_id
            and seed.generation_id == selection.code_generation_id
            and seed.repository_commit_sha == selection.repository_commit_sha
            and (not selection.unmerged or seed.path in selection.changed_paths)
        ):
            return (
                selection.code_generation_id,
                selection.repository_commit_sha,
                selection.changed_paths if selection.unmerged else (),
                (),
            )
        if (
            selection.unmerged
            and seed.provider_repository_id == selection.provider_repository_id
            and seed.generation_id == selection.base_code_generation_id
            and seed.repository_commit_sha == selection.base_repository_commit_sha
            and seed.path not in selection.changed_paths
        ):
            assert selection.base_code_generation_id is not None
            assert selection.base_repository_commit_sha is not None
            return (
                selection.base_code_generation_id,
                selection.base_repository_commit_sha,
                (),
                selection.changed_paths,
            )
        raise PermissionError("structural seed does not belong to selected effective view")

    def _search(
        self,
        request: InlineCodeSearchRequestV2,
        selections: GitHubPullOverlaySelectionResultV1,
        *,
        limit_per_need: int,
        exact: bool,
    ) -> GitHubEffectiveOverlaySearchResultV1:
        if not 1 <= limit_per_need <= 50:
            raise ValueError("effective code-search limit must be bounded")
        request = InlineCodeSearchRequestV2.model_validate(
            request.model_dump(mode="python"), strict=True
        )
        selections = GitHubPullOverlaySelectionResultV1.model_validate(
            selections.model_dump(mode="python"), strict=True
        )
        if len(request.needs) != len(selections.selections):
            raise PermissionError("code request does not match trusted snapshot selections")
        results = []
        for ordinal, (need, selection) in enumerate(
            zip(request.needs, selections.selections, strict=True), 1
        ):
            if selection.need_ordinal != ordinal or selection.evidence_ids != need.evidence_ids:
                raise PermissionError("code request does not match trusted snapshot selections")
            hits = self._search_need(need.question, selection, limit_per_need, exact=exact)
            results.append(
                GitHubEffectiveCodeNeedResultV1(
                    need_ordinal=ordinal,
                    snapshot_kind=selection.snapshot_kind,
                    pull_number=selection.pull_number,
                    unmerged=selection.unmerged,
                    hits=hits,
                )
            )
        return GitHubEffectiveOverlaySearchResultV1(needs=tuple(results))

    def _search_need(
        self,
        question: str,
        selection: GitHubCodeSnapshotSelectionV1,
        limit: int,
        *,
        exact: bool,
    ) -> tuple[CodeSearchHitV1, ...]:
        search = (
            self._reader.search_exact_symbol_chunks_snapshot
            if exact
            else self._reader.search_lexical_snapshot
        )
        if not selection.unmerged:
            hits = self._validated_hits(
                search(
                    question,
                    generation_id=selection.code_generation_id,
                    provider_repository_id=selection.provider_repository_id,
                    repository_commit_sha=selection.repository_commit_sha,
                    include_paths=(),
                    exclude_paths=(),
                    limit=limit,
                ),
                limit=limit,
            )
            self._verify_hits(hits, selection, head=True, constrained_paths=())
            return hits[:limit]

        assert selection.base_code_generation_id is not None
        assert selection.base_repository_commit_sha is not None
        base_hits = self._validated_hits(
            search(
                question,
                generation_id=selection.base_code_generation_id,
                provider_repository_id=selection.provider_repository_id,
                repository_commit_sha=selection.base_repository_commit_sha,
                include_paths=(),
                exclude_paths=selection.changed_paths,
                limit=limit,
            ),
            limit=limit,
        )
        head_hits = self._validated_hits(
            search(
                question,
                generation_id=selection.code_generation_id,
                provider_repository_id=selection.provider_repository_id,
                repository_commit_sha=selection.repository_commit_sha,
                include_paths=selection.changed_paths,
                exclude_paths=(),
                limit=limit,
            ),
            limit=limit,
        )
        self._verify_hits(
            base_hits, selection, head=False, constrained_paths=selection.changed_paths
        )
        self._verify_hits(
            head_hits, selection, head=True, constrained_paths=selection.changed_paths
        )
        return (head_hits + base_hits)[:limit]

    @staticmethod
    def _validated_hits(
        values: Sequence[CodeSearchHitV1], *, limit: int
    ) -> tuple[CodeSearchHitV1, ...]:
        if len(values) > limit:
            raise PermissionError("code snapshot reader exceeded its bounded result limit")
        return tuple(
            CodeSearchHitV1.model_validate(item.model_dump(mode="python"), strict=True)
            for item in values
        )

    @staticmethod
    def _verify_hits(
        hits: tuple[CodeSearchHitV1, ...],
        selection: GitHubCodeSnapshotSelectionV1,
        *,
        head: bool,
        constrained_paths: tuple[str, ...],
    ) -> None:
        generation = selection.code_generation_id if head else selection.base_code_generation_id
        commit = selection.repository_commit_sha if head else selection.base_repository_commit_sha
        for hit in hits:
            path_is_valid = (
                hit.path in constrained_paths
                if head and selection.unmerged
                else hit.path not in constrained_paths
            )
            if (
                hit.generation_id != generation
                or hit.repository_commit_sha != commit
                or hit.provider_repository_id != selection.provider_repository_id
                or not path_is_valid
            ):
                raise PermissionError("code snapshot provenance does not match selection")
