"""Ephemeral, typed delivery views over an already-issued Learning question."""

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from fyralis.retrieval import SourceReadPage
from fyralis.semantic_loop import (
    CapabilityAssessment,
    CapabilityView,
    LearningHypothesisRequest,
    LearningInvestigationContext,
    LearningOwnerCandidate,
    SearchResultBundle,
)
from fyralis.semantic_loop.capability_inquiries import CapabilityQuestionRecipient


class MaterialIndexEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    entry_version_id: str
    kind: Literal["observed", "synthesized"]
    object_id: str
    dimension: str | None
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    state_version: int | None = None
    history_ids: tuple[str, ...] = ()
    observation_preview: str | None = None
    relevance: str | None = None


class MaterialEntry(MaterialIndexEntry):
    statement: str
    source_lineage_ids: tuple[str, ...] = ()
    source_metadata: tuple[dict[str, Any], ...] = ()


class MaterialContext(BaseModel):
    question_recipients: tuple[CapabilityQuestionRecipient, ...] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    capability_answer: SourceReadPage | None = Field(default=None, exclude_if=lambda v: v is None)
    model_config = ConfigDict(extra="forbid", frozen=True)
    capability_need: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    capability_review_required: bool = Field(default=False, exclude_if=lambda v: not v)
    selected_entries: tuple[MaterialEntry, ...] = Field(default=(), exclude_if=lambda v: not v)
    remaining_selected_entry_version_ids: tuple[str, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    capability_context: tuple[CapabilityView, ...] = Field(default=(), exclude_if=lambda v: not v)
    capability_context_update: Literal["replace", "reuse"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_context: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_context_update: Literal["replace", "reuse"] = "replace"
    source_search_enabled: bool = False
    complete_reads_enabled: bool = False
    history_read_receipts: tuple[dict[str, Any], ...] = ()
    source_read_progress: tuple[dict[str, Any], ...] = ()
    source_searches: tuple[SearchResultBundle, ...] = ()
    source_searches_update: Literal["replace", "append"] = "replace"
    search_rationales: tuple[str, ...] = ()
    working_explanation: str | None = Field(default=None, exclude_if=lambda v: v is None)
    budget_checkpoint: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    seed_id: str
    question: str
    why_useful: str
    target: MaterialEntry | None
    inquiry: LearningInvestigationContext | None
    owners: tuple[LearningOwnerCandidate, ...]
    open_inquiry_candidates: tuple[dict[str, Any], ...] = ()
    index: tuple[MaterialIndexEntry, ...]
    truncated_history_ids: tuple[str, ...]
    remaining_search_rounds: int | None
    maintenance_source_entry_version_ids: tuple[str, ...] = ()
    prior_assessed_clauses: tuple[dict[str, Any], ...] = ()
    index_update: Literal["replace", "merge"] = "replace"
    eligible_entry_version_ids: tuple[str, ...] = ()


class MaterialRead(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    seed_id: str
    entries: tuple[MaterialEntry, ...]
    remaining_entry_version_ids: tuple[str, ...] = ()


class MaterialHistoryRead(MaterialRead):
    question_recipients: tuple[CapabilityQuestionRecipient, ...] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    object_id: str
    after_sequence: int
    next_after_sequence: int | None


def material_entries(request: LearningHypothesisRequest) -> dict[str, MaterialEntry]:
    entries: dict[str, MaterialEntry] = {}
    for history in request.trajectories:
        for entry in history.entries:
            prior = entries.get(entry.entry_version_id)
            histories = tuple(
                sorted({*(prior.history_ids if prior else ()), history.trajectory_id})
            )
            entries[entry.entry_version_id] = MaterialEntry(
                entry_version_id=entry.entry_version_id,
                kind="observed",
                object_id=str(entry.object_id),
                dimension=entry.dimension,
                state_version=entry.state_version,
                history_ids=histories,
                statement=entry.statement,
                observation_preview=entry.statement[:220],
                relevance=(
                    "Changed support: compare its complete answer with assessed clauses."
                    if entry.entry_version_id in request.maintenance_source_entry_version_ids
                    else "Observed candidate: inspect scope, outcome and possible exceptions."
                ),
                source_lineage_ids=entry.source_lineage_ids,
                source_metadata=tuple(
                    item.model_dump(mode="json") for item in entry.source_metadata
                ),
            )
    for synthesized in request.active_synthesized_entries:
        entries[synthesized.entry_version_id] = MaterialEntry(
            entry_version_id=synthesized.entry_version_id,
            kind="synthesized",
            object_id=str(synthesized.owner_object_id),
            dimension=synthesized.dimension,
            statement=synthesized.statement,
            capability=synthesized.capability,
        )
    return entries


def material_context(
    request: LearningHypothesisRequest, previous: LearningHypothesisRequest | None = None
) -> MaterialContext:
    entries = material_entries(request)
    before = material_entries(previous) if previous else {}
    index = tuple(
        MaterialIndexEntry.model_validate(
            entry.model_dump(exclude={"statement", "source_lineage_ids", "source_metadata"})
        )
        for key, entry in sorted(entries.items())
        if before.get(key) != entry
    )
    return MaterialContext(
        question_recipients=request.question_recipients,
        capability_answer=next(
            (
                p
                for p in request.source_read_pages
                if request.capability_need
                and request.capability_need.answer_evidence_id in p.evidence_ids
            ),
            None,
        ),
        capability_need=request.capability_need.model_dump(mode="json")
        if request.capability_need
        else None,
        capability_context=request.capability_context,
        capability_review_required=request.capability_review_required,
        goal_context=request.goal_context.orientation() if request.goal_context else None,
        search_rationales=tuple(r.rationale for r in request.search_rounds if r.rationale),
        working_explanation=request.working_explanation,
        budget_checkpoint=request.budget_checkpoint,
        source_search_enabled=request.source_search_enabled,
        complete_reads_enabled=request.complete_reads_enabled,
        history_read_receipts=tuple(
            r.model_dump(mode="json") for r in request.history_read_receipts
        ),
        source_read_progress=tuple(
            {
                "source_locator": locator,
                "next_offset": pages[-1].next_offset,
                "total_records": pages[-1].total_records,
                "available_page_offsets": tuple(p.offset for p in pages),
            }
            for locator in sorted({p.source_locator for p in request.source_read_pages})
            for pages in [
                tuple(p for p in request.source_read_pages if p.source_locator == locator)
            ]
        ),
        source_searches=tuple(r.source_search for r in request.search_rounds if r.source_search),
        seed_id=request.seed_id,
        question=request.hypothesis,
        why_useful=request.why_useful,
        target=entries.get(request.target_entry_version_id or ""),
        inquiry=request.investigation,
        owners=request.owner_candidates,
        open_inquiry_candidates=request.open_inquiry_candidates,
        index=index,
        truncated_history_ids=tuple(
            history.trajectory_id for history in request.trajectories if history.context_truncated
        ),
        remaining_search_rounds=(
            None
            if request.search_round_limit is None
            else request.search_round_limit - len(request.search_rounds)
        ),
        maintenance_source_entry_version_ids=request.maintenance_source_entry_version_ids,
        prior_assessed_clauses=request.prior_assessed_clauses,
        index_update="merge" if previous else "replace",
    )


def read_material(request: LearningHypothesisRequest, ids: tuple[str, ...]) -> MaterialRead:
    if not 1 <= len(ids) <= 6 or len(set(ids)) != len(ids):
        raise ValueError("Request one to six distinct issued entry version IDs")
    available = material_entries(request)
    if any(key not in available for key in ids):
        raise ValueError("Read only entry versions issued to this question")
    result = MaterialRead(seed_id=request.seed_id, entries=())
    for position, key in enumerate(ids):
        candidate = result.model_copy(update={"entries": (*result.entries, available[key])})
        remaining = ids[position + 1 :]
        candidate = candidate.model_copy(update={"remaining_entry_version_ids": remaining})
        # Bound complete records, never split or rewrite exact statements.
        if len(json.dumps(candidate.model_dump(mode="json"), ensure_ascii=False)) > 24000:
            if not result.entries:
                # The envelope is a batch target, not a ban on reading a large record.
                return candidate
            return result.model_copy(update={"remaining_entry_version_ids": ids[position:]})
        result = candidate
    return result


class LearningMaterialDelivery:
    """Reuse index text within one conversation, without sharing question authority."""

    def __init__(self, *, goal_context: dict[str, Any] | None = None) -> None:
        self._index: dict[str, MaterialIndexEntry] = {}
        self._source_counts: dict[str, int] = {}
        self._goal_context = goal_context
        self._goal_delivered = goal_context is not None
        self._capability_context: tuple[CapabilityView, ...] | None = None

    def context(
        self,
        request: LearningHypothesisRequest,
        *,
        selected_entry_version_ids: tuple[str, ...] = (),
    ) -> MaterialContext:
        current = material_context(request)
        selected = (
            read_material(request, selected_entry_version_ids[:6])
            if selected_entry_version_ids
            else MaterialRead(seed_id=request.seed_id, entries=())
        )
        inline_ids = {entry.entry_version_id for entry in selected.entries}
        changed = tuple(
            entry
            for entry in current.index
            if self._index.get(entry.entry_version_id) != entry
            and entry.entry_version_id not in inline_ids
        )
        self._index.update((entry.entry_version_id, entry) for entry in current.index)
        source_count = self._source_counts.get(request.seed_id, 0)
        self._source_counts[request.seed_id] = len(current.source_searches)
        reuse_goal = self._goal_delivered and current.goal_context == self._goal_context
        self._goal_context = current.goal_context
        self._goal_delivered = True
        reuse_capabilities = self._capability_context == current.capability_context
        capability_update = None
        if current.capability_context or self._capability_context is not None:
            capability_update = "reuse" if reuse_capabilities else "replace"
            self._capability_context = current.capability_context
        return current.model_copy(
            update={
                "selected_entries": selected.entries,
                "remaining_selected_entry_version_ids": tuple(
                    identifier
                    for identifier in selected_entry_version_ids
                    if identifier not in inline_ids
                ),
                "capability_context": () if reuse_capabilities else current.capability_context,
                "capability_context_update": capability_update,
                "goal_context": None if reuse_goal else current.goal_context,
                "goal_context_update": "reuse" if reuse_goal else "replace",
                "index": changed,
                "index_update": "merge",
                "source_searches": current.source_searches[source_count:],
                "source_searches_update": "append",
                "eligible_entry_version_ids": tuple(
                    entry.entry_version_id for entry in current.index
                ),
            }
        )
