"""Deterministic rules over paired, source-backed measurements."""

from datetime import date
from typing import Literal

from pydantic import Field

from fyralis.foundation import Contract
from fyralis.tools import (
    ArtifactRef,
    MeasurementComparisonRule,
)
from fyralis.tools import (
    ComparisonBand as ComparisonBand,
)
from fyralis.tools import (
    Decision as Decision,
)
from fyralis.tools import (
    Measurement as Measurement,
)
from fyralis.tools import (
    UpperComparisonRule as UpperComparisonRule,
)

ComparisonRule = MeasurementComparisonRule


class ComparisonSource(Contract):
    snapshot: ArtifactRef
    original: ArtifactRef
    period: date
    subject_label: str
    unit: str
    preset: str
    measurements: tuple[Measurement, ...]


class RuleValidation(Contract):
    snapshot: ArtifactRef
    expected: tuple[Literal["open", "hold", "recover"], ...] = Field(min_length=3, max_length=8)
    rule: ComparisonBand


def validation_examples(source: ComparisonSource) -> tuple[Measurement, ...]:
    return tuple(
        sorted(
            (
                row
                for row in source.measurements
                if row.period == source.period and row.baseline > 0
            ),
            key=lambda row: row.subject,
        )[:8]
    )


def verify_examples(validation: RuleValidation, source: ComparisonSource) -> None:
    if validation.snapshot != source.snapshot:
        raise ValueError(
            "ERP changed after the rule preview. Teach the rule again on the current export."
        )
    examples = validation_examples(source)
    actual = tuple(row.classify(validation.rule) for row in examples)
    if validation.expected != actual:
        differences = [
            f"{row.subject} calculates {outcome}"
            for row, expected, outcome in zip(examples, validation.expected, actual, strict=False)
            if expected != outcome
        ]
        raise ValueError(
            "The rule and expected outcomes differ. "
            + (
                ", ".join(differences)
                if differences
                else "Supply one outcome for each displayed example."
            )
        )
    if set(actual) != {"open", "hold", "recover"}:
        raise ValueError("Validation needs examples that open, hold, and recover.")


def replay_rule(
    rule: ComparisonBand,
    history: tuple[Measurement, ...],
    latest: date,
    *,
    started: date | None = None,
) -> Literal["open", "recovered", "unknown", "clear"]:
    """A neutral reading preserves state only across continuous comparable periods."""
    if not history or history[-1].period != latest:
        return "unknown"
    state: Literal["open", "recovered", "unknown", "clear"] = (
        "open" if started is not None else "clear"
    )
    previous = None
    for measurement in history:
        period = measurement.period
        if started is not None and period < started:
            continue
        if previous is not None:
            gap = (period.year - previous.year) * 12 + period.month - previous.month
            if gap != 1:
                state = "unknown"
        elif started is not None and period > started:
            state = "unknown"
        previous = period
        reading = measurement.classify(rule)
        if reading == "open":
            state = "open"
        elif reading == "recover":
            state = "recovered"
        elif reading == "unknown":
            state = "unknown"
    return state
