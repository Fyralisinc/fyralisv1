"""Frozen application inputs for Next; not another source of company truth."""

from typing import Annotated, Literal

from pydantic import Field

from fyralis.answering.goal_gap_types import GapAssessment
from fyralis.answering.types import GroundedAnswer, QuestionRequest, ReleasedQuestionAnswer
from fyralis.foundation import Contract
from fyralis.semantic_loop import CurrentInquiry, GoalVersion


class GoalNextResolveRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]
    expected_goal_version_id: Annotated[str, Field(min_length=1)]
    expected_gap_assessment_id: Annotated[str, Field(min_length=1)]
    correction_feedback: Annotated[str, Field(max_length=4000)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class FrozenGoalNext(Contract):
    change_snapshot: str
    command: GoalNextResolveRequest
    question: QuestionRequest
    gap: GapAssessment
    related_goals: tuple[GoalVersion, ...]


class ReleasedGoalNext(Contract):
    frozen: FrozenGoalNext
    released: ReleasedQuestionAnswer


class GoalNextConflict(ValueError):
    pass


class GoalNextDenied(PermissionError):
    pass


class GoalNextNotReady(ValueError):
    """No inference was started; refresh the Gap or select an active Goal."""


class GoalNextAcceptRequest(GoalNextResolveRequest):
    proposal_digest: Annotated[str, Field(min_length=1)]


class GoalNextAcceptance(Contract):
    expectation_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    no_expectation_reason: str | None = Field(default=None, exclude_if=lambda v: v is None)
    command_id: str
    status: Literal[
        "inquiry", "goal", "reused_goal", "owner_choice", "recommendation_only", "rejected"
    ]
    destination_id: str | None = None
    destination_version_id: str | None = None
    rejection_code: str | None = None


class GoalNextOwnerChoice(Contract):
    status: Literal["ready", "missing_requirements", "recorded"]
    missing_requirements: tuple[str, ...] = ()
    decision_id: str | None = None


class GoalNextRun(Contract):
    goal_id: str
    goal_version_id: str
    gap_assessment_id: str
    run_id: str
    status: Literal["pending", "running", "completed", "failed", "indeterminate"]
    freshness: Literal["current", "historical", "unavailable"] = "unavailable"
    answer: GroundedAnswer | None = None
    proposal_digest: str | None = None
    failure_code: str | None = None
    acceptance: GoalNextAcceptance | None = None
    followup_pending: bool = False
    replayed: bool = False
    owner_choice: GoalNextOwnerChoice | None = Field(default=None, exclude_if=lambda v: v is None)

    current_inquiry: CurrentInquiry | None = Field(default=None, exclude_if=lambda v: v is None)
