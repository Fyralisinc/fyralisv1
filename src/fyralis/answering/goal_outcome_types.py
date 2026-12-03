"""Application receipts for accepted expectations and separately authorized evaluation."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from fyralis.answering.types import GroundedAnswer, QuestionRequest
from fyralis.foundation import Contract, EvidenceId
from fyralis.foundation.goal_limits import GOAL_ASSESSMENT_SOURCES
from fyralis.semantic_loop import GoalOutcomeContext

Command = Annotated[str, Field(min_length=1, max_length=200, pattern=r"\S")]


class GoalOutcomeConflict(ValueError):
    pass


class GoalOutcomeDenied(PermissionError):
    pass


class GoalExpectation(Contract):
    expectation_id: str
    goal_id: str
    next_run_id: str
    acceptance_command_id: str
    proposal_digest: str
    context: GoalOutcomeContext
    accepted_at: datetime


class GoalOutcomeEvaluateRequest(Contract):
    source_evidence_ids: tuple[EvidenceId, ...] = Field(
        default=(), max_length=GOAL_ASSESSMENT_SOURCES, exclude_if=lambda v: not v
    )
    command_id: Command
    expected_assessment_id: str | None


class FrozenGoalOutcome(Contract):
    command: GoalOutcomeEvaluateRequest
    expectation_id: str
    question: QuestionRequest
    change_snapshot: str


class GoalOutcomeRun(Contract):
    assessment_id: str
    expectation_id: str
    status: Literal["pending", "running", "completed", "failed", "indeterminate"]
    answer: GroundedAnswer | None = None
    freshness: Literal["current", "historical", "unavailable"] = "unavailable"
    failure_code: str | None = None
    followup: Literal["none", "pending", "completed", "not_applicable"] = "none"
    replayed: bool = False


class GoalExpectationRead(Contract):
    expectation: GoalExpectation
    status: Literal["open", "settled", "cancelled"]
    latest_assessment_id: str | None
    latest_assessment: GoalOutcomeRun | None = None


class GoalOutcomeObservationRequest(Contract):
    command_id: Command
    expected_assessment_id: str | None
    text: Annotated[str, Field(min_length=1, max_length=16000)]
    corrects_evidence_id: EvidenceId | None = None
