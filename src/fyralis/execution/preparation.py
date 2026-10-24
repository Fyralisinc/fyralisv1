"""Host-issued work admission; optional recipes never confer model-authored grants."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from fyralis.execution.contracts import WorkRequest
from fyralis.execution.grounding import (
    GroundedWorkAdmission,
    GroundingResult,
    WorkPreparationNeeded,
)
from fyralis.foundation import PrincipalContext


@dataclass(frozen=True)
class WorkTemplate:
    request: WorkRequest
    kind: Literal["execute", "build_tool", "learn_demonstration", "maintain_outcome"]
    # Host routing can resolve an exact case/provider. Source/model text never installs a route.
    matches: Callable[[str, str], bool] = lambda message, outcome: True

    def __post_init__(self) -> None:
        if self.request.resource_ids is None:
            raise ValueError("Ask work templates require an explicit resource scope")


class WorkPreparer:
    def __init__(
        self,
        templates: Callable[[PrincipalContext], tuple[WorkTemplate, ...]] = lambda p: (),
        *,
        grounded: GroundedWorkAdmission | None = None,
    ):
        # Resolve current host scope on every admission, including resumed work.
        self.templates = templates
        self.grounded = grounded

    def explain(
        self, principal: PrincipalContext, message: str, outcome: str, kind: str
    ) -> GroundingResult | None:
        candidates = [
            t for t in self.templates(principal) if t.kind == kind and t.matches(message, outcome)
        ]
        if len(candidates) > 1:
            return GroundingResult(
                status="needs_clarification",
                question="Specify which configured company procedure to use.",
            )
        if candidates or self.grounded is None:
            return None
        return self.grounded.explain(principal, message, outcome, kind)

    def __call__(
        self, principal: PrincipalContext, command_id: str, message: str, outcome: str, kind: str
    ) -> WorkRequest | None:
        candidates = [
            t for t in self.templates(principal) if t.kind == kind and t.matches(message, outcome)
        ]
        if not candidates and self.grounded is not None:
            prepared = self.grounded.prepare_result(principal, command_id, message, outcome, kind)
            if isinstance(prepared, GroundingResult):
                raise WorkPreparationNeeded(prepared)
            return prepared
        if len(candidates) != 1:
            return None
        # Absolute host deadline/checks/tool versions remain fixed across submission retries.
        return candidates[0].request.model_copy(
            update={"command_id": command_id, "outcome": outcome}
        )

    def authorize(self, principal: PrincipalContext, request: WorkRequest) -> bool:
        if request.admission_id is not None:
            return self.grounded is not None and self.grounded.authorize(principal, request)
        return any(
            request
            == template.request.model_copy(
                update={
                    "command_id": request.command_id,
                    "outcome": request.outcome,
                    "instruction_digest": request.instruction_digest,
                }
            )
            for template in self.templates(principal)
        )
