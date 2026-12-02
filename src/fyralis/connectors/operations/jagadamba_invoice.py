"""Read scoped ERP exports and verify invoice reports through native artifact custody."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal, cast

from pydantic import AwareDatetime, Field, field_validator

from fyralis.connectors.operations.local_formats import CSV, JSON, XLSX, _resource, read_table
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import (
    ArtifactOutput,
    ArtifactRef,
    ArtifactStore,
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolResource,
    canonical_json,
    confirmed_readback,
)

ERP_RESOURCE = "erp-invoices"
REPORTS_RESOURCE = "invoice-reports"
INSPECT_INVOICE = ToolRef(tool_id="invoice.inspect", version=1)
REPORT_INVOICE = ToolRef(tool_id="invoice.report", version=1)
VERIFY_INVOICE = ToolRef(tool_id="invoice.verify", version=1)

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]
GraceRule = Literal["all_positive", "at_or_after", "after"]
RecordType = Literal["invoice", "receipt", "return", "reversal"]
EXPORT_FIELDS = frozenset(
    {
        "record_type",
        "supplier_id",
        "invoice_id",
        "plant_id",
        "export_revision",
        "line_id",
        "po_line_id",
        "receipt_id",
        "quantity",
        "unit",
        "posted_at",
        "grace_deadline",
    }
)


def _digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def _quantity(value: object) -> Decimal:
    token = str(value)
    if len(token) > 48:
        raise ValueError("Use bounded decimal quantities")
    try:
        result = Decimal(token)
    except InvalidOperation as exc:
        raise ValueError("Use decimal quantities") from exc
    if not result.is_finite() or result.adjusted() > 20 or int(result.as_tuple().exponent) < -12:
        raise ValueError("Use finite quantities with at most 21 integer and 12 fractional digits")
    return result


def _quantity_text(value: Decimal) -> str:
    result = format(value, "f")
    return result.rstrip("0").rstrip(".") if "." in result else result


class InvoiceExportRow(Contract):
    record_type: RecordType
    supplier_id: Identifier
    invoice_id: Identifier
    plant_id: Identifier
    export_revision: Identifier
    line_id: Identifier
    po_line_id: Identifier
    receipt_id: Identifier | None
    quantity: Decimal
    unit: Literal["t", "kg"]
    posted_at: AwareDatetime
    grace_deadline: AwareDatetime | None
    physical_row: int

    @field_validator("quantity", mode="before")
    @classmethod
    def positive_quantity(cls, value: object) -> Decimal:
        result = _quantity(value)
        if result <= 0 or result.adjusted() > 17 or int(result.as_tuple().exponent) < -9:
            raise ValueError("Use positive ERP quantities with at most nine fractional digits")
        return result

    @field_validator("posted_at", "grace_deadline", mode="before")
    @classmethod
    def parse_timestamp(cls, value: object) -> object:
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        return value

    @property
    def tonnes(self) -> Decimal:
        return self.quantity if self.unit == "t" else self.quantity / 1000


class ExportSource(Contract):
    original: ArtifactRef
    sheet: str | None


class InvoiceSnapshot(Contract):
    invoice_key: str
    supplier_id: Identifier
    invoice_id: Identifier
    plant_id: Identifier
    export_revision: Identifier
    billed_total_tonnes: str
    source: ExportSource
    rows: tuple[InvoiceExportRow, ...]


class InvoiceChoice(Contract):
    key: str
    invoice_id: Identifier
    supplier_id: Identifier
    plant_id: Identifier
    revision: ArtifactRef


class InvoicePage(Contract):
    invoices: tuple[InvoiceChoice, ...]
    next_offset: int | None


class InvoiceQuery(Contract):
    invoice: Annotated[
        str, Field(pattern=r"^invoice-[0-9a-f]{64}$", description="ERP invoice artifact ID")
    ]
    invoice_revision: Annotated[int, Field(ge=1)] | None = None
    as_of: AwareDatetime


class InvoiceReport(InvoiceQuery):
    grace_rule: Annotated[
        GraceRule,
        Field(
            description=(
                "all_positive includes every positive gap. at_or_after includes exact "
                "deadlines. after requires a strictly expired grace period."
            )
        ),
    ]
    output_id: Annotated[
        str,
        Field(min_length=1, max_length=200, description="Distinct internal report ID for this run"),
    ]


class InvoiceVerification(Contract):
    request: InvoiceReport
    report: ArtifactRef


class InvoiceReportRow(Contract):
    line_id: Identifier
    gap: str
    unit: Literal["t"] = "t"
    receipt_ids: tuple[Identifier, ...]

    @field_validator("gap", mode="before")
    @classmethod
    def normalize_gap(cls, value: object) -> str:
        result = _quantity(value)
        if result <= 0:
            raise ValueError("An exception gap must be positive")
        return _quantity_text(result)

    @field_validator("receipt_ids")
    @classmethod
    def ordered_receipts(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if len(value) != len(set(value)):
            raise ValueError("Receipt references must be unique")
        return tuple(sorted(value))


class InvoiceLineFact(Contract):
    line_id: Identifier
    po_line_id: Identifier
    billed: str
    net_received: str
    gap: str
    unit: Literal["t"] = "t"
    grace_deadline: AwareDatetime
    invoice_row: int
    receipt_rows: dict[str, int]


class InvoiceFacts(Contract):
    calculation_version: Literal[1] = 1
    invoice_key: str
    invoice_id: Identifier
    supplier_id: Identifier
    plant_id: Identifier
    revision: ArtifactRef
    source: ExportSource
    as_of: AwareDatetime
    lines: tuple[InvoiceLineFact, ...]


class InvoiceChecks(Contract):
    valid: bool
    checks: dict[str, bool]


class InvoiceFinding(Contract):
    finding_id: str
    invoice_key: str
    line_id: Identifier
    status: Literal["open", "resolved", "needs_review"]
    gap: str | None
    unit: Literal["t"] = "t"
    invoice_revision: ArtifactRef
    last_open_revision: ArtifactRef | None
    as_of: AwareDatetime


def _physical_rows(raw: bytes, media_type: str, sheet: str | None) -> tuple[int, ...]:
    # read_table has already verified dimensions, the archive and workbook contents.
    if media_type == CSV:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        next(reader)
        locations: list[int] = []
        while True:
            first_line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                return tuple(locations)
            if row:
                locations.append(first_line)
    from openpyxl import load_workbook  # type: ignore[import-untyped]

    if sheet is None:
        raise ValueError("Choose the ERP worksheet")
    workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        return tuple(
            number
            for number, values in enumerate(workbook[sheet].iter_rows(values_only=True), start=1)
            if number > 1 and any(value is not None for value in values)
        )
    finally:
        workbook.close()


def _parse_export(
    raw: bytes, media_type: str, sheet: str | None, expected_total: Decimal | str
) -> tuple[InvoiceExportRow, ...]:
    if media_type not in {CSV, XLSX} or (media_type == CSV and sheet is not None):
        raise ValueError("Use a CSV or a values-only XLSX export")
    records = read_table(raw, media_type, sheet)
    if not records or len(records) > 5000:
        raise ValueError("Use a nonempty export of one invoice with at most 5000 records")
    locations = _physical_rows(raw, media_type, sheet)
    rows = []
    for record, number in zip(records, locations, strict=True):
        if set(record) != EXPORT_FIELDS:
            raise ValueError("ERP export columns differ from the reviewed invoice mapping")
        optional = {key: record[key] or None for key in ("receipt_id", "grace_deadline")}
        rows.append(InvoiceExportRow.model_validate({**record, **optional, "physical_row": number}))
    identities = {(r.supplier_id, r.invoice_id, r.plant_id, r.export_revision) for r in rows}
    if len(identities) != 1:
        raise ValueError("Each export publishes one invoice at a single ERP revision")
    lines = {r.line_id: r for r in rows if r.record_type == "invoice"}
    if not lines or len(lines) != sum(r.record_type == "invoice" for r in rows):
        raise ValueError("ERP invoice rows need unique line IDs")
    receipts = set()
    for row in rows:
        if row.record_type == "invoice":
            if row.receipt_id is not None or row.grace_deadline is None:
                raise ValueError("Invoice lines require a grace deadline and no receipt ID")
            continue
        if row.receipt_id is None or row.receipt_id in receipts or row.grace_deadline is not None:
            raise ValueError("Receipt and adjustment rows need unique IDs and no grace deadline")
        if row.line_id not in lines or lines[row.line_id].po_line_id != row.po_line_id:
            raise ValueError(
                "Each receipt needs an explicit matching invoice and PO line allocation"
            )
        receipts.add(row.receipt_id)
    with localcontext() as context:
        context.prec = 48
        if sum(r.tonnes for r in lines.values()) != _quantity(expected_total):
            raise ValueError("Billed invoice total does not match the Finance control total")
    return tuple(rows)


def import_invoice_export(
    store: ArtifactStore,
    principal: PrincipalContext,
    resource_id: str,
    command_id: str,
    raw: bytes,
    media_type: str,
    expected_total: Decimal | str,
    *,
    sheet: str | None = None,
    expected_revision: int | None = None,
    expected_invoice: str | None = None,
) -> ArtifactRef:
    if resource_id != ERP_RESOURCE:
        raise PermissionError("Use the installed ERP workspace")
    rows = _parse_export(raw, media_type, sheet, expected_total)
    first = rows[0]
    invoice_key = _digest([str(principal.tenant_id), first.supplier_id, first.invoice_id])
    artifact_id = "invoice-" + invoice_key
    if expected_invoice is not None and expected_invoice != artifact_id:
        raise ValueError("The ERP export does not match the selected invoice")
    saved = store.receipt(principal, resource_id, command_id)
    if saved is None:
        head = store.head(principal, resource_id, artifact_id)
        if head is not None:
            existing = load_invoice(store, principal, head)
            if existing.plant_id != first.plant_id:
                raise ValueError(
                    "An accepted invoice cannot change plants through an export update"
                )
            if existing.export_revision == first.export_revision:
                if (
                    existing.source.original.sha256 != hashlib.sha256(raw).hexdigest()
                    or existing.source.sheet != sheet
                ):
                    raise ValueError("This ERP revision already has different contents")
                return head
    original_key = _digest([str(principal.principal_id), command_id])
    original = store.put(
        principal,
        command_id + ":original",
        resource_id,
        "erp-export-" + original_key,
        raw,
        media_type,
    )
    snapshot = InvoiceSnapshot(
        invoice_key=invoice_key,
        supplier_id=first.supplier_id,
        invoice_id=first.invoice_id,
        plant_id=first.plant_id,
        export_revision=first.export_revision,
        billed_total_tonnes=_quantity_text(_quantity(expected_total)),
        source=ExportSource(original=original, sheet=sheet),
        rows=rows,
    )
    return store.put(
        principal,
        command_id,
        resource_id,
        artifact_id,
        canonical_json(snapshot.model_dump(mode="json")).encode(),
        JSON,
        expected_revision=expected_revision,
        sources=(original,),
    )


def load_invoice(
    store: ArtifactStore, principal: PrincipalContext, ref: ArtifactRef
) -> InvoiceSnapshot:
    if ref.resource_id != ERP_RESOURCE or ref.media_type != JSON:
        raise ValueError("Choose an accepted ERP invoice")
    snapshot = InvoiceSnapshot.model_validate_json(store.read(principal, ref))
    expected_key = _digest([str(principal.tenant_id), snapshot.supplier_id, snapshot.invoice_id])
    if (
        snapshot.invoice_key != expected_key
        or ref.artifact_id != "invoice-" + expected_key
        or store.manifest(principal, ref).sources != (snapshot.source.original,)
    ):
        raise ValueError(
            "Invoice identity or original provenance differs from the accepted revision"
        )
    return snapshot


def resolve_invoice(
    store: ArtifactStore, principal: PrincipalContext, invoice_id: str, revision: int | None = None
) -> ArtifactRef:
    try:
        ref = store.reference(principal, ERP_RESOURCE, invoice_id, revision)
    except KeyError:
        raise ValueError("Choose an accepted ERP invoice and revision") from None
    load_invoice(store, principal, ref)
    return ref


def list_invoices(
    store: ArtifactStore,
    principal: PrincipalContext,
    resource_id: str,
    *,
    offset: int = 0,
    limit: int = 100,
) -> InvoicePage:
    if resource_id != ERP_RESOURCE:
        raise PermissionError("Use the installed ERP workspace")
    page = store.index(principal, resource_id, offset, limit)
    invoices = []
    for ref in page.artifacts:
        if ref.artifact_id.startswith("invoice-"):
            item = load_invoice(store, principal, ref)
            invoices.append(
                InvoiceChoice(
                    key=item.invoice_key,
                    invoice_id=item.invoice_id,
                    supplier_id=item.supplier_id,
                    plant_id=item.plant_id,
                    revision=ref,
                )
            )
    return InvoicePage(invoices=tuple(invoices), next_offset=page.next_offset)


def invoice_facts(
    store: ArtifactStore, principal: PrincipalContext, ref: ArtifactRef, as_of: datetime
) -> InvoiceFacts:
    if as_of.utcoffset() is None:
        raise ValueError("Invoice cutoffs require a timezone offset")
    invoice = load_invoice(store, principal, ref)
    billed = {}
    movements: dict[str, list[InvoiceExportRow]] = defaultdict(list)
    for row in invoice.rows:
        if row.posted_at <= as_of:
            if row.record_type == "invoice":
                billed[row.line_id] = row
            else:
                movements[row.line_id].append(row)
    facts = []
    with localcontext() as context:
        context.prec = 48
        for line_id, row in sorted(billed.items()):
            if row.grace_deadline is None:
                raise ValueError("Accepted invoice is missing the grace deadline")
            receipts = movements[line_id]
            net = sum(
                (
                    entry.tonnes if entry.record_type == "receipt" else -entry.tonnes
                    for entry in receipts
                ),
                Decimal(0),
            )
            if net < 0:
                raise ValueError("Review the receipt reversal or return allocations")
            facts.append(
                InvoiceLineFact(
                    line_id=line_id,
                    po_line_id=row.po_line_id,
                    billed=_quantity_text(row.tonnes),
                    net_received=_quantity_text(net),
                    gap=_quantity_text(row.tonnes - net),
                    grace_deadline=row.grace_deadline,
                    invoice_row=row.physical_row,
                    receipt_rows={
                        entry.receipt_id: entry.physical_row
                        for entry in receipts
                        if entry.receipt_id is not None
                    },
                )
            )
    return InvoiceFacts(
        invoice_key=invoice.invoice_key,
        invoice_id=invoice.invoice_id,
        supplier_id=invoice.supplier_id,
        plant_id=invoice.plant_id,
        revision=ref,
        source=invoice.source,
        as_of=as_of,
        lines=tuple(facts),
    )


def _report_rows(facts: InvoiceFacts, rule: GraceRule) -> list[dict[str, Any]]:
    rows = []
    for line in facts.lines:
        after = facts.as_of > line.grace_deadline
        includes = (
            rule == "all_positive"
            or after
            or (rule == "at_or_after" and facts.as_of == line.grace_deadline)
        )
        if includes and Decimal(line.gap) > 0:
            rows.append(
                InvoiceReportRow(
                    line_id=line.line_id,
                    gap=line.gap,
                    receipt_ids=tuple(line.receipt_rows),
                ).model_dump(mode="json")
            )
    return rows


def invoice_findings(
    store: ArtifactStore, principal: PrincipalContext, ref: ArtifactRef, as_of: datetime
) -> tuple[InvoiceFinding, ...]:
    """Project one finding per bill line from retained, authorized ERP revisions."""
    current = invoice_facts(store, principal, ref, as_of)
    current_lines = {line.line_id: line for line in current.lines}
    historically_open: dict[str, ArtifactRef] = {}
    revision = store.manifest(principal, ref).previous_revision
    while revision is not None:
        previous = store.reference(principal, ref.resource_id, ref.artifact_id, revision)
        old = invoice_facts(store, principal, previous, as_of)
        for prior_row in _report_rows(old, "after"):
            historically_open.setdefault(prior_row["line_id"], previous)
        revision = store.manifest(principal, previous).previous_revision
    active = {row["line_id"] for row in _report_rows(current, "after")}
    findings = []
    for line_id in sorted(active | historically_open.keys()):
        line = current_lines.get(line_id)
        state: Literal["open", "resolved", "needs_review"]
        if line_id in active:
            state = "open"
        elif line is not None and Decimal(line.gap) <= 0:
            state = "resolved"
        else:
            state = "needs_review"
        findings.append(
            InvoiceFinding(
                finding_id="invoice-gap-" + _digest([current.invoice_key, line_id]),
                invoice_key=current.invoice_key,
                line_id=line_id,
                status=state,
                gap=line.gap if line is not None else None,
                invoice_revision=ref,
                last_open_revision=ref if state == "open" else historically_open.get(line_id),
                as_of=as_of,
            )
        )
    return tuple(findings)


def invoice_bindings(connection_id: str, store: ArtifactStore) -> tuple[ToolBinding, ...]:
    def source(ctx: ToolContext, args: InvoiceQuery) -> ArtifactRef:
        return resolve_invoice(store, ctx.principal, args.invoice, args.invoice_revision)

    def inspect(ctx: ToolContext, value: Contract) -> InvoiceFacts:
        args = cast(InvoiceQuery, value)
        return invoice_facts(store, ctx.principal, source(ctx, args), args.as_of)

    def report(ctx: ToolContext, value: Contract) -> ArtifactOutput:
        args = cast(InvoiceReport, value)
        ref = source(ctx, args)
        facts = invoice_facts(store, ctx.principal, ref, args.as_of)
        rows = _report_rows(facts, args.grace_rule)
        ctx.check_dispatch()
        saved = store.put(
            ctx.principal,
            ctx.command_id,
            REPORTS_RESOURCE,
            args.output_id,
            canonical_json(rows).encode(),
            JSON,
            sources=(ref,),
        )
        return ArtifactOutput(artifacts=(saved,))

    def verify(ctx: ToolContext, value: Contract) -> InvoiceChecks:
        args = cast(InvoiceVerification, value)
        request = args.request
        ref = source(ctx, request)
        manifest = store.manifest(ctx.principal, args.report)
        snapshot = load_invoice(store, ctx.principal, ref)
        original = store.read(ctx.principal, snapshot.source.original)
        original_rows = _parse_export(
            original,
            snapshot.source.original.media_type,
            snapshot.source.sheet,
            snapshot.billed_total_tonnes,
        )
        facts = invoice_facts(store, ctx.principal, ref, request.as_of)
        expected_rows = _report_rows(facts, request.grace_rule)
        checks = {
            "report_identity": args.report.resource_id == REPORTS_RESOURCE
            and args.report.artifact_id == request.output_id
            and args.report.media_type == JSON,
            "source_and_currentness": manifest.sources == (ref,)
            and store.is_current(ctx.principal, args.report),
            "original_rows": snapshot.rows == original_rows,
            "report_rows": json.loads(store.read(ctx.principal, args.report)) == expected_rows,
        }
        return InvoiceChecks(valid=all(checks.values()), checks=checks)

    def resolve_input(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        return _resource(ctx, store, (source(ctx, cast(InvoiceQuery, value)),))

    def resolve_report(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        return _resource(
            ctx, store, (source(ctx, cast(InvoiceReport, value)),), destination=REPORTS_RESOURCE
        )

    def resolve_verify(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        args = cast(InvoiceVerification, value)
        return _resource(ctx, store, (source(ctx, args.request), args.report))

    def saved(ctx: ToolContext, _: Contract) -> ArtifactOutput | None:
        ref = store.receipt(ctx.principal, REPORTS_RESOURCE, ctx.command_id)
        return ArtifactOutput(artifacts=(ref,)) if ref else None

    def report_authorized(ctx: ToolContext, _: Contract, value: Contract) -> bool:
        return all(
            store.manifest(ctx.principal, ref) for ref in cast(ArtifactOutput, value).artifacts
        )

    def report_current(ctx: ToolContext, _: Contract, value: Contract) -> bool:
        return all(
            store.is_current(ctx.principal, ref) for ref in cast(ArtifactOutput, value).artifacts
        )

    def facts_authorized(ctx: ToolContext, _: Contract, value: Contract) -> bool:
        return bool(store.manifest(ctx.principal, cast(InvoiceFacts, value).revision))

    def facts_current(ctx: ToolContext, _: Contract, value: Contract) -> bool:
        return store.is_current(ctx.principal, cast(InvoiceFacts, value).revision)

    return (
        ToolBinding(
            INSPECT_INVOICE,
            "Read accepted invoice and receipt facts, including cutoffs and original rows.",
            "read",
            connection_id,
            InvoiceQuery,
            InvoiceFacts,
            resolve_input,
            inspect,
            authorize_output=facts_authorized,
            output_is_current=facts_current,
            authoritative_output_currentness=True,
        ),
        ToolBinding(
            REPORT_INVOICE,
            "Write an internal invoice exception report with positive gaps and receipt IDs. "
            "Apply the reviewed grace rule and use the output ID selected for this run.",
            "write",
            connection_id,
            InvoiceReport,
            ArtifactOutput,
            resolve_report,
            report,
            confirmed_readback(saved),
            report_authorized,
            report_current,
        ),
        ToolBinding(
            VERIFY_INVOICE,
            "Independently check the exact report and original ERP line arithmetic. /valid "
            "is true only when the report, lineage, revision, and business rule agree.",
            "read",
            connection_id,
            InvoiceVerification,
            InvoiceChecks,
            resolve_verify,
            verify,
            authorize_output=lambda ctx, value, _: bool(resolve_verify(ctx, value)),
            output_is_current=lambda ctx, value, _: store.is_current(
                ctx.principal, cast(InvoiceVerification, value).report
            ),
            authoritative_output_currentness=True,
        ),
    )
