"""Read-only next-step recommendations. Destination services own every later effect."""

from typing import Annotated, Any, Literal, cast

from pydantic import Field, SerializerFunctionWrapHandler, model_serializer, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.decisions import DecisionOption, DecisionScope
from fyralis.semantic_loop.goal_gap import GoalGapInquiryProposal
from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft

Text = Annotated[str, Field(min_length=1, max_length=2000)]
References = Annotated[tuple[str, ...], Field(max_length=32)]
Basis = Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]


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


class GoalNextContext(Contract):
    """Server-issued orientation, frozen with the question; never original Evidence."""

    goal_version_id: str
    gap_assessment_id: str
    gap_text: Annotated[str, Field(min_length=1, max_length=20000)]
    gap_conditions: Annotated[tuple[GoalNextConditionCandidate, ...], Field(max_length=8)] = ()
    related_goals: Annotated[tuple[GoalNextGoalCandidate, ...], Field(max_length=16)] = ()
    related_goals_complete: bool = False
    execution_bindings: tuple[GoalNextExecutionRef, ...] = Field(
        default=(), max_length=16, exclude_if=lambda v: not v
    )
    decision_authorities: Annotated[
        tuple[GoalNextDecisionAuthority, ...], Field(max_length=16)
    ] = ()


class GoalNextQuestion(GoalGapInquiryProposal):
    type: Literal["question"] = "question"
    purpose: Literal["factual", "owner_choice"]
    rationale: Text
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
