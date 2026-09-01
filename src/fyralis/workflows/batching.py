from typing import Annotated, Protocol

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class BatchClaim(Contract):
    minimum_size: Annotated[int, Field(ge=1, le=100)]
    maximum_size: Annotated[int, Field(ge=1, le=100)]

    @model_validator(mode="after")
    def ordered_bounds(self) -> "BatchClaim":
        if self.minimum_size > self.maximum_size:
            raise ValueError("batch claim minimum cannot exceed maximum")
        return self


class AssimilationBatchPolicy(Protocol):
    @property
    def policy_id(self) -> str: ...

    @property
    def target_size(self) -> int: ...

    def claim(self, remaining_capacity: int, *, drain: bool) -> BatchClaim | None: ...


class FixedCountBatchPolicy:
    """Wait for exactly N events; an explicit drain may emit the final partial batch."""

    def __init__(self, size: int = 1) -> None:
        if not 1 <= size <= 100:
            raise ValueError("fixed assimilation batch size must be between 1 and 100")
        self.size = size

    @property
    def policy_id(self) -> str:
        return f"fixed-count-v1:{self.size}"

    @property
    def target_size(self) -> int:
        return self.size

    def claim(self, remaining_capacity: int, *, drain: bool) -> BatchClaim | None:
        if remaining_capacity < 1:
            return None
        maximum = min(self.size, remaining_capacity)
        if maximum < self.size and not drain:
            return None
        return BatchClaim(
            minimum_size=1 if drain else self.size,
            maximum_size=maximum,
        )
