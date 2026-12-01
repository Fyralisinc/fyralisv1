"""Goal orientation for Learning; never establishing evidence or write authority."""

from typing import Any, Literal, Protocol

from pydantic import Field

from fyralis.foundation import Contract, ObjectId, PrincipalContext


class LearningRunInput(Contract):
    """Exact Learning input dependency; observing context does not assert publication."""

    learning_run_id: str
    seed_request_json: str
    context_digest: str
    purpose: Literal["completed_research", "observed_context"] = Field(
        default="completed_research", exclude_if=lambda value: value == "completed_research"
    )


class LearningGoalLead(Contract):
    goal_id: str
    goal_version_id: str
    owner_object_id: ObjectId
    desired_state: str
    gap_assessment_id: str | None = None
    gap: str | None = None
    next_proposal: dict[str, Any] | None = None
    outcomes: tuple[dict[str, Any], ...] = ()


class LearningGoalContext(Contract):
    principal: PrincipalContext
    goals: tuple[LearningGoalLead, ...] = ()
    complete: bool = False
    # Trusted receipts, retained in journals but withheld from model transport.
    authorization_inputs: tuple[dict[str, Any], ...] = ()

    def orientation(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"principal", "authorization_inputs"})


class LearningGoalReader(Protocol):
    def load(
        self, principal: PrincipalContext, object_ids: tuple[ObjectId, ...]
    ) -> LearningGoalContext | None: ...

    def authorize(self, principal: PrincipalContext, context: LearningGoalContext) -> None: ...

    def authorize_completed(
        self, principal: PrincipalContext, context: LearningGoalContext
    ) -> None: ...


GOAL_LEARNING_GUIDANCE = """
Goal context is scoped orientation, not evidence of facts, execution, success or capability.
Use it to identify questions whose different answers could change a consequential Gap or Next.
Keep general company discovery and issued fair work obligations; Goals are not the whole company.
Compare relevant supporting, contrasting, out-of-scope and unresolved cases before synthesizing.
A Next proposal is not accepted work; accepted work is not execution. Compare prospective
expectations with observed execution, immediate effects and parent benefits separately. Missing
observations are inconclusive, not failure. Concurrent changes can prevent causal attribution.
Reuse equivalent open Investigations. Do not restate a Gap as novel Learning or invent episodes.
Ground every learned claim in issued observed State and its original Evidence, never Goal prose,
Gap, Next or Outcome summaries. Do not revise Goals, accept recommendations or grant authority.
"""


def learning_model_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Hide host authorization receipts while keeping the same frozen orientation in all modes."""
    payload = {
        key: value
        for key, value in payload.items()
        if key
        not in {
            "native_correction",
            "inquiry_lookup_deliveries",
            "capability_principal",
            "capability_snapshot",
            "capability_inquiry_reads",
        }
    }
    context = payload.get("goal_context")
    if context is not None:
        payload = dict(payload)
        payload["goal_context"] = {
            key: value
            for key, value in context.items()
            if key not in {"principal", "authorization_inputs"}
        }
    return payload
