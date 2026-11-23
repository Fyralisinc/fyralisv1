"""Immutable acceptance terms for a Goal admitted to the existing Work executor."""

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract


class GoalCriterion(Contract):
    key: Annotated[str, Field(min_length=1, max_length=200)]
    statement: Annotated[str, Field(min_length=1, max_length=4000)]
    evidence_ids: Annotated[tuple[str, ...], Field(min_length=1, max_length=32)]
    initial_status: Literal["satisfied", "unsatisfied", "blocked", "unknown"] = "unknown"


class GoalCompletionBasis(Contract):
    goal_id: Annotated[str, Field(min_length=1, max_length=200)]
    goal_version: Annotated[str, Field(min_length=1, max_length=200)]
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)]
    assessment_id: str | None = None
    approval_bindings: dict[str, str] = Field(default_factory=dict, max_length=100)
    criteria: Annotated[tuple[GoalCriterion, ...], Field(min_length=1, max_length=24)]

    @model_validator(mode="after")
    def unique(self) -> "GoalCompletionBasis":
        if len({c.key for c in self.criteria}) != len(self.criteria):
            raise ValueError("Goal completion criteria must have unique immutable keys")
        return self

    def digest(self) -> str:
        return hashlib.sha256(
            json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
