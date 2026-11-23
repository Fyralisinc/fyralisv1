"""Prospective predictions and read-only outcome judgments; never original Evidence."""

from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, HandleKind, RunHandle

if TYPE_CHECKING:
    from fyralis.semantic_loop.types import SemanticTurnRequest

Text = Annotated[str, Field(min_length=1, max_length=2000)]
EffectStatus = Literal["supported", "partially_supported", "not_supported", "inconclusive"]


class GoalExpectationDraft(Contract):
    parent_effect: Text
    observation_basis: Text
    evaluation_horizon: Text | None = None


class GoalOutcomeContext(Contract):
    expectation_id: Text
    parent_goal_version_id: Text
    basis_gap_assessment_id: Text
    chosen_next: Text
    immediate_effect: Text
    expectation: GoalExpectationDraft
    predicted_at: Text
    accepted_at: Text
    prior_assessment: Text | None = None


class GoalFeedbackEpisode(Contract):
    expectation_id: Text
    assessment_id: Text
    parent_goal_version_id: Text
    expected_effect: Text
    summary: Annotated[str, Field(min_length=1, max_length=6000)]


class GoalFeedbackContext(Contract):
    episodes: Annotated[tuple[GoalFeedbackEpisode, ...], Field(max_length=4)] = ()
    complete: bool = False


class GoalOutcomeLayer(Contract):
    status: EffectStatus
    summary: Text
    basis_evidence: Annotated[tuple[RunHandle, ...], Field(max_length=8)] = ()

    @model_validator(mode="after")
    def grounded(self) -> "GoalOutcomeLayer":
        if self.status != "inconclusive" and not self.basis_evidence:
            raise ValueError("Conclusive effects require original Evidence")
        return self


class GoalOutcomeAnswer(Contract):
    execution_outcome: Literal[
        "completed", "partially_completed", "failed", "abandoned", "still_active", "unknown"
    ]
    execution_summary: Text
    execution_basis: Annotated[tuple[RunHandle, ...], Field(max_length=8)] = ()
    immediate_effect: GoalOutcomeLayer
    parent_effect: GoalOutcomeLayer
    observation_sufficiency: Text
    concurrent_changes: Text
    disposition: Literal["continue_observing", "settle", "cancel"]
    disposition_reason: Text

    @property
    def grounded_claims(self) -> tuple[tuple[str, tuple[RunHandle, ...]], ...]:
        """One host-owned presentation of the authored assessment and its limits."""
        return (
            (
                f"Execution ({self.execution_outcome}): {self.execution_summary}",
                self.execution_basis,
            ),
            (
                f"Immediate effect ({self.immediate_effect.status}): "
                f"{self.immediate_effect.summary}",
                self.immediate_effect.basis_evidence,
            ),
            (
                f"Parent effect ({self.parent_effect.status}): {self.parent_effect.summary}",
                self.parent_effect.basis_evidence,
            ),
            (
                "Observation limits: "
                + self.observation_sufficiency
                + " "
                + self.concurrent_changes,
                self.evidence_handles,
            ),
            ("Review: " + self.disposition + ". " + self.disposition_reason, self.evidence_handles),
        )

    @property
    def evidence_handles(self) -> tuple[RunHandle, ...]:
        return tuple(
            dict.fromkeys(
                (
                    *self.execution_basis,
                    *self.immediate_effect.basis_evidence,
                    *self.parent_effect.basis_evidence,
                )
            )
        )

    @property
    def lifecycle(self) -> str:
        return {"continue_observing": "open", "settle": "settled", "cancel": "cancelled"}[
            self.disposition
        ]

    @model_validator(mode="after")
    def coherent(self) -> "GoalOutcomeAnswer":
        if self.execution_outcome != "unknown" and not self.execution_basis:
            raise ValueError("Execution claims require original Evidence")
        for basis in (
            self.execution_basis,
            self.immediate_effect.basis_evidence,
            self.parent_effect.basis_evidence,
        ):
            if len(set(basis)) != len(basis) or any(h.kind != HandleKind.EVIDENCE for h in basis):
                raise ValueError("Outcome basis requires unique original Evidence handles")
        if (
            self.immediate_effect.status in {"not_supported", "inconclusive"}
            and self.parent_effect.status != "inconclusive"
        ):
            raise ValueError("Untested immediate mechanism cannot establish parent benefit")
        return self


def validate_goal_outcome(
    details: GoalOutcomeAnswer | None, request: "SemanticTurnRequest"
) -> None:
    if request.goal_outcome_context is None:
        if details is not None:
            raise ValueError("goal_outcome_not_enabled")
    elif details is None:
        raise ValueError("goal_outcome_required")
    elif not set(details.evidence_handles) <= set(request.model_evidence_handles):
        raise ValueError("goal_outcome_evidence_not_issued")
