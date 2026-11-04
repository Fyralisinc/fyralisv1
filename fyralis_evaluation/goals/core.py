"""The G0 core: select attributable intent and reuse the existing read-only answer path.

This deliberately does not infer or admit Goals. Its caller supplies an already reviewed,
declared pursuit. Evidence access is checked before and after answering; semantic declaration
and authority correctness are judged separately by the frozen evaluation cases.
"""

import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.answering import GroundedAnswer, QuestionAnsweringService, QuestionRequest
from fyralis.evidence import EvidenceReader
from fyralis.foundation import Contract, EvidenceId, ObjectId, PrincipalContext, TenantId
from fyralis.objects import ObjectReader
from fyralis.retrieval import RetrievalSnapshot

GOAL_READING_GUIDANCE = (
    "\nVerify this intent against original authorized Evidence. Keep desired outcome "
    "distinct from forecasts, customer commitments and other owners' pursuits. Explain "
    "supported progress, obstacles and consequential unknowns. A revised target is not "
    "execution progress. An absence of retrieved evidence is not a failed requirement. "
    "A maintenance threshold met today does not establish achievement over its period."
)


class DeclaredGoal(Contract):
    goal_id: Annotated[str, Field(min_length=1)]
    tenant_id: TenantId
    owner_object_id: ObjectId
    desired_state: Annotated[str, Field(min_length=1)]
    standing: Literal["declared"] = "declared"
    grounded_object_ids: Annotated[tuple[ObjectId, ...], Field(min_length=1)]
    supporting_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def distinct_support_and_grounding(self) -> "DeclaredGoal":
        if len(set(self.supporting_evidence_ids)) != len(self.supporting_evidence_ids):
            raise ValueError("Goal support must be distinct")
        if len(set(self.grounded_object_ids)) != len(self.grounded_object_ids):
            raise ValueError("Goal grounding must be distinct")
        if not self.desired_state.strip():
            raise ValueError("Goal desired state cannot be blank")
        return self


class GoalQuestionCore:
    def __init__(
        self,
        answering: QuestionAnsweringService,
        evidence: EvidenceReader,
        objects: ObjectReader,
    ) -> None:
        self._answering = answering
        self._evidence = evidence
        self._objects = objects

    def ask(self, goal: DeclaredGoal, request: QuestionRequest) -> GroundedAnswer:
        if goal.tenant_id != request.tenant_id:
            raise ValueError("Goal and question tenants must match")
        names = self._visible_names(goal, request.principal, request.snapshot)
        selected = {
            "goal_id": goal.goal_id,
            "owner": names[goal.owner_object_id],
            "desired_state": goal.desired_state,
            "standing": goal.standing,
            "grounded_objects": [names[item] for item in goal.grounded_object_ids],
        }
        question = (
            request.question
            + "\nSelected declared pursuit (orientation, not independent Evidence):\n"
            + json.dumps(selected, sort_keys=True)
            + GOAL_READING_GUIDANCE
        )
        answer = self._answering.ask(request.model_copy(update={"question": question}))
        self._visible_names(goal, request.principal, answer.snapshot)
        return answer

    def _visible_names(
        self, goal: DeclaredGoal, principal: PrincipalContext, snapshot: RetrievalSnapshot | None
    ) -> dict[ObjectId, str]:
        support = self._evidence.get_many(goal.tenant_id, goal.supporting_evidence_ids, principal)
        if {item.evidence_id for item in support} != set(goal.supporting_evidence_ids):
            raise ValueError("Goal establishing Evidence is absent or inaccessible")
        if snapshot is not None and any(
            item.evidence_sequence > snapshot.evidence_cutoff_sequence for item in support
        ):
            raise ValueError("Goal establishing Evidence exceeds the question snapshot")
        names = {}
        for object_id in dict.fromkeys((goal.owner_object_id, *goal.grounded_object_ids)):
            item = self._objects.get(goal.tenant_id, object_id, principal)
            if item is None:
                raise ValueError("Goal owner or grounding is absent or inaccessible")
            names[object_id] = item.canonical_name
        return names
