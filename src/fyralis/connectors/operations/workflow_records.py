"""Staff-taught comparisons on immutable tabular originals, with inspectable row links."""

import csv
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from io import StringIO
from math import prod
from operator import eq, ge, gt, le, lt
from typing import Annotated, Literal, Protocol, cast

from pydantic import Field, field_validator, model_validator

from fyralis.connectors.operations.local_formats import (
    CSV,
    _quantity,
    _resource,
    read_table_with_rows,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import (
    ArtifactOutput,
    ArtifactRef,
    ArtifactStore,
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    confirmed_readback,
)

REPORTS_RESOURCE = "workflow-reports"
RECORDS_CHECK = ToolRef(tool_id="records.check", version=1)
RECORDS_REPORT = ToolRef(tool_id="records.report", version=1)
VERIFY_RECORDS = ToolRef(tool_id="records.verify", version=1)
MEASURE_RECORDS = ToolRef(tool_id="records.measure", version=1)

Column = Annotated[str, Field(min_length=1, max_length=200)]
KeyColumns = Annotated[tuple[Column, ...], Field(min_length=1, max_length=4)]
Number = Annotated[str, Field(min_length=1, max_length=100)]
Compare = Literal["eq", "lt", "le", "gt", "ge"]
OperandIndex = Annotated[int, Field(ge=0, le=7)]
ProductTerm = Annotated[tuple[OperandIndex, ...], Field(min_length=1, max_length=2)]
_PROGRESS = frozenset({"accepted_pending", "unallocated", "unfulfilled"})
_COMPARE: dict[Compare, Callable[[Decimal | Fraction, Decimal | Fraction], bool]] = {
    "eq": eq,
    "lt": lt,
    "le": le,
    "gt": gt,
    "ge": ge,
}


class _OriginalReader(Protocol):
    def read(self, principal: PrincipalContext, ref: ArtifactRef) -> bytes: ...


def _decimal(value: str) -> Decimal:
    try:
        return _quantity(value)
    except ArithmeticError as error:
        raise ValueError("Supply a finite decimal number") from error


class NumericPredicate(Contract):
    column: Column
    comparison: Compare
    threshold: Number

    @field_validator("threshold")
    @classmethod
    def finite_threshold(cls, value: str) -> str:
        _decimal(value)
        return value


class RecordGroupAnchor(Contract):
    column: Column
    value: Column


class RecordSource(Contract):
    source: ArtifactRef
    keys: KeyColumns = Field(
        description="Exact match columns, in the same key order in each source."
    )
    value: Column
    where: dict[Column, str] = Field(default_factory=dict, max_length=12)
    where_numeric: tuple[NumericPredicate, ...] = Field(
        default=(), max_length=12, description="All numeric filters must pass."
    )
    aggregate: Literal["one", "sum", "average"] = Field(
        default="one",
        description="Use one row per key, sum distinct rows, or average an exact row count.",
    )
    row_id: Column | None = None
    row_id_scope: Literal["source", "group"] = Field(
        default="source",
        description="Choose group when row IDs are unique only within each exact key.",
    )
    expected_rows: Annotated[int, Field(ge=1, le=50_000)] | None = None
    group_anchor: RecordGroupAnchor | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="Require exactly one selected row with this column value in each group.",
    )
    multiply_by: Column | None = Field(
        default=None, description="Multiply the value by this column within each source row."
    )
    unit: Column | None = None
    weight: Number = "1"
    sheet: Column | None = None

    @model_validator(mode="after")
    def columns(self) -> "RecordSource":
        if len(set(self.keys)) != len(self.keys):
            raise ValueError("Use distinct columns for the exact group key")
        if (self.aggregate != "one" or self.row_id_scope == "group") and self.row_id is None:
            raise ValueError("Declare a stable row identity before grouping or aggregating")
        if self.aggregate == "average" and self.expected_rows is None:
            raise ValueError("Declare the exact number of rows expected in each average")
        if self.source.resource_id == REPORTS_RESOURCE:
            raise ValueError("Select an original source separate from the report workspace")
        if not _decimal(self.weight):
            raise ValueError("Use a nonzero operand weight")
        return self


class RecordCheck(Contract):
    sources: tuple[RecordSource, ...] = Field(min_length=1, max_length=8)
    operation: Literal[
        "difference",
        "ratio",
        "sum",
        "sum_products",
        "accepted_pending",
        "unallocated",
        "unfulfilled",
    ] = Field(
        description=(
            "Use the keys in the first source. Difference subtracts later weighted operands "
            "from the first. Ratio divides the first weighted operand by the second. Sum adds all. "
            "Sum_products adds weighted terms defined by zero-based source indexes in products. "
            "For quantity progress supply requested, accepted and received, in that order, "
            "with matching units. accepted_pending is accepted minus received, unallocated "
            "is requested minus accepted, and unfulfilled is requested minus received."
        )
    )
    comparison: Compare
    threshold: Number
    products: tuple[ProductTerm, ...] = Field(
        default=(),
        max_length=8,
        description="Each term is one operand or the product of two weighted operands.",
    )

    @field_validator("threshold")
    @classmethod
    def finite_threshold(cls, value: str) -> str:
        _decimal(value)
        return value

    @model_validator(mode="after")
    def compatible(self) -> "RecordCheck":
        if len({len(source.keys) for source in self.sources}) != 1:
            raise ValueError(
                "A record match requires the same number of key columns in every source"
            )
        if self.operation == "ratio" and len(self.sources) != 2:
            raise ValueError("Choose exactly two sources for a ratio")
        if self.operation == "difference" and len(self.sources) < 2:
            raise ValueError("Choose at least two sources for a difference")
        if self.operation == "sum_products":
            if {index for term in self.products for index in term} != set(range(len(self.sources))):
                raise ValueError(
                    "Product terms must reference every source by its zero-based index"
                )
        elif self.products:
            raise ValueError("Only sum_products accepts product terms")
        if self.operation in _PROGRESS and (
            len(self.sources) != 3
            or any(
                not s.unit or _decimal(s.weight) != 1 or s.aggregate == "average"
                for s in self.sources
            )
        ):
            raise ValueError(
                "Choose requested, accepted and received in the same unit, with weight 1."
            )
        if len({s.unit is None for s in self.sources}) != 1:
            raise ValueError("Declare the unit column in every comparable source")
        return self


class RecordRow(Contract):
    key: tuple[str, ...]
    operands: tuple[str | None, ...]
    units: tuple[str | None, ...] = ()
    source_rows: tuple[tuple[int, ...], ...]
    value: str | None
    status: Literal["met", "unmet", "unknown"]
    reason: str | None
    anchor_rows: tuple[int | None, ...] = Field(default=(), exclude_if=lambda counts: not counts)


class RecordResult(Contract):
    sources: tuple[ArtifactRef, ...]
    rows: tuple[RecordRow, ...]
    complete: bool


class RecordMeasurements(Contract):
    checks: tuple[RecordCheck, ...] = Field(min_length=1, max_length=8)


class RecordMeasurementsResult(Contract):
    results: tuple[RecordResult, ...] = Field(min_length=1, max_length=8)
    complete: bool


class RecordReport(Contract):
    request: RecordCheck
    output_id: Column
    expected_revision: Annotated[int, Field(ge=1)] | None = None


class RecordVerification(Contract):
    request: RecordCheck
    report: ArtifactRef


class RecordProof(Contract):
    valid: bool
    complete: bool
    met: bool


@dataclass
class _Operand:
    numbers: list[int]
    total: Decimal = Decimal(0)
    unit: str | None = None
    error: str | None = None
    negative: bool = False
    anchor_rows: int = 0


class QuantityProgress(Contract):
    """Read-only measures from physical-contract-v13 9ec5530, physical_dispatch.OrderProgress."""

    requested: Decimal
    accepted: Decimal
    received: Decimal

    @property
    def accepted_pending(self) -> Decimal:
        return self.accepted - self.received

    @property
    def unallocated(self) -> Decimal:
        return self.requested - self.accepted

    @property
    def unfulfilled(self) -> Decimal:
        return self.requested - self.received


def _cell(row: dict[str, object], name: str) -> str:
    if name not in row:
        raise ValueError(f"Source column {name!r} is missing")
    value = row[name]
    return "" if value is None else str(value)


def _number(value: str, column: str, number: int) -> Decimal:
    try:
        return _quantity(value)
    except (ArithmeticError, ValueError) as error:
        raise ValueError(f"Invalid decimal in {column!r} at source row {number}") from error


def _index(
    store: _OriginalReader, principal: PrincipalContext, source: RecordSource
) -> dict[tuple[str, ...], _Operand]:
    records = read_table_with_rows(
        store.read(principal, source.source), source.source.media_type, source.sheet
    )
    by_key: dict[tuple[str, ...], _Operand] = {}
    ids: dict[tuple[str, ...], tuple[str, ...]] = {}
    predicates = [
        (p.column, _COMPARE[p.comparison], _quantity(p.threshold)) for p in source.where_numeric
    ]
    for number, row in records:
        if any(_cell(row, name) != required for name, required in source.where.items()):
            continue
        if not all(
            compare(_number(_cell(row, col), col, number), n) for col, compare, n in predicates
        ):
            continue
        key = tuple(_cell(row, name) for name in source.keys)
        if any(not value.strip() for value in key):
            raise ValueError(f"Source row {number} has an empty identity; clarify the record")
        operand = by_key.setdefault(key, _Operand([]))
        operand.numbers.append(number)
        anchor = source.group_anchor
        if anchor and _cell(row, anchor.column) == anchor.value:
            operand.anchor_rows += 1
        if source.aggregate == "one" and len(operand.numbers) != 1:
            operand.error = "Multiple source rows match a single-record field"
        if source.row_id:
            ident = _cell(row, source.row_id)
            identity = (*key, ident) if source.row_id_scope == "group" else (ident,)
            if not ident.strip():
                operand.error = "A matched row has no stable identity"
            elif identity in ids:
                operand.error = by_key[ids[identity]].error = (
                    "A source identity appears more than once"
                )
            ids[identity] = key
        if source.unit:
            unit = _cell(row, source.unit)
            if not unit.strip() or operand.unit not in {None, unit}:
                operand.error = "The matched rows have missing or inconsistent units"
            operand.unit = unit
        value = _cell(row, source.value)
        multiplier = _cell(row, source.multiply_by) if source.multiply_by else "1"
        if not value.strip() or not multiplier.strip():
            operand.error = "A matched source value is missing"
        else:
            quantity = _number(value, source.value, number)
            if source.multiply_by:
                quantity *= _number(multiplier, source.multiply_by, number)
            operand.total += quantity
            operand.negative |= quantity < 0
    if source.expected_rows is not None:
        for operand in by_key.values():
            if operand.error is None and len(operand.numbers) != source.expected_rows:
                operand.error = f"Expected {source.expected_rows} matched rows in the group"
    return by_key


def _operand_value(operand: _Operand | None, source: RecordSource) -> Fraction | None:
    if operand is None or operand.error:
        return None
    total = Fraction(operand.total)
    return total / len(operand.numbers) if source.aggregate == "average" else total


def _text(value: Fraction, *, ratio: bool = False) -> str:
    if not value:
        return "0"
    with localcontext() as display:
        # This bound keeps terminating decimals exact, including products with large scales.
        display.prec = (
            34 if ratio else len(str(abs(value.numerator))) + value.denominator.bit_length()
        )
        decimal = Decimal(value.numerator) / Decimal(value.denominator)
        if not ratio and Fraction(decimal) != value:
            display.prec = 34
            decimal = Decimal(value.numerator) / Decimal(value.denominator)
    token = format(decimal, "f")
    return token.rstrip("0").rstrip(".") if "." in token else token


def evaluate_records(
    store: _OriginalReader, principal: PrincipalContext, request: RecordCheck
) -> RecordResult:
    """Use the first source's selected keys; a missing or ambiguous operand cannot pass."""
    with localcontext() as arithmetic:
        arithmetic.prec = 512
        indexes = [_index(store, principal, source) for source in request.sources]
        weights = [_quantity(source.weight) for source in request.sources]
        threshold = _quantity(request.threshold)
        compare = _COMPARE[request.comparison]
        result = []
        for key in sorted(indexes[0]):
            operands = [index.get(key) for index in indexes]
            reason = next(
                (
                    "No matching source row" if item is None else item.error
                    for item in operands
                    if item is None or item.error
                ),
                None,
            )
            anchor_rows = tuple(
                item.anchor_rows if item is not None and source.group_anchor is not None else None
                for item, source in zip(operands, request.sources, strict=True)
            )
            for source, count in zip(request.sources, anchor_rows, strict=True):
                if source.group_anchor is not None and count is not None and count != 1:
                    anchor = source.group_anchor
                    reason = f"Expected one {anchor.value!r} row in {anchor.column!r} per group"
                    break
            units = {item.unit for item in operands if item and item.unit is not None}
            totals = [
                _operand_value(item, source)
                for item, source in zip(operands, request.sources, strict=True)
            ]
            if len(units) > 1:
                reason = "Matched sources use different units"
            value = None
            passed = False
            if reason is None:
                weighted = [
                    cast(Fraction, n) * Fraction(w) for n, w in zip(totals, weights, strict=True)
                ]
                if request.operation in _PROGRESS:
                    requested, accepted, received = weighted
                    if (
                        any(item and item.negative for item in operands)
                        or not 0 <= received <= accepted <= requested
                    ):
                        reason = (
                            "Nonnegative quantities must satisfy received <= accepted <= requested"
                        )
                    else:
                        requested_qty, accepted_qty, received_qty = (
                            item.total for item in operands if item is not None
                        )
                        progress = QuantityProgress(
                            requested=requested_qty, accepted=accepted_qty, received=received_qty
                        )
                        value = Fraction(getattr(progress, request.operation))
                elif request.operation == "ratio":
                    a, b = weighted
                    if not b:
                        reason = "The ratio denominator is zero"
                    else:
                        value = a / b
                elif request.operation == "sum_products":
                    value = sum(
                        (
                            prod((weighted[index] for index in term), start=Fraction(1))
                            for term in request.products
                        ),
                        Fraction(0),
                    )
                else:
                    value = (
                        weighted[0] - sum(weighted[1:], Fraction(0))
                        if request.operation == "difference"
                        else sum(weighted, Fraction(0))
                    )
                if value is not None:
                    passed = compare(value, threshold)
            result.append(
                RecordRow(
                    key=key,
                    operands=tuple(_text(n) if n is not None else None for n in totals),
                    units=tuple(
                        item.unit if item and not item.error else None for item in operands
                    ),
                    source_rows=tuple(tuple(item.numbers) if item else () for item in operands),
                    value=_text(value, ratio=request.operation == "ratio")
                    if value is not None
                    else None,
                    reason=reason,
                    status="unknown" if reason else "met" if passed else "unmet",
                    anchor_rows=anchor_rows
                    if any(count is not None for count in anchor_rows)
                    else (),
                )
            )
    return RecordResult(
        sources=tuple(source.source for source in request.sources),
        rows=tuple(result),
        complete=bool(result) and all(row.status != "unknown" for row in result),
    )


def _report_csv(request: RecordCheck, result: RecordResult) -> bytes:
    stream = StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    columns = [f"key_{i}" for i in range(1, len(request.sources[0].keys) + 1)]
    writer.writerow([*columns, "value", "status"])
    for row in result.rows:
        writer.writerow([*row.key, row.value, row.status])
    return stream.getvalue().encode()


def workflow_record_bindings(
    connection_id: str, store: ArtifactStore, *, source_resources: frozenset[str] | None = None
) -> tuple[ToolBinding, ...]:
    def original_refs(args: Contract) -> tuple[ArtifactRef, ...]:
        command = cast(RecordCheck | RecordReport | RecordVerification | RecordMeasurements, args)
        if isinstance(command, RecordMeasurements):
            checks = command.checks
        elif isinstance(command, RecordCheck):
            checks = (command,)
        else:
            checks = (command.request,)
        return tuple(dict.fromkeys(source.source for check in checks for source in check.sources))

    def resources(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        refs = original_refs(value)
        if source_resources is not None and any(
            r.resource_id not in source_resources for r in refs
        ):
            raise ToolRejected(
                "record_source_denied", "Choose an approved source for this workflow."
            )
        if isinstance(value, RecordVerification):
            if value.report.resource_id != REPORTS_RESOURCE:
                raise ToolRejected("record_report_denied", "Choose a saved workflow report.")
            refs += (value.report,)
        return _resource(
            ctx,
            store,
            refs,
            destination=REPORTS_RESOURCE if isinstance(value, RecordReport) else None,
        )

    def check(ctx: ToolContext, args: Contract) -> RecordResult:
        return evaluate(ctx, cast(RecordCheck, args))

    def evaluate(ctx: ToolContext, request: RecordCheck) -> RecordResult:
        try:
            return evaluate_records(store, ctx.principal, request)
        except (ArithmeticError, ValueError) as error:
            raise ToolRejected("invalid_record_mapping", str(error)[:1000]) from error

    def measure(ctx: ToolContext, args: Contract) -> RecordMeasurementsResult:
        measurements = cast(RecordMeasurements, args)
        results = tuple(evaluate(ctx, request) for request in measurements.checks)
        return RecordMeasurementsResult(results=results, complete=all(r.complete for r in results))

    def save(ctx: ToolContext, args: Contract) -> ArtifactOutput:
        command = cast(RecordReport, args)
        result = evaluate(ctx, command.request)
        ctx.check_dispatch()
        ref = store.put(
            ctx.principal,
            ctx.command_id,
            REPORTS_RESOURCE,
            command.output_id,
            _report_csv(command.request, result),
            CSV,
            expected_revision=command.expected_revision,
            sources=tuple(dict.fromkeys(result.sources)),
        )
        return ArtifactOutput(artifacts=(ref,))

    def saved(ctx: ToolContext, _: Contract) -> ArtifactOutput | None:
        ref = store.receipt(ctx.principal, REPORTS_RESOURCE, ctx.command_id)
        return ArtifactOutput(artifacts=(ref,)) if ref else None

    def verify(ctx: ToolContext, args: Contract) -> RecordProof:
        verification = cast(RecordVerification, args)
        ref = verification.report
        result = evaluate(ctx, verification.request)
        valid = (
            ref.resource_id == REPORTS_RESOURCE
            and ref.media_type == CSV
            and store.manifest(ctx.principal, ref).sources == tuple(dict.fromkeys(result.sources))
            and all(store.is_current(ctx.principal, r) for r in (*result.sources, ref))
            and store.read(ctx.principal, ref) == _report_csv(verification.request, result)
        )
        return RecordProof(
            valid=valid,
            complete=valid and result.complete,
            met=valid and result.complete and all(row.status == "met" for row in result.rows),
        )

    def source_refs(args: Contract, out: Contract) -> tuple[ArtifactRef, ...]:
        refs = original_refs(args)
        if isinstance(args, RecordVerification):
            refs += (args.report,)
        if isinstance(out, ArtifactOutput):
            refs += out.artifacts
        return refs

    def authorized(ctx: ToolContext, args: Contract, out: Contract) -> bool:
        return all(store.manifest(ctx.principal, ref) for ref in source_refs(args, out))

    def current(ctx: ToolContext, args: Contract, out: Contract) -> bool:
        return all(store.is_current(ctx.principal, ref) for ref in source_refs(args, out))

    return (
        ToolBinding(
            RECORDS_CHECK,
            "Match exact source keys and compare selected numeric fields; inspect row evidence.",
            "read",
            connection_id,
            RecordCheck,
            RecordResult,
            resources,
            check,
            authorize_output=authorized,
            output_is_current=current,
            authoritative_output_currentness=True,
        ),
        ToolBinding(
            RECORDS_REPORT,
            "Save the key, value and check status as a CSV linked to its originals.",
            "write",
            connection_id,
            RecordReport,
            ArtifactOutput,
            resources,
            save,
            confirmed_readback(saved),
            authorized,
            current,
        ),
        ToolBinding(
            VERIFY_RECORDS,
            "Verify the CSV against current originals. /met requires every selected key to pass.",
            "read",
            connection_id,
            RecordVerification,
            RecordProof,
            resources,
            verify,
            authorize_output=authorized,
            output_is_current=current,
            authoritative_output_currentness=True,
        ),
        ToolBinding(
            MEASURE_RECORDS,
            "Read several comparisons with current source revisions and exact row evidence.",
            "read",
            connection_id,
            RecordMeasurements,
            RecordMeasurementsResult,
            resources,
            measure,
            authorize_output=authorized,
            output_is_current=current,
            authoritative_output_currentness=True,
        ),
    )
