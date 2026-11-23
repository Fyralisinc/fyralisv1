"""Shared immutable allowance view for semantic and Work boundaries; no spending authority."""

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from fyralis.foundation.contract import Contract

PursuitStopReason = Literal[
    "model_limit", "tool_limit", "deadline", "unsettled", "stopped", "duplicate_request"
]


class PursuitDispatchDenied(ValueError):
    """Native reservation denial, safe to persist through semantic failure receipts."""

    def __init__(self, message: str, *, reason: PursuitStopReason = "stopped") -> None:
        super().__init__(message)
        self.reason = reason
        self.error_code = "pursuit_" + reason

    @classmethod
    def from_error_code(cls, code: str | None) -> "PursuitDispatchDenied | None":
        # Only native static codes carry this meaning; provider prose is never parsed.
        reasons: tuple[PursuitStopReason, ...] = (
            "model_limit",
            "tool_limit",
            "deadline",
            "unsettled",
            "stopped",
            "duplicate_request",
        )
        for reason in reasons:
            if code == "pursuit_" + reason:
                return cls("Pursuit dispatch denied: " + reason, reason=reason)
        return None


class PursuitAllowance(Contract):
    model_limit: int = Field(ge=0, le=1000)
    tool_limit: int = Field(ge=0, le=10000)
    deadline: datetime
    model_calls: int = Field(default=0, ge=0)
    tool_calls: int = Field(default=0, ge=0)
    unsettled: tuple[str, ...] = ()

    @model_validator(mode="after")
    def bounded(self) -> "PursuitAllowance":
        if self.deadline.tzinfo is None:
            raise ValueError("Pursuit deadline requires a timezone")
        if self.model_calls > self.model_limit or self.tool_calls > self.tool_limit:
            raise ValueError("Pursuit allowance exceeded")
        return self


class PursuitAllowanceView(Contract):
    """Capacity projection; the current contact is distinct from an unknown past contact."""

    model_calls_remaining: int = Field(ge=0)
    tool_calls_remaining: int = Field(ge=0)
    deadline: datetime
    current_request_reserved: bool
