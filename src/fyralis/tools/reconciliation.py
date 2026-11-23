"""Closed readback outcomes; only installed adapters can attest terminal no effect."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis.tools.contracts import ToolResult

if TYPE_CHECKING:
    from fyralis.tools.dispatch import ToolContext


class NoEffectEvidence(Contract):
    format_version: Literal[1] = 1
    intent_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    source_reference: Annotated[str, Field(min_length=1, max_length=2000)]
    terminal_status: Annotated[str, Field(min_length=1, max_length=200)]
    completion_impossible: Literal[True]
    observed_at: datetime

    @model_validator(mode="after")
    def aware(self) -> "NoEffectEvidence":
        if self.observed_at.tzinfo is None:
            raise ValueError("No-effect evidence requires an aware observation time")
        return self


@dataclass(frozen=True)
class ConfirmedReadback:
    output: Contract


@dataclass(frozen=True)
class NotPerformedReadback:
    evidence: NoEffectEvidence


@dataclass(frozen=True)
class UnknownReadback:
    pass


Reconciliation = ConfirmedReadback | NotPerformedReadback | UnknownReadback


def preserve_unresolved_readback(result: ToolResult) -> ToolResult:
    """Denied readback cannot erase an already unknown external effect."""
    if result.status == "rejected" and (
        result.feedback is None or result.feedback.code != "effect_not_performed"
    ):
        return ToolResult.model_validate({**result.model_dump(), "status": "uncertain"})
    return result


def confirmed_readback(
    read: Callable[["ToolContext", Contract], Contract | None],
) -> Callable[["ToolContext", Contract], Reconciliation]:
    """Adapt a provider's optional output to confirmed/unknown, never to no-effect proof."""

    def reconcile(context: "ToolContext", arguments: Contract) -> Reconciliation:
        output = read(context, arguments)
        return UnknownReadback() if output is None else ConfirmedReadback(output)

    return reconcile
