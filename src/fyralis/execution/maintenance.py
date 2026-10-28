"""Versioned maintenance assessment without rewriting historical review mandates."""

from datetime import datetime
from typing import TYPE_CHECKING

from fyralis.execution.conditions import ConditionAssessment, MaintainedCondition, assess_conditions
from fyralis.execution.outcomes import OutcomeAssessment, assess_outcome

if TYPE_CHECKING:
    from fyralis.execution.contracts import WorkFrame


def reassess_maintenance(
    frame: "WorkFrame", now: datetime
) -> OutcomeAssessment | ConditionAssessment:
    mandate = frame.request.maintenance
    if mandate is None:
        raise ValueError("There is no maintained mandate to assess")
    if isinstance(mandate, MaintainedCondition):
        if frame.outcome is not None and not isinstance(frame.outcome, ConditionAssessment):
            raise ValueError("Neutral mandates require their exact observation codec")
        return assess_conditions(
            mandate,
            frame.request.checks,
            frame.outcome.observations if frame.outcome else (),
            (),
            now,
        )
    if frame.outcome is not None and not isinstance(frame.outcome, OutcomeAssessment):
        raise ValueError("Historical mandates require their original observation codec")
    previous = frame.outcome
    return assess_outcome(mandate, previous.observations if previous else (), (), now)
