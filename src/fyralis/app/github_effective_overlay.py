"""Provider-free effective search over default code plus one exact PR overlay."""

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.app.github_code_context import (
    GitHubCodeExcerptV1,
    GitHubCodeRelationshipV1,
    RetrievalRoute,
)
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
from fyralis.foundation import Contract, EvidenceId, HandleKind
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    InlineCodeSearchNeedV2,
    InlineCodeSearchRequestV2,
    InlineCodeSearchToolRequestV2,
    SemanticTurnRequest,
)

PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_QUERY_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_.:]{2,}")
_QUERY_STOPWORDS = frozenset(
    {
        "are",
        "code",
        "does",
        "from",
        "github",
        "how",
        "implemented",
        "implementation",
        "into",
        "the",
        "that",
        "this",
        "through",
        "what",
        "when",
        "where",
        "which",
        "with",
    }
)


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

    def search_semantic_snapshot(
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


class GitHubOverlaySelectorV2(Protocol):
    def select(self, request: InlineCodeSearchRequestV2) -> GitHubPullOverlaySelectionResultV1: ...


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


class GitHubEffectiveCodeNeedV2(Contract):
    need_ordinal: PositiveInteger
    question: Annotated[str, Field(min_length=1, max_length=512)]
    evidence_count: PositiveInteger
    snapshot_kind: Literal["default_branch", "pull_request_head_overlay"]
    pull_number: PositiveInteger | None
    unmerged: bool
    excerpt_count: NonNegativeInteger
    truncated: bool
    unavailable_reason: Literal["no_match", "budget_exhausted"] | None

    @model_validator(mode="after")
    def labels_and_availability_are_coherent(self) -> "GitHubEffectiveCodeNeedV2":
        overlay = self.snapshot_kind == "pull_request_head_overlay"
        if overlay != self.unmerged or overlay != (self.pull_number is not None):
            raise ValueError("effective code need snapshot label is inconsistent")
        if self.excerpt_count and self.unavailable_reason is not None:
            raise ValueError("matched effective code need cannot be unavailable")
        if not self.excerpt_count and self.unavailable_reason is None:
            raise ValueError("empty effective code need requires an unavailable reason")
        return self


class GitHubEffectiveCodeContextResultV2(Contract):
    schema_version: Literal["github-effective-code-context-v2"] = "github-effective-code-context-v2"
    repository_ids_searched: Annotated[tuple[PositiveInteger, ...], Field(min_length=1)]
    needs: Annotated[tuple[GitHubEffectiveCodeNeedV2, ...], Field(min_length=1, max_length=4)]
    excerpts: tuple[GitHubCodeExcerptV1, ...]
    total_excerpt_characters: NonNegativeInteger
    request_digest: Sha256Hex
    result_digest: Sha256Hex

    @model_validator(mode="after")
    def result_is_canonical(self) -> "GitHubEffectiveCodeContextResultV2":
        if self.repository_ids_searched != tuple(sorted(set(self.repository_ids_searched))):
            raise ValueError("searched Repository IDs must be unique and sorted")
        if tuple(item.need_ordinal for item in self.needs) != tuple(range(1, len(self.needs) + 1)):
            raise ValueError("effective code needs must be contiguous")
        if self.total_excerpt_characters != sum(len(item.text) for item in self.excerpts):
            raise ValueError("effective code-context character accounting does not balance")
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

    def search_semantic(
        self,
        request: InlineCodeSearchRequestV2,
        selections: GitHubPullOverlaySelectionResultV1,
        *,
        limit_per_need: int,
    ) -> GitHubEffectiveOverlaySearchResultV1:
        return self._search(
            request,
            selections,
            limit_per_need=limit_per_need,
            exact=False,
            semantic=True,
        )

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
        semantic: bool = False,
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
            hits = self._search_need(
                need.question,
                selection,
                limit_per_need,
                exact=exact,
                semantic=semantic,
            )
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
        semantic: bool,
    ) -> tuple[CodeSearchHitV1, ...]:
        queries = (question,) if semantic else self._planned_queries(question, exact=exact)
        snapshot_sides = (True, False) if selection.unmerged else (True,)
        for head in snapshot_sides:
            hits: dict[tuple[str, str], CodeSearchHitV1] = {}
            for query in queries:
                for hit in self._search_query(
                    query,
                    selection,
                    limit,
                    exact=exact,
                    semantic=semantic,
                    head=head,
                ):
                    hits.setdefault((hit.generation_id, hit.node_key), hit)
                    if len(hits) == limit:
                        return tuple(hits.values())
            if hits:
                return tuple(hits.values())
        return ()

    @staticmethod
    def _planned_queries(question: str, *, exact: bool) -> tuple[str, ...]:
        words = []
        seen = set()
        for item in _QUERY_WORD.findall(question):
            normalized = item.casefold()
            if normalized in _QUERY_STOPWORDS or normalized in seen:
                continue
            seen.add(normalized)
            words.append(item)
            if len(words) == 6:
                break
        if not words:
            return (question,)
        if exact:
            return tuple(words)
        queries = [words[0]]
        if len(words) > 1:
            longest = sorted(words[1:], key=lambda item: (-len(item), item.casefold()))[0]
            queries.extend((longest, " ".join(words[:2])))
        return tuple(dict.fromkeys(queries))

    def _search_query(
        self,
        query: str,
        selection: GitHubCodeSnapshotSelectionV1,
        limit: int,
        *,
        exact: bool,
        semantic: bool,
        head: bool,
    ) -> tuple[CodeSearchHitV1, ...]:
        search = (
            self._reader.search_semantic_snapshot
            if semantic
            else (
                self._reader.search_exact_symbol_chunks_snapshot
                if exact
                else self._reader.search_lexical_snapshot
            )
        )
        if not selection.unmerged:
            hits = self._validated_hits(
                search(
                    query,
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

        if head:
            hits = self._validated_hits(
                search(
                    query,
                    generation_id=selection.code_generation_id,
                    provider_repository_id=selection.provider_repository_id,
                    repository_commit_sha=selection.repository_commit_sha,
                    include_paths=selection.changed_paths,
                    exclude_paths=(),
                    limit=limit,
                ),
                limit=limit,
            )
            self._verify_hits(hits, selection, head=True, constrained_paths=selection.changed_paths)
            return hits

        assert selection.base_code_generation_id is not None
        assert selection.base_repository_commit_sha is not None
        hits = self._validated_hits(
            search(
                query,
                generation_id=selection.base_code_generation_id,
                provider_repository_id=selection.provider_repository_id,
                repository_commit_sha=selection.base_repository_commit_sha,
                include_paths=(),
                exclude_paths=selection.changed_paths,
                limit=limit,
            ),
            limit=limit,
        )
        self._verify_hits(hits, selection, head=False, constrained_paths=selection.changed_paths)
        return hits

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


class GitHubEffectiveCodeContextV2:
    """Assemble model-visible code context from Evidence-selected effective snapshots."""

    def __init__(
        self,
        *,
        selector: GitHubOverlaySelectorV2,
        search: GitHubEffectiveOverlaySearchV1,
        semantic_search_enabled: bool = False,
        maximum_excerpts: int = 12,
        maximum_excerpt_characters: int = 30_000,
    ) -> None:
        if not 1 <= maximum_excerpts <= 24 or not 1 <= maximum_excerpt_characters <= 60_000:
            raise ValueError("effective code-context limits must be bounded")
        self._selector = selector
        self._search = search
        self._semantic_search_enabled = semantic_search_enabled
        self._maximum_excerpts = maximum_excerpts
        self._maximum_excerpt_characters = maximum_excerpt_characters

    def search(self, request: InlineCodeSearchRequestV2) -> GitHubEffectiveCodeContextResultV2:
        request = InlineCodeSearchRequestV2.model_validate(
            request.model_dump(mode="python"), strict=True
        )
        selections = self._selector.select(request)
        lexical = self._search.search(request, selections, limit_per_need=12)
        exact = self._search.search_exact_symbols(request, selections, limit_per_need=8)
        semantic = (
            self._search.search_semantic(request, selections, limit_per_need=12)
            if self._semantic_search_enabled
            else None
        )
        hits: dict[tuple[str, str], CodeSearchHitV1] = {}
        routes: dict[tuple[str, str], set[RetrievalRoute]] = {}
        ordinals: dict[tuple[str, str], set[int]] = {}
        relationships: dict[
            tuple[str, str], dict[tuple[str, str, str, str], GitHubCodeRelationshipV1]
        ] = {}
        ordered: dict[int, list[tuple[str, str]]] = {
            ordinal: [] for ordinal in range(1, len(request.needs) + 1)
        }

        def add(ordinal: int, route: RetrievalRoute, hit: CodeSearchHitV1) -> None:
            key = (hit.generation_id, hit.node_key)
            existing = hits.setdefault(key, hit)
            if existing != hit:
                raise PermissionError("conflicting code candidate identity across retrieval routes")
            routes.setdefault(key, set()).add(route)
            ordinals.setdefault(key, set()).add(ordinal)
            if key not in ordered[ordinal]:
                ordered[ordinal].append(key)

        semantic_needs = semantic.needs if semantic is not None else (None,) * len(request.needs)
        for ordinal, (lexical_need, exact_need, semantic_need, selection) in enumerate(
            zip(
                lexical.needs,
                exact.needs,
                semantic_needs,
                selections.selections,
                strict=True,
            ),
            1,
        ):
            lexical_hits = lexical_need.hits
            exact_hits = exact_need.hits
            semantic_hits = () if semantic_need is None else semantic_need.hits
            if selection.unmerged and any(
                hit.generation_id == selection.code_generation_id
                for hit in (*lexical_hits, *exact_hits, *semantic_hits)
            ):
                lexical_hits = tuple(
                    hit for hit in lexical_hits if hit.generation_id == selection.code_generation_id
                )
                exact_hits = tuple(
                    hit for hit in exact_hits if hit.generation_id == selection.code_generation_id
                )
                semantic_hits = tuple(
                    hit
                    for hit in semantic_hits
                    if hit.generation_id == selection.code_generation_id
                )
            route_hits: tuple[tuple[RetrievalRoute, tuple[CodeSearchHitV1, ...]], ...] = (
                ("lexical", lexical_hits),
                ("exact_symbol", exact_hits),
                ("semantic", semantic_hits),
            )
            for route, route_values in route_hits:
                for hit in route_values:
                    add(ordinal, route, hit)
            if semantic is not None:
                ordered[ordinal] = self._reciprocal_rank_fusion(route_hits)
            seeds = tuple(ordered[ordinal][:8])
            for key in seeds:
                expansion = self._search.expand_structural(
                    hits[key], selection, edge_limit=6, hit_limit=6
                )
                seed_node = CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1.CHUNK,
                    node_key=hits[key].node_key,
                )
                for edge in expansion.edges:
                    if edge.source == seed_node:
                        related = edge.target
                        direction: Literal["outgoing", "incoming"] = "outgoing"
                    else:
                        related = edge.source
                        direction = "incoming"
                    if related is None or related.node_kind is not CodeNodeKindV1.CHUNK:
                        continue
                    self._add_relationship(relationships, key, edge, direction, related)
                    related_key = (edge.generation_id, related.node_key)
                    reverse: Literal["outgoing", "incoming"] = (
                        "incoming" if direction == "outgoing" else "outgoing"
                    )
                    self._add_relationship(
                        relationships,
                        related_key,
                        edge,
                        reverse,
                        seed_node,
                    )
                for hit in expansion.hits:
                    add(ordinal, "structural_graph", hit)

        if self._selector.select(request) != selections:
            raise PermissionError("GitHub overlay selection changed during retrieval")

        selection_order: list[tuple[str, str]] = []
        for depth in range(max((len(items) for items in ordered.values()), default=0)):
            for ordinal in ordered:
                if depth < len(ordered[ordinal]) and ordered[ordinal][depth] not in selection_order:
                    selection_order.append(ordered[ordinal][depth])
        excerpts: list[GitHubCodeExcerptV1] = []
        returned: set[tuple[str, str]] = set()
        used_characters = 0
        for key in selection_order:
            if len(excerpts) >= self._maximum_excerpts:
                break
            hit = hits[key]
            if hit.text is None or any(
                item.provider_repository_id == hit.provider_repository_id
                and item.code_generation_id == hit.generation_id
                and item.path == hit.path
                and item.start_line <= hit.end_line
                and hit.start_line <= item.end_line
                for item in excerpts
            ):
                continue
            remaining = self._maximum_excerpt_characters - used_characters
            if remaining <= 0:
                break
            text = hit.text[: min(6_000, remaining)]
            if not text:
                continue
            excerpts.append(
                GitHubCodeExcerptV1(
                    provider_repository_id=hit.provider_repository_id,
                    repository_commit_sha=hit.repository_commit_sha,
                    code_generation_id=hit.generation_id,
                    path=hit.path,
                    start_line=hit.start_line,
                    end_line=hit.end_line,
                    content_digest=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    text=text,
                    matched_question_ordinals=tuple(sorted(ordinals[key])),
                    retrieval_routes=tuple(sorted(routes[key])),
                    relationships=tuple(
                        value for _, value in sorted(relationships.get(key, {}).items())
                    ),
                    truncated=len(text) < len(hit.text),
                )
            )
            returned.add(key)
            used_characters += len(text)

        needs = tuple(
            GitHubEffectiveCodeNeedV2(
                need_ordinal=ordinal,
                question=need.question,
                evidence_count=len(need.evidence_ids),
                snapshot_kind=selection.snapshot_kind,
                pull_number=selection.pull_number,
                unmerged=selection.unmerged,
                excerpt_count=sum(ordinal in item.matched_question_ordinals for item in excerpts),
                truncated=bool(set(ordered[ordinal]) - returned),
                unavailable_reason=(
                    "no_match"
                    if not ordered[ordinal]
                    else (
                        "budget_exhausted"
                        if not any(ordinal in item.matched_question_ordinals for item in excerpts)
                        else None
                    )
                ),
            )
            for ordinal, (need, selection) in enumerate(
                zip(request.needs, selections.selections, strict=True), 1
            )
        )
        repository_ids = tuple(
            sorted({item.provider_repository_id for item in selections.selections})
        )
        request_digest = _digest(request.model_dump(mode="json"))
        result_body = {
            "repository_ids_searched": repository_ids,
            "needs": [item.model_dump(mode="json") for item in needs],
            "excerpts": [item.model_dump(mode="json") for item in excerpts],
        }
        return GitHubEffectiveCodeContextResultV2(
            repository_ids_searched=repository_ids,
            needs=needs,
            excerpts=tuple(excerpts),
            total_excerpt_characters=used_characters,
            request_digest=request_digest,
            result_digest=_digest(result_body),
        )

    @staticmethod
    def _reciprocal_rank_fusion(
        route_hits: tuple[tuple[RetrievalRoute, tuple[CodeSearchHitV1, ...]], ...],
    ) -> list[tuple[str, str]]:
        scores: dict[tuple[str, str], Fraction] = {}
        best_ranks: dict[tuple[str, str], int] = {}
        stable: dict[tuple[str, str], tuple[str, int, int, str]] = {}
        for _route, values in route_hits:
            for rank, hit in enumerate(values, 1):
                key = (hit.generation_id, hit.node_key)
                scores[key] = scores.get(key, Fraction()) + Fraction(1, 60 + rank)
                best_ranks[key] = min(best_ranks.get(key, rank), rank)
                stable[key] = (hit.path, hit.start_line, hit.end_line, hit.node_key)
        return sorted(
            scores,
            key=lambda key: (-scores[key], best_ranks[key], stable[key]),
        )

    @staticmethod
    def _add_relationship(
        values: dict[tuple[str, str], dict[tuple[str, str, str, str], GitHubCodeRelationshipV1]],
        key: tuple[str, str],
        edge: CodeEdgeV1,
        direction: Literal["outgoing", "incoming"],
        related: CodeNodeReferenceV1,
    ) -> None:
        identity = (
            edge.relationship.value,
            edge.authority.value,
            direction,
            related.node_key,
        )
        values.setdefault(key, {})[identity] = GitHubCodeRelationshipV1(
            relationship=edge.relationship.value,
            authority=edge.authority.value,
            direction=direction,
            related_node_kind=related.node_kind.value,
            related_node_key=related.node_key,
            unresolved_target_locator=None,
        )


class GitHubEffectiveCodeContextToolV2:
    """Resolve model-visible turn handles before trusted effective-view selection."""

    def __init__(
        self,
        context: GitHubEffectiveCodeContextV2,
        *,
        issued_evidence_ids: Mapping[str, EvidenceId],
    ) -> None:
        issued = dict(issued_evidence_ids)
        if not issued or any(not token.strip() for token in issued):
            raise ValueError("effective code tool requires issued Evidence handles")
        if len(issued.values()) != len(set(issued.values())):
            raise ValueError("effective code tool Evidence handles must be one-to-one")
        self._context = context
        self._issued_evidence_ids = issued

    def search(self, request: InlineCodeSearchToolRequestV2) -> GitHubEffectiveCodeContextResultV2:
        request = InlineCodeSearchToolRequestV2.model_validate(
            request.model_dump(mode="python"), strict=True
        )
        needs = []
        for need in request.needs:
            try:
                evidence_ids = tuple(
                    self._issued_evidence_ids[token] for token in need.evidence_handles
                )
            except KeyError as error:
                raise PermissionError(
                    "code question cited Evidence handle not issued to this turn"
                ) from error
            needs.append(
                InlineCodeSearchNeedV2(
                    question=need.question,
                    evidence_ids=evidence_ids,
                )
            )
        return self._context.search(InlineCodeSearchRequestV2(needs=tuple(needs)))


def issued_evidence_ids_for_turn_v2(
    request: SemanticTurnRequest,
    known_evidence_ids: Sequence[EvidenceId],
) -> dict[str, EvidenceId]:
    """Resolve only Evidence handles visible in one exact frozen semantic turn."""

    visible = set(request.model_evidence_handles)
    visible.update(
        handle
        for state in request.object_local_states
        for entry in state.entries
        for handle in entry.supporting_evidence_handles
    )
    if not visible or any(handle.kind is not HandleKind.EVIDENCE for handle in visible):
        raise PermissionError("V2 code context requires issued Evidence handles")
    resolved: dict[str, EvidenceId] = {}
    for evidence_id in set(known_evidence_ids):
        handle = make_run_handle(
            request.context.tenant_id,
            request.context.snapshot,
            HandleKind.EVIDENCE,
            str(evidence_id),
        )
        if handle in visible:
            if handle.token in resolved and resolved[handle.token] != evidence_id:
                raise PermissionError("V2 code context Evidence handles collided")
            resolved[handle.token] = evidence_id
    if not resolved:
        raise PermissionError("V2 code context has no issued GitHub Evidence handle")
    return resolved


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
