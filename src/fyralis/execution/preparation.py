"""Host-issued exact work templates for ordinary Ask; no model-authored grants or criteria."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from fyralis.execution.contracts import WorkRequest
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
    def __init__(self, templates: Callable[[PrincipalContext], tuple[WorkTemplate, ...]]):
        # Resolve current host scope on every admission, including resumed work.
        self.templates = templates

    def __call__(
        self, principal: PrincipalContext, command_id: str, message: str, outcome: str, kind: str
    ) -> WorkRequest | None:
        candidates = [
            t for t in self.templates(principal) if t.kind == kind and t.matches(message, outcome)
        ]
        if len(candidates) != 1:
            return None
        # Absolute host deadline/checks/tool versions remain fixed across submission retries.
        return candidates[0].request.model_copy(
            update={"command_id": command_id, "outcome": outcome}
        )

    def authorize(self, principal: PrincipalContext, request: WorkRequest) -> bool:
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
