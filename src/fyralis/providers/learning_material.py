"""Ephemeral, typed delivery views over an already-issued Learning question."""

import json
from collections import Counter
from collections.abc import Callable
from copy import deepcopy
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

from fyralis.semantic_loop import (
    ActiveSynthesizedEntry,
    CapabilityAssessment,
    CapabilityQuestionRecipient,
    CapabilityView,
    LearningFrontierEntry,
    LearningHypothesisRequest,
    LearningInvestigationContext,
    LearningOwnerCandidate,
    LearningStateEntryVersion,
    LearningTrajectory,
    SearchResultBundle,
    learning_source_progress,
)
from fyralis.semantic_loop import LearningSourcePage as SourceReadPage

LEARNING_DELIVERY_TOOLS = frozenset(
    {
        "select_learning_questions",
        "prepare_learning_question",
        "read_learning_material",
        "read_learning_history",
        "read_learning_source",
        "search_state_history",
        "finish_learning_explanation",
        "submit_learning_result",
        "read_learning_capabilities",
        "publish_learning_capabilities",
        "lookup_investigations",
    }
)


def selected_learning_references(value: object) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Separate explicit evidence choices from related context; never promote one role."""
    selected: dict[str, None] = {}
    related: dict[str, None] = {}

    def visit(item: object) -> None:
        if isinstance(item, dict):
            for key, child in item.items():
                if key == "related_entry_version_ids" and isinstance(child, list):
                    related.update(
                        (reference, None) for reference in child if isinstance(reference, str)
                    )
                if key in {"observations", "routing_observations", "support"} and isinstance(
                    child, list
                ):
                    for reference in child:
                        if isinstance(reference, dict) and isinstance(
                            reference.get("entry_version_id"), str
                        ):
                            selected[reference["entry_version_id"]] = None
                visit(child)
        elif isinstance(item, list):
            for child in item:
                visit(child)

    visit(value)
    return tuple(selected), tuple(related)


class MaterialPage(BaseModel):
    """Lossless pieces of one already-issued response, never a new knowledge claim."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    status: Literal["material_page"] = "material_page"
    seed_id: str
    source_tool: str
    source_is_error: bool = False
    fields: dict[str, Any]
    page: str
    continuation: str | None
    complete: bool
    remaining_fields: dict[str, int]
    session_time_budget: dict[str, float] | None = None
    pending_material: tuple[dict[str, Any], ...] = ()
    instruction: str = (
        "Read these complete fields and records directly for this question; the host retains "
        "the current view, support scope and accepted state. Ordinary page retries reuse "
        "delivered fields; view='restore' with the same page choice rereads a lost response "
        "without rebuilding the question. Complete records are never cut. A partial array "
        "is not a complete catalog "
        "or proof of absence. The page envelope has the current session_time_budget. "
        "remaining_fields names omitted material. Read needed pages with "
        "prepare_learning_question(seed_id, continuation), never by repeating Search, publication "
        "or view='restore'. pending_material preserves earlier unfinished views."
    )


def material_page_units(packet: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    """Keep records intact; split only response containers, using the existing read choices."""
    units: list[dict[str, Any]] = []

    def visit(value: Any, path: tuple[str, ...]) -> None:
        record = isinstance(value, dict) and isinstance(value.get("entry_version_id"), str)
        if (
            isinstance(value, dict)
            and value
            and not record
            and (not path or len(json.dumps(value, ensure_ascii=False)) > limit // 2)
        ):
            for key, child in value.items():
                visit(child, (*path, key))
            return
        values = ([item] for item in value) if isinstance(value, list) and value else (value,)
        for item in values:
            nested = deepcopy(item)
            for key in reversed(path):
                nested = {key: nested}
            units.append(cast(dict[str, Any], nested))

    # Preserve required obligations/contracts before the larger navigation catalogs.
    # Ordering within each existing list/record remains exactly the producer's order.
    first = (
        "status",
        "seed_ids",
        "seed_id",
        "question",
        "why_useful",
        "code",
        "instruction",
        "issues",
        "max_questions",
        "required_challenges",
        "capability_need",
        "human_need",
        "remaining_new_investigations",
        "submission_schema",
        "capability_publication_schema",
        "capability_choices",
        "target",
        "inquiry",
        "selected_entries",
    )
    ordered = {key: packet[key] for key in first if key in packet}
    ordered.update({key: value for key, value in packet.items() if key not in ordered})
    visit(ordered, ())
    return units


def merge_material_fields(target: dict[str, Any], fields: dict[str, Any]) -> None:
    for key, value in fields.items():
        if isinstance(value, dict):
            merge_material_fields(target.setdefault(key, {}), value)
        elif isinstance(value, list):
            target.setdefault(key, []).extend(deepcopy(value))
        else:
            target[key] = value


def material_remaining_fields(units: list[dict[str, Any]], offset: int) -> dict[str, int]:
    return dict(Counter(key for unit in units[offset:] for key in unit))


def fit_material_page(
    units: list[dict[str, Any]],
    offset: int,
    frame: Callable[[dict[str, Any], int], dict[str, Any]],
    measure: Callable[[dict[str, Any]], int],
    limit: int,
) -> tuple[dict[str, Any], int]:
    """Measure the complete response, including metadata, before delivery can advance."""
    from fyralis.semantic_loop import SemanticHostDefect

    fields: dict[str, Any] = {}
    position = offset
    result = frame(fields, position)
    if measure(result) > limit:
        raise SemanticHostDefect("Learning delivery metadata exceeds its configured budget")
    while position < len(units):
        candidate = deepcopy(fields)
        merge_material_fields(candidate, units[position])
        page = frame(candidate, position + 1)
        if measure(page) > limit:
            if position == offset:
                raise SemanticHostDefect(
                    "One complete Learning field/record exceeds its configured delivery budget"
                )
            break
        fields, result = candidate, page
        position += 1
    return result, position


class LearningPhaseControl(BaseModel):
    """Native scheduling acknowledgement, never a material/source read or publication."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    status: Literal["research_time_reserved_for_goals", "budget_paused"]
    session_time_budget: dict[str, float]
    instruction: str
    checkpoint: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def paused_checkpoint(self) -> "LearningPhaseControl":
        if (self.status == "budget_paused") != (self.checkpoint is not None):
            raise ValueError("Only a durable Learning pause has a checkpoint")
        return self


class MaterialSourceRead(SourceReadPage):
    """Native delivery metadata; the durable retrieval page remains unchanged."""

    seed_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    session_time_budget: dict[str, float] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    learning_checkpoint: LearningPhaseControl | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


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
    predecessor_entry_version_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    superseding_entry_version_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda v: not v)
    history_ids: tuple[str, ...] = ()
    observation_preview: str | None = None
    relevance: str | None = None


class MaterialEntry(MaterialIndexEntry):
    statement: str
    source_lineage_ids: tuple[str, ...] = ()
    source_metadata: tuple[dict[str, Any], ...] = ()


class MaterialContext(BaseModel):
    learning_checkpoint: LearningPhaseControl | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    capability_choices: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    session_time_budget: dict[str, float] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    status: Literal["research_time_reserved_for_goals"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    instruction: str | None = Field(default=None, exclude_if=lambda v: v is None)
    publication_instructions: str | None = Field(default=None, exclude_if=lambda v: v is None)
    submission_schema: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    capability_publication_schema: dict[str, Any] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    question_recipients: tuple[CapabilityQuestionRecipient, ...] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    capability_answer: SourceReadPage | None = Field(default=None, exclude_if=lambda v: v is None)
    model_config = ConfigDict(extra="forbid", frozen=True)
    capability_need: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    human_need: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    capability_review_required: bool = Field(default=False, exclude_if=lambda v: not v)
    read_coverage: dict[str, Any] | None = Field(default=None, exclude_if=lambda v: v is None)
    selected_entries: tuple[MaterialEntry, ...] = Field(default=(), exclude_if=lambda v: not v)
    remaining_selected_entry_version_ids: tuple[str, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    capability_context: tuple[CapabilityView, ...] = Field(default=(), exclude_if=lambda v: not v)
    capability_provider_object_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda v: not v)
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
    remaining_new_investigations: int | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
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
    session_time_budget: dict[str, float] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    learning_checkpoint: LearningPhaseControl | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    seed_id: str
    entries: tuple[MaterialEntry, ...]
    remaining_entry_version_ids: tuple[str, ...] = ()
    support_eligible_entry_version_ids: tuple[str, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    instruction: str | None = Field(default=None, exclude_if=lambda value: value is None)


class MaterialHistoryRead(MaterialRead):
    question_recipients: tuple[CapabilityQuestionRecipient, ...] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    object_id: str
    after_sequence: int
    next_after_sequence: int | None


_MaterialInput = tuple[
    LearningStateEntryVersion | ActiveSynthesizedEntry, tuple[str, ...], bool, tuple[str, ...]
]


def material_entries(
    request: LearningHypothesisRequest,
    *,
    _prepared: dict[str, tuple[_MaterialInput, MaterialEntry]] | None = None,
) -> dict[str, MaterialEntry]:
    # Reuse projection only, never eligibility or permission. Every request constructs
    # its own membership from the issued trajectories and synthesized entries.
    inputs: dict[str, _MaterialInput] = {}
    successors: dict[str, set[str]] = {}
    for history in request.trajectories:
        for entry in history.entries:
            if entry.predecessor_entry_version_id is not None:
                successors.setdefault(entry.predecessor_entry_version_id, set()).add(
                    entry.entry_version_id
                )
    for history in request.trajectories:
        for entry in history.entries:
            prior = inputs.get(entry.entry_version_id)
            histories = tuple(sorted({*(prior[1] if prior else ()), history.trajectory_id}))
            inputs[entry.entry_version_id] = (
                entry,
                histories,
                entry.entry_version_id in request.maintenance_source_entry_version_ids,
                tuple(sorted(successors.get(entry.entry_version_id, ()))),
            )
    for synthesized in request.active_synthesized_entries:
        inputs[synthesized.entry_version_id] = (synthesized, (), False, ())
    entries: dict[str, MaterialEntry] = {}
    for identifier, value in inputs.items():
        cached = _prepared.get(identifier) if _prepared is not None else None
        if cached is not None and cached[0] == value:
            entries[identifier] = cached[1]
            continue
        raw, histories, maintenance, superseding = value
        if isinstance(raw, ActiveSynthesizedEntry):
            projected = MaterialEntry(
                entry_version_id=identifier,
                kind="synthesized",
                object_id=str(raw.owner_object_id),
                dimension=raw.dimension,
                statement=raw.statement,
                capability=raw.capability,
            )
        else:
            projected = MaterialEntry(
                entry_version_id=identifier,
                kind="observed",
                object_id=str(raw.object_id),
                dimension=raw.dimension,
                state_version=raw.state_version,
                predecessor_entry_version_id=raw.predecessor_entry_version_id,
                superseding_entry_version_ids=superseding,
                history_ids=histories,
                statement=raw.statement,
                observation_preview=raw.statement[:220],
                relevance=(
                    "Changed support: compare its complete answer with assessed clauses."
                    if maintenance
                    else "Observed candidate: inspect scope, outcome and possible exceptions."
                ),
                source_lineage_ids=raw.source_lineage_ids,
                source_metadata=tuple(item.model_dump(mode="json") for item in raw.source_metadata),
            )
        entries[identifier] = projected
        if _prepared is not None:
            _prepared[identifier] = (value, projected)
    return entries


def material_context(
    request: LearningHypothesisRequest,
    previous: LearningHypothesisRequest | None = None,
    *,
    _entries: dict[str, MaterialEntry] | None = None,
) -> MaterialContext:
    answer_need = request.capability_need or request.human_need
    answer_id = answer_need.answer_evidence_id if answer_need is not None else None
    entries = material_entries(request) if _entries is None else _entries
    before = material_entries(previous) if previous else {}
    index = tuple(
        MaterialIndexEntry.model_validate(
            entry.model_dump(exclude={"statement", "source_lineage_ids", "source_metadata"})
        )
        for key, entry in sorted(entries.items())
        if before.get(key) != entry
    )
    return MaterialContext(
        read_coverage=(
            request.read_coverage.model_dump(mode="json") if request.read_coverage else None
        ),
        question_recipients=request.question_recipients,
        human_need=request.human_need.model_dump(mode="json") if request.human_need else None,
        capability_answer=next(
            (
                p
                for p in request.source_read_pages
                if answer_id is not None and answer_id in p.evidence_ids
            ),
            None,
        ),
        capability_need=request.capability_need.model_dump(mode="json")
        if request.capability_need
        else None,
        capability_context=request.capability_context,
        capability_provider_object_ids=tuple(
            dict.fromkeys(
                (
                    *map(str, request.capability_provider_object_ids),
                    *(str(owner.object_id) for owner in request.owner_candidates),
                )
            )
        ),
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
                "source_locator": pages[-1].source_locator,
                "next_offset": pages[-1].next_offset,
                "total_records": pages[-1].total_records,
                "available_page_offsets": tuple(p.offset for p in pages),
            }
            for _, pages in sorted(learning_source_progress(request).items())
        ),
        source_searches=tuple(r.source_search for r in request.search_rounds if r.source_search),
        seed_id=request.seed_id,
        question=request.hypothesis,
        why_useful=request.why_useful,
        target=entries.get(request.target_entry_version_id or ""),
        inquiry=request.investigation,
        owners=request.owner_candidates,
        open_inquiry_candidates=request.open_inquiry_candidates,
        remaining_new_investigations=request.remaining_new_investigations,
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


def read_material(
    request: LearningHypothesisRequest,
    ids: tuple[str, ...],
    *,
    _entries: dict[str, MaterialEntry] | None = None,
) -> MaterialRead:
    if not 1 <= len(ids) <= 6 or len(set(ids)) != len(ids):
        raise ValueError("Request one to six distinct issued entry version IDs")
    available = material_entries(request) if _entries is None else _entries
    unknown = [key for key in ids if key not in available]
    if unknown:
        raise ValueError(f"Unissued entry version IDs: {unknown}; use known material handles")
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

    def __init__(
        self,
        *,
        goal_context: dict[str, Any] | None = None,
        frontier_entries: tuple[LearningFrontierEntry | ActiveSynthesizedEntry, ...] = (),
    ) -> None:
        self._index: dict[str, MaterialIndexEntry] = {}
        self._prepared: dict[str, tuple[_MaterialInput, MaterialEntry]] = {}
        self._request: LearningHypothesisRequest | None = None
        self._entries: dict[str, MaterialEntry] = {}
        self._context: MaterialContext | None = None
        self._source_counts: dict[str, int] = {}
        self._frontier = {
            e.entry_version_id: MaterialEntry(
                entry_version_id=e.entry_version_id,
                kind="synthesized" if isinstance(e, ActiveSynthesizedEntry) else "observed",
                object_id=str(
                    e.owner_object_id if isinstance(e, ActiveSynthesizedEntry) else e.object_id
                ),
                dimension=e.dimension,
                statement=e.statement,
                capability=e.capability if isinstance(e, ActiveSynthesizedEntry) else None,
            )
            for e in frontier_entries
        }
        self._goal_context = goal_context
        self._goal_delivered = goal_context is not None
        self._capability_context: tuple[CapabilityView, ...] | None = None

    def checkpoint_delivery(self) -> Callable[[], None]:
        """Rollback only delivery bookkeeping; immutable projection is not read authority."""
        index, sources = dict(self._index), dict(self._source_counts)
        goal, delivered, capabilities = (
            self._goal_context,
            self._goal_delivered,
            self._capability_context,
        )

        def rollback() -> None:
            self._index, self._source_counts = index, sources
            self._goal_context, self._goal_delivered = goal, delivered
            self._capability_context = capabilities

        return rollback

    def known_entry(self, identifier: str) -> MaterialEntry | None:
        entry = self._frontier.get(identifier)
        if entry is None and identifier in self._prepared:
            entry = self._prepared[identifier][1]
        return entry

    def known_statement(self, identifier: str) -> str | None:
        entry = self.known_entry(identifier)
        return entry.statement if entry is not None else None

    def entries(self, request: LearningHypothesisRequest) -> dict[str, MaterialEntry]:
        """Project changed issued records; retained bodies grant no question authority."""
        if request is not self._request:
            self._entries = material_entries(request, _prepared=self._prepared)
            self._context = material_context(request, _entries=self._entries)
            self._request = request
        return self._entries

    def capability_page(self, page: dict[str, Any], *, exact: bool = False) -> dict[str, Any]:
        """Reuse a fully delivered catalog; exact record reads remain complete."""
        views = tuple(
            CapabilityView.model_validate_json(json.dumps(v)) for v in page.get("capabilities", ())
        )
        known = {
            (v.record.capability_id, v.record.version): v for v in self._capability_context or ()
        }
        if (
            not exact
            and views
            and all(known.get((v.record.capability_id, v.record.version)) == v for v in views)
        ):
            return {
                **page,
                "capabilities": [],
                "capability_context_update": "reuse",
                "capability_references": [
                    {"capability_id": v.record.capability_id, "version": v.record.version}
                    for v in views
                ],
                "instruction": "These exact capability records were already delivered. "
                "Reuse them; an empty capabilities list here is not an empty catalog. "
                "Use exact references to reread complete records, or restore the question "
                "only if its earlier context was lost.",
            }
        if views:
            known.update({(v.record.capability_id, v.record.version): v for v in views})
            self._capability_context = tuple(known.values())
        return page

    def read(
        self,
        request: LearningHypothesisRequest,
        ids: tuple[str, ...],
        *,
        conversation_known: bool = False,
        acquired_trajectories: tuple[LearningTrajectory, ...] = (),
    ) -> MaterialRead:
        eligible = self.entries(request)
        if acquired_trajectories:
            # Exact authorized bodies are delivery material, not selected support.
            # Reuse the existing immutable input/body projection map; do not widen
            # this question's context, index or support eligibility by reading.
            material_entries(
                request.model_copy(
                    update={
                        "trajectories": acquired_trajectories,
                        "active_synthesized_entries": (),
                    }
                ),
                _prepared=self._prepared,
            )
        available = (
            {**self._frontier, **{k: v[1] for k, v in self._prepared.items()}, **eligible}
            if conversation_known
            else eligible
        )
        return read_material(request, ids, _entries=available)

    def missing_bodies(
        self, request: LearningHypothesisRequest, ids: tuple[str, ...]
    ) -> tuple[str, ...]:
        available = self.entries(request).keys() | self._frontier.keys() | self._prepared.keys()
        return tuple(identifier for identifier in ids if identifier not in available)

    def context(
        self,
        request: LearningHypothesisRequest,
        *,
        selected_entry_version_ids: tuple[str, ...] = (),
        restore: bool = False,
    ) -> MaterialContext:
        self.entries(request)
        current = self._context
        assert current is not None
        if restore:
            # Receiver state was lost; acquired records and read receipts were not.
            # Later questions must also resend their first view after this restore.
            self._index.clear()
            self._source_counts.clear()
            self._goal_delivered = False
            self._capability_context = None
        selected = (
            self.read(request, selected_entry_version_ids[:6])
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
        if restore or current.capability_context or self._capability_context is not None:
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
                "index_update": "replace" if restore else "merge",
                "source_searches": current.source_searches[source_count:],
                "source_searches_update": "replace" if restore else "append",
                "eligible_entry_version_ids": tuple(
                    entry.entry_version_id for entry in current.index
                ),
            }
        )


class PublicationReviewView(BaseModel):
    """Read-only acknowledged research plus the only currently open admission decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    session_time_budget: dict[str, float] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    learning_checkpoint: LearningPhaseControl | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    phase: Literal["publication_review"]
    seed_id: str
    question: str
    acknowledged_response: dict[str, Any]
    candidates: tuple[dict[str, Any], ...]
    access_compartments: tuple[str, ...]
    instruction: str
    submission_schema: dict[str, Any]
