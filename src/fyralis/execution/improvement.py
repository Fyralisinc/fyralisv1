"""Measured case comparison; proposals, adoption and causal generalization stay separate."""

from pydantic import Field, field_serializer, model_validator

from fyralis.foundation import Contract
from fyralis.tools import ToolRef, ToolResult


class CaseMeasurement(Contract):
    case_id: str = Field(min_length=1, max_length=200)
    correct: bool
    manual_actions: int = Field(ge=0)
    elapsed_seconds: float = Field(ge=0, allow_inf_nan=False)
    source_receipt: str = Field(min_length=1, max_length=200)


class ImprovementComparison(Contract):
    proposal_reference: str
    adoption_tool: ToolRef
    adoption_receipt: ToolResult | None
    excluded_case_ids: frozenset[str]
    before: tuple[CaseMeasurement, ...]
    after: tuple[CaseMeasurement, ...]

    @field_serializer("excluded_case_ids", when_used="json")
    def sorted_cases(self, value: frozenset[str]) -> tuple[str, ...]:
        return tuple(sorted(value))

    @model_validator(mode="after")
    def exact_cases(self) -> "ImprovementComparison":
        before, after = [m.case_id for m in self.before], [m.case_id for m in self.after]
        if (
            len(set(before)) != len(before)
            or len(set(after)) != len(after)
            or set(before) != set(after)
        ):
            raise ValueError("Compare unique matched cases")
        if set(before) & self.excluded_case_ids:
            raise ValueError(
                "Demonstration and qualification cases cannot be held-out measurements"
            )
        return self


def compare_improvement(comparison: ImprovementComparison) -> dict[str, object]:
    adopted = (
        comparison.adoption_receipt is not None
        and comparison.adoption_receipt.status == "completed"
        and comparison.adoption_receipt.tool == comparison.adoption_tool
    )
    if not adopted:
        return {"status": "proposal", "reason": "No independently confirmed adoption receipt"}
    if len(comparison.before) < 2:
        return {
            "status": "adopted_unmeasured",
            "reason": "Acquire multiple independent matched cases",
        }
    return compare_measurements(comparison.before, comparison.after)


def compare_measurements(
    before: tuple[CaseMeasurement, ...], after: tuple[CaseMeasurement, ...]
) -> dict[str, object]:
    """Arithmetic only; the caller separately authenticates adoption and source measurements."""
    correct_before = sum(case.correct for case in before)
    correct_after = sum(case.correct for case in after)
    manual_before = sum(case.manual_actions for case in before)
    manual_after = sum(case.manual_actions for case in after)
    elapsed_before = sum(case.elapsed_seconds for case in before)
    elapsed_after = sum(case.elapsed_seconds for case in after)
    improved = correct_after >= correct_before and (
        correct_after > correct_before
        or manual_after < manual_before
        or elapsed_after < elapsed_before
    )
    return {
        "status": "observed_on_cases" if improved else "no_observed_improvement",
        "cases": len(before),
        "correct_before": correct_before,
        "correct_after": correct_after,
        "manual_actions_before": manual_before,
        "manual_actions_after": manual_after,
        "seconds_before": elapsed_before,
        "seconds_after": elapsed_after,
        "limit": "Measurements require source review; no general causal claim",
    }
