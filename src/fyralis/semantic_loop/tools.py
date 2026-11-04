import json
from enum import StrEnum
from typing import Annotated, Literal, cast

from pydantic import BaseModel, Field, TypeAdapter, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.semantic_loop.citations import require_citations
from fyralis.semantic_loop.object_states import (
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
)

NonEmpty = Annotated[str, Field(min_length=1)]

OBJECT_STATE_ENTRY_CONTRACT = (
    "The complete warranted answer to one independently maintained material question about the "
    "target Object. Separate distinct responsibilities; keep scope, conditions, time and proposed "
    "versus confirmed status with the claim they qualify. Fuse reports answering the same "
    "question. Identify the chosen State owner clearly and attribute other actors only when "
    "the source supports that attribution; ordinary source words are not Object links. "
    "Do not replace an anonymous source account with a human name merely because that name "
    "appears elsewhere or discusses the same work. Use an exact source-specific identity "
    "binding and retain its support; otherwise preserve the source account label. "
    "Preserve semantic "
    "time: a useful latest-episode outcome or measurement need not be a present-tense condition."
)


class StateEntryEpistemicForm(StrEnum):
    """How strongly the cited Evidence is allowed to answer the State question."""

    GOVERNING_FACT = "governing_fact"
    ATTRIBUTED_REPORT = "attributed_report"
    QUALIFIED_SYNTHESIS = "qualified_synthesis"


class StateEntryAdd(Contract):
    lifecycle: ObjectLocalStateLifecycle = ObjectLocalStateLifecycle.CONTINUOUS
    epistemic_form: StateEntryEpistemicForm = StateEntryEpistemicForm.GOVERNING_FACT
    dimension: Annotated[
        str,
        Field(
            min_length=1,
            max_length=200,
            description=(
                "A specific natural-language question or precise label for one maintained "
                "responsibility or situation, not a topic containing different questions. "
                "Keep changeable answer values out of the question identity."
            ),
        ),
    ]
    statement: Annotated[
        str,
        Field(
            min_length=1,
            description=OBJECT_STATE_ENTRY_CONTRACT,
        ),
    ]
    basis_evidence_handles: Annotated[
        tuple[RunHandle, ...],
        Field(min_length=1, max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE),
    ]
    contextual_objects: Annotated[tuple[RunHandle, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def evidence_handles(self) -> "StateEntryAdd":
        _evidence_handles(self.basis_evidence_handles)
        _object_handles(self.contextual_objects)
        return self


class StateEntryRevision(Contract):
    entry: ObjectLocalStateEntryHandle
    support_mode: ObjectLocalStateRevisionSupportMode
    epistemic_form: StateEntryEpistemicForm = StateEntryEpistemicForm.GOVERNING_FACT
    statement: Annotated[
        str,
        Field(
            min_length=1,
            description=OBJECT_STATE_ENTRY_CONTRACT,
        ),
    ]
    basis_evidence_handles: Annotated[
        tuple[RunHandle, ...],
        Field(min_length=1, max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE),
    ]
    contextual_objects: Annotated[tuple[RunHandle, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def evidence_handles(self) -> "StateEntryRevision":
        _evidence_handles(self.basis_evidence_handles)
        _object_handles(self.contextual_objects)
        return self


class StateEntryClosure(Contract):
    entry: ObjectLocalStateEntryHandle
    disposition: ObjectLocalStateCloseDisposition
    reason: Annotated[str, Field(min_length=1, max_length=1_000)]
    basis_evidence_handles: Annotated[
        tuple[RunHandle, ...],
        Field(min_length=1, max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE),
    ]

    @model_validator(mode="after")
    def evidence_handles(self) -> "StateEntryClosure":
        _evidence_handles(self.basis_evidence_handles)
        return self


class StateEntrySupport(Contract):
    """Independent corroboration that does not change the active State belief."""

    entry: ObjectLocalStateEntryHandle
    evidence_handle: RunHandle
    reason: Annotated[
        str,
        Field(
            min_length=1,
            max_length=500,
            description="Why Evidence supports the whole answer, including temporal scope.",
        ),
    ]

    @model_validator(mode="after")
    def typed_evidence_handle(self) -> "StateEntrySupport":
        _is(self.evidence_handle, HandleKind.EVIDENCE, "State-entry support Evidence")
        if not self.reason.strip():
            raise ValueError("State-entry support reason must not be blank")
        return self


class StateEntryKeep(Contract):
    """Explicit review assertion that an active State answer remains current."""

    entry: ObjectLocalStateEntryHandle
    reason: Annotated[
        str,
        Field(
            min_length=1,
            max_length=500,
            description=(
                "Why this exact issued question still needs its unchanged current answer after "
                "applying the visible Evidence."
            ),
        ),
    ]

    reconsidered_evidence_handles: Annotated[
        tuple[RunHandle, ...],
        Field(
            max_length=MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
            description=(
                "Evidence assessed to explain why a previously proposed change is unnecessary. "
                "Required when repair changes REVISE/CLOSE to KEEP. "
                "This is an assessment receipt, not corroborating support."
            ),
        ),
    ] = ()

    @model_validator(mode="after")
    def assessment_evidence(self) -> "StateEntryKeep":
        _evidence_handles(self.reconsidered_evidence_handles)
        return self


class SearchCall(Contract):
    tool: Literal["search_memory"] = "search_memory"
    questions: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=1_000)], ...],
        Field(min_length=1, max_length=4),
    ]

    @model_validator(mode="after")
    def bounded_unique_questions(self) -> "SearchCall":
        normalized = tuple(" ".join(item.casefold().split()) for item in self.questions)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Search questions must be unique after normalization")
        if sum(len(item) for item in self.questions) > 4_000:
            raise ValueError("Search question character budget exceeded")
        return self


class RememberCall(Contract):
    tool: Literal["remember"] = "remember"
    statement: NonEmpty

    @model_validator(mode="after")
    def statement_is_cited(self) -> "RememberCall":
        require_citations(self.statement, "remember statement")
        return self


class ReplaceCall(Contract):
    tool: Literal["replace"] = "replace"
    target: RunHandle
    statement: NonEmpty

    @model_validator(mode="after")
    def validate_call(self) -> "ReplaceCall":
        _is(self.target, HandleKind.PROPOSITION, "target")
        require_citations(self.statement, "replace statement")
        return self


class SameAsCall(Contract):
    tool: Literal["same_as"] = "same_as"
    target: RunHandle
    evidence_handles: tuple[RunHandle, ...] = ()

    @model_validator(mode="after")
    def validate_call(self) -> "SameAsCall":
        _is(self.target, HandleKind.PROPOSITION, "target")
        for handle in self.evidence_handles:
            _is(handle, HandleKind.EVIDENCE, "same_as Evidence")
        if len(self.evidence_handles) != len(set(self.evidence_handles)):
            raise ValueError("same_as Evidence handles must be unique")
        return self


class RetireCall(Contract):
    tool: Literal["retire"] = "retire"
    target: RunHandle
    reason: NonEmpty

    @model_validator(mode="after")
    def validate_call(self) -> "RetireCall":
        _is(self.target, HandleKind.PROPOSITION, "target")
        require_citations(self.reason, "retire reason")
        return self


class StateAddWithdrawal(Contract):
    """Repair-only explanation; never a State mutation or identity."""

    dimension: Annotated[str, Field(min_length=1, max_length=200)]
    reason: Annotated[str, Field(min_length=1, max_length=1_000)]

    @model_validator(mode="after")
    def nonblank(self) -> "StateAddWithdrawal":
        if not self.dimension.strip() or not self.reason.strip():
            raise ValueError("State ADD withdrawal requires a dimension and explanation")
        return self


class UpdateObjectStateCall(Contract):
    tool: Literal["update_object_state"] = "update_object_state"
    object: RunHandle
    add: Annotated[tuple[StateEntryAdd, ...], Field(max_length=16)] = ()
    revise: Annotated[tuple[StateEntryRevision, ...], Field(max_length=16)] = ()
    close: Annotated[tuple[StateEntryClosure, ...], Field(max_length=16)] = ()
    support: Annotated[tuple[StateEntrySupport, ...], Field(max_length=16)] = ()
    keep: tuple[StateEntryKeep, ...] = ()
    withdraw_add: Annotated[tuple[StateAddWithdrawal, ...], Field(max_length=16)] = Field(
        default=(), exclude_if=lambda v: not v
    )

    @model_validator(mode="after")
    def validate_call(self) -> "UpdateObjectStateCall":
        _is(self.object, HandleKind.OBJECT, "Object-local state target")
        if not any((self.add, self.revise, self.close, self.support, self.keep, self.withdraw_add)):
            raise ValueError("Object-local state update requires an entry operation or review")
        if len(self.add) + len(self.revise) + len(self.close) + len(self.support) > 16:
            raise ValueError("Object-local state update exceeds the entry-operation limit")
        withdrawn = [item.dimension for item in self.withdraw_add]
        if len(withdrawn) != len(set(withdrawn)) or set(withdrawn) & {
            item.dimension for item in self.add
        }:
            raise ValueError("State ADD withdrawals must be unique and disjoint from additions")
        targets = tuple(item.entry.token for item in self.revise) + tuple(
            item.entry.token for item in self.close
        )
        if len(targets) != len(set(targets)):
            raise ValueError("one State entry may be revised or closed only once per update")
        support_targets = tuple(
            (item.entry.token, item.evidence_handle.token) for item in self.support
        )
        if len(support_targets) != len(set(support_targets)):
            raise ValueError("one Evidence item may support one State entry only once per update")
        changed_targets = {item.entry.token for item in self.revise} | {
            item.entry.token for item in self.close
        }
        support_targets_set = {item.entry.token for item in self.support}
        keep_targets = tuple(item.entry.token for item in self.keep)
        if len(keep_targets) != len(set(keep_targets)):
            raise ValueError("one State entry may be kept only once per update")
        if changed_targets & support_targets_set:
            raise ValueError("one State entry cannot be changed and supported in the same update")
        if set(keep_targets) & (changed_targets | support_targets_set):
            raise ValueError("one State entry cannot be kept and otherwise handled in one update")
        return self


class InvestigateCall(Contract):
    """Open one bounded, noncanonical question from issued trigger Evidence."""

    tool: Literal["open_investigation"] = "open_investigation"
    focus_objects: Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]
    question: Annotated[str, Field(min_length=1, max_length=1_000)]
    materiality: Annotated[str, Field(min_length=1)]
    resolution_need: Annotated[str, Field(min_length=1, max_length=2_000)]
    seed_evidence_handles: Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]

    # Optional only for immutable pre-lookup receipts. Current candidates are checked at admission.
    reviewed_investigation_ids: tuple[str, ...] = ()
    novelty_reason: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None
    reuse_investigation_id: str | None = None

    @model_validator(mode="after")
    def typed_unique_handles(self) -> "InvestigateCall":
        for handle in self.focus_objects:
            _is(handle, HandleKind.OBJECT, "investigation focus")
        if len(self.focus_objects) != len(set(self.focus_objects)):
            raise ValueError("investigation focus Object handles must be unique")
        for handle in self.seed_evidence_handles:
            _is(handle, HandleKind.EVIDENCE, "investigation seed")
        if len(self.seed_evidence_handles) != len(set(self.seed_evidence_handles)):
            raise ValueError("investigation seed Evidence handles must be unique")
        return self


MemoryToolName = Literal["remember", "replace", "same_as", "retire"]
MemoryToolCall = Annotated[
    RememberCall | ReplaceCall | SameAsCall | RetireCall,
    Field(discriminator="tool"),
]
_MEMORY_TOOL_ADAPTERS: dict[str, TypeAdapter[BaseModel]] = {
    "remember": TypeAdapter(RememberCall),
    "replace": TypeAdapter(ReplaceCall),
    "same_as": TypeAdapter(SameAsCall),
    "retire": TypeAdapter(RetireCall),
}


def parse_memory_tool_call(tool: str, arguments: object) -> MemoryToolCall:
    """Parse JSON-shaped arguments for a provider tool whose name is transport metadata."""

    adapter = _MEMORY_TOOL_ADAPTERS.get(tool)
    if adapter is None:
        raise ValueError(f"unknown Memory tool {tool!r}")
    if isinstance(arguments, BaseModel):
        arguments = arguments.model_dump(mode="json")
    payload = json.dumps(arguments, separators=(",", ":"))
    return cast(MemoryToolCall, adapter.validate_json(payload))


def _is(handle: RunHandle, expected: HandleKind, field: str) -> None:
    if handle.kind != expected:
        raise ValueError(f"{field} must be an issued {expected.value} handle")


def _evidence_handles(handles: tuple[RunHandle, ...]) -> None:
    for handle in handles:
        _is(handle, HandleKind.EVIDENCE, "State-entry basis Evidence")
    if len(handles) != len(set(handles)):
        raise ValueError("State-entry basis Evidence handles must be unique")


def _object_handles(handles: tuple[RunHandle, ...]) -> None:
    for handle in handles:
        _is(handle, HandleKind.OBJECT, "State-entry contextual Object")
    if len(handles) != len(set(handles)):
        raise ValueError("State-entry contextual Object handles must be unique")
