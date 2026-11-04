"""Provider usage and explicit call budgets, independent of evaluation policy."""

from typing import Annotated

from pydantic import Field

from fyralis.foundation.contract import Contract


class FairnessBudget(Contract):
    max_model_calls: Annotated[int, Field(ge=0)]
    max_input_characters: Annotated[int, Field(ge=1)]
    max_output_characters: Annotated[int, Field(ge=1)]
    max_input_tokens: Annotated[int, Field(ge=0)] = 0
    max_output_tokens: Annotated[int, Field(ge=0)] = 0
    max_cost_microusd: Annotated[int, Field(ge=0)] = 0


class UsageAccounting(Contract):
    physical_model_calls: Annotated[int, Field(ge=0)] = 0
    input_characters: Annotated[int, Field(ge=0)] = 0
    output_characters: Annotated[int, Field(ge=0)] = 0
    input_tokens: Annotated[int, Field(ge=0)] = 0
    output_tokens: Annotated[int, Field(ge=0)] = 0
    latency_milliseconds: Annotated[int, Field(ge=0)] = 0
    cost_microusd: Annotated[int, Field(ge=0)] = 0

    def within(self, budget: FairnessBudget) -> bool:
        return (
            self.physical_model_calls <= budget.max_model_calls
            and self.input_characters <= budget.max_input_characters
            and self.output_characters <= budget.max_output_characters
            and (budget.max_input_tokens == 0 or self.input_tokens <= budget.max_input_tokens)
            and (budget.max_output_tokens == 0 or self.output_tokens <= budget.max_output_tokens)
            and (budget.max_cost_microusd == 0 or self.cost_microusd <= budget.max_cost_microusd)
        )

    def plus(self, other: "UsageAccounting") -> "UsageAccounting":
        return UsageAccounting(
            physical_model_calls=self.physical_model_calls + other.physical_model_calls,
            input_characters=self.input_characters + other.input_characters,
            output_characters=self.output_characters + other.output_characters,
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            latency_milliseconds=self.latency_milliseconds + other.latency_milliseconds,
            cost_microusd=self.cost_microusd + other.cost_microusd,
        )
