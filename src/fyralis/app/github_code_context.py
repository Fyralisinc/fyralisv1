"""Trusted, bounded GitHub code context for the controlled Think trial lane."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal, Protocol

from pydantic import Field, field_validator, model_validator

from fyralis.app.github_repository_composition import (
    GitHubMultiRepositoryCompositionReceiptV1,
    GitHubRepositoryCompositionReceiptV1,
)
from fyralis.code_index import (
    CodeEdgeV1,
    CodeIndexAuthorityV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeSearchHitV1,
)
from fyralis.foundation import Contract, PrincipalContext, can_read
from fyralis.ingestion import TrustedGitHubAuthorityV1
from fyralis.semantic_loop import InlineCodeSearchQuestions

PositiveInteger = Annotated[int, Field(ge=1)]
NonNegativeInteger = Annotated[int, Field(ge=0)]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
Question = Annotated[str, Field(min_length=1, max_length=512)]
RetrievalRoute = Literal["lexical", "exact_symbol", "structural_graph"]
_MAX_EXCERPT_CHARACTERS = 6_000


GitHubCodeContextQuestionsV1 = InlineCodeSearchQuestions


@dataclass(frozen=True)
class _RegisteredCodeComposition:
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int
    provider_repository_id: int
    repository_commit_sha: str
    code_generation_id: str


class GitHubCodeRelationshipV1(Contract):
    relationship: str
    authority: str
    direction: Literal["outgoing", "incoming"]
    related_node_kind: str | None
    related_node_key: str | None
    unresolved_target_locator: str | None

    @model_validator(mode="after")
    def related_target_is_explicit(self) -> GitHubCodeRelationshipV1:
        resolved = self.related_node_kind is not None or self.related_node_key is not None
        if resolved != (self.related_node_kind is not None and self.related_node_key is not None):
            raise ValueError("resolved code relationship requires kind and key")
        if resolved == (self.unresolved_target_locator is not None):
            raise ValueError("code relationship requires exactly one related target form")
        return self


class GitHubCodeExcerptV1(Contract):
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    code_generation_id: GenerationId
    path: Annotated[str, Field(min_length=1, max_length=4_096)]
    start_line: PositiveInteger
    end_line: PositiveInteger
    content_digest: Sha256Hex
    text: Annotated[str, Field(min_length=1, max_length=20_000)]
    matched_question_ordinals: Annotated[tuple[PositiveInteger, ...], Field(min_length=1)]
    retrieval_routes: Annotated[tuple[RetrievalRoute, ...], Field(min_length=1)]
    relationships: tuple[GitHubCodeRelationshipV1, ...]
    truncated: bool = False

    @field_validator("matched_question_ordinals")
    @classmethod
    def ordinals_are_unique_and_sorted(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        if value != tuple(sorted(set(value))):
            raise ValueError("code excerpt provenance must be unique and sorted")
        return value

    @field_validator("retrieval_routes")
    @classmethod
    def routes_are_unique_and_sorted(
        cls, value: tuple[RetrievalRoute, ...]
    ) -> tuple[RetrievalRoute, ...]:
        if value != tuple(sorted(set(value))):
            raise ValueError("code excerpt retrieval routes must be unique and sorted")
        return value

    @model_validator(mode="after")
    def span_and_digest_match(self) -> GitHubCodeExcerptV1:
        if self.end_line < self.start_line:
            raise ValueError("code excerpt line range is invalid")
        if hashlib.sha256(self.text.encode("utf-8")).hexdigest() != self.content_digest:
            raise ValueError("code excerpt digest does not match its text")
        return self


class GitHubCodeQuestionCoverageV1(Contract):
    question_ordinal: PositiveInteger
    excerpt_count: NonNegativeInteger
    truncated: bool
    unavailable_reason: Literal["no_match", "budget_exhausted"] | None

    @model_validator(mode="after")
    def availability_is_coherent(self) -> GitHubCodeQuestionCoverageV1:
        if self.excerpt_count and self.unavailable_reason == "no_match":
            raise ValueError("matched code question cannot report no match")
        if not self.excerpt_count and self.unavailable_reason is None:
            raise ValueError("empty code question requires an unavailable reason")
        return self


class GitHubCodeContextResultV1(Contract):
    schema_version: Literal["github-code-context-result-v1"] = "github-code-context-result-v1"
    repository_ids_searched: Annotated[tuple[PositiveInteger, ...], Field(min_length=1)]
    questions: Annotated[tuple[Question, ...], Field(min_length=1, max_length=4)]
    excerpts: tuple[GitHubCodeExcerptV1, ...]
    coverage: Annotated[tuple[GitHubCodeQuestionCoverageV1, ...], Field(min_length=1)]
    total_excerpt_characters: NonNegativeInteger
    request_digest: Sha256Hex
    result_digest: Sha256Hex

    @model_validator(mode="after")
    def result_is_canonical(self) -> GitHubCodeContextResultV1:
        if self.repository_ids_searched != tuple(sorted(set(self.repository_ids_searched))):
            raise ValueError("searched Repository IDs must be unique and sorted")
        if tuple(item.question_ordinal for item in self.coverage) != tuple(
            range(1, len(self.questions) + 1)
        ):
            raise ValueError("code-context coverage must match every question")
        if self.total_excerpt_characters != sum(len(item.text) for item in self.excerpts):
            raise ValueError("code-context character accounting does not balance")
        return self


class GitHubCodeContextReceiptExcerptV1(Contract):
    provider_repository_id: PositiveInteger
    repository_commit_sha: CommitSha
    code_generation_id: GenerationId
    path: str
    start_line: PositiveInteger
    end_line: PositiveInteger
    content_digest: Sha256Hex


class GitHubCodeContextReceiptV1(Contract):
    """Provenance receipt with no source text."""

    schema_version: Literal["github-code-context-receipt-v1"] = "github-code-context-receipt-v1"
    request_digest: Sha256Hex
    result_digest: Sha256Hex
    repository_ids_searched: tuple[PositiveInteger, ...]
    excerpt_count: NonNegativeInteger
    total_excerpt_characters: NonNegativeInteger
    excerpts: tuple[GitHubCodeContextReceiptExcerptV1, ...]


class GitHubCodeContextReaderV1(Protocol):
    def search_lexical(
        self, query: str, *, authority: CodeIndexAuthorityV1, limit: int
    ) -> tuple[CodeSearchHitV1, ...]: ...

    def search_exact_symbol(
        self, query: str, *, authority: CodeIndexAuthorityV1, limit: int
    ) -> tuple[CodeSearchHitV1, ...]: ...

    def hydrate_symbols(
        self,
        symbols: tuple[CodeSearchHitV1, ...],
        *,
        authority: CodeIndexAuthorityV1,
        per_symbol_chunk_limit: int,
        total_chunk_limit: int,
    ) -> tuple[CodeSearchHitV1, ...]: ...

    def expand_structural(
        self,
        node: CodeNodeReferenceV1,
        *,
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeEdgeV1, ...]: ...

    def hydrate_nodes(
        self,
        nodes: tuple[CodeNodeReferenceV1, ...],
        *,
        authority: CodeIndexAuthorityV1,
        limit: int,
    ) -> tuple[CodeSearchHitV1, ...]: ...


class GitHubCodeContextCoordinatorV1:
    """Infer trusted snapshots, retrieve actual code, and preserve exact provenance."""

    def __init__(
        self,
        reader: GitHubCodeContextReaderV1,
        *,
        github_authority_reader: Callable[[], TrustedGitHubAuthorityV1],
        code_authority_reader: Callable[[], CodeIndexAuthorityV1],
        compositions: (
            tuple[GitHubRepositoryCompositionReceiptV1, ...]
            | GitHubMultiRepositoryCompositionReceiptV1
        ),
        principal: PrincipalContext,
        receipt_sink: Callable[[GitHubCodeContextReceiptV1], None] | None = None,
        maximum_excerpts: int = 12,
        maximum_excerpt_characters: int = 30_000,
    ) -> None:
        if not 1 <= maximum_excerpts <= 24 or not 1 <= maximum_excerpt_characters <= 60_000:
            raise ValueError("GitHub code-context limits must be bounded")
        if isinstance(compositions, GitHubMultiRepositoryCompositionReceiptV1):
            registered = tuple(
                _RegisteredCodeComposition(
                    tenant_id=str(compositions.tenant_id),
                    source_instance_id=compositions.source_instance_id,
                    connector_installation_id=compositions.connector_installation_id,
                    installation_generation=compositions.installation_generation,
                    provider_repository_id=item.provider_repository_id,
                    repository_commit_sha=item.repository_commit_sha,
                    code_generation_id=item.code_generation_id,
                )
                for item in compositions.repositories
            )
        else:
            registered = tuple(
                _RegisteredCodeComposition(
                    tenant_id=str(item.tenant_id),
                    source_instance_id=item.source_instance_id,
                    connector_installation_id=item.connector_installation_id,
                    installation_generation=item.installation_generation,
                    provider_repository_id=item.provider_repository_id,
                    repository_commit_sha=item.repository_commit_sha,
                    code_generation_id=item.code_generation_id,
                )
                for item in compositions
            )
        if not registered:
            raise ValueError("GitHub code context requires at least one registered composition")
        repository_ids = tuple(item.provider_repository_id for item in registered)
        if repository_ids != tuple(sorted(set(repository_ids))):
            raise ValueError("GitHub code-context compositions must be unique and sorted")
        self._reader = reader
        self._github_authority_reader = github_authority_reader
        self._code_authority_reader = code_authority_reader
        self._compositions = registered
        self._principal = principal
        self._receipt_sink = receipt_sink
        self._maximum_excerpts = maximum_excerpts
        self._maximum_excerpt_characters = maximum_excerpt_characters

    def search(self, request: GitHubCodeContextQuestionsV1) -> GitHubCodeContextResultV1:
        request = GitHubCodeContextQuestionsV1.model_validate(
            request.model_dump(mode="python"), strict=True
        )
        initial_github = self._github_authority_reader()
        initial_code = self._code_authority_reader()
        authority, snapshots = self._trusted_scope(initial_github, initial_code)
        routes_by_key: dict[tuple[str, str], set[RetrievalRoute]] = {}
        ordinals_by_key: dict[tuple[str, str], set[int]] = {}
        hits_by_key: dict[tuple[str, str], CodeSearchHitV1] = {}
        matched_by_question: dict[int, set[tuple[str, str]]] = {
            ordinal: set() for ordinal in range(1, len(request.questions) + 1)
        }
        ordered_by_question: dict[int, list[tuple[str, str]]] = {
            ordinal: [] for ordinal in matched_by_question
        }

        for ordinal, question in enumerate(request.questions, 1):
            initial = self._candidates(question, authority)
            expanded: list[tuple[Literal["structural_graph"], CodeSearchHitV1]] = []
            for _, seed in initial[:8]:
                related_nodes = self._related_nodes(seed, authority)
                if related_nodes:
                    expanded.extend(
                        ("structural_graph", item)
                        for item in self._reader.hydrate_nodes(
                            related_nodes,
                            authority=authority,
                            limit=6,
                        )
                    )
            for route, hit in (*initial, *expanded):
                key = (hit.generation_id, hit.node_key)
                self._validate_hit(hit, snapshots)
                hits_by_key.setdefault(key, hit)
                routes_by_key.setdefault(key, set()).add(route)
                ordinals_by_key.setdefault(key, set()).add(ordinal)
                if key not in matched_by_question[ordinal]:
                    ordered_by_question[ordinal].append(key)
                matched_by_question[ordinal].add(key)

        excerpts: list[GitHubCodeExcerptV1] = []
        returned_keys: set[tuple[str, str]] = set()
        selection_order: list[tuple[str, str]] = []
        for depth in range(max((len(items) for items in ordered_by_question.values()), default=0)):
            for ordinal in ordered_by_question:
                items = ordered_by_question[ordinal]
                if depth < len(items) and items[depth] not in selection_order:
                    selection_order.append(items[depth])
        for key in selection_order:
            if len(excerpts) >= self._maximum_excerpts:
                break
            hit = hits_by_key[key]
            assert hit.text is not None
            if any(
                item.provider_repository_id == hit.provider_repository_id
                and item.code_generation_id == hit.generation_id
                and item.path == hit.path
                and item.start_line <= hit.end_line
                and hit.start_line <= item.end_line
                for item in excerpts
            ):
                continue
            remaining = self._maximum_excerpt_characters - sum(len(item.text) for item in excerpts)
            if remaining <= 0:
                break
            text = hit.text[: min(_MAX_EXCERPT_CHARACTERS, remaining)]
            if not text:
                break
            relationships = self._relationships(hit, authority)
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
                    matched_question_ordinals=tuple(sorted(ordinals_by_key[key])),
                    retrieval_routes=tuple(sorted(routes_by_key[key])),
                    relationships=relationships,
                    truncated=len(text) < len(hit.text),
                )
            )
            returned_keys.add(key)
        exhausted = any(
            bool(matched_by_question[ordinal] - returned_keys) for ordinal in matched_by_question
        )

        current_github = self._github_authority_reader()
        current_code = self._code_authority_reader()
        if current_github != initial_github or current_code != initial_code:
            raise PermissionError("GitHub code-context authority changed during retrieval")
        self._trusted_scope(current_github, current_code)

        coverage = tuple(
            GitHubCodeQuestionCoverageV1(
                question_ordinal=ordinal,
                excerpt_count=sum(ordinal in item.matched_question_ordinals for item in excerpts),
                truncated=exhausted and bool(matched_by_question[ordinal] - returned_keys),
                unavailable_reason=(
                    "no_match"
                    if not matched_by_question[ordinal]
                    else (
                        "budget_exhausted"
                        if not any(ordinal in item.matched_question_ordinals for item in excerpts)
                        else None
                    )
                ),
            )
            for ordinal in matched_by_question
        )
        request_digest = _digest(request.model_dump(mode="json"))
        result_body = {
            "repository_ids_searched": sorted(snapshots),
            "questions": list(request.questions),
            "excerpts": [item.model_dump(mode="json") for item in excerpts],
            "coverage": [item.model_dump(mode="json") for item in coverage],
        }
        result = GitHubCodeContextResultV1(
            repository_ids_searched=tuple(sorted(snapshots)),
            questions=request.questions,
            excerpts=tuple(excerpts),
            coverage=coverage,
            total_excerpt_characters=sum(len(item.text) for item in excerpts),
            request_digest=request_digest,
            result_digest=_digest(result_body),
        )
        if self._receipt_sink is not None:
            self._receipt_sink(
                GitHubCodeContextReceiptV1(
                    request_digest=result.request_digest,
                    result_digest=result.result_digest,
                    repository_ids_searched=result.repository_ids_searched,
                    excerpt_count=len(result.excerpts),
                    total_excerpt_characters=result.total_excerpt_characters,
                    excerpts=tuple(
                        GitHubCodeContextReceiptExcerptV1(
                            provider_repository_id=item.provider_repository_id,
                            repository_commit_sha=item.repository_commit_sha,
                            code_generation_id=item.code_generation_id,
                            path=item.path,
                            start_line=item.start_line,
                            end_line=item.end_line,
                            content_digest=item.content_digest,
                        )
                        for item in result.excerpts
                    ),
                )
            )
        return result

    def _trusted_scope(
        self,
        github: TrustedGitHubAuthorityV1,
        code: CodeIndexAuthorityV1,
    ) -> tuple[CodeIndexAuthorityV1, dict[int, _RegisteredCodeComposition]]:
        github = TrustedGitHubAuthorityV1.model_validate(
            github.model_dump(mode="python"), strict=True
        )
        code = CodeIndexAuthorityV1.model_validate(code.model_dump(mode="python"), strict=True)
        installation = github.installation
        if not installation.active or not code.active:
            raise PermissionError("GitHub code context requires active current authority")
        if self._principal.tenant_id != installation.tenant_id:
            raise PermissionError("GitHub code-context principal tenant does not match")
        if (
            code.tenant_id != installation.tenant_id
            or code.source_instance_id != installation.source_instance_id
            or code.connector_installation_id != installation.connector_installation_id
            or code.installation_generation != installation.installation_generation
        ):
            raise PermissionError("GitHub code authorities do not match")
        access_by_repository = {
            item.repository_id: item.access for item in github.accepted_repository_access
        }
        readable = []
        snapshots: dict[int, _RegisteredCodeComposition] = {}
        for receipt in self._compositions:
            repository_id = receipt.provider_repository_id
            access = access_by_repository.get(repository_id)
            if (
                repository_id in github.allowed_repository_ids
                and repository_id in code.allowed_repository_ids
                and access is not None
                and can_read(access, self._principal)
            ):
                if (
                    receipt.tenant_id != installation.tenant_id
                    or receipt.source_instance_id != installation.source_instance_id
                    or receipt.connector_installation_id != installation.connector_installation_id
                    or receipt.installation_generation != installation.installation_generation
                ):
                    raise PermissionError("GitHub composition does not match current authority")
                readable.append(repository_id)
                snapshots[repository_id] = receipt
        if not readable:
            raise PermissionError("GitHub code context has no readable registered Repository")
        narrowed = code.model_copy(update={"allowed_repository_ids": tuple(sorted(readable))})
        return narrowed, snapshots

    def _candidates(
        self, question: str, authority: CodeIndexAuthorityV1
    ) -> tuple[tuple[Literal["lexical", "exact_symbol"], CodeSearchHitV1], ...]:
        candidates: list[tuple[Literal["lexical", "exact_symbol"], CodeSearchHitV1]] = []
        stopwords = {
            "are",
            "be",
            "does",
            "from",
            "fyralis",
            "github",
            "have",
            "how",
            "implemented",
            "implementation",
            "into",
            "is",
            "private",
            "the",
            "to",
            "that",
            "this",
            "through",
            "what",
            "when",
            "where",
            "which",
            "with",
        }
        words = [
            item
            for item in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", question)
            if item.casefold() not in stopwords
        ]
        selected_words = words[:6]
        lexical_queries = selected_words[:1]
        lexical_queries.extend(
            sorted(selected_words[1:], key=lambda item: (-len(item), item.casefold()))[:1]
        )
        if len(selected_words) > 1:
            lexical_queries.append(" ".join(selected_words[:2]))
        seen_queries: set[str] = set()
        for query in lexical_queries:
            normalized = query.casefold()
            if normalized in seen_queries:
                continue
            seen_queries.add(normalized)
            candidates.extend(
                ("lexical", item)
                for item in self._reader.search_lexical(query, authority=authority, limit=6)
            )
        symbols: list[CodeSearchHitV1] = []
        for query in words[:6]:
            symbols.extend(self._reader.search_exact_symbol(query, authority=authority, limit=4))
        unique_symbols = tuple(
            {(item.generation_id, item.node_key): item for item in symbols}.values()
        )
        if unique_symbols:
            candidates.extend(
                ("exact_symbol", item)
                for item in self._reader.hydrate_symbols(
                    unique_symbols,
                    authority=authority,
                    per_symbol_chunk_limit=2,
                    total_chunk_limit=12,
                )
            )
        return tuple(candidates)

    @staticmethod
    def _validate_hit(
        hit: CodeSearchHitV1,
        snapshots: dict[int, _RegisteredCodeComposition],
    ) -> None:
        receipt = snapshots.get(hit.provider_repository_id)
        if (
            hit.hit_kind != "chunk"
            or hit.text is None
            or receipt is None
            or hit.generation_id != receipt.code_generation_id
            or hit.repository_commit_sha != receipt.repository_commit_sha
        ):
            raise PermissionError("code result does not match an exact registered code snapshot")

    def _relationships(
        self, hit: CodeSearchHitV1, authority: CodeIndexAuthorityV1
    ) -> tuple[GitHubCodeRelationshipV1, ...]:
        node = CodeNodeReferenceV1(
            node_kind=CodeNodeKindV1.CHUNK,
            node_key=hit.node_key,
        )
        values = []
        for edge in self._reader.expand_structural(node, authority=authority, limit=6):
            outgoing = edge.source == node
            related = edge.target if outgoing else edge.source
            values.append(
                GitHubCodeRelationshipV1(
                    relationship=edge.relationship.value,
                    authority=edge.authority.value,
                    direction="outgoing" if outgoing else "incoming",
                    related_node_kind=None if related is None else related.node_kind.value,
                    related_node_key=None if related is None else related.node_key,
                    unresolved_target_locator=(
                        edge.unresolved_target_locator if outgoing and edge.target is None else None
                    ),
                )
            )
        return tuple(values)

    def _related_nodes(
        self, hit: CodeSearchHitV1, authority: CodeIndexAuthorityV1
    ) -> tuple[CodeNodeReferenceV1, ...]:
        node = CodeNodeReferenceV1(
            node_kind=CodeNodeKindV1.CHUNK,
            node_key=hit.node_key,
        )
        related = []
        for edge in self._reader.expand_structural(node, authority=authority, limit=6):
            candidate = edge.target if edge.source == node else edge.source
            if candidate is not None and candidate.node_kind in {
                CodeNodeKindV1.CHUNK,
                CodeNodeKindV1.SYMBOL,
            }:
                related.append(candidate)
        return tuple({(item.node_kind.value, item.node_key): item for item in related}.values())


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
