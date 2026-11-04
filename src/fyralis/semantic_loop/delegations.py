"""Explicit, bounded transfer of existing authority to one canonical Person."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from fyralis.foundation import Contract, ObjectId
from fyralis.semantic_loop.authority import AuthorityScope

DelegationStatus = Literal["proposed", "accepted", "revoked"]


class Delegation(Contract):
    delegation_id: Annotated[str, Field(min_length=1, max_length=200)]
    parent_binding_id: Annotated[str, Field(min_length=1, max_length=200)]
    delegator_object_id: ObjectId
    delegate_object_id: ObjectId
    scope: AuthorityScope
    target_goal_ids: Annotated[tuple[str, ...], Field(min_length=1, max_length=32)]
    rationale: Annotated[str, Field(min_length=1, max_length=2000)]
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    status: DelegationStatus = "proposed"
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None

    @field_validator("valid_from", "valid_to", "accepted_at", "revoked_at")
    @classmethod
    def aware_times(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Delegation times require an explicit timezone")
        return value

    @model_validator(mode="after")
    def coherent(self) -> "Delegation":
        if self.delegator_object_id == self.delegate_object_id:
            raise ValueError("Delegation requires a different delegate")
        if len(self.target_goal_ids) != len(set(self.target_goal_ids)):
            raise ValueError("Delegation targets must be unique")
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to <= self.valid_from
        ):
            raise ValueError("Delegation validity must end after it starts")
        if self.status == "proposed" and (
            self.accepted_at is not None or self.revoked_at is not None
        ):
            raise ValueError("Proposed Delegation cannot have a terminal timestamp")
        if self.status == "accepted" and (self.accepted_at is None or self.revoked_at is not None):
            raise ValueError("Accepted Delegation requires only accepted_at")
        if self.status == "revoked" and self.revoked_at is None:
            raise ValueError("Revoked Delegation requires revoked_at")
        return self


class DelegationVersion(Delegation):
    version: Annotated[int, Field(ge=1)]
    created_at: datetime


def delegation_is_active(delegation: Delegation, *, at: datetime) -> bool:
    return (
        delegation.status == "accepted"
        and (delegation.valid_from is None or delegation.valid_from <= at)
        and (delegation.valid_to is None or at < delegation.valid_to)
    )


__all__ = [
    "Delegation",
    "DelegationStatus",
    "DelegationVersion",
    "delegation_is_active",
]
