"""Read-only next-step recommendations. Destination services own every later effect."""

from typing import Annotated, Any, Literal, cast

from pydantic import (
    Field,
    JsonValue,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.foundation import (
    GOAL_EXECUTION_BINDINGS,
    GOAL_MANAGED_DESTINATIONS,
    GOAL_NEXT_BASIS,
    GOAL_RELATED_CANDIDATES,
)
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.decisions import DecisionOption, DecisionScope
from fyralis.semantic_loop.goal_gap import GoalGapInquiryProposal
from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft

Text = Annotated[str, Field(min_length=1, max_length=2000)]
References = Annotated[tuple[str, ...], Field(max_length=32)]
Basis = Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=GOAL_NEXT_BASIS)]


class GoalNextGoalCandidate(Contract):
    goal_id: str
    version_id: str
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)]
    status: Literal["active", "closed"]


class GoalNextConditionCandidate(Contract):
    condition_id: str
    label: Text
    status: Literal["satisfied", "unsatisfied", "blocked", "unknown"]


class GoalNextDecisionAuthority(Contract):
    authority_binding_id: str
    version: int
    required_scope: DecisionScope


class GoalNextDecisionRequest(Contract):
    authority_binding_id: Annotated[str, Field(min_length=1, max_length=200)]
    required_scope: DecisionScope
    options: Annotated[tuple[DecisionOption, ...], Field(min_length=1, max_length=16)]
    constraints: Annotated[tuple[Text, ...], Field(max_length=32)] = ()

    @model_validator(mode="after")
    def unique_options(self) -> "GoalNextDecisionRequest":
        if len({option.option_id for option in self.options}) != len(self.options):
            raise ValueError("Decision options must be unique")
        return self


class GoalNextExecutionRef(Contract):
    capability: CapabilityReference
    binding_version: Annotated[int, Field(ge=1)]


class GoalNextTool(Contract):
    tool_id: str
    version: int
    description: Text
    effect: Literal["read", "write"]
    connection_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    resource_ids: tuple[str, ...] = Field(default=(), exclude_if=lambda value: not value)
    output_schema: dict[str, JsonValue] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    input_schema: dict[str, JsonValue] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class GoalNextQueryTerm(Contract):
    pointer: Annotated[str, Field(max_length=500, pattern=r"^(?:/(?:[^~/]|~[01])*)+$")]
    value_json: Annotated[str, Field(min_length=1, max_length=2000)]


class GoalNextToolOutput(Contract):
    tool_id: Annotated[str, Field(min_length=1, max_length=200)]
    version: Annotated[int, Field(ge=1)]
    pointer: Annotated[str, Field(max_length=1000, pattern=r"^(?:/(?:[^~/]|~[01])*)*$")]
    query: tuple[GoalNextQueryTerm, ...] | None = Field(
        default=None, max_length=8, exclude_if=lambda value: not value
    )


ToolOutputs = Annotated[tuple[GoalNextToolOutput, ...], Field(max_length=32)]


class GoalNextVerification(Contract):
    """A trusted, currently offered completion predicate, scoped by its tool."""

    profile_id: str
    tool_id: str
    version: int
    pointer: str
    expected: JsonValue
    semantics: Annotated[str, Field(min_length=1, max_length=4000)]
    requires_resources: bool
    required_profiles: tuple[str, ...]
    exact_write_tool_id: str | None = Field(default=None, exclude_if=lambda v: v is None)


class GoalNextAssignmentHistory(Contract):
    """The assignment's own persisted Work and write custody."""

    work_issued: bool
    confirmed_writes: Annotated[int, Field(ge=0)]
    unsettled_writes: Annotated[int, Field(ge=0)]


class GoalNextOperations(Contract):
    tools: Annotated[tuple[GoalNextTool, ...], Field(max_length=100)]
    resource_ids: tuple[str, ...]
    oneoff_available: bool
    verification_profiles: tuple[GoalNextVerification, ...] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    handoffs: tuple[Literal["factual", "owner_choice", "action", "managed_goal"], ...]
    managed_goal_ids: (
        Annotated[tuple[str, ...], Field(max_length=GOAL_MANAGED_DESTINATIONS)] | None
    ) = Field(default=None, exclude_if=lambda v: v is None)
    approval_bindings: dict[str, str] = Field(
        default_factory=dict, max_length=100, exclude_if=lambda v: not v
    )
    assignment_history: GoalNextAssignmentHistory | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    requester_instruction: Annotated[str, Field(min_length=1, max_length=16000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class GoalNextContext(Contract):
    """Server-issued orientation, frozen with the question; never original Evidence."""

    goal_version_id: str
    gap_assessment_id: str
    gap_text: Annotated[str, Field(min_length=1, max_length=20000)]
    correction_feedback: Annotated[str, Field(max_length=4000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    operations: GoalNextOperations | None = Field(default=None, exclude_if=lambda v: v is None)
    gap_conditions: Annotated[tuple[GoalNextConditionCandidate, ...], Field(max_length=8)] = ()
    related_goals: Annotated[
        tuple[GoalNextGoalCandidate, ...], Field(max_length=GOAL_RELATED_CANDIDATES)
    ] = ()
    related_goals_complete: bool = False
    execution_bindings: tuple[GoalNextExecutionRef, ...] = Field(
        default=(), max_length=GOAL_EXECUTION_BINDINGS, exclude_if=lambda v: not v
    )
    decision_authorities: tuple[GoalNextDecisionAuthority, ...] = ()


class GoalNextQuestion(GoalGapInquiryProposal):
    type: Literal["question"] = "question"
    purpose: Literal["factual", "owner_choice"]
    rationale: Text
    required_tool_outputs: ToolOutputs | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    decision_request: GoalNextDecisionRequest | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def decision_is_owner_choice(self) -> "GoalNextQuestion":
        if self.decision_request is not None and self.purpose != "owner_choice":
            raise ValueError("Only an owner choice can propose a Decision request")
        return self


class GoalNextAction(Contract):
    execution: GoalNextExecutionRef | None = Field(default=None, exclude_if=lambda v: v is None)
    expectation: GoalExpectationDraft | None = Field(default=None, exclude_if=lambda v: v is None)
    no_expectation_reason: Text | None = Field(default=None, exclude_if=lambda v: v is None)
    type: Literal["action"] = "action"
    statement: Text
    intended_effect: Text
    rationale: Text
    constraints: Text
    required_tool_outputs: ToolOutputs | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    subject_handles: Annotated[tuple[RunHandle, ...], Field(max_length=8)]
    state_entry_version_ids: References
    capability_entry_version_ids: References
    existing_work_state_version_id: str | None = None
    existing_work_status: Literal["moving", "blocked", "waiting", "complete"] | None = None
    basis_evidence: Basis
    target_condition_ids: References = ()

    @model_serializer(mode="wrap")
    def _preserve_stored_shape(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        result = cast(dict[str, Any], handler(self))
        for name in ("existing_work_status", "target_condition_ids"):
            if name not in self.model_fields_set:
                result.pop(name, None)
        return result


class GoalNextGoal(Contract):
    expectation: GoalExpectationDraft | None = Field(default=None, exclude_if=lambda v: v is None)
    no_expectation_reason: Text | None = Field(default=None, exclude_if=lambda v: v is None)
    type: Literal["goal"] = "goal"
    desired_state: Text
    rationale: Text
    owner_handle: RunHandle
    existing_goal_id: str | None = None
    basis_evidence: Basis
    target_condition_ids: References = ()

    @model_serializer(mode="wrap")
    def _preserve_stored_shape(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        result = cast(dict[str, Any], handler(self))
        if "target_condition_ids" not in self.model_fields_set:
            result.pop("target_condition_ids", None)
        return result


GoalNextRecommendation = Annotated[
    GoalNextQuestion | GoalNextAction | GoalNextGoal, Field(discriminator="type")
]


class GoalNextAnswer(Contract):
    status: Literal["ready", "no_next", "insufficient_context"]
    recommendation: GoalNextRecommendation | None = None

    @model_validator(mode="after")
    def coherent(self) -> "GoalNextAnswer":
        if (self.status == "ready") != (self.recommendation is not None):
            raise ValueError("Only a ready Next has a recommendation")
        item = self.recommendation
        if (
            isinstance(item, (GoalNextAction, GoalNextGoal))
            and item.expectation is not None
            and item.no_expectation_reason is not None
        ):
            raise ValueError("Expectation and exemption are mutually exclusive")
        if item is not None:
            if len(set(item.basis_evidence)) != len(item.basis_evidence) or any(
                h.kind != HandleKind.EVIDENCE for h in item.basis_evidence
            ):
                raise ValueError("Next basis requires unique original Evidence handles")
            subjects = (
                item.subject_handles
                if isinstance(item, GoalNextAction)
                else (item.owner_handle,)
                if isinstance(item, GoalNextGoal)
                else item.focus_objects
            )
            if len(set(subjects)) != len(subjects) or any(
                h.kind != HandleKind.OBJECT for h in subjects
            ):
                raise ValueError("Next subjects require unique Object handles")
        if isinstance(item, GoalNextAction) and (
            "existing_work_status" in item.model_fields_set
            and (item.existing_work_state_version_id is None) != (item.existing_work_status is None)
        ):
            raise ValueError("Existing work reference and status must be supplied together")
        return self
