"""Read-only next-step recommendations. Destination services own every later effect."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle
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


class GoalNextContext(Contract):
    """Server-issued orientation, frozen with the question; never original Evidence."""

    goal_version_id: str
    gap_assessment_id: str
    gap_text: Annotated[str, Field(min_length=1, max_length=20000)]
    related_goals: Annotated[tuple[GoalNextGoalCandidate, ...], Field(max_length=16)] = ()
    related_goals_complete: bool = False


class GoalNextQuestion(GoalGapInquiryProposal):
    type: Literal["question"] = "question"
    purpose: Literal["factual", "owner_choice"]
    rationale: Text


class GoalNextAction(Contract):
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
    basis_evidence: Basis


class GoalNextGoal(Contract):
    expectation: GoalExpectationDraft | None = Field(default=None, exclude_if=lambda v: v is None)
    no_expectation_reason: Text | None = Field(default=None, exclude_if=lambda v: v is None)
    type: Literal["goal"] = "goal"
    desired_state: Text
    rationale: Text
    owner_handle: RunHandle
    existing_goal_id: str | None = None
    basis_evidence: Basis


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
        return self
