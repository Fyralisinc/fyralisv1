"""Minimal explicit authority semantics for product work that needs a named human input."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract, EvidenceId, ObjectId

AuthorityScope = Literal[
    "goal_route_edit",
    "decision",
    "approval",
    "delegation",
]
AuthorityStatus = Literal["active", "revoked"]


class AuthorityBinding(Contract):
    """Evidence-grounded authority for a bounded product action, never inferred from a title."""

    binding_id: Annotated[str, Field(min_length=1, max_length=200)]
    subject_object_id: ObjectId
    scope: AuthorityScope
    target_goal_ids: Annotated[tuple[str, ...], Field(min_length=1, max_length=32)]
    rationale: Annotated[str, Field(min_length=1, max_length=2000)]
    basis_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=64)]
    delegable: bool = False
    status: AuthorityStatus = "active"
    valid_from: datetime | None = None
    valid_to: datetime | None = None

    @field_validator("valid_from", "valid_to")
    @classmethod
    def aware_window(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Authority validity requires an explicit timezone")
        return value

    @model_validator(mode="after")
    def coherent(self) -> "AuthorityBinding":
        if len(self.target_goal_ids) != len(set(self.target_goal_ids)):
            raise ValueError("Authority targets must be unique")
        if len(self.basis_evidence_ids) != len(set(self.basis_evidence_ids)):
            raise ValueError("Authority basis Evidence must be unique")
        if any(not goal_id.strip() for goal_id in self.target_goal_ids):
            raise ValueError("Authority targets must be nonempty")
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to <= self.valid_from
        ):
            raise ValueError("Authority validity must end after it starts")
        return self


class AuthorityBindingVersion(AuthorityBinding):
    version: Annotated[int, Field(ge=1)]
    created_at: datetime


def authority_is_active(binding: AuthorityBinding, *, at: datetime) -> bool:
    return (
        binding.status == "active"
        and (binding.valid_from is None or binding.valid_from <= at)
        and (binding.valid_to is None or at < binding.valid_to)
    )


__all__ = [
    "AuthorityBinding",
    "AuthorityBindingVersion",
    "AuthorityScope",
    "AuthorityStatus",
    "authority_is_active",
]
