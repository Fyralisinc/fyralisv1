"""Native Goal assessment inputs; provenance roles never confer authority."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId, HandleKind, RunHandle
from fyralis.foundation import GOAL_ASSESSMENT_SOURCES
from fyralis.semantic_loop.decisions import DecisionVersion
from fyralis.semantic_loop.goals import GoalSuccessCriterion, GoalVersion
from fyralis.tools import ToolInvocation


class GoalAssessmentSource(Contract):
    evidence_id: EvidenceId
    role: Literal["goal_intent", "observation", "authorization", "execution_record"]
    verified_lookup: ToolInvocation | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def lookup_requires_observation(self) -> "GoalAssessmentSource":
        if self.verified_lookup is not None and self.role != "observation":
            raise ValueError("Only a native observation can carry its verified lookup")
        return self


class GoalAssessmentContext(Contract):
    pursuit_id: str
    goal_id: str
    goal_version: str
    assessment_only: bool = Field(default=False, exclude_if=lambda value: not value)
    execution_check: bool = Field(default=False, exclude_if=lambda value: not value)
    success_criteria: tuple[GoalSuccessCriterion, ...] = Field(
        default=(), max_length=8, exclude_if=lambda values: not values
    )
    sources: Annotated[
        tuple[GoalAssessmentSource, ...], Field(min_length=1, max_length=GOAL_ASSESSMENT_SOURCES)
    ]

    @model_validator(mode="after")
    def original_intent(self) -> "GoalAssessmentContext":
        if not any(s.role == "goal_intent" for s in self.sources):
            raise ValueError("Pursuit assessment requires original Goal intent")
        if len({s.evidence_id for s in self.sources}) != len(self.sources):
            raise ValueError("Assessment sources require unique original identities")
        return self

    @property
    def required_evidence_ids(self) -> tuple[EvidenceId, ...]:
        return tuple(s.evidence_id for s in self.sources)


class GoalAchievementAssessment(Contract):
    status: Literal["achieved", "not_achieved", "undetermined"]
    rationale: Annotated[str, Field(min_length=1, max_length=2000)]
    basis_evidence: Annotated[tuple[RunHandle, ...], Field(min_length=1, max_length=8)]

    @model_validator(mode="after")
    def original_basis(self) -> "GoalAchievementAssessment":
        if len(set(self.basis_evidence)) != len(self.basis_evidence) or any(
            h.kind != HandleKind.EVIDENCE for h in self.basis_evidence
        ):
            raise ValueError("Achievement requires unique original Evidence handles")
        return self


class NativeGoalPursuitReceipt(Contract):
    kind: Literal["native_goal_decision", "native_child_goal_outcome"]
    pursuit_id: str
    goal_id: str
    decision: DecisionVersion | None = None
    child_goal: GoalVersion | None = None

    @model_validator(mode="after")
    def exact_native_record(self) -> "NativeGoalPursuitReceipt":
        if self.kind == "native_goal_decision":
            if (
                self.decision is None
                or self.child_goal is not None
                or self.decision.status != "committed"
            ):
                raise ValueError("Decision receipt requires one committed native Decision")
        elif (
            self.child_goal is None
            or self.decision is not None
            or self.child_goal.status != "closed"
        ):
            raise ValueError("Child outcome requires one closed canonical Goal")
        return self
