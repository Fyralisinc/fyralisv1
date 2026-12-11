"""Closed contracts for taught follow-ups over authorized, verified business findings."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from fyralis.execution.comparison_rules import ComparisonBand
from fyralis.foundation import Contract
from fyralis.tools import ArtifactRef

Identifier = Annotated[str, Field(min_length=1, max_length=160, pattern=r"^\S+$")]
Title = Annotated[str, Field(min_length=1, max_length=100, pattern=r"\S")]
Note = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"\S")]
Amount = Annotated[str, Field(pattern=r"^[0-9]{1,21}(\.[0-9]{1,12})?$")]


class FollowUpDefinition(Contract):
    title: Title
    preset: Identifier
    evidence: Literal["posted_cash", "finding_resolved"]
    follow_up_days: Annotated[int, Field(ge=1, le=90)]
    comparison_rule: ComparisonBand | None = None


class TeachFollowUp(FollowUpDefinition):
    operation: Literal["teach"]


class StartFollowUp(Contract):
    operation: Literal["start"]
    finding_id: Identifier
    due_date: date
    amount: Amount | None = None


class LogFollowUp(Contract):
    operation: Literal["log"]
    finding_id: Identifier
    next_follow_up: date | None = None


class ReadFollowUps(Contract):
    operation: Literal["read"]


FollowUpIntent = Annotated[
    TeachFollowUp | StartFollowUp | LogFollowUp | ReadFollowUps, Field(discriminator="operation")
]


class FollowUpCase(Contract):
    definition: FollowUpDefinition
    initial_note: Note
    next_follow_up: date
    last_note: Note | None = None
    opened_period: date | None = None
    comparison_subject: str | None = None


class FollowUpProgress(Contract):
    record: FollowUpCase
    status: Literal[
        "open", "awaiting_payment", "checking_erp", "missed", "part_paid", "paid", "resolved"
    ]
    due: bool
    source: ArtifactRef | None = None
    source_rows: tuple[Annotated[int, Field(ge=2)], ...] = ()
    verified_amount: str | None = None
    currency: str | None = None
