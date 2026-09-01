from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import (
    Contract,
    EvidenceId,
    PrincipalContext,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import SemanticExecutionConfig

NonEmpty = Annotated[str, Field(min_length=1)]


class QuestionRequest(Contract):
    tenant_id: TenantId
    question_run_id: RunId
    principal: PrincipalContext
    question: NonEmpty
    snapshot: RetrievalSnapshot | None = None
    config: SemanticExecutionConfig = SemanticExecutionConfig(
        max_search_rounds=1,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
    )

    @model_validator(mode="after")
    def coherent_request(self) -> "QuestionRequest":
        if self.principal.tenant_id != self.tenant_id:
            raise ValueError("question and Principal tenants must match")
        if self.snapshot is not None and self.snapshot.scope_id != self.question_run_id:
            raise ValueError("question snapshot scope must match the question run")
        return self


class ReleasedCitation(Contract):
    handle: RunHandle
    evidence_id: EvidenceId
    document_key: NonEmpty | None = None
    document_title: NonEmpty | None = None
    document_revision_key: NonEmpty | None = None
    section_key: NonEmpty | None = None
    section_ordinal: Annotated[int, Field(ge=1)] | None = None
    section_kind: NonEmpty | None = None
    heading_path: tuple[NonEmpty, ...] = ()
    source_locator: NonEmpty | None = None


class ReleasedAnswerSegment(Contract):
    text: NonEmpty
    factual: bool
    citations: tuple[ReleasedCitation, ...] = ()

    @model_validator(mode="after")
    def cited_facts_only(self) -> "ReleasedAnswerSegment":
        if self.factual != bool(self.citations):
            raise ValueError("released factual segments require citations and only facts cite")
        return self


class GroundedAnswer(Contract):
    tenant_id: TenantId
    question_run_id: RunId
    question: NonEmpty
    segments: Annotated[tuple[ReleasedAnswerSegment, ...], Field(min_length=1)]
    coverage_statement: NonEmpty
    rendered_text: NonEmpty
    snapshot: RetrievalSnapshot
    resolved_object_names: tuple[NonEmpty, ...]
    semantic_calls: Annotated[int, Field(ge=1)]
    searches: Annotated[int, Field(ge=0)]
    replayed: bool = False
