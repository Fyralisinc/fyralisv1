"""Invoice artifact contracts, exact quantities, and scoped ERP readback."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, InvalidOperation, localcontext
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, Field, ValidationInfo, field_validator

from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore, ToolRef, ToolRejected, canonical_json

INVOICE_JSON = "application/json"

ERP_RESOURCE = "erp-invoices"
REPORTS_RESOURCE = "invoice-reports"
INSPECT_INVOICE = ToolRef(tool_id="invoice.inspect", version=1)
REPORT_INVOICE = ToolRef(tool_id="invoice.report", version=1)
VERIFY_INVOICE = ToolRef(tool_id="invoice.verify", version=1)

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}$")]
GraceRule = Literal["all_positive", "at_or_after", "after"]
RecordType = Literal["invoice", "receipt", "return", "reversal", "receipt_control"]


def invoice_digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def invoice_quantity(value: object) -> Decimal:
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


def invoice_quantity_text(value: Decimal) -> str:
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
    movement_count: Annotated[int, Field(ge=0, le=5000)] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @field_validator("unit", mode="before")
    @classmethod
    def mass_unit(cls, value: object) -> object:
        if isinstance(value, str):
            unit = value.strip().lower()
            if unit in {"kg", "kgm"}:
                return "kg"
            if unit in {"t", "tne"}:
                return "t"
        raise ValueError(
            "Use kg or tonnes; convert bags only with an approved item-specific weight"
        )

    @field_validator("quantity", mode="before")
    @classmethod
    def valid_quantity(cls, value: object, info: ValidationInfo) -> Decimal:
        result = invoice_quantity(value)
        if (
            result < 0
            or (result == 0 and info.data.get("record_type") != "receipt_control")
            or result.adjusted() > 17
            or int(result.as_tuple().exponent) < -9
        ):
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


def invoice_receiving_cutoff(rows: tuple[InvoiceExportRow, ...]) -> datetime | None:
    return next((r.posted_at for r in rows if r.record_type == "receipt_control"), None)


def require_report_cutoff(invoice: InvoiceSnapshot, cutoff: datetime) -> None:
    through = invoice_receiving_cutoff(invoice.rows)
    if through is not None and cutoff > through:
        raise ToolRejected(
            "uncovered_posting_cutoff",
            f"Use the covered posting cutoff {through.isoformat()} for this report.",
            fields=("as_of",),
        )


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
        result = invoice_quantity(value)
        if result <= 0:
            raise ValueError("An exception gap must be positive")
        return invoice_quantity_text(result)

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
    receipt_covered_through: AwareDatetime | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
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


def invoice_identity(principal: PrincipalContext, supplier_id: str, invoice_id: str) -> str:
    return invoice_digest([str(principal.tenant_id), supplier_id, invoice_id])


def load_invoice(
    store: ArtifactStore, principal: PrincipalContext, ref: ArtifactRef
) -> InvoiceSnapshot:
    if ref.resource_id != ERP_RESOURCE or ref.media_type != INVOICE_JSON:
        raise ValueError("Choose an accepted ERP invoice")
    snapshot = InvoiceSnapshot.model_validate_json(store.read(principal, ref))
    expected_key = invoice_identity(principal, snapshot.supplier_id, snapshot.invoice_id)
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
    covered = invoice_receiving_cutoff(invoice.rows)
    if covered is not None:
        as_of = min(as_of, covered)
    return InvoiceFacts(
        invoice_key=invoice.invoice_key,
        invoice_id=invoice.invoice_id,
        supplier_id=invoice.supplier_id,
        plant_id=invoice.plant_id,
        revision=ref,
        source=invoice.source,
        as_of=as_of,
        receipt_covered_through=covered,
        lines=invoice_line_facts(invoice.rows, as_of),
    )


def invoice_line_facts(
    rows: tuple[InvoiceExportRow, ...], as_of: datetime
) -> tuple[InvoiceLineFact, ...]:
    billed = {}
    movements: dict[str, list[InvoiceExportRow]] = defaultdict(list)
    for row in rows:
        if row.posted_at <= as_of:
            if row.record_type == "invoice":
                billed[row.line_id] = row
            elif row.record_type != "receipt_control":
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
                    billed=invoice_quantity_text(row.tonnes),
                    net_received=invoice_quantity_text(net),
                    gap=invoice_quantity_text(row.tonnes - net),
                    grace_deadline=row.grace_deadline,
                    invoice_row=row.physical_row,
                    receipt_rows={
                        entry.receipt_id: entry.physical_row
                        for entry in receipts
                        if entry.receipt_id is not None
                    },
                )
            )
    return tuple(facts)
