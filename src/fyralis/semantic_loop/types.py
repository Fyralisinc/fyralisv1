import json
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Protocol

from pydantic import (
    Field,
    JsonValue,
    TypeAdapter,
    ValidationInfo,
    field_serializer,
    field_validator,
    model_validator,
)

from fyralis.foundation import (
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.foundation.pursuit_allowance import PursuitAllowanceView
from fyralis.memory import MemoryCommit
from fyralis.retrieval import (
    BootstrapMode,
    CanonicalExposure,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextProposition,
    ContextSource,
    SearchReplayPayload,
    SearchRequest,
    make_run_handle,
)
from fyralis.semantic_loop.capabilities import CapabilityView
from fyralis.semantic_loop.goal_assessment import GoalAssessmentContext
from fyralis.semantic_loop.goal_gap import GoalGapAnswerDetails, GoalGapRejection
from fyralis.semantic_loop.goal_lookup import GoalLookupReceipt
from fyralis.semantic_loop.goal_next import GoalNextAnswer, GoalNextContext
from fyralis.semantic_loop.goal_outcomes import (
    GoalFeedbackContext,
    GoalOutcomeAnswer,
    GoalOutcomeContext,
)
from fyralis.semantic_loop.goals import (
    GoalContext,
    GoalLookupCall,
    GoalReceipt,
    GoalRejection,
    GoalUpdateCall,
)
from fyralis.semantic_loop.learning_goals import LearningRunInput
from fyralis.semantic_loop.object_states import (
    MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE,
    MAX_SYNTHESIZED_STATE_EVIDENCE,
    CapabilityAssessment,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateLifecycle,
    ObjectLocalStateReceipt,
    ObjectLocalStateWriteScope,
)
from fyralis.semantic_loop.tools import (
    InvestigateCall,
    RememberCall,
    ReplaceCall,
    RetireCall,
    SameAsCall,
    SearchCall,
    UpdateObjectStateCall,
)

NonEmpty = Annotated[str, Field(min_length=1)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
OpaqueToken = Annotated[str, Field(min_length=1, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")]
DEFAULT_MAX_OPEN_INVESTIGATIONS = 1_000


class _HandledRecord(Protocol):
    handle: RunHandle


class RunMode(StrEnum):
    ASSIMILATE = "assimilate"
    RECONCILE = "reconcile"
    QUESTION = "question"


class RunCapability(StrEnum):
    SEARCH = "search"
    MEMORY_EDIT = "memory_edit"
    OBJECT_STATE = "object_state"
    GOAL = "goal"
    ANSWER = "answer"


class SemanticPhase(StrEnum):
    INVESTIGATION = "investigation"
    FINALIZATION = "finalization"
    PROTOCOL_CORRECTION = "protocol_correction"
    SEMANTIC_REPAIR = "semantic_repair"


class SemanticToolName(StrEnum):
    SEARCH_MEMORY = "search_memory"
    REMEMBER = "remember"
    REPLACE = "replace"
    SAME_AS = "same_as"
    RETIRE = "retire"
    UPDATE_OBJECT_STATE = "update_object_state"
    UPDATE_GOAL = "update_goal"
    LOOKUP_GOALS = "lookup_goals"
    # Decode-only historical receipt tool; never issued by the current runtime.
    REVIEW_STATE_COHERENCE = "review_state_coherence"
    OPEN_INVESTIGATION = "open_investigation"
    CONTINUE_INVESTIGATION = "continue_investigation"
    RESOLVE_INVESTIGATION = "resolve_investigation"
    REJECT_INVESTIGATION = "reject_investigation"
    NO_CHANGE = "no_change"
    ABSTAIN = "abstain"
    ANSWER = "answer"


class InvestigationHandle(Contract):
    """Opaque run-local handle for noncanonical investigation state."""

    token: OpaqueToken


class InvestigationDisposition(StrEnum):
    KEEP_OPEN = "keep_open"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class InvestigationDurability(StrEnum):
    LOCAL_ONLY = "local_only"
    REUSABLE_STRUCTURE = "reusable_structure"


class InvestigationActivationRoute(StrEnum):
    EXACT_FOCUS = "exact_focus"
    FOCUS_RESOLUTION = "focus_resolution"
    DIRECT_LINEAGE = "direct_lineage"
    MODEL_SELECTION = "model_selection"


class InvestigationSelection(Contract):
    """Trusted batch receipt for loading an existing inquiry against new Evidence."""

    investigation_id: NonEmpty
    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]
    reason: Annotated[str, Field(min_length=1, max_length=2_000)]

    @model_validator(mode="after")
    def unique_evidence(self) -> "InvestigationSelection":
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("inquiry selection Evidence must be unique")
        return self


class InquiryReadReceipt(Contract):
    investigation_id: NonEmpty
    digest: Digest
    evidence_ids: tuple[EvidenceId, ...]
    object_ids: tuple[ObjectId, ...]


class QuestionInputClosure(Contract):
    """Trusted conservative union of all question inputs, never model-declared citations."""

    version: Literal[1] = 1
    exposure: CanonicalExposure
    contexts: tuple[ContextBundle, ...]
    inquiries: tuple[InquiryReadReceipt, ...] = ()
    evidence_ids: tuple[EvidenceId, ...]
    object_ids: tuple[ObjectId, ...]
    state_entry_ids: tuple[str, ...] = ()


class QuestionUncertainty(Contract):
    """Read-only unresolved inquiry; never Evidence or a mutation handle."""

    investigation_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    question: Annotated[str, Field(min_length=1, max_length=1_000)]
    materiality: Annotated[str, Field(min_length=1)]
    resolution_need: Annotated[str, Field(min_length=1, max_length=2_000)]
    working_state: Annotated[str, Field(min_length=1)] | None = None
    next_needed: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None


class ActivatedInvestigation(Contract):
    handle: InvestigationHandle
    focus_object_handles: Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]
    question: Annotated[str, Field(min_length=1, max_length=1_000)]
    materiality: Annotated[str, Field(min_length=1)]
    resolution_need: Annotated[str, Field(min_length=1, max_length=2_000)]
    working_state: Annotated[str, Field(min_length=1)] | None = None
    next_needed: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None
    progress_count: Annotated[int, Field(ge=0)] = 0
    no_progress_count: Annotated[int, Field(ge=0)] = 0
    created_at: datetime
    created_evidence_sequence: Annotated[int, Field(ge=1)]
    last_evaluated_evidence_sequence: Annotated[int, Field(ge=1)]
    matching_evidence_handles: Annotated[tuple[RunHandle, ...], Field(min_length=1)]
    activation_routes: Annotated[tuple[InvestigationActivationRoute, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def valid_matches(self) -> "ActivatedInvestigation":
        if any(handle.kind != HandleKind.OBJECT for handle in self.focus_object_handles):
            raise ValueError("investigation focus requires Object handles")
        if len(self.focus_object_handles) != len(set(self.focus_object_handles)):
            raise ValueError("investigation focus Object handles must be unique")
        if len(self.activation_routes) != len(set(self.activation_routes)):
            raise ValueError("investigation activation routes must be unique")
        if len(self.matching_evidence_handles) != len(set(self.matching_evidence_handles)):
            raise ValueError("matching investigation Evidence handles must be unique")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.matching_evidence_handles):
            raise ValueError("investigation matches require Evidence handles")
        if (self.working_state is None) != (self.next_needed is None):
            raise ValueError("investigation working state and next needed must be present together")
        return self


class InvestigationDecision(Contract):
    investigation: InvestigationHandle
    disposition: InvestigationDisposition
    reason: NonEmpty
    evidence_handles: tuple[RunHandle, ...] = ()
    working_state: Annotated[str, Field(min_length=1)] | None = None
    next_needed: Annotated[str, Field(min_length=1, max_length=2_000)] | None = None
    durability: InvestigationDurability | None = None
    represented_by: RunHandle | None = None

    @model_validator(mode="after")
    def evidence_references(self) -> "InvestigationDecision":
        if len(self.evidence_handles) != len(set(self.evidence_handles)):
            raise ValueError("investigation decision Evidence handles must be unique")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.evidence_handles):
            raise ValueError("investigation decisions may reference only Evidence handles")
        if self.disposition == InvestigationDisposition.KEEP_OPEN:
            if self.working_state is None or self.next_needed is None:
                raise ValueError("keep_open requires working state and next needed")
        elif self.working_state is not None or self.next_needed is not None:
            raise ValueError("only keep_open may update investigation working state")
        if self.disposition == InvestigationDisposition.RESOLVED:
            if self.durability == InvestigationDurability.LOCAL_ONLY and self.represented_by:
                raise ValueError("local-only investigation resolution cannot name a Proposition")
            if self.durability is None and self.represented_by is not None:
                raise ValueError("legacy unresolved durability cannot name a Proposition")
            if (
                self.represented_by is not None
                and self.represented_by.kind != HandleKind.PROPOSITION
            ):
                raise ValueError("represented Proposition requires a Proposition handle")
        elif self.durability is not None or self.represented_by is not None:
            raise ValueError("only resolved investigations carry settlement metadata")
        return self


class ContinueInvestigationCall(Contract):
    tool: Literal["continue_investigation"] = "continue_investigation"
    investigation: InvestigationHandle
    reason: NonEmpty
    evidence_handles: tuple[RunHandle, ...] = ()
    working_state: Annotated[str, Field(min_length=1)]
    next_needed: Annotated[str, Field(min_length=1, max_length=2_000)]

    @model_validator(mode="after")
    def valid_evidence(self) -> "ContinueInvestigationCall":
        _validate_investigation_evidence(self.evidence_handles)
        return self

    def decision(self) -> InvestigationDecision:
        return InvestigationDecision(
            investigation=self.investigation,
            disposition=InvestigationDisposition.KEEP_OPEN,
            reason=self.reason,
            evidence_handles=self.evidence_handles,
            working_state=self.working_state,
            next_needed=self.next_needed,
        )


class ResolveInvestigationCall(Contract):
    tool: Literal["resolve_investigation"] = "resolve_investigation"
    investigation: InvestigationHandle
    reason: NonEmpty
    evidence_handles: tuple[RunHandle, ...] = ()
    durability: InvestigationDurability | None = None
    represented_by: RunHandle | None = None

    @model_validator(mode="after")
    def valid_evidence(self) -> "ResolveInvestigationCall":
        _validate_investigation_evidence(self.evidence_handles)
        if self.durability == InvestigationDurability.LOCAL_ONLY and self.represented_by:
            raise ValueError("local-only investigation resolution cannot name a Proposition")
        if self.represented_by is not None and self.represented_by.kind != HandleKind.PROPOSITION:
            raise ValueError("represented Proposition requires a Proposition handle")
        return self

    def decision(self) -> InvestigationDecision:
        return InvestigationDecision(
            investigation=self.investigation,
            disposition=InvestigationDisposition.RESOLVED,
            reason=self.reason,
            evidence_handles=self.evidence_handles,
            durability=self.durability,
            represented_by=self.represented_by,
        )


class RejectInvestigationCall(Contract):
    tool: Literal["reject_investigation"] = "reject_investigation"
    investigation: InvestigationHandle
    reason: NonEmpty
    evidence_handles: tuple[RunHandle, ...] = ()

    @model_validator(mode="after")
    def valid_evidence(self) -> "RejectInvestigationCall":
        _validate_investigation_evidence(self.evidence_handles)
        return self

    def decision(self) -> InvestigationDecision:
        return InvestigationDecision(
            investigation=self.investigation,
            disposition=InvestigationDisposition.REJECTED,
            reason=self.reason,
            evidence_handles=self.evidence_handles,
        )


InvestigationToolCall = Annotated[
    InvestigateCall
    | ContinueInvestigationCall
    | ResolveInvestigationCall
    | RejectInvestigationCall,
    Field(discriminator="tool"),
]


def _validate_investigation_evidence(handles: tuple[RunHandle, ...]) -> None:
    if len(handles) != len(set(handles)):
        raise ValueError("investigation decision Evidence handles must be unique")
    if any(handle.kind != HandleKind.EVIDENCE for handle in handles):
        raise ValueError("investigation decisions may reference only Evidence handles")


class InvestigationEffectReceipt(Contract):
    opened_investigation_ids: tuple[NonEmpty, ...] = ()
    deduplicated_investigation_ids: tuple[NonEmpty, ...] = ()
    kept_open_investigation_ids: tuple[NonEmpty, ...] = ()
    resolved_investigation_ids: tuple[NonEmpty, ...] = ()
    rejected_investigation_ids: tuple[NonEmpty, ...] = ()
    expired_investigation_ids: tuple[NonEmpty, ...] = ()
    open_investigation_backlog: Annotated[int, Field(ge=0)] = 0
    settlements: tuple["InvestigationSettlementReceipt", ...] = ()

    @model_validator(mode="after")
    def has_effect(self) -> "InvestigationEffectReceipt":
        identities = (
            *self.opened_investigation_ids,
            *self.deduplicated_investigation_ids,
            *self.kept_open_investigation_ids,
            *self.resolved_investigation_ids,
            *self.rejected_investigation_ids,
            *self.expired_investigation_ids,
        )
        if len(identities) != len(set(identities)):
            raise ValueError("one investigation may have only one effect in a receipt")
        if self.settlements and tuple(item.investigation_id for item in self.settlements) != tuple(
            self.resolved_investigation_ids
        ):
            raise ValueError("settlement receipts must match resolved investigations in order")
        return self


class InvestigationSettlementReceipt(Contract):
    investigation_id: NonEmpty
    durability: InvestigationDurability
    represented_by_proposition_id: PropositionId | None = None

    @model_validator(mode="after")
    def coherent_settlement(self) -> "InvestigationSettlementReceipt":
        if (
            self.durability == InvestigationDurability.LOCAL_ONLY
            and self.represented_by_proposition_id is not None
        ):
            raise ValueError("local-only settlement cannot name a Proposition")
        return self


class NoChange(Contract):
    reason: NonEmpty


class Abstain(Contract):
    reason: NonEmpty


class AnswerSegment(Contract):
    text: NonEmpty
    factual: bool
    citation_handles: tuple[RunHandle, ...] = ()
    state_entry_version_ids: tuple[NonEmpty, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def factual_segments_are_cited(self) -> "AnswerSegment":
        if len(self.state_entry_version_ids) != len(set(self.state_entry_version_ids)):
            raise ValueError("answer State references must be unique")
        if not self.factual and self.state_entry_version_ids:
            raise ValueError("State-backed answer segments must be factual")
        if self.factual and not self.citation_handles:
            raise ValueError("factual answer segments require issued citation handles")
        if not self.factual and self.citation_handles:
            raise ValueError("non-factual answer segments do not take citations")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.citation_handles):
            raise ValueError("answer citations must be issued Evidence handles")
        return self


class WorkflowControlBinding(Contract):
    """A currently authorized workflow scene, supplied by its native owner."""

    authoring_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_revision: Annotated[int, Field(ge=1)]
    target_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    description: Annotated[str, Field(min_length=1, max_length=2000)]


class WorkflowControlProposal(Contract):
    """Current-message proposal; native receipt custody and review checks remain authoritative."""

    operation: Literal[
        "answer", "revise_case", "revise_method", "approve_trial", "save_method", "cancel"
    ]
    authoring_id: Annotated[str, Field(min_length=1, max_length=200)]
    expected_revision: Annotated[int, Field(ge=1)]
    target_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    passage: Annotated[str, Field(min_length=1, max_length=4000)]


class HumanReplyTarget(Contract):
    """Host-issued question custody, frozen with Ask; never supplied by client prose."""

    kind: Literal["work", "goal_pursuit"]
    record_id: Annotated[str, Field(min_length=1, max_length=200)]
    version: Annotated[int, Field(ge=1)]
    question_key: Annotated[str, Field(min_length=1, max_length=200)]
    question: Annotated[str, Field(min_length=1, max_length=16000)]
    basis_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None


class GoalReplyProposal(Contract):
    pursuit_id: Annotated[str, Field(min_length=1, max_length=200)]
    passage: Annotated[str, Field(min_length=1, max_length=2000)]


class AssignmentQuestionContext(Contract):
    """Authorized saved status for a read-only question about a Work assignment."""

    assignment_id: str
    goal_id: str
    title: str
    status: str
    phase: str
    version: int
    wait_reason: str | None = None
    current_step: str | None = None
    blocker: str | None = None
    next_action: str | None = None
    waiting_for: str | None = None


class RecordCreationProposal(Contract):
    kind: Literal["goal", "workflow"]
    passage: Annotated[str, Field(min_length=1, max_length=4000)]
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)] | None = None
    owner: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    pursue: bool = False

    @model_validator(mode="after")
    def goal_terms(self) -> "RecordCreationProposal":
        if self.kind == "goal" and (
            self.desired_state is None
            or not self.desired_state.strip()
            or self.desired_state not in self.passage
            or (self.owner is not None and self.owner not in self.passage)
        ):
            raise ValueError("A Goal declaration requires the exact stated outcome")
        if self.kind == "workflow" and (
            self.desired_state is not None or self.owner is not None or self.pursue
        ):
            raise ValueError("Only a Goal declaration carries Goal terms")
        return self


class MessageInterpretation(Contract):
    """A proposed interpretation of the current user message, never write authority."""

    report_kind: Literal["none", "update", "correction", "suggestion"] = "none"
    report_passages: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=4000)], ...], Field(max_length=4)
    ] = ()
    action: Literal["pin", "unpin", "refresh_next", "open_goal"] | None = None
    work_outcome: Annotated[str, Field(min_length=1, max_length=2000)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    complete_goal: bool = Field(default=False, exclude_if=lambda value: not value)
    work_passage: Annotated[str, Field(min_length=1, max_length=4000)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    work_kind: (
        Literal["execute", "build_tool", "learn_demonstration", "maintain_outcome"] | None
    ) = Field(default=None, exclude_if=lambda value: value is None)
    work_values: dict[Annotated[str, Field(min_length=1, max_length=200)], JsonValue] = Field(
        default_factory=dict,
        max_length=64,
        exclude_if=lambda value: not value,
    )
    work_control: Literal["cancel", "resume", "reply", "steer"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    work_decision_choice: Literal["approve", "revise"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    goal_reply: GoalReplyProposal | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    work_id: Annotated[str, Field(min_length=1, max_length=200)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    workflow_control: WorkflowControlProposal | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    create_record: RecordCreationProposal | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def coherent(self) -> "MessageInterpretation":
        if self.create_record is not None and (
            self.work_outcome is not None
            or self.work_control is not None
            or self.work_values
            or self.workflow_control is not None
            or self.goal_reply is not None
            or self.report_kind != "none"
            or self.action is not None
        ):
            raise ValueError("A conversation creates one Goal or workflow at a time")
        if self.work_decision_choice is not None and self.work_control != "reply":
            raise ValueError("Only a Work reply proposes a decision choice")
        if self.goal_reply is not None and (
            self.work_control is not None
            or self.work_outcome is not None
            or self.workflow_control is not None
            or self.report_kind != "none"
            or self.action is not None
            or self.work_values
            or self.complete_goal
        ):
            raise ValueError("A Goal answer cannot also issue another operation")
        if self.complete_goal and (self.work_outcome is None or self.work_kind != "execute"):
            raise ValueError("Goal completion requires an explicit execute work instruction")
        if self.workflow_control is not None and (
            self.work_outcome is not None
            or self.work_control is not None
            or self.work_values
            or self.report_kind != "none"
            or self.action is not None
        ):
            raise ValueError(
                "Workflow teaching controls cannot also perform another native operation"
            )
        if self.work_control is not None:
            if (
                self.work_id is None
                or self.work_passage is None
                or self.work_outcome is not None
                or self.work_kind is not None
                or self.work_values
            ):
                raise ValueError(
                    "Work control requires exact work identity and verbatim instruction"
                )
        elif self.work_id is not None:
            raise ValueError("Only work control references an existing work identity")
        elif sum(
            value is not None for value in (self.work_outcome, self.work_passage, self.work_kind)
        ) not in {0, 3}:
            raise ValueError("A work proposal requires outcome, verbatim command and kind")
        if self.work_values and self.work_outcome is None:
            raise ValueError("Only a work proposal can propose typed input values")
        if (
            len(
                json.dumps(
                    self.work_values, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                ).encode()
            )
            > 64000
        ):
            raise ValueError("Proposed work input values exceed the native preparation boundary")
        if (self.report_kind != "none") != bool(self.report_passages):
            raise ValueError("Only a report has verbatim current-message passages")
        return self


class AnswerOutcome(Contract):
    message_interpretation: MessageInterpretation | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_outcome: GoalOutcomeAnswer | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_next: GoalNextAnswer | None = Field(default=None, exclude_if=lambda v: v is None)
    segments: Annotated[tuple[AnswerSegment, ...], Field(min_length=1)]
    coverage_statement: NonEmpty
    goal_gap: GoalGapAnswerDetails | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_gap_rejection: GoalGapRejection | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class NoChangeCall(Contract):
    tool: Literal["no_change"] = "no_change"
    reason: NonEmpty

    def outcome(self) -> NoChange:
        return NoChange(reason=self.reason)


class AbstainCall(Contract):
    tool: Literal["abstain"] = "abstain"
    reason: NonEmpty

    def outcome(self) -> Abstain:
        return Abstain(reason=self.reason)


class AnswerCall(Contract):
    message_interpretation: MessageInterpretation | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_outcome: GoalOutcomeAnswer | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_next: GoalNextAnswer | None = Field(default=None, exclude_if=lambda v: v is None)
    tool: Literal["answer"] = "answer"
    segments: Annotated[tuple[AnswerSegment, ...], Field(min_length=1)]
    coverage_statement: NonEmpty
    goal_gap: GoalGapAnswerDetails | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_gap_rejection: GoalGapRejection | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    def outcome(self) -> AnswerOutcome:
        return AnswerOutcome(
            message_interpretation=self.message_interpretation,
            segments=self.segments,
            coverage_statement=self.coverage_statement,
            goal_next=self.goal_next,
            goal_outcome=self.goal_outcome,
            goal_gap=self.goal_gap,
            goal_gap_rejection=self.goal_gap_rejection,
        )


class StateCoherenceFinding(Contract):
    # Absent fields remain readable in historical receipts; current admission requires all three.
    change_required: Annotated[str, Field(min_length=1, max_length=1000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    preserve_supported: Annotated[str, Field(min_length=1, max_length=1000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    uncertainty: Annotated[str, Field(min_length=1, max_length=1000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    entry: ObjectLocalStateEntryHandle
    verdict: Literal["compatible", "stale", "uncertain"]
    reason: Annotated[str, Field(min_length=1, max_length=1000)]
    evidence_handles: Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]


class StateCoherenceReviewCall(Contract):
    tool: Literal["review_state_coherence"] = "review_state_coherence"
    findings: Annotated[tuple[StateCoherenceFinding, ...], Field(min_length=1)]


SemanticCall = Annotated[
    SearchCall
    | RememberCall
    | ReplaceCall
    | SameAsCall
    | RetireCall
    | UpdateObjectStateCall
    | GoalUpdateCall
    | GoalLookupCall
    | InvestigateCall
    | ContinueInvestigationCall
    | ResolveInvestigationCall
    | RejectInvestigationCall
    | NoChangeCall
    | AbstainCall
    | AnswerCall
    | StateCoherenceReviewCall,
    Field(discriminator="tool"),
]


class StateCoherenceReview(Contract):
    prior_findings: tuple[StateCoherenceFinding, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    proposed_calls: Annotated[tuple[SemanticCall, ...], Field(min_length=1)]
    required_entries: Annotated[tuple[ObjectLocalStateEntryHandle, ...], Field(min_length=1)]


class ProtocolIssue(Contract):
    code: Annotated[str, Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9_.:-]+$")]


class SemanticIssue(Contract):
    code: Annotated[str, Field(min_length=1, pattern=r"^[^\r\n;]+$")]


class FrozenSemanticCall(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    tool: SemanticToolName
    call_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class AnswerSupportRepair(Contract):
    segment_ordinal: Annotated[int, Field(ge=1)]
    state_entry_version_id: NonEmpty
    missing_citation_handles: tuple[RunHandle, ...]


class SemanticRepairScope(Contract):
    original_ordinals: Annotated[tuple[Annotated[int, Field(ge=1)], ...], Field(min_length=1)]
    invalid_calls: Annotated[tuple[SemanticCall, ...], Field(min_length=1)]
    issues: Annotated[tuple[SemanticIssue, ...], Field(min_length=1, max_length=4)]
    coherence_findings: tuple[StateCoherenceFinding, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    frozen_siblings: tuple[FrozenSemanticCall, ...] = ()
    allowed_replacement_tools: Annotated[tuple[SemanticToolName, ...], Field(min_length=1)]
    answer_support_repairs: tuple[AnswerSupportRepair, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def coherent_scope(self) -> "SemanticRepairScope":
        if tuple(sorted(set(self.original_ordinals))) != self.original_ordinals:
            raise ValueError("repair ordinals must be sorted and unique")
        if len(self.original_ordinals) != len(self.invalid_calls):
            raise ValueError("repair ordinals must exactly cover invalid calls")
        if len(self.frozen_siblings) != len({item.ordinal for item in self.frozen_siblings}):
            raise ValueError("frozen sibling ordinals must be unique")
        if set(self.original_ordinals) & {item.ordinal for item in self.frozen_siblings}:
            raise ValueError("repair scope and frozen siblings must be disjoint")
        if len(self.allowed_replacement_tools) != len(set(self.allowed_replacement_tools)):
            raise ValueError("repair replacement tools must be unique")
        return self


class DossierSourceGroup(Contract):
    source_handle: RunHandle
    evidence_handles: Annotated[tuple[RunHandle, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def typed_unique_handles(self) -> "DossierSourceGroup":
        if self.source_handle.kind != HandleKind.SOURCE_INSTANCE:
            raise ValueError("dossier source group requires a source handle")
        if len(self.evidence_handles) != len(set(self.evidence_handles)):
            raise ValueError("dossier source group Evidence handles must be unique")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.evidence_handles):
            raise ValueError("dossier source group requires Evidence handles")
        return self


class ObjectDossier(Contract):
    object_handle: RunHandle
    current_proposition_handles: tuple[RunHandle, ...] = ()
    historical_proposition_handles: tuple[RunHandle, ...] = ()
    lifecycle_target_handles: tuple[RunHandle, ...] = ()
    trigger_evidence_handles: tuple[RunHandle, ...] = ()
    relevant_evidence_handles: tuple[RunHandle, ...] = ()
    source_groups: tuple[DossierSourceGroup, ...] = ()
    investigation_handles: tuple[InvestigationHandle, ...] = ()

    @model_validator(mode="after")
    def typed_unique_handles(self) -> "ObjectDossier":
        if self.object_handle.kind != HandleKind.OBJECT:
            raise ValueError("Object dossier requires an Object handle")
        for handles, kind, label in (
            (self.current_proposition_handles, HandleKind.PROPOSITION, "current Proposition"),
            (
                self.historical_proposition_handles,
                HandleKind.PROPOSITION,
                "historical Proposition",
            ),
            (self.lifecycle_target_handles, HandleKind.PROPOSITION, "lifecycle target"),
            (self.trigger_evidence_handles, HandleKind.EVIDENCE, "trigger Evidence"),
            (self.relevant_evidence_handles, HandleKind.EVIDENCE, "relevant Evidence"),
        ):
            if len(handles) != len(set(handles)):
                raise ValueError(f"Object dossier {label} handles must be unique")
            if any(handle.kind != kind for handle in handles):
                raise ValueError(f"Object dossier {label} handles have the wrong kind")
        if len(self.investigation_handles) != len(set(self.investigation_handles)):
            raise ValueError("Object dossier Investigation handles must be unique")
        if len(self.source_groups) != len({group.source_handle for group in self.source_groups}):
            raise ValueError("Object dossier source groups must be unique")
        return self


class HistoricalObjectStateContext(Contract):
    """One evaluator-supplied prior State interpretation; never current truth or Evidence."""

    state_version: Annotated[int, Field(ge=1)]
    summary: Annotated[str, Field(min_length=1)]


class ObjectLocalStateEntryContext(Contract):
    """One visible active State entry addressable by a model delta."""

    entry: ObjectLocalStateEntryHandle
    presentation: Literal["detailed", "catalog"] = "detailed"
    dimension: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    lifecycle: ObjectLocalStateLifecycle = ObjectLocalStateLifecycle.CONTINUOUS
    statement: Annotated[str, Field(min_length=1)]
    entry_version_id: NonEmpty | None = None
    capability: CapabilityAssessment | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    formation_mode: Literal["observed", "synthesized"] = "observed"
    learning_receipt_digest: Digest | None = None
    effective_at: datetime | None = None
    basis_quality_flags: tuple[NonEmpty, ...] = ()
    support_evidence_count: Annotated[int, Field(ge=1, le=MAX_SYNTHESIZED_STATE_EVIDENCE)] = 1
    supporting_evidence_handles: tuple[RunHandle, ...] = ()
    corroborating_evidence_handles: tuple[RunHandle, ...] = ()

    grounded_object_handles: tuple[RunHandle, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    contextual_object_handles: tuple[RunHandle, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def coherent_lineage(self) -> "ObjectLocalStateEntryContext":
        if self.capability is not None and self.formation_mode != "synthesized":
            raise ValueError("capability assessments require synthesized State")
        if (
            self.formation_mode == "observed"
            and self.support_evidence_count > MAX_OBJECT_STATE_ESTABLISHING_EVIDENCE
        ):
            raise ValueError("observed State support exceeds its Evidence capacity")
        if any(handle.kind != HandleKind.OBJECT for handle in self.grounded_object_handles):
            raise ValueError("State grounded links require Object handles")
        if len(self.grounded_object_handles) != len(set(self.grounded_object_handles)):
            raise ValueError("State grounded Object handles must be unique")
        if any(handle.kind != HandleKind.OBJECT for handle in self.contextual_object_handles):
            raise ValueError("State contextual links require Object handles")
        if len(self.contextual_object_handles) != len(set(self.contextual_object_handles)):
            raise ValueError("State contextual Object handles must be unique")
        if self.formation_mode == "synthesized":
            if self.entry_version_id is None or self.learning_receipt_digest is None:
                raise ValueError("synthesized State context requires exact Learning lineage")
        elif self.learning_receipt_digest is not None:
            raise ValueError("observed State context cannot carry a Learning receipt")
        if self.basis_quality_flags != tuple(sorted(set(self.basis_quality_flags))):
            raise ValueError("State-entry basis quality flags must be unique and ordered")
        for label, handles in (
            ("support", self.supporting_evidence_handles),
            ("corroboration", self.corroborating_evidence_handles),
        ):
            if any(handle.kind != HandleKind.EVIDENCE for handle in handles):
                raise ValueError(f"State-entry {label} requires Evidence handles")
            if len(handles) != len(set(handles)):
                raise ValueError(f"State-entry {label} handles must be unique")
        if set(self.supporting_evidence_handles) & set(self.corroborating_evidence_handles):
            raise ValueError("State-entry support and corroboration must remain separate")
        if self.supporting_evidence_handles and (
            len(self.supporting_evidence_handles) != self.support_evidence_count
        ):
            raise ValueError("State-entry support count must match visible support handles")
        return self


_STATE_CONTEXT_ENTRIES = TypeAdapter(tuple[ObjectLocalStateEntryContext, ...])
_STATE_CONTEXT_HISTORY = TypeAdapter(tuple[HistoricalObjectStateContext, ...])


class ObjectLocalStateContext(Contract):
    """Primary current semantic context for one issued Object; never source evidence."""

    object_handle: RunHandle
    representative_object_handle: RunHandle | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    write_scope: ObjectLocalStateWriteScope = "direct"
    entries: tuple[ObjectLocalStateEntryContext, ...] = ()
    state_entry_count: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    legacy_orientation: Annotated[str, Field(min_length=1)] | None = None
    historical_states: Annotated[tuple[HistoricalObjectStateContext, ...], Field(max_length=8)] = ()

    @model_validator(mode="before")
    @classmethod
    def read_legacy_summary_context(cls, value: Any) -> Any:
        """Read frozen v24 request artifacts without making summaries writable again."""

        if isinstance(value, dict) and "summary" in value:
            if "legacy_orientation" in value:
                raise ValueError("legacy State context cannot provide two orientations")
            value = dict(value)
            value["legacy_orientation"] = value.pop("summary")
        return value

    @field_validator("entries", "historical_states", mode="before")
    @classmethod
    def read_json_sequences(cls, value: Any, info: ValidationInfo) -> Any:
        # The retained model-before reader receives Python containers even for
        # JSON input. Validate nested arrays/enums on their strict JSON readers;
        # Python input still requires tuples, and field errors keep their paths.
        if info.mode == "json" and isinstance(value, list):
            adapter = (
                _STATE_CONTEXT_ENTRIES if info.field_name == "entries" else _STATE_CONTEXT_HISTORY
            )
            return adapter.validate_json(json.dumps(value))
        return value

    @model_validator(mode="after")
    def object_target(self) -> "ObjectLocalStateContext":
        if self.object_handle.kind != HandleKind.OBJECT:
            raise ValueError("Object-local state context requires an Object handle")
        if (
            self.representative_object_handle is not None
            and self.representative_object_handle.kind != HandleKind.OBJECT
        ):
            raise ValueError("State identity representative requires an Object handle")
        if (
            not self.entries and self.legacy_orientation is None
            and self.representative_object_handle is None
            and self.write_scope == "direct"
            and self.state_entry_count is None
        ):
            raise ValueError("Object-local state context requires entries or legacy orientation")
        if self.entries and self.legacy_orientation is not None:
            raise ValueError("entry State and legacy orientation cannot share one current context")
        entry_tokens = tuple(item.entry.token for item in self.entries)
        if self.state_entry_count is not None and self.state_entry_count < len(self.entries):
            raise ValueError("selected State entries exceed the readable current State")
        if len(entry_tokens) != len(set(entry_tokens)):
            raise ValueError("Object-local State entry handles must be unique")
        versions = tuple(item.state_version for item in self.historical_states)
        if versions != tuple(sorted(set(versions))):
            raise ValueError("historical Object States must have unique ascending versions")
        return self


class AnswerCitation(Contract):
    """Trusted binding from one issued answer handle to canonical Evidence."""

    handle: RunHandle
    evidence_id: EvidenceId

    @model_validator(mode="after")
    def evidence_handle(self) -> "AnswerCitation":
        if self.handle.kind != HandleKind.EVIDENCE:
            raise ValueError("answer citation bindings require Evidence handles")
        return self


class AnswerSearchCoverage(Contract):
    """Trusted Search limitations retained with a terminal question answer."""

    had_visible_matches: bool = False
    unavailable_pathways: tuple[NonEmpty, ...] = ()
    omissions: tuple[NonEmpty, ...] = ()
    truncated: bool = False


TerminalOutcome = NoChange | Abstain | AnswerOutcome


class SemanticSearchRequest(Contract):
    """The natural-language Search request without trusted execution metadata."""

    questions: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=1_000)], ...],
        Field(min_length=1, max_length=4),
    ]

    @model_validator(mode="after")
    def bounded_unique_questions(self) -> "SemanticSearchRequest":
        normalized = tuple(" ".join(item.casefold().split()) for item in self.questions)
        if len(normalized) != len(set(normalized)):
            raise ValueError("Semantic Search questions must be unique after normalization")
        if sum(len(item) for item in self.questions) > 4_000:
            raise ValueError("Semantic Search question character budget exceeded")
        return self


class SemanticSearchContext(Contract):
    """New canonical records issued by one Search, excluding already visible records."""

    resolved_objects: tuple[ContextObject, ...] = ()
    source_context: tuple[ContextSource, ...] = ()
    current_propositions: tuple[ContextProposition, ...] = ()
    historical_predecessors: tuple[ContextProposition, ...] = ()
    directly_affected_propositions: tuple[ContextProposition, ...] = ()
    evidence_candidates: tuple[RunHandle, ...] = ()
    counterevidence_candidates: tuple[RunHandle, ...] = ()
    visible_evidence: tuple[ContextEvidence, ...] = ()

    @property
    def propositions(self) -> tuple[ContextProposition, ...]:
        result: dict[RunHandle, ContextProposition] = {}
        for item in (
            *self.current_propositions,
            *self.historical_predecessors,
            *self.directly_affected_propositions,
        ):
            existing = result.get(item.handle)
            if existing is not None and existing != item:
                raise ValueError("Search delta contains conflicting Proposition records")
            result[item.handle] = item
        return tuple(result.values())

    @property
    def evidence(self) -> tuple[ContextEvidence, ...]:
        return self.visible_evidence

    @property
    def objects(self) -> tuple[ContextObject, ...]:
        return self.resolved_objects


class SemanticInformationNeed(Contract):
    ordinal: Annotated[int, Field(ge=1, le=4)]
    question: NonEmpty
    relevant_handles: tuple[RunHandle, ...] = ()
    programs_attempted: Annotated[int, Field(ge=0, le=24)]
    unavailable_pathways: tuple[NonEmpty, ...] = ()
    omissions: tuple[NonEmpty, ...] = ()
    truncated: bool = False

    @model_validator(mode="after")
    def valid_handles(self) -> "SemanticInformationNeed":
        for handle in self.relevant_handles:
            if handle.kind not in (HandleKind.EVIDENCE, HandleKind.PROPOSITION):
                raise ValueError(
                    "Semantic information needs may reference only Evidence or Propositions"
                )
        if len(self.relevant_handles) != len(set(self.relevant_handles)):
            raise ValueError("Semantic information-need handles must be unique")
        return self


class SemanticSearchResult(Contract):
    """Compact, cumulative-safe provider view of one trusted canonical Search result."""

    ordinal: Annotated[int, Field(ge=1)]
    request: SemanticSearchRequest
    results: SemanticSearchContext
    information_needs: Annotated[
        tuple[SemanticInformationNeed, ...], Field(min_length=1, max_length=4)
    ]
    result_count: Annotated[int, Field(ge=0)]
    new_result_count: Annotated[int, Field(ge=0)]
    searched_source_handles: tuple[RunHandle, ...] = ()
    omissions: tuple[NonEmpty, ...] = ()
    truncated: bool = False

    @model_validator(mode="after")
    def coherent_result(self) -> "SemanticSearchResult":
        if tuple(item.ordinal for item in self.information_needs) != tuple(
            range(1, len(self.information_needs) + 1)
        ):
            raise ValueError("Semantic information-need ordinals must be contiguous")
        if tuple(item.question for item in self.information_needs) != self.request.questions:
            raise ValueError("Semantic information needs must mirror Search questions")
        for handle in self.searched_source_handles:
            if handle.kind != HandleKind.SOURCE_INSTANCE:
                raise ValueError("searched sources must use source handles")
        if len(self.searched_source_handles) != len(set(self.searched_source_handles)):
            raise ValueError("searched source handles must be unique")
        return self


class SemanticSignalType(Contract):
    signal_type: NonEmpty
    description: Annotated[str, Field(min_length=1, max_length=1_000)]
    epistemic_ceiling: Literal["attributed_report", "governing_fact"]


class QuestionStateDiscoveryLead(Contract):
    """An authorized omitted question and exact originals, never a learned answer."""

    entry_version_id: NonEmpty
    question: NonEmpty
    original_references: Annotated[tuple[RunHandle, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def evidence_references(self) -> "QuestionStateDiscoveryLead":
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.original_references):
            raise ValueError("State discovery leads require Evidence references")
        if len(set(self.original_references)) != len(self.original_references):
            raise ValueError("State discovery lead Evidence references must be unique")
        return self


class SavedGoalRecord(Contract):
    """A freshly authorized saved judgment, never original company Evidence."""

    kind: Literal["assessment", "next"]
    record_id: NonEmpty
    freshness: Literal["current", "stale", "historical"]
    text: NonEmpty


class SavedGoalContext(Contract):
    """Read-only orientation pinned to one selected Goal and exact saved records."""

    goal_id: NonEmpty
    goal_version_id: NonEmpty
    records: Annotated[tuple[SavedGoalRecord, ...], Field(max_length=2)] = ()
    not_supplied: Annotated[
        tuple[Literal["assessment", "next"], ...], Field(max_length=2)
    ] = ()

    @model_validator(mode="after")
    def coherent_records(self) -> "SavedGoalContext":
        kinds = tuple(record.kind for record in self.records)
        if len(set(kinds)) != len(kinds) or len(set(self.not_supplied)) != len(self.not_supplied):
            raise ValueError("Saved Goal records and missing kinds must be unique")
        if set(kinds) & set(self.not_supplied) or set(kinds) | set(self.not_supplied) != {
            "assessment", "next"
        }:
            raise ValueError("Saved Goal coverage must identify each supplied or missing kind")
        return self


class SemanticTurnRequest(Contract):
    # Versioned product authoring contract. Frozen older questions keep their wire.
    question_findings: bool = Field(default=False, exclude_if=lambda value: not value)
    question_state_answers: bool = Field(default=False, exclude_if=lambda value: not value)
    question_state_composition: bool = Field(default=False, exclude_if=lambda value: not value)
    pursuit_allowance: PursuitAllowanceView | None = Field(default=None, exclude_if=lambda v: v is None)
    question_user_message: str | None = Field(default=None, exclude_if=lambda v: v is None)
    question_reply_target: HumanReplyTarget | None = Field(default=None, exclude_if=lambda v: v is None)
    question_work_available: bool = Field(default=False, exclude_if=lambda v: not v)
    question_work_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    question_assignment_context: AssignmentQuestionContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    question_workflow_controls: tuple[WorkflowControlBinding, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    capability_context: tuple[CapabilityView, ...] = Field(default=(), exclude_if=lambda v: not v)
    question_state_entry_version_ids: tuple[str, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    max_input_characters: int | None = Field(default=None, exclude_if=lambda v: v is None)
    search_max_results: int | None = Field(default=None, exclude_if=lambda v: v is None)
    search_max_characters: int | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_outcome_context: GoalOutcomeContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_feedback_context: GoalFeedbackContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_saved_context: SavedGoalContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_assessment_context: GoalAssessmentContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_next_context: GoalNextContext | None = Field(default=None, exclude_if=lambda v: v is None)
    allow_goal_gap: bool = Field(default=False, exclude_if=lambda v: not v)
    prompt_version: NonEmpty | None = Field(default=None, exclude=True)
    protocol_version: NonEmpty = Field(default="capability-calls-v38", exclude=True)
    provider_attempt_number: Annotated[int, Field(ge=1)] | None = Field(default=None, exclude=True)
    mode: RunMode
    phase: SemanticPhase
    capabilities: frozenset[RunCapability]
    instructions: NonEmpty
    context: ContextBundle
    model_evidence_handles: tuple[RunHandle, ...]
    signal_type_catalog_version: NonEmpty | None = None
    signal_types: tuple[SemanticSignalType, ...] = ()
    prior_searches: tuple[SemanticSearchRequest, ...] = ()
    search_results: tuple[SemanticSearchResult, ...] = ()
    mutable_proposition_handles: tuple[RunHandle, ...] = ()
    corroboration_proposition_handles: tuple[RunHandle, ...] = ()
    activated_investigations: tuple[ActivatedInvestigation, ...] = ()
    question_uncertainties: tuple[QuestionUncertainty, ...] = ()
    state_discovery_omissions: tuple[NonEmpty, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    state_discovery_leads: tuple[QuestionStateDiscoveryLead, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    state_entry_priority: tuple[NonEmpty, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    question_state_selection_truncated: bool = Field(
        default=False, exclude_if=lambda value: not value
    )
    allowed_tools: Annotated[tuple[SemanticToolName, ...], Field(min_length=1)]
    protocol_issues: tuple[ProtocolIssue, ...] = ()
    coherence_review: StateCoherenceReview | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    repair_scope: SemanticRepairScope | None = None
    object_dossiers: tuple[ObjectDossier, ...] = ()
    unresolved_evidence_handles: tuple[RunHandle, ...] = ()
    goals: tuple[GoalContext, ...] = Field(default=(), exclude_if=lambda v: not v)
    goal_catalog_complete: bool = Field(default=False, exclude_if=lambda v: not v)
    goal_lookup_results: tuple[dict[str, Any], ...] = Field(default=(), exclude_if=lambda v: not v)
    goal_contract_version: str | None = Field(default=None, exclude_if=lambda v: v is None)
    object_local_states: tuple[ObjectLocalStateContext, ...] = ()
    object_state_target_handles: tuple[RunHandle, ...] = ()
    company_state_fallback_handle: RunHandle | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    required_state_review_entry_handles: tuple[ObjectLocalStateEntryHandle, ...] = ()
    max_new_investigations_per_run: Annotated[int, Field(ge=0, le=8)] = Field(
        default=8, exclude=True
    )
    remaining_new_investigations: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    max_questions_per_search: Annotated[int, Field(ge=1, le=4)] = 4
    remaining_search_rounds: Annotated[int, Field(ge=0, le=4)]

    @field_serializer("capabilities", when_used="json")
    def serialize_capabilities(
        self, capabilities: frozenset[RunCapability]
    ) -> tuple[RunCapability, ...]:
        return tuple(sorted(capabilities, key=lambda capability: capability.value))

    @model_validator(mode="after")
    def coherent_turn(self) -> "SemanticTurnRequest":
        if (
            SemanticToolName.UPDATE_GOAL in self.allowed_tools
            and RunCapability.GOAL not in self.capabilities
        ):
            raise ValueError("Goal mutation requires Goal capability")
        if self.mode == RunMode.QUESTION and RunCapability.GOAL in self.capabilities:
            raise ValueError("question turns cannot mutate Goals")
        if self.coherence_review is not None:
            if self.mode == RunMode.QUESTION or self.allowed_tools != (
                SemanticToolName.REVIEW_STATE_COHERENCE,
            ):
                raise ValueError("coherence review is read-only State assessment")
        elif SemanticToolName.REVIEW_STATE_COHERENCE in self.allowed_tools:
            raise ValueError("coherence tool requires a frozen proposal")
        if self.company_state_fallback_handle is not None:
            owner = next(
                (
                    o
                    for o in self.context.resolved_objects
                    if o.handle == self.company_state_fallback_handle
                ),
                None,
            )
            if (
                owner is None
                or owner.kind != "organization"
                or owner.handle not in self.object_state_target_handles
            ):
                raise ValueError("company State fallback must be an issued writable organization")
        expected = {
            RunMode.ASSIMILATE: BootstrapMode.ASSIMILATION,
            RunMode.RECONCILE: BootstrapMode.RECONCILIATION,
            RunMode.QUESTION: BootstrapMode.ANSWER,
        }[self.mode]
        if self.context.mode != expected:
            raise ValueError("Semantic mode and Retrieval bootstrap mode must match")
        if self.question_findings and (
            self.mode != RunMode.QUESTION or self.max_input_characters is None
        ):
            raise ValueError("qualified findings require a bounded question turn")
        if self.question_state_answers and not self.question_findings:
            raise ValueError("State answer assembly requires the bounded finding contract")
        if self.question_state_composition and not self.question_state_answers:
            raise ValueError("State composition requires bounded State answer assembly")
        if self.prior_searches != tuple(item.request for item in self.search_results):
            raise ValueError("prior Search requests must match supplied Search results")
        if tuple(item.ordinal for item in self.search_results) != tuple(
            range(1, len(self.search_results) + 1)
        ):
            raise ValueError("Semantic Search result ordinals must be contiguous")
        signal_types = tuple(item.signal_type for item in self.signal_types)
        if signal_types != tuple(sorted(set(signal_types))):
            raise ValueError("Semantic signal types must be unique and ordered")
        if bool(self.signal_types) != (self.signal_type_catalog_version is not None):
            raise ValueError(
                "Semantic signal types and their catalog version must be supplied together"
            )
        if self.mode == RunMode.QUESTION and RunCapability.MEMORY_EDIT in self.capabilities:
            raise ValueError("question turns cannot receive memory_edit capability")
        if self.mode == RunMode.QUESTION and RunCapability.OBJECT_STATE in self.capabilities:
            raise ValueError("question turns cannot receive object_state capability")
        if self.mode == RunMode.QUESTION and (
            self.mutable_proposition_handles or self.corroboration_proposition_handles
        ):
            raise ValueError("question turns cannot receive Proposition action handles")
        if self.mode != RunMode.QUESTION and self.question_uncertainties:
            raise ValueError("read-only uncertainty context is question-only")
        if self.mode != RunMode.ASSIMILATE and self.activated_investigations:
            raise ValueError("only assimilation turns may receive activated investigations")
        if self.mode == RunMode.QUESTION and (
            self.object_state_target_handles or self.required_state_review_entry_handles
        ):
            raise ValueError(
                "question turns cannot receive Object-state mutation or review targets"
            )
        if len(self.allowed_tools) != len(set(self.allowed_tools)):
            raise ValueError("allowed Semantic tools must be unique")
        if self.phase == SemanticPhase.PROTOCOL_CORRECTION and not self.protocol_issues:
            raise ValueError("protocol correction requires safe issue codes")
        if self.phase != SemanticPhase.PROTOCOL_CORRECTION and self.protocol_issues:
            raise ValueError("protocol issue codes are correction-only")
        if self.phase == SemanticPhase.SEMANTIC_REPAIR and self.repair_scope is None:
            raise ValueError("semantic repair requires a frozen repair scope")
        if self.phase != SemanticPhase.SEMANTIC_REPAIR and self.repair_scope is not None:
            raise ValueError("repair scope is semantic-repair-only")
        if self.repair_scope is not None and set(self.allowed_tools) != set(
            self.repair_scope.allowed_replacement_tools
        ):
            raise ValueError("semantic repair tools must match the frozen repair scope")
        if SemanticToolName.SEARCH_MEMORY in self.allowed_tools:
            if RunCapability.SEARCH not in self.capabilities:
                raise ValueError("Search tool requires search capability")
            if self.remaining_search_rounds == 0:
                raise ValueError("Search cannot be allowed with no remaining rounds")
        elif self.remaining_search_rounds and self.phase == SemanticPhase.INVESTIGATION:
            raise ValueError("remaining Search rounds require the Search tool")
        if (
            SemanticToolName.REPLACE in self.allowed_tools
            or SemanticToolName.RETIRE in self.allowed_tools
        ) and not self.mutable_proposition_handles:
            raise ValueError("lifecycle tools require issued mutable Proposition handles")
        if (
            SemanticToolName.SAME_AS in self.allowed_tools
            and not self.corroboration_proposition_handles
        ):
            raise ValueError("same_as requires issued corroboration handles")
        if (
            SemanticToolName.UPDATE_OBJECT_STATE in self.allowed_tools
            and not self.object_state_target_handles
        ):
            raise ValueError("Object-state updates require issued target handles")
        memory_tools = {
            SemanticToolName.REMEMBER,
            SemanticToolName.REPLACE,
            SemanticToolName.SAME_AS,
            SemanticToolName.RETIRE,
        }
        if (
            set(self.allowed_tools) & memory_tools
            and RunCapability.MEMORY_EDIT not in self.capabilities
        ):
            raise ValueError("Proposition tools require memory_edit capability")
        if (
            SemanticToolName.UPDATE_OBJECT_STATE in self.allowed_tools
            and not {
                RunCapability.MEMORY_EDIT,
                RunCapability.OBJECT_STATE,
            }
            & self.capabilities
        ):
            raise ValueError("Object-state tool requires an Object-state write capability")
        investigation_progress_tools = {
            SemanticToolName.CONTINUE_INVESTIGATION,
            SemanticToolName.RESOLVE_INVESTIGATION,
            SemanticToolName.REJECT_INVESTIGATION,
        }
        investigation_tools = investigation_progress_tools | {SemanticToolName.OPEN_INVESTIGATION}
        if (
            set(self.allowed_tools) & investigation_tools
            and not {
                RunCapability.MEMORY_EDIT,
                RunCapability.OBJECT_STATE,
            }
            & self.capabilities
        ):
            raise ValueError("Investigation tools require a persistent write capability")
        if (
            set(self.allowed_tools) & investigation_progress_tools
            and not self.activated_investigations
        ):
            raise ValueError("Investigation progress tools require activated Investigations")
        investigation_tokens = [item.handle.token for item in self.activated_investigations]
        if len(investigation_tokens) != len(set(investigation_tokens)):
            raise ValueError("activated investigation handles must be unique")
        trigger_handles = set(self.context.trigger.evidence_handles)
        if any(
            not set(item.matching_evidence_handles) <= trigger_handles
            for item in self.activated_investigations
        ):
            raise ValueError("investigation activation may cite only trigger Evidence")
        if len(self.mutable_proposition_handles) != len(set(self.mutable_proposition_handles)):
            raise ValueError("mutable Proposition handles must be unique")
        if len(self.corroboration_proposition_handles) != len(
            set(self.corroboration_proposition_handles)
        ):
            raise ValueError("corroboration Proposition handles must be unique")
        objects = {item.handle: item for item in self.context.resolved_objects}
        sources = {item.handle: item for item in self.context.source_context}
        evidence = {item.handle: item for item in self.context.visible_evidence}
        propositions = {item.handle: item for item in self.context.propositions}
        for result in self.search_results:
            _merge_semantic_records(objects, result.results.resolved_objects, "Object")
            _merge_semantic_records(sources, result.results.source_context, "source")
            _merge_semantic_evidence(evidence, result.results.visible_evidence)
            _merge_semantic_records(propositions, result.results.propositions, "Proposition")
            if any(item.source_handle not in sources for item in result.results.visible_evidence):
                raise ValueError("Search-delta Evidence references an unissued source")
            if any(
                not set(item.context_object_handles) <= set(objects)
                for item in result.results.visible_evidence
            ):
                raise ValueError("Search-delta Evidence references an unissued bound Object")
            if any(
                item.author_object_handle is not None and item.author_object_handle not in objects
                for item in result.results.visible_evidence
            ):
                raise ValueError("Search-delta Evidence references an unissued author")
            for item in result.results.propositions:
                if not set(item.object_handles) <= set(objects):
                    raise ValueError("Search-delta Proposition references an unissued Object")
                linked = {
                    *item.basis_evidence_handles,
                    *item.visible_corroborating_evidence_handles,
                    *item.retirement_evidence_handles,
                }
                if not linked <= set(evidence):
                    raise ValueError("Search-delta Proposition references unissued Evidence")
                if (
                    item.superseded_by_handle is not None
                    and item.superseded_by_handle not in propositions
                ):
                    raise ValueError("Search-delta Proposition references an unissued successor")
        if any(
            not set(item.focus_object_handles) <= set(objects)
            for item in self.activated_investigations
        ):
            raise ValueError("activated Investigation focus references an unissued Object")
            if not set(result.results.evidence_candidates) <= set(evidence):
                raise ValueError("Search-delta retrieved Evidence is not issued Evidence")
            if not set(result.results.counterevidence_candidates) <= set(evidence):
                raise ValueError("Search-delta counterevidence is not issued Evidence")
            if not set(result.searched_source_handles) <= set(sources):
                raise ValueError("Search-delta coverage references an unissued source")
            issued_candidates = {*evidence, *propositions}
            if any(
                handle not in issued_candidates
                for need in result.information_needs
                for handle in need.relevant_handles
            ):
                raise ValueError("Semantic information need references an unissued candidate")
        if len(self.model_evidence_handles) != len(set(self.model_evidence_handles)):
            raise ValueError("model-visible Evidence handles must be unique")
        if any(handle.kind != HandleKind.EVIDENCE for handle in self.model_evidence_handles):
            raise ValueError("model-visible Evidence handles must be Evidence handles")
        if not set(self.model_evidence_handles) <= set(evidence):
            raise ValueError("model-visible Evidence must be present in trusted context")
        required_model_evidence = {
            *self.context.trigger.evidence_handles,
            *(
                ()
                if self.context.trigger.previous_evidence_handle is None
                else (self.context.trigger.previous_evidence_handle,)
            ),
            *(
                item.handle
                for result in self.search_results
                for item in result.results.visible_evidence
            ),
        }
        if not required_model_evidence <= set(self.model_evidence_handles):
            raise ValueError("trigger and Search Evidence must be model-visible")
        for label, handles in (
            ("mutable", self.mutable_proposition_handles),
            ("corroboration", self.corroboration_proposition_handles),
        ):
            for handle in handles:
                if handle.kind != HandleKind.PROPOSITION:
                    raise ValueError(f"{label} targets must be Proposition handles")
                proposition = propositions.get(handle)
                if proposition is None or not proposition.is_current:
                    raise ValueError(f"{label} targets must be issued current Propositions")
        if not set(self.mutable_proposition_handles) <= set(self.corroboration_proposition_handles):
            raise ValueError("lifecycle targets must also be eligible corroboration targets")
        if self.mode == RunMode.RECONCILE:
            direct = {
                item.handle
                for item in self.context.directly_affected_propositions
                if item.is_current
            }
            if not set(self.mutable_proposition_handles) <= direct:
                raise ValueError("reconciliation mutation authority must be directly affected")
        issued_objects = set(objects)
        if len(self.object_state_target_handles) != len(set(self.object_state_target_handles)):
            raise ValueError("Object-local state target handles must be unique")
        if any(handle.kind != HandleKind.OBJECT for handle in self.object_state_target_handles):
            raise ValueError("Object-local state targets must be Object handles")
        if not set(self.object_state_target_handles) <= issued_objects:
            raise ValueError("Object-local state target is not an issued Object")
        state_objects = tuple(item.object_handle for item in self.object_local_states)
        if len(state_objects) != len(set(state_objects)):
            raise ValueError("Object-local state contexts must be unique")
        if self.mode != RunMode.QUESTION and not set(state_objects) <= issued_objects:
            raise ValueError("Object-local state context is not an issued Object")
        state_entry_tokens = tuple(
            entry.entry.token
            for state_context in self.object_local_states
            for entry in state_context.entries
        )
        if len(state_entry_tokens) != len(set(state_entry_tokens)):
            raise ValueError("State-entry handles must be unique across the semantic turn")
        required_review_tokens = tuple(
            item.token for item in self.required_state_review_entry_handles
        )
        if len(required_review_tokens) != len(set(required_review_tokens)):
            raise ValueError("required State-entry review handles must be unique")
        state_entry_by_handle = {
            entry.entry: (state_context, entry)
            for state_context in self.object_local_states
            for entry in state_context.entries
        }
        if not set(self.required_state_review_entry_handles) <= set(state_entry_by_handle):
            raise ValueError("required State-entry reviews must reference issued active entries")
        for review_handle in self.required_state_review_entry_handles:
            state_context, entry = state_entry_by_handle[review_handle]
            if state_context.write_scope not in {
                "direct",
                "affected_existing",
                "referenced_close_only",
            }:
                raise ValueError("required State-entry reviews must have mutable review scope")
            if entry.formation_mode != "observed":
                raise ValueError("synthesized State entries cannot require ordinary review")
            if entry.presentation != "detailed":
                raise ValueError("required State-entry reviews must reference detailed entries")
            if state_context.object_handle not in self.object_state_target_handles:
                raise ValueError("required State-entry review Object must be an issued target")
        historical_states = tuple(
            historical
            for state_context in self.object_local_states
            for historical in state_context.historical_states
        )
        if len(historical_states) > 8:
            raise ValueError("a semantic turn may expose at most eight historical Object States")
        if self.mode == RunMode.QUESTION and historical_states:
            raise ValueError("question turns cannot receive historical Object State")
        if sum(len(item.summary) for item in historical_states) > 8_000:
            raise ValueError("historical Object State context exceeds the character limit")
        dossier_objects = tuple(item.object_handle for item in self.object_dossiers)
        if len(dossier_objects) != len(set(dossier_objects)):
            raise ValueError("Object dossiers must be unique")
        if not set(dossier_objects) <= issued_objects:
            raise ValueError("Object dossier references an unissued Object")
        issued_investigations = {item.handle for item in self.activated_investigations}
        for dossier in self.object_dossiers:
            if not {
                *dossier.current_proposition_handles,
                *dossier.historical_proposition_handles,
            } <= set(propositions):
                raise ValueError("Object dossier references an unissued Proposition")
            if not set(dossier.lifecycle_target_handles) <= set(self.mutable_proposition_handles):
                raise ValueError("Object dossier lifecycle target is not mutable")
            if not {
                *dossier.trigger_evidence_handles,
                *dossier.relevant_evidence_handles,
            } <= set(evidence):
                raise ValueError("Object dossier references unissued Evidence")
            for group in dossier.source_groups:
                if group.source_handle not in sources:
                    raise ValueError("Object dossier references an unissued source")
                if not set(group.evidence_handles) <= set(evidence):
                    raise ValueError("Object dossier source group references unissued Evidence")
                if not set(group.evidence_handles) <= set(dossier.relevant_evidence_handles):
                    raise ValueError("Object dossier source group is outside related Evidence")
            if not set(dossier.investigation_handles) <= issued_investigations:
                raise ValueError("Object dossier references an unissued Investigation")
        if len(self.unresolved_evidence_handles) != len(set(self.unresolved_evidence_handles)):
            raise ValueError("unresolved Evidence handles must be unique")
        if not set(self.unresolved_evidence_handles) <= set(evidence):
            raise ValueError("unresolved Evidence must be issued")
        return self


def _merge_semantic_records[Record: _HandledRecord](
    existing: dict[RunHandle, Record], additions: tuple[Record, ...], label: str
) -> None:
    for item in additions:
        handle = item.handle
        prior = existing.get(handle)
        if prior is not None and prior != item:
            raise ValueError(f"one handle exposes conflicting {label} context")
        existing[handle] = item


def _merge_semantic_evidence(
    existing: dict[RunHandle, ContextEvidence], additions: tuple[ContextEvidence, ...]
) -> None:
    """Accept only monotonic binding expansion for an already issued Evidence handle."""

    for item in additions:
        prior = existing.get(item.handle)
        if prior is None:
            existing[item.handle] = item
            continue
        existing[item.handle] = merge_context_evidence(prior, item)


def merge_context_evidence(
    existing: ContextEvidence,
    incoming: ContextEvidence,
) -> ContextEvidence:
    """Merge exposure-local Object bindings without weakening canonical Evidence identity."""

    if existing.handle != incoming.handle:
        raise ValueError("cannot merge different Evidence handles")
    without_bindings = {"bound_object_handles": (), "references": ()}
    if existing.model_copy(update=without_bindings) != incoming.model_copy(update=without_bindings):
        raise ValueError("one handle exposes conflicting Evidence context")
    if (
        set(incoming.bound_object_handles) <= set(existing.bound_object_handles)
        and incoming.references == existing.references
    ):
        return existing
    references = {(r.decision_key, r.start, r.end): r for r in existing.references}
    for reference in incoming.references:
        key = (reference.decision_key, reference.start, reference.end)
        if key in references and references[key] != reference:
            raise ValueError("one Evidence decision exposes conflicting reference interpretations")
        references[key] = reference
    return existing.model_copy(
        update={
            "bound_object_handles": tuple(
                sorted({*existing.bound_object_handles, *incoming.bound_object_handles}, key=str)
            ),
            "references": tuple(
                references[key]
                for key in sorted(
                    references,
                    key=lambda item: (
                        -1 if item[1] is None else item[1],
                        -1 if item[2] is None else item[2],
                        item[0] or "",
                    ),
                )
            ),
        }
    )


class SemanticTurnResponse(Contract):
    calls: tuple[SemanticCall, ...] = ()
    goal_rejection: GoalRejection | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="before")
    @classmethod
    def parse_flat_calls(cls, value: object) -> object:
        """Parse the current discriminated call list."""

        if not isinstance(value, dict):
            return value
        if "calls" in value:
            raw_calls = value.get("calls")
            if not isinstance(raw_calls, list):
                return value
            parsed = tuple(
                item
                if isinstance(
                    item,
                    (
                        StateCoherenceReviewCall,
                        SearchCall,
                        RememberCall,
                        ReplaceCall,
                        SameAsCall,
                        RetireCall,
                        UpdateObjectStateCall,
                        GoalUpdateCall,
                        GoalLookupCall,
                        InvestigateCall,
                        ContinueInvestigationCall,
                        ResolveInvestigationCall,
                        RejectInvestigationCall,
                        NoChangeCall,
                        AbstainCall,
                        AnswerCall,
                    ),
                )
                else _semantic_call_from_json(item)
                for item in raw_calls
            )
            return {**value, "calls": parsed}
        return value

    @model_validator(mode="after")
    def coherent_call_set(self) -> "SemanticTurnResponse":
        search_calls = [
            call for call in self.calls if isinstance(call, (SearchCall, GoalLookupCall))
        ]
        if search_calls and (len(search_calls) != 1 or len(self.calls) != 1):
            raise ValueError("Search must be the only call in one response")
        terminal = [
            call
            for call in self.calls
            if isinstance(call, (NoChangeCall, AbstainCall, AnswerCall, StateCoherenceReviewCall))
        ]
        if terminal and (len(terminal) != 1 or len(self.calls) != 1):
            raise ValueError("terminal calls cannot be mixed with semantic effects")
        return self


def _semantic_call_from_json(value: object) -> SemanticCall:
    if not isinstance(value, dict):
        raise ValueError("Semantic call must be an object")
    return TypeAdapter(SemanticCall).validate_json(json.dumps(value))


class SemanticExecutionConfig(Contract):
    native_context_characters: Annotated[int, Field(ge=256)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    product_question: bool = Field(default=False, exclude_if=lambda v: not v)
    goal_gap: bool = Field(default=False, exclude_if=lambda v: not v)
    company_state_owner_object_id: ObjectId | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    provider_id: NonEmpty = "scripted"
    model_version: NonEmpty = "scripted-v1"
    prompt_version: NonEmpty = "semantic-state-backed-answering-v93-state-normalization"
    protocol_version: NonEmpty = "capability-calls-v38"
    retrieval_version: NonEmpty = "deterministic-algebra-v2"
    investigation_frontier_version: NonEmpty = "investigation-frontier-v2"
    bootstrap_max_characters: Annotated[int, Field(ge=256, le=500_000)] = 20_000
    max_search_rounds: Annotated[int, Field(ge=0, le=4)] = 2
    max_questions_per_search: Annotated[int, Field(ge=1, le=4)] = 4
    search_max_results: Annotated[int, Field(ge=1, le=100)] = 40
    search_max_characters: Annotated[int, Field(ge=256, le=100_000)] = 40_000
    max_protocol_corrections: Annotated[int, Field(ge=0, le=1)] = 1
    # Bounded ordinary semantic admission repair.
    max_semantic_repairs: Annotated[int, Field(ge=0, le=1)] = 1
    max_actions_per_finalization: Annotated[int, Field(ge=1)] = 16
    max_evidence_references_per_finalization: Annotated[int, Field(ge=1)] = 64
    max_basis_evidence_per_action: Annotated[int, Field(ge=1)] = 8
    max_new_investigations_per_run: Annotated[int, Field(ge=0, le=8)] = 2
    max_activated_investigations_per_run: Annotated[int, Field(ge=0, le=8)] = 3
    max_seed_evidence_per_investigation: Annotated[int, Field(ge=1, le=8)] = 8
    max_open_investigations_per_tenant: Annotated[int, Field(ge=1, le=10_000)] = (
        DEFAULT_MAX_OPEN_INVESTIGATIONS
    )
    investigation_inactivity_window: Annotated[int, Field(ge=1)] = 5_000
    investigation_focus_suppression_after_no_progress: Annotated[int, Field(ge=1, le=100)] = 3

    @model_validator(mode="after")
    def bounded_combined_input(self) -> "SemanticExecutionConfig":
        # Preserve the previous maximum: a 100k bootstrap plus four 100k Searches.
        # Funding mandatory originals may move that allowance into the bootstrap.
        total = self.bootstrap_max_characters + self.max_search_rounds * self.search_max_characters
        if total > 500_000:
            raise ValueError("Combined semantic input allowance exceeds 500000 characters")
        return self


class PriorSearch(Contract):
    """Trusted coordinator-issued Search recipe; no source text is duplicated."""

    request: SearchRequest
    replay: SearchReplayPayload


class SemanticRunRequest(Contract):
    document_read_evidence_handles: tuple[RunHandle, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    question_user_message: str | None = Field(default=None, exclude_if=lambda v: v is None)
    question_reply_target: HumanReplyTarget | None = Field(default=None, exclude_if=lambda v: v is None)
    question_work_available: bool = Field(default=False, exclude_if=lambda v: not v)
    question_work_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    question_assignment_context: AssignmentQuestionContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    question_workflow_controls: tuple[WorkflowControlBinding, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    capability_context: tuple[CapabilityView, ...] = Field(default=(), exclude_if=lambda v: not v)
    learning_run_inputs: tuple[LearningRunInput, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    question_state_entry_version_ids: tuple[str, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    question_actor_context: str | None = Field(default=None, exclude_if=lambda v: v is None)
    question_actor_object_id: ObjectId | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_outcome_context: GoalOutcomeContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_feedback_context: GoalFeedbackContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_saved_context: SavedGoalContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_assessment_context: GoalAssessmentContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_next_context: GoalNextContext | None = Field(default=None, exclude_if=lambda v: v is None)
    tenant_id: TenantId
    semantic_run_id: RunId
    principal: PrincipalContext
    mode: RunMode
    capabilities: frozenset[RunCapability]
    context: ContextBundle
    config: SemanticExecutionConfig = SemanticExecutionConfig()
    prior_searches: tuple[PriorSearch, ...] = Field(default=(), exclude_if=lambda value: not value)
    prior_goal_lookups: tuple[GoalLookupReceipt, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    prior_inquiry_lookup_ids: tuple[str, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    prior_investigation_selections: tuple[InvestigationSelection, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    retained_state_entry_handles: tuple[ObjectLocalStateEntryHandle, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    direct_state_object_ids: tuple[ObjectId, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    state_read_selections: tuple[tuple[EvidenceId, ObjectId], ...] = Field(
        default=(), exclude_if=lambda value: not value
    )

    @field_serializer("capabilities", when_used="json")
    def serialize_capabilities(
        self, capabilities: frozenset[RunCapability]
    ) -> tuple[RunCapability, ...]:
        return tuple(sorted(capabilities, key=lambda capability: capability.value))

    @model_validator(mode="after")
    def valid_run(self) -> "SemanticRunRequest":
        if (
            len(self.document_read_evidence_handles)
            != len(set(self.document_read_evidence_handles))
            or any(h.kind != HandleKind.EVIDENCE for h in self.document_read_evidence_handles)
            or not set(self.document_read_evidence_handles)
            <= {e.handle for e in self.context.visible_evidence}
        ):
            raise ValueError("document read handles must be unique issued Evidence in context")
        if self.goal_outcome_context is not None and (
            self.mode != RunMode.QUESTION
            or self.goal_next_context is not None
            or self.config.goal_gap
        ):
            raise ValueError("Outcome evaluation requires exclusive read-only Question mode")
        if self.goal_next_context is not None and (
            self.mode != RunMode.QUESTION or self.config.goal_gap
        ):
            raise ValueError("Next requires read-only Question mode, separate from Gap synthesis")
        if self.principal.tenant_id != self.tenant_id or self.context.tenant_id != self.tenant_id:
            raise ValueError("Semantic run, Principal and context tenants must match")
        if self.context.snapshot.scope_id != self.semantic_run_id:
            raise ValueError("Semantic run ID must match the Retrieval snapshot scope")
        selections = self.prior_investigation_selections
        if selections and (
            self.mode != RunMode.ASSIMILATE
            or RunCapability.OBJECT_STATE not in self.capabilities
            or len(selections) > self.config.max_activated_investigations_per_run
            or len({item.investigation_id for item in selections}) != len(selections)
        ):
            raise ValueError("inquiry selection requires bounded unique assimilation context")
        if self.prior_goal_lookups and (
            RunCapability.GOAL not in self.capabilities
        ):
            raise ValueError("prior Goal lookup requires capability and bounded receipts")
        if any(
            r.attempt_number != 0 or r.ordinal != index
            for index, r in enumerate(self.prior_goal_lookups, 1)
        ):
            raise ValueError("shared Goal lookup receipt order changed")
        if len(self.prior_searches) > self.config.max_search_rounds:
            raise ValueError("prior Search exceeds shared budget")
        if self.prior_searches and RunCapability.SEARCH not in self.capabilities:
            raise ValueError("prior Search requires Search capability")
        if len(self.retained_state_entry_handles) != len(set(self.retained_state_entry_handles)):
            raise ValueError("retained State-entry handles must be unique")
        # The base namespace or an explicit host-selected read pair bounds seeds.
        # A pair is read intent: the State reader still checks identity/current
        # access, and publication still requires independent source grounding.
        if len(self.direct_state_object_ids) != len(set(self.direct_state_object_ids)):
            raise ValueError("direct State Object seeds must be unique")
        if (
            len(self.state_read_selections) != len(set(self.state_read_selections))
            or any(
                make_run_handle(
                    self.tenant_id, self.context.snapshot, HandleKind.EVIDENCE, str(evidence_id)
                ) not in self.context.trigger.evidence_handles
                or object_id not in self.direct_state_object_ids
                for evidence_id, object_id in self.state_read_selections
            )
        ):
            raise ValueError("State read selections require unique issued source/owner pairs")
        explicit_read_owners = {owner for _, owner in self.state_read_selections}
        if self.direct_state_object_ids and (
            self.mode != RunMode.ASSIMILATE
            or RunCapability.OBJECT_STATE not in self.capabilities
            or not {
                make_run_handle(
                    self.tenant_id,
                    self.context.snapshot,
                    HandleKind.OBJECT,
                    str(identifier),
                )
                for identifier in self.direct_state_object_ids
                if identifier not in explicit_read_owners
            }
            <= {item.handle for item in self.context.resolved_objects}
        ):
            raise ValueError("direct State Object seeds must be issued assimilation Objects")
        if (
            self.retained_state_entry_handles
            and RunCapability.OBJECT_STATE not in self.capabilities
        ):
            raise ValueError("retained State-entry handles require Object State capability")
        if any(s.request.snapshot != self.context.snapshot for s in self.prior_searches):
            raise ValueError("prior Search must use the run snapshot")
        expected_mode = {
            RunMode.ASSIMILATE: BootstrapMode.ASSIMILATION,
            RunMode.RECONCILE: BootstrapMode.RECONCILIATION,
            RunMode.QUESTION: BootstrapMode.ANSWER,
        }[self.mode]
        if self.context.mode != expected_mode:
            raise ValueError("Semantic run mode and bootstrap context must match")
        if self.mode == RunMode.QUESTION:
            expected_capabilities = frozenset({RunCapability.SEARCH, RunCapability.ANSWER})
            if self.capabilities != expected_capabilities:
                raise ValueError("Semantic run capabilities must exactly match the selected mode")
            return self
        valid_capabilities = {
            frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
            frozenset({RunCapability.OBJECT_STATE}),
            frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        }
        valid_capabilities |= {
            frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
            frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}),
        }
        if self.capabilities not in valid_capabilities:
            raise ValueError("Semantic run capabilities must match a supported write composition")
        return self


class SemanticDisposition(StrEnum):
    COMPLETED_WITH_WRITES = "completed_with_writes"
    COMPLETED_WITH_INVESTIGATIONS = "completed_with_investigations"
    COMPLETED_NO_CHANGE = "completed_no_change"
    ABSTAINED_NO_WRITE = "abstained_no_write"
    ANSWERED = "answered"
    UNRESOLVED_NO_WRITE = "unresolved_no_write"
    FAILED_RETRYABLE = "failed_retryable"
    FAILED_TERMINAL = "failed_terminal"


class TriggerSemanticDisposition(StrEnum):
    CONTRIBUTED = "contributed"
    CONTRIBUTED_TO_INVESTIGATION = "contributed_to_investigation"
    UNRESOLVED = "unresolved"
    NO_CHANGE = "no_change"
    ABSTAINED = "abstained"


class TriggerAccounting(Contract):
    evidence_id: EvidenceId
    disposition: TriggerSemanticDisposition


class RejectedNoncanonicalCall(Contract):
    ordinal: Annotated[int, Field(ge=1)]
    tool: SemanticToolName
    error_code: NonEmpty
    call_digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

    @model_validator(mode="after")
    def investigation_only(self) -> "RejectedNoncanonicalCall":
        if self.tool not in {
            SemanticToolName.OPEN_INVESTIGATION,
            SemanticToolName.CONTINUE_INVESTIGATION,
            SemanticToolName.RESOLVE_INVESTIGATION,
            SemanticToolName.REJECT_INVESTIGATION,
        }:
            raise ValueError("only noncanonical Investigation calls may be rejected")
        return self


class SemanticRunOutcome(Contract):
    tenant_id: TenantId
    semantic_run_id: RunId
    mode: RunMode
    disposition: SemanticDisposition
    semantic_calls: Annotated[int, Field(ge=0)]
    searches: Annotated[int, Field(ge=0)]
    repairs: Annotated[int, Field(ge=0)]
    protocol_corrections: Annotated[int, Field(ge=0)] = 0
    semantic_repairs: Annotated[int, Field(ge=0)] = 0
    memory_commit: MemoryCommit | None = None
    goal_receipt: GoalReceipt | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_rejection: GoalRejection | None = Field(default=None, exclude_if=lambda v: v is None)
    object_state_receipt: ObjectLocalStateReceipt | None = None
    investigation_receipt: InvestigationEffectReceipt | None = None
    no_change: NoChange | None = None
    abstain: Abstain | None = None
    answer: AnswerOutcome | None = None
    answer_citations: tuple[AnswerCitation, ...] = ()
    answer_search_coverage: AnswerSearchCoverage | None = None
    question_inputs: QuestionInputClosure | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    error_code: str | None = None
    trigger_accounting: tuple[TriggerAccounting, ...] = ()
    rejected_noncanonical_calls: tuple[RejectedNoncanonicalCall, ...] = ()
    replayed: bool = False

    @model_validator(mode="after")
    def terminal_shape(self) -> "SemanticRunOutcome":
        if self.repairs and self.protocol_corrections == 0 and self.semantic_repairs == 0:
            # Old receipts had one undifferentiated repair counter. Preserve replay by classifying
            # those historical repairs as semantic repairs; all new outcomes supply both fields.
            object.__setattr__(self, "semantic_repairs", self.repairs)
        if self.repairs != self.protocol_corrections + self.semantic_repairs:
            raise ValueError("repairs must equal protocol corrections plus semantic repairs")
        if len(self.trigger_accounting) != len(
            {item.evidence_id for item in self.trigger_accounting}
        ):
            raise ValueError("trigger accounting Evidence IDs must be unique")
        if len(self.rejected_noncanonical_calls) != len(
            {item.ordinal for item in self.rejected_noncanonical_calls}
        ):
            raise ValueError("rejected noncanonical call ordinals must be unique")
        effects = (
            self.memory_commit,
            self.object_state_receipt,
            self.investigation_receipt,
            self.no_change,
            self.abstain,
            self.answer,
            self.goal_receipt,
        )
        if self.disposition == SemanticDisposition.COMPLETED_WITH_WRITES:
            if (
                self.memory_commit is None
                and self.object_state_receipt is None
                and self.goal_receipt is None
            ) or any(item is not None for item in (self.no_change, self.abstain, self.answer)):
                raise ValueError("write outcome requires only compatible effect receipts")
        elif self.disposition == SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS:
            if self.investigation_receipt is None or any(
                item is not None
                for item in (
                    self.memory_commit,
                    self.goal_receipt,
                    self.object_state_receipt,
                    self.no_change,
                    self.abstain,
                    self.answer,
                )
            ):
                raise ValueError("investigation outcome requires only a frontier receipt")
        else:
            expected_index = {
                SemanticDisposition.COMPLETED_NO_CHANGE: 3,
                SemanticDisposition.ABSTAINED_NO_WRITE: 4,
                SemanticDisposition.ANSWERED: 5,
            }.get(self.disposition)
            if expected_index is None:
                if any(item is not None for item in effects) or not self.error_code:
                    raise ValueError("failed/unresolved outcomes require only an error_code")
            elif effects[expected_index] is None or sum(item is not None for item in effects) != 1:
                raise ValueError("terminal disposition and effect payload must match")
        if self.disposition in {
            SemanticDisposition.COMPLETED_WITH_WRITES,
            SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
            SemanticDisposition.COMPLETED_NO_CHANGE,
            SemanticDisposition.ABSTAINED_NO_WRITE,
            SemanticDisposition.ANSWERED,
        }:
            if self.error_code is not None:
                raise ValueError("successful terminal outcomes cannot contain an error_code")
        elif any(item is not None for item in effects) or not self.error_code:
            raise ValueError("failed/unresolved outcomes require only an error_code")
        if self.rejected_noncanonical_calls and self.disposition not in {
            SemanticDisposition.COMPLETED_WITH_WRITES,
            SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
        }:
            raise ValueError("only successful assimilation outcomes may reject noncanonical calls")
        if self.mode != RunMode.QUESTION and self.disposition == SemanticDisposition.ANSWERED:
            raise ValueError("only question runs may return an Answer")
        if self.mode == RunMode.QUESTION and self.disposition in {
            SemanticDisposition.COMPLETED_WITH_WRITES,
            SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
            SemanticDisposition.COMPLETED_NO_CHANGE,
        }:
            raise ValueError("question runs cannot return Memory outcomes")
        cited_handles = {
            handle
            for segment in (() if self.answer is None else self.answer.segments)
            for handle in segment.citation_handles
        }
        bound_handles = tuple(item.handle for item in self.answer_citations)
        if self.disposition == SemanticDisposition.ANSWERED:
            if len(bound_handles) != len(set(bound_handles)):
                raise ValueError("trusted answer citation bindings must be unique")
            if set(bound_handles) != cited_handles:
                raise ValueError("trusted answer citation bindings must exactly cover citations")
        elif self.answer_citations or self.answer_search_coverage is not None:
            raise ValueError("only answered outcomes may carry trusted answer metadata")
        return self
