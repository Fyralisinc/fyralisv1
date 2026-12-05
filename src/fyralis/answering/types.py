from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import (
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunHandle,
    RunId,
    TenantId,
)
from fyralis.retrieval import BootstrapRequest, ReconciliationCoverageInput, RetrievalSnapshot
from fyralis.semantic_loop import (
    AssignmentQuestionContext,
    CapabilityView,
    GoalFeedbackContext,
    GoalGapAnswerDetails,
    GoalGapRejection,
    GoalNextAnswer,
    GoalNextContext,
    GoalOutcomeAnswer,
    GoalOutcomeContext,
    GoalVersion,
    HumanReplyTarget,
    LearningRunInput,
    MessageInterpretation,
    QuestionInputClosure,
    SavedGoalContext,
    SemanticExecutionConfig,
    WorkflowControlBinding,
)
from fyralis.semantic_loop import GoalAssessmentContext

NonEmpty = Annotated[str, Field(min_length=1)]


class GoalFeedbackInput(Contract):
    """Flat authorization dependencies of derived goal context, never model-issued facts."""

    capability_context: tuple[CapabilityView, ...] = Field(default=(), exclude_if=lambda v: not v)
    learning_run_inputs: tuple[LearningRunInput, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    principal: PrincipalContext
    inputs: QuestionInputClosure
    evidence_ids: tuple[EvidenceId, ...]
    object_ids: tuple[ObjectId, ...]


class SavedGoalSelection(Contract):
    """Exact saved records selected for a committed Product Ask, awaiting authorization."""

    assessment_id: NonEmpty | None = None
    next_run_id: NonEmpty | None = None


class WorkspaceAskScope(Contract):
    """Opaque references to an authorized workspace read and its optional exact case."""

    subscription_id: str = Field(min_length=1, max_length=200)
    snapshot_id: str = Field(min_length=1, max_length=512)
    case_id: str | None = Field(
        default=None, min_length=1, max_length=200, exclude_if=lambda v: v is None
    )

    def same_selection(self, other: "WorkspaceAskScope") -> bool:
        return (self.subscription_id, self.case_id) == (other.subscription_id, other.case_id)


class QuestionRequest(Contract):
    """Use the returned snapshot and Goal publication pin for exact historical replay.

    A fresh current view uses a new question_run_id; reusing a run ID with changed
    unpinned context is rejected by the semantic journal rather than silently refreshed.
    """

    goal_assessment_context: GoalAssessmentContext | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    capability_context: tuple[CapabilityView, ...] = Field(default=(), exclude_if=lambda v: not v)
    learning_run_inputs: tuple[LearningRunInput, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    state_candidate_version_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda v: not v)
    context_owner_object_id: ObjectId | None = Field(default=None, exclude_if=lambda v: v is None)
    context_evidence_ids: tuple[EvidenceId, ...] = Field(default=(), exclude_if=lambda v: not v)
    required_evidence_ids: tuple[EvidenceId, ...] = Field(default=(), exclude_if=lambda v: not v)
    # Delivery order within the existing budget; every ID remains in the authorized closure.
    priority_evidence_ids: tuple[EvidenceId, ...] = Field(default=(), exclude_if=lambda v: not v)
    context_object_ids: tuple[ObjectId, ...] = Field(default=(), exclude_if=lambda v: not v)
    actor_context: str | None = Field(default=None, exclude_if=lambda v: v is None)
    actor_object_id: ObjectId | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_feedback_inputs: Annotated[tuple[GoalFeedbackInput, ...], Field(max_length=128)] = Field(
        default=(), exclude_if=lambda v: not v
    )
    goal_outcome_context: GoalOutcomeContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_feedback_context: GoalFeedbackContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_saved_selection: SavedGoalSelection | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    goal_saved_context: SavedGoalContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    goal_next_context: GoalNextContext | None = Field(default=None, exclude_if=lambda v: v is None)
    user_message: str | None = Field(default=None, exclude_if=lambda v: v is None)
    message_assignment: Literal["work", "pursue_goal", "assess_goal", "add_workflow"] | None = (
        Field(default=None, exclude_if=lambda value: value is None)
    )
    display_message: str | None = Field(
        default=None, max_length=4000, exclude_if=lambda v: v is None
    )
    thread_id: str | None = Field(
        default=None, min_length=1, max_length=160, exclude_if=lambda v: v is None
    )
    parent_request_id: str | None = Field(
        default=None, min_length=1, max_length=200, exclude_if=lambda v: v is None
    )
    workspace_scope: WorkspaceAskScope | None = Field(default=None, exclude_if=lambda v: v is None)
    message_context: str | None = Field(default=None, exclude_if=lambda v: v is None)
    conversation_search_question: str | None = Field(
        default=None, min_length=1, max_length=500, exclude_if=lambda v: v is None
    )
    interpreted_turn: bool = Field(default=False, exclude_if=lambda value: not value)
    # Product Ask resolves this operational reference through the native Work reader.
    message_work_id: str | None = Field(
        default=None, min_length=1, max_length=200, exclude_if=lambda v: v is None
    )
    message_assignment_context: AssignmentQuestionContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    message_work_available: bool = Field(default=False, exclude_if=lambda v: not v)
    message_workflow_controls: tuple[WorkflowControlBinding, ...] = Field(
        default=(), exclude_if=lambda v: not v
    )
    message_reply_target: HumanReplyTarget | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    message_goal_version_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    tenant_id: TenantId
    question_run_id: RunId
    principal: PrincipalContext
    question: NonEmpty
    goal_id: NonEmpty | None = Field(default=None, exclude_if=lambda value: value is None)
    goal_publication_sequence: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    snapshot: RetrievalSnapshot | None = None
    config: SemanticExecutionConfig = SemanticExecutionConfig(
        max_search_rounds=1,
        max_protocol_corrections=1,
        max_semantic_repairs=1,
    )

    @model_validator(mode="after")
    def coherent_request(self) -> "QuestionRequest":
        assignment = self.message_assignment_context
        if assignment is not None and (
            assignment.assignment_id != self.message_work_id
            or self.user_message is not None
            or self.message_work_available
            or (self.goal_id is not None and assignment.goal_id != self.goal_id)
        ):
            raise ValueError("Assignment context requires its exact read-only scope")
        if self.required_evidence_ids and (
            self.goal_id is None
            or not set(self.required_evidence_ids) <= set(self.context_evidence_ids)
        ):
            raise ValueError("Required Goal originals must belong to the authorized context")
        if self.goal_assessment_context is not None and (
            not self.config.goal_gap
            or self.goal_id != self.goal_assessment_context.goal_id
            or not set(self.goal_assessment_context.required_evidence_ids)
            <= set(self.context_evidence_ids)
        ):
            raise ValueError(
                "Pursuit assessment requires selected Goal and original source closure"
            )
        if self.priority_evidence_ids and (
            not self.config.goal_gap
            or self.goal_id is None
            or not set(self.priority_evidence_ids) <= set(self.context_evidence_ids)
            or len(self.priority_evidence_ids) != len(set(self.priority_evidence_ids))
        ):
            raise ValueError("Goal evidence priority requires unique authorized context IDs")
        if self.display_message is not None and (
            self.user_message is not None or not self.config.product_question
        ):
            raise ValueError("Read-only display text is separate from interpreted instructions")
        selection = self.goal_saved_selection
        if selection is not None and (
            not self.config.product_question
            or self.config.goal_gap
            or self.goal_id is None
            or self.snapshot is None
            or self.goal_publication_sequence is None
            or self.goal_saved_context is not None
            or self.state_candidate_version_ids
            or self.goal_next_context is not None
            or self.goal_outcome_context is not None
            or (selection.next_run_id is not None and selection.assessment_id is None)
        ):
            raise ValueError("Pending saved context requires a pinned Product Goal Question")
        if self.goal_saved_context is not None and (
            not self.config.product_question
            or self.config.goal_gap
            or self.goal_next_context is not None
            or self.goal_outcome_context is not None
            or self.goal_id != self.goal_saved_context.goal_id
            or (
                self.message_goal_version_id is not None
                and self.message_goal_version_id != self.goal_saved_context.goal_version_id
            )
        ):
            raise ValueError("Saved assessment context requires its selected Goal Product Question")
        if (
            self.goal_saved_context is not None
            and self.goal_saved_context.records
            and not self.goal_feedback_inputs
        ):
            raise ValueError("Saved Goal records require their complete input dependencies")
        if self.message_assignment is not None and (
            not self.user_message
            or self.message_work_id is not None
            or (self.message_assignment in {"pursue_goal", "assess_goal"} and self.goal_id is None)
            or (self.message_assignment == "add_workflow" and self.goal_id is not None)
        ):
            raise ValueError("Assignment admission requires the current user command and its scope")
        if self.user_message is not None and (
            not self.config.product_question
            or self.config.goal_gap
            or self.goal_next_context is not None
            or self.goal_outcome_context is not None
        ):
            raise ValueError("Conversational interpretation requires a plain Product Question")
        if self.goal_outcome_context is not None and (
            self.goal_next_context is not None or self.config.goal_gap
        ):
            raise ValueError("Outcome evaluation is separate from Next and Gap synthesis")
        if self.goal_next_context is not None and (self.goal_id is None or self.config.goal_gap):
            raise ValueError("Next requires a selected Goal and cannot synthesize its Gap")
        if self.goal_publication_sequence is not None and self.goal_id is None:
            raise ValueError("Goal publication pin requires a selected Goal")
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
    message_interpretation: MessageInterpretation | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    answer_origin: str | None = Field(default=None, exclude_if=lambda v: v is None)
    matched_question: str | None = Field(default=None, exclude_if=lambda v: v is None)
    state_entry_version_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_outcome: GoalOutcomeAnswer | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_next: GoalNextAnswer | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_gap: GoalGapAnswerDetails | None = Field(default=None, exclude_if=lambda v: v is None)
    goal_gap_rejection: GoalGapRejection | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    tenant_id: TenantId
    question_run_id: RunId
    question: NonEmpty
    segments: Annotated[tuple[ReleasedAnswerSegment, ...], Field(min_length=1)]
    coverage_statement: NonEmpty
    rendered_text: NonEmpty
    snapshot: RetrievalSnapshot
    resolved_object_names: tuple[NonEmpty, ...]
    semantic_calls: Annotated[int, Field(ge=0)]
    searches: Annotated[int, Field(ge=0)]
    replayed: bool = False
    goal_id: NonEmpty | None = Field(default=None, exclude_if=lambda value: value is None)
    goal_version_id: NonEmpty | None = Field(default=None, exclude_if=lambda value: value is None)
    goal_history_version_ids: tuple[NonEmpty, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    goal_history_complete: bool | None = Field(default=None, exclude_if=lambda value: value is None)
    goal_processing_warnings: tuple[NonEmpty, ...] = Field(
        default=(), exclude_if=lambda value: not value
    )
    goal_publication_sequence: Annotated[int, Field(ge=0)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class QuestionReleaseReceipt(Contract):
    # Missing versions decode as the original contract. Current issuance explicitly
    # uses v3: canonical answer JSON hashing with v2's strict coverage accounting.
    # Versions 1/2 keep their original order-sensitive answer digest contract.
    version: int = 1
    request: QuestionRequest
    inputs: QuestionInputClosure
    bootstrap: BootstrapRequest
    coverage: ReconciliationCoverageInput
    answer_digest: str
    goal_history: tuple[GoalVersion, ...] = ()
    goal_names: dict[ObjectId, str] = Field(default_factory=dict)
    goal_processing_warnings: tuple[str, ...] = ()

    @property
    def evidence_ids(self) -> tuple[EvidenceId, ...]:
        return tuple(
            sorted(
                set(self.inputs.evidence_ids)
                | set(self.request.context_evidence_ids)
                | {
                    e
                    for dependency in self.request.goal_feedback_inputs
                    for e in dependency.evidence_ids
                }
                | {
                    evidence
                    for goal in self.goal_history
                    for evidence in goal.supporting_evidence_ids
                },
                key=str,
            )
        )

    @property
    def object_ids(self) -> tuple[ObjectId, ...]:
        return tuple(
            sorted(
                set(self.inputs.object_ids)
                | set(self.request.context_object_ids)
                | set(self.goal_names)
                | {
                    o
                    for dependency in self.request.goal_feedback_inputs
                    for o in dependency.object_ids
                },
                key=str,
            )
        )

    @property
    def state_entry_ids(self) -> tuple[str, ...]:
        return self.inputs.state_entry_ids

    @property
    def investigation_ids(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                {item.investigation_id for item in self.inputs.inquiries}
                | {
                    item.investigation_id
                    for dependency in self.request.goal_feedback_inputs
                    for item in dependency.inputs.inquiries
                }
            )
        )


class ReleasedQuestionAnswer(Contract):
    answer: GroundedAnswer
    receipt: QuestionReleaseReceipt
