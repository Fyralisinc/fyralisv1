"""Read scoped ERP exports and verify invoice reports through native artifact custody."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Any, Literal, cast

from fyralis.connectors.operations.local_formats import (
    CSV,
    JSON,
    XLSX,
    _resource,
    read_table_with_rows,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import (
    ERP_RESOURCE as ERP_RESOURCE,
)
from fyralis.tools import (
    INSPECT_INVOICE as INSPECT_INVOICE,
)
from fyralis.tools import (
    REPORT_INVOICE as REPORT_INVOICE,
)
from fyralis.tools import (
    REPORTS_RESOURCE as REPORTS_RESOURCE,
)
from fyralis.tools import (
    VERIFY_INVOICE as VERIFY_INVOICE,
)
from fyralis.tools import (
    ArtifactOutput,
    ArtifactRef,
    ArtifactStore,
    InvoiceIdentifier,
    ToolBinding,
    ToolContext,
    ToolResource,
    canonical_json,
    confirmed_readback,
)
from fyralis.tools import (
    ExportSource as ExportSource,
)
from fyralis.tools import (
    GraceRule as GraceRule,
)
from fyralis.tools import (
    InvoiceChecks as InvoiceChecks,
)
from fyralis.tools import (
    InvoiceChoice as InvoiceChoice,
)
from fyralis.tools import (
    InvoiceExportRow as InvoiceExportRow,
)
from fyralis.tools import (
    InvoiceFacts as InvoiceFacts,
)
from fyralis.tools import (
    InvoiceFinding as InvoiceFinding,
)
from fyralis.tools import (
    InvoiceLineFact as InvoiceLineFact,
)
from fyralis.tools import (
    InvoicePage as InvoicePage,
)
from fyralis.tools import (
    InvoiceQuery as InvoiceQuery,
)
from fyralis.tools import (
    InvoiceReport as InvoiceReport,
)
from fyralis.tools import (
    InvoiceReportRow as InvoiceReportRow,
)
from fyralis.tools import (
    InvoiceSnapshot as InvoiceSnapshot,
)
from fyralis.tools import (
    InvoiceVerification as InvoiceVerification,
)
from fyralis.tools import (
    RecordType as RecordType,
)
from fyralis.tools import (
    invoice_digest as invoice_digest,
)
from fyralis.tools import (
    invoice_facts as invoice_facts,
)
from fyralis.tools import (
    invoice_identity as invoice_identity,
)
from fyralis.tools import (
    invoice_line_facts as invoice_line_facts,
)
from fyralis.tools import (
    invoice_quantity as invoice_quantity,
)
from fyralis.tools import (
    invoice_quantity_text as invoice_quantity_text,
)
from fyralis.tools import (
    invoice_receiving_cutoff as invoice_receiving_cutoff,
)
from fyralis.tools import (
    list_invoices as list_invoices,
)
from fyralis.tools import (
    load_invoice as load_invoice,
)
from fyralis.tools import (
    require_report_cutoff as require_report_cutoff,
)
from fyralis.tools import (
    resolve_invoice as resolve_invoice,
)

Identifier = InvoiceIdentifier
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


def _parse_export(
    raw: bytes, media_type: str, sheet: str | None, expected_total: Decimal | str
) -> tuple[InvoiceExportRow, ...]:
    if media_type not in {CSV, XLSX} or (media_type == CSV and sheet is not None):
        raise ValueError("Use a CSV or a values-only XLSX export")
    records = read_table_with_rows(raw, media_type, sheet)
    if not records or len(records) > 5000:
        raise ValueError("Use a nonempty export of one invoice with at most 5000 records")
    rows = tuple(parse_invoice_row(number, record) for number, record in records)
    validate_invoice_rows(rows)
    with localcontext() as context:
        context.prec = 48
        if sum(r.tonnes for r in rows if r.record_type == "invoice") != invoice_quantity(
            expected_total
        ):
            raise ValueError("Billed invoice total does not match the Finance control total")
    return rows


def parse_invoice_row(number: int, record: dict[str, Any]) -> InvoiceExportRow:
    if set(record) - {"movement_count"} != EXPORT_FIELDS:
        raise ValueError("ERP export columns differ from the reviewed invoice mapping")
    optional = {key: record[key] or None for key in ("receipt_id", "grace_deadline")}
    count = record.get("movement_count")
    if record["record_type"] == "receipt_control":
        if (
            not isinstance(count, (int, str))
            or not str(count).isascii()
            or not str(count).isdecimal()
        ):
            raise ValueError("A receiving control requires the ERP movement count")
        optional["movement_count"] = int(count)
    elif count not in (None, ""):
        raise ValueError("The ERP movement count belongs only on a receiving control")
    elif "movement_count" in record:
        optional["movement_count"] = None
    return InvoiceExportRow.model_validate({**record, **optional, "physical_row": number})


def validate_invoice_rows(rows: tuple[InvoiceExportRow, ...]) -> None:
    identities = {(r.supplier_id, r.invoice_id, r.plant_id, r.export_revision) for r in rows}
    if len(identities) != 1:
        raise ValueError("Each export publishes one invoice at a single ERP revision")
    lines = {r.line_id: r for r in rows if r.record_type == "invoice"}
    if not lines or len(lines) != sum(r.record_type == "invoice" for r in rows):
        raise ValueError("ERP invoice rows need unique line IDs")
    receipts = set()
    controls: dict[str, InvoiceExportRow] = {}
    for row in rows:
        if row.record_type == "invoice":
            if row.receipt_id is not None or row.grace_deadline is None:
                raise ValueError("Invoice lines require a grace deadline and no receipt ID")
            continue
        if row.record_type == "receipt_control":
            if (
                row.line_id in controls
                or row.line_id not in lines
                or row.po_line_id != lines[row.line_id].po_line_id
                or row.receipt_id is not None
                or row.grace_deadline is not None
            ):
                raise ValueError("Each receiving control must identify exactly one billed PO line")
            controls[row.line_id] = row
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
        if controls:
            cutoffs = {row.posted_at for row in controls.values()}
            if controls.keys() != lines.keys() or len(cutoffs) != 1:
                raise ValueError("Supply a receiving control for every invoice line at one cutoff")
            cutoff = next(iter(cutoffs))
            net: dict[str, Decimal] = defaultdict(Decimal)
            counts: dict[str, int] = defaultdict(int)
            for row in rows:
                if row.posted_at > cutoff:
                    raise ValueError("A posting is newer than the receiving control cutoff")
                if row.record_type in {"receipt", "return", "reversal"}:
                    counts[row.line_id] += 1
                    net[row.line_id] += row.tonnes if row.record_type == "receipt" else -row.tonnes
            if any(
                net[key] != row.tonnes or counts[key] != row.movement_count
                for key, row in controls.items()
            ):
                raise ValueError(
                    "Allocated receipts and adjustments differ from the receiving control"
                )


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
    original_sources: tuple[ArtifactRef, ...] = (),
) -> ArtifactRef:
    if resource_id != ERP_RESOURCE:
        raise PermissionError("Use the installed ERP workspace")
    rows = _parse_export(raw, media_type, sheet, expected_total)
    first = rows[0]
    invoice_key = invoice_identity(principal, first.supplier_id, first.invoice_id)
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
            covered = invoice_receiving_cutoff(rows)
            previous_cutoff = invoice_receiving_cutoff(existing.rows)
            if previous_cutoff and (covered is None or covered < previous_cutoff):
                raise ValueError("Retain the receiving controls and use a current source cutoff")
            if covered is None:
                previous_receipts = {r.receipt_id for r in existing.rows if r.receipt_id}
                received_ids = {r.receipt_id for r in rows if r.receipt_id}
                if previous_receipts - received_ids:
                    raise ValueError(
                        "Previously posted receipts are missing. Supply the complete movement "
                        "export or independent receiving controls for the corrected balances."
                    )
            prior = store.manifest(principal, head).previous_revision
            while prior is not None:
                historical = store.reference(principal, resource_id, artifact_id, prior)
                if (
                    load_invoice(store, principal, historical).export_revision
                    == first.export_revision
                ):
                    raise ValueError(
                        "This historical ERP revision cannot replace the current export"
                    )
                prior = store.manifest(principal, historical).previous_revision
    original_key = invoice_digest([str(principal.principal_id), command_id])
    original = store.put(
        principal,
        command_id + ":original",
        resource_id,
        "erp-export-" + original_key,
        raw,
        media_type,
        sources=original_sources,
    )
    snapshot = InvoiceSnapshot(
        invoice_key=invoice_key,
        supplier_id=first.supplier_id,
        invoice_id=first.invoice_id,
        plant_id=first.plant_id,
        export_revision=first.export_revision,
        billed_total_tonnes=invoice_quantity_text(invoice_quantity(expected_total)),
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
    as_of = current.as_of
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
                finding_id="invoice-gap-" + invoice_digest([current.invoice_key, line_id]),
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
            "covered_cutoff": facts.as_of == request.as_of,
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
        args = cast(InvoiceReport, value)
        ref = source(ctx, args)
        require_report_cutoff(load_invoice(store, ctx.principal, ref), args.as_of)
        return _resource(ctx, store, (ref,), destination=REPORTS_RESOURCE)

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
