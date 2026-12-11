"""Source-backed numeric measurements and deterministic threshold bands."""

from datetime import date
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator

from fyralis.foundation import Contract

Decision = Literal["open", "hold", "recover", "unknown"]


def _classify_band(
    observed: Decimal,
    baseline: Decimal,
    opening: int,
    recovery: int,
    *,
    direction: Literal[-1, 1],
    observed_divisor: Decimal,
    baseline_divisor: Decimal,
) -> Decision:
    if baseline <= 0:
        return "unknown"
    current = Fraction(observed) * Fraction(baseline_divisor) * 100 * direction
    reference = Fraction(baseline) * Fraction(observed_divisor) * direction
    if current > reference * opening:
        return "open"
    if current <= reference * recovery:
        return "recover"
    return "hold"


class ComparisonRule(Contract):
    open_below_pct: Annotated[int, Field(ge=1, le=99)]
    recover_at_pct: Annotated[int, Field(ge=2, le=100)]

    @model_validator(mode="after")
    def ordered(self) -> "ComparisonRule":
        if self.open_below_pct >= self.recover_at_pct:
            raise ValueError("Recovery must be higher than the opening threshold.")
        return self

    def classify(
        self,
        observed: Decimal,
        baseline: Decimal,
        *,
        observed_divisor: Decimal = Decimal(1),
        baseline_divisor: Decimal = Decimal(1),
    ) -> Decision:
        return _classify_band(
            observed,
            baseline,
            self.open_below_pct,
            self.recover_at_pct,
            direction=-1,
            observed_divisor=observed_divisor,
            baseline_divisor=baseline_divisor,
        )

    def description(self) -> str:
        return f"Open below {self.open_below_pct}% of the comparison. Recover at {self.recover_at_pct}% or higher."


class UpperComparisonRule(Contract):
    open_above_pct: Annotated[int, Field(ge=2, le=10000)]
    recover_at_pct: Annotated[int, Field(ge=1, le=9999)]

    @model_validator(mode="after")
    def ordered(self) -> "UpperComparisonRule":
        if self.open_above_pct <= self.recover_at_pct:
            raise ValueError("Recovery must be lower than the opening threshold.")
        return self

    def classify(
        self,
        observed: Decimal,
        baseline: Decimal,
        *,
        observed_divisor: Decimal = Decimal(1),
        baseline_divisor: Decimal = Decimal(1),
    ) -> Decision:
        return _classify_band(
            observed,
            baseline,
            self.open_above_pct,
            self.recover_at_pct,
            direction=1,
            observed_divisor=observed_divisor,
            baseline_divisor=baseline_divisor,
        )

    def description(self) -> str:
        return f"Open above {self.open_above_pct}% of the comparison. Recover at {self.recover_at_pct}% or lower."


ComparisonBand = ComparisonRule | UpperComparisonRule


class Measurement(Contract):
    subject: str
    period: date
    observed: Decimal
    baseline: Decimal
    observed_divisor: Annotated[Decimal, Field(gt=0)] = Decimal(1)
    baseline_divisor: Annotated[Decimal, Field(gt=0)] = Decimal(1)
    source_rows: tuple[Annotated[int, Field(ge=2)], ...] = Field(min_length=1)

    def classify(self, rule: ComparisonBand) -> Decision:
        return rule.classify(
            self.observed,
            self.baseline,
            observed_divisor=self.observed_divisor,
            baseline_divisor=self.baseline_divisor,
        )

    def values(self) -> tuple[str, str]:
        with localcontext() as arithmetic:
            arithmetic.prec = 128
            return cast(
                tuple[str, str],
                tuple(
                    f"{amount:f}" if divisor == 1 else f"{amount / divisor:.2f}"
                    for amount, divisor in (
                        (self.observed, self.observed_divisor),
                        (self.baseline, self.baseline_divisor),
                    )
                ),
            )
