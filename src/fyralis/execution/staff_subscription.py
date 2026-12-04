"""Closed proposal for scheduled use of a qualified method on staff-selected records."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract

Label = Annotated[str, Field(min_length=1, max_length=200)]
Number = Annotated[str, Field(min_length=1, max_length=100)]
KeyColumns = Annotated[tuple[Label, ...], Field(min_length=1, max_length=4)]
Comparison = Literal["eq", "lt", "le", "gt", "ge"]


class ColumnFilter(Contract):
    column: Label
    equals: str = Field(max_length=1000)


class NumericColumnFilter(Contract):
    column: Label
    comparison: Comparison
    threshold: Number


class ProposedSource(Contract):
    table: int = Field(ge=1, le=64)
    keys: KeyColumns
    value: Label
    where: tuple[ColumnFilter, ...] = Field(default=(), max_length=12)
    where_numeric: tuple[NumericColumnFilter, ...] = Field(default=(), max_length=12)
    aggregate: Literal["one", "sum", "average"] = "one"
    row_id: Label | None = None
    row_id_scope: Literal["source", "group"] = "source"
    expected_rows: int | None = Field(default=None, ge=1, le=50000)
    multiply_by: Label | None = None
    unit: Label | None = None
    weight: Number = "1"


class ProposedCheck(Contract):
    sources: tuple[ProposedSource, ...] = Field(min_length=1, max_length=8)
    operation: Label
    comparison: Comparison
    threshold: Number
    products: tuple[
        Annotated[tuple[Annotated[int, Field(ge=0, lt=8)], ...], Field(min_length=1, max_length=2)],
        ...,
    ] = Field(
        default=(), max_length=8
    )


class KeySlot(Contract):
    slot: Label
    index: int = Field(ge=0, le=3)


class SourceSlot(Contract):
    slot: Label
    check: Literal["opening", "settlement"]
    index: int = Field(ge=0, le=7)
    field: Literal[
        "resource_id",
        "artifact_id",
        "logical_revision",
        "sha256",
        "media_type",
        "byte_count",
        "reference_json",
        "evidence_id",
        "payload_digest",
    ]


class ReferenceSlot(Contract):
    slot: Label
    reference: int = Field(ge=1, le=256)


class TextSlot(Contract):
    slot: Label
    template: str = Field(min_length=1, max_length=2000)


class FixedSlot(Contract):
    slot: Label
    value: str | int | bool


class StaffSubscriptionDraft(Contract):
    opening: ProposedCheck
    settlement: ProposedCheck
    key_slots: tuple[KeySlot, ...] = Field(default=(), max_length=64)
    source_slots: tuple[SourceSlot, ...] = Field(default=(), max_length=64)
    text_slots: tuple[TextSlot, ...] = Field(default=(), max_length=64)
    reference_slots: tuple[ReferenceSlot, ...] = Field(default=(), max_length=64)
    fixed_slots: tuple[FixedSlot, ...] = Field(default=(), max_length=64)
    case_slot: Label | None = None
    follow_up_seconds: int | None = Field(default=None, ge=1, le=31536000)
    progress_source: int | None = Field(
        default=None,
        ge=0,
        lt=8,
        description=(
            "Zero-based index in settlement.sources for the cumulative posted quantity that "
            "verifies how much of a staff commitment was met. Use null if none is taught."
        ),
    )
    duration_seconds: int = Field(ge=1, le=31536000)
    max_cases: int = Field(ge=1, le=100)
    max_runs: int = Field(ge=1, le=500)

    @model_validator(mode="after")
    def issued_progress_source(self) -> "StaffSubscriptionDraft":
        if self.progress_source is not None and self.progress_source >= len(
            self.settlement.sources
        ):
            raise ValueError("Choose an existing settlement source for cumulative progress")
        return self
