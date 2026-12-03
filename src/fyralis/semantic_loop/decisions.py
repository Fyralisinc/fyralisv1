"""Small, explicit decision contract used before a durable decision workflow exists."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract, EvidenceId, ObjectId
from fyralis.semantic_loop.authority import AuthorityBinding, AuthorityScope, authority_is_active

DecisionStatus = Literal["open", "committed", "obsolete"]
DecisionScope = Literal["decision", "approval", "delegation"]


class DecisionOption(Contract):
    option_id: Annotated[str, Field(min_length=1, max_length=200)]
    description: Annotated[str, Field(min_length=1, max_length=4000)]


class Decision(Contract):
    """A person-specific choice request; it cannot mutate State or Goal structure itself."""

    decision_id: Annotated[str, Field(min_length=1, max_length=200)]
    question: Annotated[str, Field(min_length=1, max_length=4000)]
    blocking_reason: Annotated[str, Field(min_length=1, max_length=4000)]
    authority_binding_id: Annotated[str, Field(min_length=1, max_length=200)]
    authority_binding_version: Annotated[int, Field(ge=1)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    required_scope: DecisionScope
    related_goal_ids: Annotated[tuple[str, ...], Field(min_length=1, max_length=32)]
    constraints: Annotated[tuple[str, ...], Field(max_length=32)] = ()
    options: Annotated[tuple[DecisionOption, ...], Field(min_length=1, max_length=16)]
    basis_evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=64)]
    status: DecisionStatus = "open"
    chosen_option_id: str | None = None
    committed_by: ObjectId | None = None
    committed_via_delegation_id: str | None = None
    committed_at: datetime | None = None

    @model_validator(mode="after")
    def coherent(self) -> "Decision":
        if len(self.related_goal_ids) != len(set(self.related_goal_ids)):
            raise ValueError("Decision Goal references must be unique")
        if len(self.basis_evidence_ids) != len(set(self.basis_evidence_ids)):
            raise ValueError("Decision basis Evidence must be unique")
        option_ids = tuple(option.option_id for option in self.options)
        if len(option_ids) != len(set(option_ids)):
            raise ValueError("Decision options must be unique")
        committed = (self.chosen_option_id, self.committed_by, self.committed_at)
        if self.status == "committed":
            if any(value is None for value in committed):
                raise ValueError("Committed decision requires choice, actor, and timestamp")
            if self.chosen_option_id not in option_ids:
                raise ValueError("Committed choice must be a declared option")
        elif any(value is not None for value in (*committed, self.committed_via_delegation_id)):
            raise ValueError("Only committed decisions may have a choice receipt")
        return self


class DecisionVersion(Decision):
    version: Annotated[int, Field(ge=1)]
    created_at: datetime


class WaitingOnUserItem(Contract):
    """Derived only from an unresolved decision with active, matching authority."""

    item_id: str
    user_object_id: ObjectId
    type: DecisionScope
    title: str
    why: str
    blocking_goal_ids: tuple[str, ...]
    authority_binding_id: str
    required_input: str
    created_at: datetime


def waiting_on_user(
    decision: Decision,
    authority: AuthorityBinding,
    *,
    created_at: datetime,
) -> WaitingOnUserItem | None:
    """Return no item when a decision is settled, stale, or outside its stated authority."""
    if (
        decision.status != "open"
        or decision.authority_binding_id != authority.binding_id
        or decision.required_scope != authority.scope
        or (
            decision.authority_binding_version is not None
            and decision.authority_binding_version != getattr(authority, "version", None)
        )
        or not authority_is_active(authority, at=created_at)
        or not set(decision.related_goal_ids).issubset(authority.target_goal_ids)
    ):
        return None
    return WaitingOnUserItem(
        item_id=decision.decision_id,
        user_object_id=authority.subject_object_id,
        type=decision.required_scope,
        title=decision.question,
        why=decision.blocking_reason,
        blocking_goal_ids=decision.related_goal_ids,
        authority_binding_id=authority.binding_id,
        required_input=decision.question,
        created_at=created_at,
    )


def decision_scope(scope: AuthorityScope) -> DecisionScope | None:
    """Only authority scopes with an executable human choice create a decision request."""
    if scope == "decision":
        return "decision"
    if scope == "approval":
        return "approval"
    if scope == "delegation":
        return "delegation"
    return None


__all__ = [
    "Decision",
    "DecisionOption",
    "DecisionScope",
    "DecisionStatus",
    "DecisionVersion",
    "WaitingOnUserItem",
    "decision_scope",
    "waiting_on_user",
]
