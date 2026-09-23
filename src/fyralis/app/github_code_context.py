"""Shared source-code excerpt contracts for trusted GitHub V2 context."""

from __future__ import annotations

import hashlib
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract

PositiveInteger = Annotated[int, Field(ge=1)]
CommitSha = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
GenerationId = Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
RetrievalRoute = Literal["exact_symbol", "lexical", "semantic", "structural_graph"]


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
