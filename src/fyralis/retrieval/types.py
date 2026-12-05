import hashlib
import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import (
    AccessPolicyVersion,
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PropositionId,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.objects import ResolutionKind

NonEmpty = Annotated[str, Field(min_length=1)]
ISSUE_REFERENCE_PATTERN = r"[A-Z][A-Z0-9]+-\d+"
WORKSPACE_ARTIFACT_REFERENCE_PATTERN = (
    r"workspace-artifact:[^\s<>:]{1,200}:[^\s<>]{1,200}:[1-9][0-9]*"
)
SOURCE_REFERENCE_BODY = rf"[a-z][a-z0-9+.-]*://[^\s<>]+|{WORKSPACE_ARTIFACT_REFERENCE_PATTERN}|{ISSUE_REFERENCE_PATTERN}|jira:issue:[^:\s<>]+(?::comment:[^:\s<>]+)?"
SOURCE_REFERENCE_PATTERN = rf"^(?:{SOURCE_REFERENCE_BODY})$(?![\s\S])"
SourceReference = Annotated[
    str,
    Field(
        # Compile with Python so Pydantic and JSON Schema share exact-end semantics:
        # a bare '$' can accept a trailing newline in JSON Schema's regex engine.
        min_length=1,
        max_length=1_000,
        pattern=re.compile(SOURCE_REFERENCE_PATTERN),
        description="An exact locator URI or workspace artifact locator from delivered source metadata, "
        "or a supported "
        "uppercase issue key (at least two characters before the hyphen, then digits). "
        "Business labels and unknown addresses belong in questions: omit source_reads for "
        "discovery, then use a returned source_locator. Never invent a locator.",
    ),
]


class BootstrapMode(StrEnum):
    ASSIMILATION = "assimilation"
    RECONCILIATION = "reconciliation"
    ANSWER = "answer"


class RetrievalReason(StrEnum):
    TRIGGER = "trigger"
    PREVIOUS_REVISION = "previous_revision"
    DIRECT_TARGET = "direct_target"
    PROVENANCE = "provenance"
    OBJECT_INTERSECTION = "object_intersection"
    LEXICAL = "lexical"
    SOURCE_LOCAL = "source_local"
    RECENT_EVIDENCE = "recent_evidence"
    SUCCESSOR_HISTORY = "successor_history"
    COUNTEREVIDENCE_CANDIDATE = "counterevidence_candidate"
    OPTIONAL_ACCELERATION = "optional_acceleration"
    EXACT_REFERENCE = "exact_reference"
    SEMANTIC = "semantic"
    SOURCE = "source"
    ACTOR = "actor"
    TEMPORAL = "temporal"
    REVISION = "revision"
    LIFECYCLE = "lifecycle"
    DOCUMENT_NEIGHBOR = "document_neighbor"
    SOURCE_PARENT = "source_parent"
    SOURCE_CONTEXT = "source_context"
    FUSED = "fused"


class RetrievalBudget(Contract):
    max_results: Annotated[int, Field(ge=1, le=100)] = 40
    max_characters: Annotated[int, Field(ge=256, le=100_000)] = 40_000


class CandidateBackendSnapshot(Contract):
    generation_id: NonEmpty
    model_id: NonEmpty
    model_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    dimensions: Annotated[int, Field(ge=1)]
    indexed_semantic_version: Annotated[int, Field(ge=0)]
    indexed_evidence_sequence: Annotated[int, Field(ge=0)]


class RetrievalSnapshot(Contract):
    scope_id: RunId
    frozen_at: datetime
    evidence_cutoff_sequence: Annotated[int, Field(ge=0)]
    semantic_cutoff_version: Annotated[int, Field(ge=0)]
    object_cutoff_version: Annotated[int, Field(ge=0)]
    binding_cutoff_sequence: Annotated[int, Field(ge=0)]
    document_catalog_version: Annotated[int, Field(ge=0)] = 0
    document_entitlement_version: Annotated[int, Field(ge=0)] = 0
    access_policy_version: AccessPolicyVersion
    access_scope_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    compiler_version: NonEmpty = "deterministic-query-v7"
    program_version: NonEmpty = "retrieval-algebra-v3"
    fusion_version: NonEmpty = "integer-rrf-v5"
    candidate_backend: CandidateBackendSnapshot | None = None
    candidate_backend_omission: NonEmpty | None = None

    @model_validator(mode="after")
    def timezone_aware(self) -> "RetrievalSnapshot":
        if self.frozen_at.tzinfo is None:
            raise ValueError("Retrieval snapshot time must be timezone-aware")
        if self.candidate_backend is not None and self.candidate_backend_omission is not None:
            raise ValueError("a pinned candidate backend cannot also be omitted")
        return self


def make_run_handle(
    tenant_id: TenantId,
    snapshot: RetrievalSnapshot,
    kind: HandleKind,
    canonical_id: str,
) -> RunHandle:
    """Issue one deterministic opaque handle inside a frozen Retrieval scope."""

    payload = (
        f"{tenant_id}:{snapshot.scope_id}:{snapshot.access_scope_digest}:"
        f"{kind.value}:{canonical_id}"
    ).encode()
    return RunHandle(kind=kind, token=f"h_{hashlib.sha256(payload).hexdigest()[:24]}")


class CoverageLimitations(Contract):
    searched_sources: tuple[RunHandle, ...]
    evidence_cutoff_sequence: Annotated[int, Field(ge=0)]
    semantic_cutoff_version: Annotated[int, Field(ge=0)]
    object_cutoff_version: Annotated[int, Field(ge=0)]
    binding_cutoff_sequence: Annotated[int, Field(ge=0)]
    document_catalog_version: Annotated[int, Field(ge=0)] = 0
    document_entitlement_version: Annotated[int, Field(ge=0)] = 0
    access_policy_version: AccessPolicyVersion
    access_scope_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    omissions: tuple[NonEmpty, ...] = ()
    truncated: bool = False

    @model_validator(mode="after")
    def typed_sources(self) -> "CoverageLimitations":
        for handle in self.searched_sources:
            _is(handle, HandleKind.SOURCE_INSTANCE, "searched source")
        _unique(self.searched_sources, "searched source handles")
        return self


class RetrievalLane(StrEnum):
    PROPOSITION = "proposition"
    EVIDENCE = "evidence"


class RetrievalLaneReport(Contract):
    lane: RetrievalLane
    offered_results: Annotated[int, Field(ge=0)]
    selected_results: Annotated[int, Field(ge=0)]
    omitted_results: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def balanced(self) -> "RetrievalLaneReport":
        if self.offered_results != self.selected_results + self.omitted_results:
            raise ValueError("Retrieval lane offered results must balance")
        return self


class BudgetReport(Contract):
    max_results: Annotated[int, Field(ge=1)]
    max_characters: Annotated[int, Field(ge=256)]
    consumed_results: Annotated[int, Field(ge=0)]
    consumed_characters: Annotated[int, Field(ge=0)]
    omitted_results: Annotated[int, Field(ge=0)] = 0
    mandatory_closure_results: Annotated[int, Field(ge=0)] = 0
    lane_reports: tuple[RetrievalLaneReport, ...] = ()
    truncated: bool = False

    @model_validator(mode="after")
    def bounded(self) -> "BudgetReport":
        if self.consumed_results > self.max_results:
            raise ValueError("Retrieval result budget was exceeded")
        if self.consumed_characters > self.max_characters:
            raise ValueError("Retrieval character budget was exceeded")
        if self.truncated != (self.omitted_results > 0):
            raise ValueError("budget truncation must match omitted result count")
        if self.lane_reports:
            lanes = tuple(item.lane for item in self.lane_reports)
            if len(lanes) != len(set(lanes)):
                raise ValueError("Retrieval lane reports must be unique")
            if sum(item.selected_results for item in self.lane_reports) != self.consumed_results:
                raise ValueError("Retrieval lane selections must equal consumed results")
            if sum(item.omitted_results for item in self.lane_reports) != self.omitted_results:
                raise ValueError("Retrieval lane omissions must equal omitted results")
        return self


class ContextReference(Contract):
    """Source-local interpretation; alternatives and attribution are not resolved membership."""

    text: NonEmpty
    start: Annotated[int, Field(ge=0)] | None = None
    end: Annotated[int, Field(gt=0)] | None = None
    decision_key: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    resolution_kind: ResolutionKind
    object_handles: tuple[RunHandle, ...] = ()

    @model_validator(mode="after")
    def valid_reference(self) -> "ContextReference":
        for handle in self.object_handles:
            _is(handle, HandleKind.OBJECT, "reference Object")
        _unique(self.object_handles, "reference Objects")
        count = len(self.object_handles)
        if self.decision_key is None:
            if (
                self.start is None
                or self.end is None
                or self.end <= self.start
                or self.end - self.start != len(self.text)
            ):
                raise ValueError("reference span must match its text")
        elif self.start is not None or self.end is not None:
            raise ValueError("source decision cannot claim a text span")
        if (
            (self.resolution_kind == "resolved" and count < 1)
            # Canonical merges may collapse historical alternatives to one handle.
            or (self.resolution_kind == "ambiguous" and count < 1)
            or (self.resolution_kind == "unresolved" and count != 0)
            or (self.resolution_kind == "attributed" and count != 1)
        ):
            raise ValueError("reference members contradict its interpretation")
        return self


class ContextEvidence(Contract):
    parent_source_locator: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    surface: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    parent_item_id: NonEmpty | None = Field(default=None, exclude_if=lambda v: v is None)
    handle: RunHandle
    content: NonEmpty
    source_handle: RunHandle
    source_locator: NonEmpty
    signal_type: NonEmpty | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
    )
    recorded_at: datetime
    source_created_at: datetime | None = None
    source_updated_at: datetime | None = None
    author_locator: NonEmpty | None = None
    author_object_handle: RunHandle | None = Field(default=None, exclude_if=lambda v: v is None)
    source_item_key: NonEmpty | None = None
    revision_key: NonEmpty | None = None
    predecessor_revision_key: NonEmpty | None = None
    quality_flags: tuple[NonEmpty, ...] = ()
    bound_object_handles: tuple[RunHandle, ...] = ()
    references: tuple[ContextReference, ...] = ()
    document_key: NonEmpty | None = None
    document_title: NonEmpty | None = None
    document_revision_key: NonEmpty | None = None
    section_key: NonEmpty | None = None
    section_ordinal: Annotated[int, Field(ge=1)] | None = None
    section_count: Annotated[int, Field(ge=1)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    section_kind: NonEmpty | None = None
    heading_path: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def typed_handles(self) -> "ContextEvidence":
        _is(self.handle, HandleKind.EVIDENCE, "Evidence")
        _is(self.source_handle, HandleKind.SOURCE_INSTANCE, "source")
        for handle in self.bound_object_handles:
            _is(handle, HandleKind.OBJECT, "bound Object")
        if self.author_object_handle is not None:
            _is(self.author_object_handle, HandleKind.OBJECT, "source author")
        _unique(self.bound_object_handles, "Evidence bound Object handles")
        spans = set()
        for reference in self.references:
            if (
                reference.decision_key is None
                and self.content[reference.start : reference.end] != reference.text
            ):
                raise ValueError("reference is not an exact Evidence span")
            anchor = (reference.decision_key, reference.start, reference.end)
            if anchor in spans:
                raise ValueError("duplicate Evidence reference")
            spans.add(anchor)
            if reference.resolution_kind == "resolved" and not set(reference.object_handles) <= set(
                self.bound_object_handles
            ):
                raise ValueError("resolved reference is absent from bound Objects")

        if self.quality_flags != tuple(sorted(set(self.quality_flags))):
            raise ValueError("Evidence quality flags must be unique and ordered")
        return self

    @property
    def context_object_handles(self) -> frozenset[RunHandle]:
        return frozenset(
            (*self.bound_object_handles, *(h for r in self.references for h in r.object_handles))
        )


class ContextObject(Contract):
    handle: RunHandle
    kind: NonEmpty
    canonical_name: NonEmpty
    aliases: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def object_handle(self) -> "ContextObject":
        _is(self.handle, HandleKind.OBJECT, "Object")
        return self


class ContextSource(Contract):
    handle: RunHandle
    source_type: NonEmpty
    semantic_role: NonEmpty
    authority_notes: NonEmpty
    freshness_notes: NonEmpty
    descriptor_version: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def source_handle(self) -> "ContextSource":
        _is(self.handle, HandleKind.SOURCE_INSTANCE, "source")
        return self


class EvidenceHydration(Contract):
    """Exact access-checked Evidence context requested by trusted runtime code."""

    evidence: tuple[ContextEvidence, ...]
    objects: tuple[ContextObject, ...]
    sources: tuple[ContextSource, ...]

    @model_validator(mode="after")
    def closed_context(self) -> "EvidenceHydration":
        evidence = _indexed(self.evidence, "hydrated Evidence")
        objects = _indexed(self.objects, "hydrated Object")
        sources = _indexed(self.sources, "hydrated source")
        for item in evidence.values():
            if item.source_handle not in sources:
                raise ValueError("hydrated Evidence references an unissued source")
            if not set(item.context_object_handles) <= set(objects):
                raise ValueError("hydrated Evidence references an unissued Object")
            if item.author_object_handle is not None and item.author_object_handle not in objects:
                raise ValueError("hydrated Evidence references an unissued author")
        return self


class SourceReadPage(Contract):
    """Complete records from one exact authorized source scope, with explicit continuation."""

    source_locator: NonEmpty
    read_scope: Literal["item", "conversation"] = Field(
        default="item", exclude_if=lambda value: value == "item"
    )
    source_scope_id: NonEmpty | None = Field(default=None, exclude_if=lambda value: value is None)
    snapshot: RetrievalSnapshot
    offset: Annotated[int, Field(ge=0)]
    total_records: Annotated[int, Field(ge=1)]
    next_offset: Annotated[int, Field(ge=1)] | None
    evidence_ids: tuple[EvidenceId, ...]
    context: EvidenceHydration

    @model_validator(mode="after")
    def complete_page(self) -> "SourceReadPage":
        if self.read_scope == "conversation" and self.source_scope_id is None:
            raise ValueError("conversation page requires its resolved source scope identity")
        _unique(self.evidence_ids, "source page Evidence IDs")
        size = len(self.evidence_ids)
        end = self.offset + size
        if not size or size != len(self.context.evidence) or end > self.total_records:
            raise ValueError("source page must contain complete, nonempty records")
        if self.next_offset != (end if end < self.total_records else None):
            raise ValueError("source page continuation must exactly follow delivered records")
        return self


class ContextProposition(Contract):
    handle: RunHandle
    meaning: NonEmpty
    object_handles: tuple[RunHandle, ...]
    basis_evidence_handles: Annotated[tuple[RunHandle, ...], Field(min_length=1)]
    visible_corroborating_evidence_handles: tuple[RunHandle, ...] = ()
    proposition_version: Annotated[int, Field(ge=1)]
    is_current: bool
    superseded_by_handle: RunHandle | None = None
    retirement_reason: str | None = None
    retirement_evidence_handles: tuple[RunHandle, ...] = ()

    @model_validator(mode="after")
    def typed_unique_handles(self) -> "ContextProposition":
        _is(self.handle, HandleKind.PROPOSITION, "Proposition")
        for handle in self.object_handles:
            _is(handle, HandleKind.OBJECT, "Object")
        for handle in (
            *self.basis_evidence_handles,
            *self.visible_corroborating_evidence_handles,
            *self.retirement_evidence_handles,
        ):
            _is(handle, HandleKind.EVIDENCE, "Evidence")
        if self.superseded_by_handle is not None:
            _is(self.superseded_by_handle, HandleKind.PROPOSITION, "successor")
        _unique(self.object_handles, "Proposition Object handles")
        _unique(self.basis_evidence_handles, "Proposition basis handles")
        _unique(
            self.visible_corroborating_evidence_handles,
            "Proposition corroboration handles",
        )
        _unique(self.retirement_evidence_handles, "retirement Evidence handles")
        if (self.retirement_reason is None) != (not self.retirement_evidence_handles):
            raise ValueError("retirement reason and Evidence must be present together")
        return self


class ContextTrigger(Contract):
    mode: BootstrapMode
    evidence_handles: tuple[RunHandle, ...] = ()
    previous_evidence_handle: RunHandle | None = None
    question: str | None = None
    reconciliation_instruction: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_singular_trigger(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        normalized = dict(value)
        # This before-validator crosses JSON into strict Python validation.
        if isinstance(normalized.get("evidence_handles"), list):
            normalized["evidence_handles"] = tuple(normalized["evidence_handles"])
        if "evidence_handle" not in normalized:
            return normalized
        singular = normalized.pop("evidence_handle")
        if singular is not None:
            if normalized.get("evidence_handles"):
                raise ValueError("use singular or plural trigger Evidence handles, not both")
            normalized["evidence_handles"] = (singular,)
        return normalized

    @model_validator(mode="after")
    def mode_shape(self) -> "ContextTrigger":
        for handle in self.evidence_handles:
            _is(handle, HandleKind.EVIDENCE, "trigger Evidence")
        _unique(self.evidence_handles, "trigger Evidence handles")
        if self.previous_evidence_handle is not None:
            _is(self.previous_evidence_handle, HandleKind.EVIDENCE, "previous Evidence")
        if self.mode == BootstrapMode.ASSIMILATION:
            if not self.evidence_handles or self.previous_evidence_handle is not None:
                raise ValueError("assimilation trigger requires one or more current Evidence")
            if self.question is not None or self.reconciliation_instruction is not None:
                raise ValueError("assimilation trigger cannot contain answer/reconciliation fields")
        elif self.mode == BootstrapMode.RECONCILIATION:
            if len(self.evidence_handles) > 1:
                raise ValueError("reconciliation accepts at most one current Evidence handle")
            has_current = bool(self.evidence_handles)
            has_previous = self.previous_evidence_handle is not None
            if has_current != has_previous:
                raise ValueError("reconciliation trigger requires both or neither Evidence handle")
            if not has_current and (
                self.reconciliation_instruction is None
                or not self.reconciliation_instruction.strip()
            ):
                raise ValueError("identity reconciliation requires a trusted instruction")
            if self.question is not None:
                raise ValueError("reconciliation trigger cannot contain a question")
        else:
            if self.question is None or not self.question.strip():
                raise ValueError("answer trigger requires a question")
            if self.evidence_handles or self.previous_evidence_handle is not None:
                raise ValueError("answer trigger cannot contain Evidence")
            if self.reconciliation_instruction is not None:
                raise ValueError("answer trigger cannot contain a reconciliation instruction")
        return self

    @property
    def evidence_handle(self) -> RunHandle | None:
        """Compatibility accessor for workflows whose trigger is necessarily singular."""

        return self.evidence_handles[0] if len(self.evidence_handles) == 1 else None


class ReconciliationCoverage(Contract):
    scope_id: str | None = None
    pending_target_handles: tuple[RunHandle, ...] = ()
    complete: bool = True
    note: NonEmpty

    @model_validator(mode="after")
    def target_handles(self) -> "ReconciliationCoverage":
        for handle in self.pending_target_handles:
            _is(handle, HandleKind.PROPOSITION, "pending target")
        _unique(self.pending_target_handles, "pending reconciliation targets")
        if self.complete and self.pending_target_handles:
            raise ValueError("complete reconciliation coverage cannot have pending targets")
        return self


class ReconciliationCoverageInput(Contract):
    scope_id: NonEmpty
    pending_target_ids: tuple[PropositionId, ...] = ()
    complete: bool
    note: NonEmpty

    @model_validator(mode="after")
    def valid_coverage(self) -> "ReconciliationCoverageInput":
        _unique(self.pending_target_ids, "pending reconciliation target IDs")
        if self.complete and self.pending_target_ids:
            raise ValueError("complete reconciliation input cannot have pending targets")
        return self


class WhyRetrieved(Contract):
    handle: RunHandle
    reasons: Annotated[tuple[RetrievalReason, ...], Field(min_length=1)]
    score: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def unique_reasons(self) -> "WhyRetrieved":
        _unique(self.reasons, "retrieval reasons")
        return self


class BootstrapRequest(Contract):
    mode: BootstrapMode
    scope_id: RunId
    snapshot: RetrievalSnapshot | None = None
    trigger_evidence_id: EvidenceId | None = None
    trigger_evidence_ids: tuple[EvidenceId, ...] = ()
    previous_evidence_id: EvidenceId | None = None
    question: str | None = None
    reconciliation_instruction: str | None = None
    object_ids: tuple[ObjectId, ...] = ()
    directly_affected_proposition_ids: tuple[PropositionId, ...] = ()
    reconciliation_coverage: ReconciliationCoverageInput | None = None
    budget: RetrievalBudget = RetrievalBudget(max_results=10, max_characters=20_000)

    @model_validator(mode="after")
    def mode_shape(self) -> "BootstrapRequest":
        if self.snapshot is not None and self.snapshot.scope_id != self.scope_id:
            raise ValueError("fixed Retrieval snapshot scope must match bootstrap scope")
        _unique(self.object_ids, "bootstrap Object IDs")
        _unique(self.trigger_evidence_ids, "trigger Evidence IDs")
        if self.trigger_evidence_id is not None and self.trigger_evidence_ids:
            raise ValueError("use singular or plural trigger Evidence IDs, not both")
        _unique(
            self.directly_affected_proposition_ids,
            "directly affected Proposition IDs",
        )
        if self.mode == BootstrapMode.ASSIMILATION:
            if not self.all_trigger_evidence_ids or self.previous_evidence_id is not None:
                raise ValueError("assimilation requires one or more trigger Evidence IDs")
            if (
                self.question is not None
                or self.reconciliation_instruction is not None
                or self.directly_affected_proposition_ids
                or self.reconciliation_coverage is not None
            ):
                raise ValueError("assimilation cannot contain answer/reconciliation fields")
        elif self.mode == BootstrapMode.RECONCILIATION:
            if self.trigger_evidence_ids:
                raise ValueError("reconciliation requires the singular trigger Evidence field")
            has_current = self.trigger_evidence_id is not None
            has_previous = self.previous_evidence_id is not None
            if has_current != has_previous:
                raise ValueError("reconciliation requires both or neither Evidence ID")
            if not has_current and (
                self.reconciliation_instruction is None
                or not self.reconciliation_instruction.strip()
            ):
                raise ValueError("identity reconciliation requires a trusted instruction")
            if self.question is not None:
                raise ValueError("reconciliation cannot contain a question")
        else:
            if self.question is None or not self.question.strip():
                raise ValueError("answer bootstrap requires a question")
            if self.all_trigger_evidence_ids or self.previous_evidence_id is not None:
                raise ValueError("answer bootstrap cannot contain Evidence IDs")
            if self.directly_affected_proposition_ids:
                raise ValueError("answer bootstrap cannot contain direct reconciliation targets")
            if self.reconciliation_instruction is not None:
                raise ValueError("answer bootstrap cannot contain a reconciliation instruction")
        return self

    @property
    def all_trigger_evidence_ids(self) -> tuple[EvidenceId, ...]:
        if self.trigger_evidence_ids:
            return self.trigger_evidence_ids
        return () if self.trigger_evidence_id is None else (self.trigger_evidence_id,)


class ContextBundle(Contract):
    tenant_id: TenantId
    mode: BootstrapMode
    snapshot: RetrievalSnapshot
    trigger: ContextTrigger
    resolved_objects: tuple[ContextObject, ...]
    source_context: tuple[ContextSource, ...]
    current_propositions: tuple[ContextProposition, ...]
    historical_predecessors: tuple[ContextProposition, ...]
    directly_affected_propositions: tuple[ContextProposition, ...]
    counterevidence_candidates: tuple[RunHandle, ...]
    visible_evidence: tuple[ContextEvidence, ...]
    unsettled_reconciliation_coverage: ReconciliationCoverage
    retrieval_coverage: CoverageLimitations
    budget_report: BudgetReport
    why_retrieved: tuple[WhyRetrieved, ...]
    evidence_candidates: tuple[RunHandle, ...] = ()

    @model_validator(mode="after")
    def closed_typed_context(self) -> "ContextBundle":
        if self.trigger.mode != self.mode:
            raise ValueError("Context mode and trigger mode must match")
        if self.snapshot.access_policy_version != self.retrieval_coverage.access_policy_version:
            raise ValueError("Context snapshot and coverage policy versions must match")
        if self.snapshot.access_scope_digest != self.retrieval_coverage.access_scope_digest:
            raise ValueError("Context snapshot and coverage access scopes must match")
        cutoffs = (
            self.snapshot.evidence_cutoff_sequence,
            self.snapshot.semantic_cutoff_version,
            self.snapshot.object_cutoff_version,
            self.snapshot.binding_cutoff_sequence,
            self.snapshot.document_catalog_version,
            self.snapshot.document_entitlement_version,
        )
        coverage_cutoffs = (
            self.retrieval_coverage.evidence_cutoff_sequence,
            self.retrieval_coverage.semantic_cutoff_version,
            self.retrieval_coverage.object_cutoff_version,
            self.retrieval_coverage.binding_cutoff_sequence,
            self.retrieval_coverage.document_catalog_version,
            self.retrieval_coverage.document_entitlement_version,
        )
        if cutoffs != coverage_cutoffs:
            raise ValueError("Context snapshot and coverage cutoffs must match")

        objects = _indexed(self.resolved_objects, "Object")
        evidence = _indexed(self.visible_evidence, "Evidence")
        sources = _indexed(self.source_context, "source")
        propositions = _indexed(
            (
                *self.current_propositions,
                *self.historical_predecessors,
                *self.directly_affected_propositions,
            ),
            "Proposition",
            allow_equivalent_duplicates=True,
        )
        trigger_handles = {
            *self.trigger.evidence_handles,
            *(
                ()
                if self.trigger.previous_evidence_handle is None
                else (self.trigger.previous_evidence_handle,)
            ),
        }
        if not trigger_handles <= set(evidence):
            raise ValueError("trigger Evidence is absent from visible context")
        for evidence_item in self.visible_evidence:
            if evidence_item.source_handle not in sources:
                raise ValueError("Context Evidence references an unissued source handle")
            if not set(evidence_item.context_object_handles) <= set(objects):
                raise ValueError("Context Evidence references an unissued bound Object")
            if (
                evidence_item.author_object_handle is not None
                and evidence_item.author_object_handle not in objects
            ):
                raise ValueError("Context Evidence references an unissued author")
        if not set(self.retrieval_coverage.searched_sources) <= set(sources):
            raise ValueError("searched source is absent from source context")
        for proposition_item in propositions.values():
            if not set(proposition_item.object_handles) <= set(objects):
                raise ValueError("Context Proposition references an unissued Object handle")
            linked_evidence = {
                *proposition_item.basis_evidence_handles,
                *proposition_item.visible_corroborating_evidence_handles,
                *proposition_item.retirement_evidence_handles,
            }
            if not linked_evidence <= set(evidence):
                raise ValueError("Context Proposition references unissued Evidence")
            if (
                proposition_item.superseded_by_handle is not None
                and proposition_item.superseded_by_handle not in propositions
            ):
                raise ValueError("Context Proposition references an unissued successor")
        for handle in self.counterevidence_candidates:
            _is(handle, HandleKind.EVIDENCE, "counterevidence")
            if handle not in evidence:
                raise ValueError("counterevidence handle is absent from visible Evidence")
        for handle in self.evidence_candidates:
            _is(handle, HandleKind.EVIDENCE, "Evidence candidate")
            if handle not in evidence:
                raise ValueError("Evidence candidate handle is absent from visible Evidence")
        if set(self.evidence_candidates) & set(self.counterevidence_candidates):
            raise ValueError("Evidence candidates and counterevidence candidates must be disjoint")
        if not set(self.unsettled_reconciliation_coverage.pending_target_handles) <= set(
            propositions
        ):
            raise ValueError("pending reconciliation target is absent from Proposition context")
        issued = {*objects, *evidence, *sources, *propositions}
        for explanation in self.why_retrieved:
            if explanation.handle not in issued:
                raise ValueError("retrieval explanation references an unissued handle")
        return self

    @property
    def propositions(self) -> tuple[ContextProposition, ...]:
        return tuple(
            _indexed(
                (
                    *self.current_propositions,
                    *self.historical_predecessors,
                    *self.directly_affected_propositions,
                ),
                "Proposition",
                allow_equivalent_duplicates=True,
            ).values()
        )

    @property
    def evidence(self) -> tuple[ContextEvidence, ...]:
        return self.visible_evidence

    @property
    def objects(self) -> tuple[ContextObject, ...]:
        return self.resolved_objects

    @property
    def coverage(self) -> CoverageLimitations:
        return self.retrieval_coverage


class SearchAnchorSet(Contract):
    mode: BootstrapMode
    trigger_evidence_handles: tuple[RunHandle, ...] = ()
    object_handles: tuple[RunHandle, ...] = ()
    source_handles: tuple[RunHandle, ...] = ()
    current_proposition_handles: tuple[RunHandle, ...] = ()
    historical_proposition_handles: tuple[RunHandle, ...] = ()
    shown_evidence_handles: tuple[RunHandle, ...] = ()
    shown_handles: tuple[RunHandle, ...] = ()

    @model_validator(mode="after")
    def typed_unique_handles(self) -> "SearchAnchorSet":
        groups = (
            (self.trigger_evidence_handles, HandleKind.EVIDENCE, "trigger Evidence"),
            (self.object_handles, HandleKind.OBJECT, "anchor Object"),
            (self.source_handles, HandleKind.SOURCE_INSTANCE, "anchor source"),
            (
                self.current_proposition_handles,
                HandleKind.PROPOSITION,
                "current Proposition",
            ),
            (
                self.historical_proposition_handles,
                HandleKind.PROPOSITION,
                "historical Proposition",
            ),
            (self.shown_evidence_handles, HandleKind.EVIDENCE, "shown Evidence"),
        )
        for handles, kind, field in groups:
            for handle in handles:
                _is(handle, kind, field)
            _unique(handles, f"{field} handles")
        _unique(self.shown_handles, "shown handles")
        classified = {
            *self.object_handles,
            *self.source_handles,
            *self.current_proposition_handles,
            *self.historical_proposition_handles,
            *self.shown_evidence_handles,
        }
        if not classified <= set(self.shown_handles):
            raise ValueError("classified Search anchors must be present in shown handles")
        return self


class SearchRequest(Contract):
    delivery_breadth: Literal["focused", "expanded"] | None = Field(
        default=None,
        exclude_if=lambda value: value is None or value == "expanded",
    )
    source_reads: Annotated[
        tuple[SourceReference, ...],
        Field(max_length=3),
    ] = Field(default=(), exclude_if=lambda value: not value)
    questions: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=1_000)], ...],
        Field(min_length=1, max_length=4),
    ]
    snapshot: RetrievalSnapshot
    anchors: SearchAnchorSet
    hard_object_handles: tuple[RunHandle, ...] = ()
    budget: RetrievalBudget = RetrievalBudget()

    @model_validator(mode="after")
    def bounded_unique_questions_and_typed_objects(self) -> "SearchRequest":
        normalized = tuple(" ".join(item.casefold().split()) for item in self.questions)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Search questions must be unique after normalization")
        if sum(len(item) for item in self.questions) > 4_000:
            raise ValueError("Search question character budget exceeded")
        for handle in self.hard_object_handles:
            _is(handle, HandleKind.OBJECT, "search Object")
        _unique(self.hard_object_handles, "search Object handles")
        return self


class PropositionCandidateHit(Contract):
    proposition_id: PropositionId
    rank: Annotated[int, Field(ge=1, le=100)]
    similarity: Annotated[float, Field(ge=-1.0, le=1.0)]


class CandidateBackendResult(Contract):
    generation_id: NonEmpty
    model_id: NonEmpty
    model_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    evidence_cutoff_sequence: Annotated[int, Field(ge=0)]
    semantic_cutoff_version: Annotated[int, Field(ge=0)]
    proposition_hits: tuple[PropositionCandidateHit, ...] = ()
    evidence_ids: tuple[EvidenceId, ...] = ()

    @model_validator(mode="after")
    def unique_candidates(self) -> "CandidateBackendResult":
        _unique(
            tuple(item.proposition_id for item in self.proposition_hits),
            "backend Proposition IDs",
        )
        ranks = tuple(item.rank for item in self.proposition_hits)
        _unique(ranks, "backend Proposition ranks")
        if ranks != tuple(range(1, len(ranks) + 1)):
            raise ValueError("backend Proposition hits must be ordered by contiguous rank")
        _unique(self.evidence_ids, "backend Evidence IDs")
        return self


class ProgramReceiptSummary(Contract):
    program_id: NonEmpty
    pathway: NonEmpty
    candidate_count: Annotated[int, Field(ge=0, le=200)]
    unavailable: bool = False


class InformationNeedCoverage(Contract):
    programs_attempted: Annotated[int, Field(ge=0, le=24)]
    unavailable_pathways: tuple[NonEmpty, ...] = ()
    omissions: tuple[NonEmpty, ...] = ()
    truncated: bool = False


class InformationNeedResult(Contract):
    need_id: Annotated[str, Field(pattern=r"^need-[1-4]$")]
    ordinal: Annotated[int, Field(ge=1, le=4)]
    question: NonEmpty
    relevant_handles: tuple[RunHandle, ...] = ()
    coverage: InformationNeedCoverage
    program_receipts: tuple[ProgramReceiptSummary, ...] = ()

    @model_validator(mode="after")
    def valid_need(self) -> "InformationNeedResult":
        if self.need_id != f"need-{self.ordinal}":
            raise ValueError("information need ID must match its ordinal")
        for handle in self.relevant_handles:
            if handle.kind not in (HandleKind.EVIDENCE, HandleKind.PROPOSITION):
                raise ValueError("information needs may reference only candidate record handles")
        _unique(self.relevant_handles, "information need handles")
        return self


class SearchResultBundle(Contract):
    # Resolved alongside acquisition; navigation spellings are not scope identity.
    source_read_scopes: dict[str, NonEmpty] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    request: SearchRequest
    results: ContextBundle
    information_needs: Annotated[
        tuple[InformationNeedResult, ...], Field(min_length=1, max_length=4)
    ]
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    result_count: Annotated[int, Field(ge=0)]
    searched_sources: tuple[RunHandle, ...]
    cutoff: RetrievalSnapshot
    coverage_limitations: CoverageLimitations
    why_retrieved: tuple[WhyRetrieved, ...]
    budget_consumed: BudgetReport

    @model_validator(mode="after")
    def mirrors_context(self) -> "SearchResultBundle":
        if self.cutoff != self.request.snapshot or self.results.snapshot != self.cutoff:
            raise ValueError("Search result must use the requested frozen snapshot")
        if self.searched_sources != self.results.retrieval_coverage.searched_sources:
            raise ValueError("Search source coverage must match result context")
        if self.coverage_limitations != self.results.retrieval_coverage:
            raise ValueError("Search limitations must match result context")
        if self.why_retrieved != self.results.why_retrieved:
            raise ValueError("Search explanations must match result context")
        if self.budget_consumed != self.results.budget_report:
            raise ValueError("Search budget report must match result context")
        unique_results = {
            *(item.handle for item in self.results.propositions),
            *self.results.evidence_candidates,
            *self.results.counterevidence_candidates,
        }
        if self.result_count != len(unique_results):
            raise ValueError("Search result_count must count unique returned candidates")
        if tuple(item.question for item in self.information_needs) != self.request.questions:
            raise ValueError("information needs must mirror requested questions in order")
        issued = {
            *(item.handle for item in self.results.propositions),
            *self.results.evidence_candidates,
            *self.results.counterevidence_candidates,
        }
        if any(
            handle not in issued
            for need in self.information_needs
            for handle in need.relevant_handles
        ):
            raise ValueError("information need references a candidate absent from merged context")
        return self

    @property
    def context(self) -> ContextBundle:
        return self.results


class SearchReplayPayload(Contract):
    """Content-free recipe for access-checked reconstruction of one Search result."""

    version: Literal[1] = 1
    evidence_ids: tuple[EvidenceId, ...]
    object_ids: tuple[ObjectId, ...]
    current_proposition_ids: tuple[PropositionId, ...]
    historical_proposition_ids: tuple[PropositionId, ...]
    directly_affected_proposition_ids: tuple[PropositionId, ...]
    source_handles: tuple[RunHandle, ...]
    evidence_candidate_ids: tuple[EvidenceId, ...]
    counterevidence_candidate_ids: tuple[EvidenceId, ...]
    unsettled_reconciliation_coverage: ReconciliationCoverage
    retrieval_coverage: CoverageLimitations
    budget_report: BudgetReport
    why_retrieved: tuple[WhyRetrieved, ...]
    information_needs: tuple[InformationNeedResult, ...]
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    result_count: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def unique_canonical_references(self) -> "SearchReplayPayload":
        _unique(self.evidence_ids, "replay Evidence IDs")
        _unique(self.object_ids, "replay Object IDs")
        _unique(self.current_proposition_ids, "replay current Proposition IDs")
        _unique(self.historical_proposition_ids, "replay historical Proposition IDs")
        _unique(
            self.directly_affected_proposition_ids,
            "replay directly affected Proposition IDs",
        )
        _unique(self.source_handles, "replay source handles")
        _unique(self.evidence_candidate_ids, "replay Evidence candidate IDs")
        _unique(self.counterevidence_candidate_ids, "replay counterevidence IDs")
        return self


class ExposedEvidence(Contract):
    handle: RunHandle
    evidence_id: EvidenceId
    bound_object_ids: tuple[ObjectId, ...] = ()
    author_object_id: ObjectId | None = Field(default=None, exclude_if=lambda v: v is None)
    identity_support_evidence_ids: tuple[EvidenceId, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def evidence_handle(self) -> "ExposedEvidence":
        _is(self.handle, HandleKind.EVIDENCE, "exposed Evidence")
        _unique(self.bound_object_ids, "exposed Evidence bound Object IDs")
        _unique(self.identity_support_evidence_ids, "exposed identity support Evidence")
        return self


class ExposedObject(Contract):
    handle: RunHandle
    object_id: ObjectId

    @model_validator(mode="after")
    def object_handle(self) -> "ExposedObject":
        _is(self.handle, HandleKind.OBJECT, "exposed Object")
        return self


class ExposedProposition(Contract):
    handle: RunHandle
    proposition_id: PropositionId
    proposition_version: Annotated[int, Field(ge=1)]

    @model_validator(mode="after")
    def proposition_handle(self) -> "ExposedProposition":
        _is(self.handle, HandleKind.PROPOSITION, "exposed Proposition")
        return self


class CanonicalExposure(Contract):
    snapshot: RetrievalSnapshot
    evidence: tuple[ExposedEvidence, ...]
    objects: tuple[ExposedObject, ...]
    propositions: tuple[ExposedProposition, ...]
    current_binding_ids: tuple[NonEmpty, ...] = ()

    @model_validator(mode="after")
    def unique_bindings(self) -> "CanonicalExposure":
        _indexed(self.evidence, "exposed Evidence")
        _indexed(self.objects, "exposed Object")
        _indexed(self.propositions, "exposed Proposition")
        _unique(self.current_binding_ids, "current binding IDs")
        exposed_object_ids = {item.object_id for item in self.objects}
        for item in self.evidence:
            if not set(item.bound_object_ids) <= exposed_object_ids:
                raise ValueError("exposed Evidence bindings must reference exposed Objects")
        return self


def _is(handle: RunHandle, expected: HandleKind, field: str) -> None:
    if handle.kind != expected:
        raise ValueError(f"{field} handle must be {expected.value}")


def _unique(values: tuple[object, ...], field: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{field} must be unique")


def _indexed[ContextRecord](
    values: tuple[ContextRecord, ...],
    field: str,
    *,
    allow_equivalent_duplicates: bool = False,
) -> dict[RunHandle, ContextRecord]:
    result: dict[RunHandle, ContextRecord] = {}
    for value in values:
        handle = getattr(value, "handle", None)
        if not isinstance(handle, RunHandle):
            raise TypeError(f"{field} context records require handles")
        existing = result.get(handle)
        if existing is not None:
            if not allow_equivalent_duplicates or existing != value:
                raise ValueError(f"{field} context handles must be unique")
            continue
        result[handle] = value
    return result
