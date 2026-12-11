"""Publish a dated plant receiving brief from complete, independently controlled exports."""

import csv
import hashlib
import io
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, ValidationError

from fyralis.connectors import (
    invoice_validate_invoice_rows,
)
from fyralis.connectors import (
    invoice_parse_invoice_row,
)
from fyralis.tools import (
    load_invoice,
)
from fyralis.tools import (
    invoice_line_facts,
)
from fyralis.tools import (
    invoice_identity,
)
from fyralis.connectors import (
    invoice_import_invoice_export,
)
from fyralis.tools import (
    InvoiceLineFact,
)
from fyralis.tools import (
    InvoiceExportRow,
)
from fyralis.tools import (
    InvoiceChoice,
)
from fyralis.tools import (
    InvoiceIdentifier,
)
from fyralis.connectors import (
    invoice_export_fields,
)
from fyralis.tools import (
    ERP_RESOURCE,
)
from fyralis.connectors import CSV, JSON, read_table_with_rows, write_table
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore, ToolRejected, canonical_json

_LOCAL = ZoneInfo("Asia/Kathmandu")
_FILES = ("invoices", "movements", "controls")
_TYPES = ({"invoice"}, {"receipt", "return", "reversal"}, {"receipt_control"})


class DailyFinding(Contract):
    finding_id: str
    supplier_id: InvoiceIdentifier
    invoice_id: InvoiceIdentifier
    line_id: InvoiceIdentifier
    status: Literal["open", "changed", "cleared", "needs_review"]
    gap: str
    billed: str
    net_received: str
    unit: Literal["t"] = "t"
    invoice_row: int | None
    receipt_rows: dict[str, int]


class DailyReceivingReport(Contract):
    plant: InvoiceIdentifier
    as_of: AwareDatetime
    invoices: ArtifactRef
    movements: ArtifactRef
    controls: ArtifactRef
    findings: tuple[DailyFinding, ...]

    @property
    def day(self) -> date:
        return self.as_of.astimezone(_LOCAL).date()

    @property
    def sources(self) -> tuple[ArtifactRef, ...]:
        return self.invoices, self.movements, self.controls


class DailyReceivingView(Contract):
    expected_as_of: AwareDatetime
    status: Literal["ready", "awaiting_batch"]
    revision: ArtifactRef | None
    report: DailyReceivingReport | None


class DailyInvoiceSelection(Contract):
    invoice: InvoiceChoice
    as_of: AwareDatetime


def _checked_lines(
    plant: str, cutoff: datetime, files: tuple[bytes, bytes, bytes]
) -> dict[tuple[str, str, str], InvoiceLineFact]:
    batches: dict[tuple[str, str], list[InvoiceExportRow]] = defaultdict(list)
    used_movements: set[str] = set()
    for name, content, allowed in zip(_FILES, files, _TYPES, strict=True):
        header = next(csv.reader(io.StringIO(content.decode("utf-8-sig"))), [])
        columns = invoice_export_fields | ({"movement_count"} if name == "controls" else set())
        if set(header) != columns or len(header) != len(columns):
            raise ValueError(f"The {name} file differs from the reviewed daily CSV mapping")
        records = read_table_with_rows(content, CSV)
        if len(records) > 5000:
            raise ValueError(f"Use at most 5000 rows in the {name} file")
        for number, record in records:
            try:
                row = invoice_parse_invoice_row(number, record)
            except ValidationError as error:
                issue = error.errors(include_input=False, include_url=False)[0]
                raise ValueError(f"{name} row {number}: {issue['msg']}") from None
            if row.plant_id != plant or row.record_type not in allowed or row.posted_at > cutoff:
                raise ValueError(f"Check the plant, posting time and type in {name} row {number}")
            if row.record_type == "receipt_control" and row.posted_at != cutoff:
                raise ValueError("Use receiving controls generated for this exact posting cutoff")
            if row.receipt_id:
                if row.receipt_id in used_movements:
                    raise ValueError("Give each allocated movement a unique source identifier")
                used_movements.add(row.receipt_id)
            batches[(row.supplier_id, row.invoice_id)].append(row)

    if not batches:
        raise ValueError("An empty plant snapshot has no dated receiving controls")
    facts = {}
    for (supplier, invoice_id), group in sorted(batches.items()):
        rows = tuple(group)
        if not any(row.record_type == "receipt_control" for row in rows):
            raise ValueError(f"Supply independent receiving controls for invoice {invoice_id}")
        invoice_validate_invoice_rows(rows)
        for line in invoice_line_facts(rows, cutoff):
            facts[(supplier, invoice_id, line.line_id)] = line
    return facts


class DailyReceiving:
    def __init__(self, store: ArtifactStore):
        self.store = store

    @staticmethod
    def _id(plant: str) -> str:
        return "daily-receiving-" + hashlib.sha256(plant.encode()).hexdigest()

    def _read(
        self, principal: PrincipalContext, ref: ArtifactRef, plant: str
    ) -> DailyReceivingReport:
        report = DailyReceivingReport.model_validate_json(self.store.read(principal, ref))
        if (
            ref.artifact_id != self._id(plant)
            or report.plant != plant
            or self.store.manifest(principal, ref).sources != report.sources
        ):
            raise PermissionError("Daily receiving report custody changed")
        return report

    def view(
        self, principal: PrincipalContext, plant: str, expected_as_of: datetime
    ) -> DailyReceivingView:
        ref = self.store.head(principal, ERP_RESOURCE, self._id(plant))
        report = self._read(principal, ref, plant) if ref else None
        day = expected_as_of.astimezone(_LOCAL).date()
        if report and report.day > day:
            raise ValueError("Select the latest published reporting day or a later day")
        return DailyReceivingView(
            expected_as_of=expected_as_of,
            status="ready" if report and report.as_of >= expected_as_of else "awaiting_batch",
            revision=ref,
            report=report,
        )

    def open_exception(
        self, principal: PrincipalContext, plant: str, revision: int, finding_id: str
    ) -> DailyInvoiceSelection:
        batch = self.store.head(principal, ERP_RESOURCE, self._id(plant))
        if batch is None or batch.logical_revision != revision:
            raise ValueError("Refresh the daily brief and choose a current exception")
        report = self._read(principal, batch, plant)
        finding = next(
            (
                r
                for r in report.findings
                if r.finding_id == finding_id
                and r.status in {"open", "changed"}
                and r.invoice_row is not None
            ),
            None,
        )
        if finding is None:
            raise ValueError("Choose an open receiving exception with ERP evidence")
        key = invoice_identity(principal, finding.supplier_id, finding.invoice_id)
        artifact_id = "invoice-" + key
        head = self.store.head(principal, ERP_RESOURCE, artifact_id)
        if head is not None:
            original = load_invoice(self.store, principal, head).source.original
            if self.store.manifest(principal, original).sources == (batch,):
                return DailyInvoiceSelection(
                    invoice=InvoiceChoice(
                        key=key,
                        invoice_id=finding.invoice_id,
                        supplier_id=finding.supplier_id,
                        plant_id=plant,
                        revision=head,
                    ),
                    as_of=report.as_of,
                )
        with localcontext() as context:
            context.prec = 48
            total = Decimal(0)
            rows = []
            for source in report.sources:
                for number, record in read_table_with_rows(self.store.read(principal, source), CSV):
                    if (record["supplier_id"], record["invoice_id"]) != (
                        finding.supplier_id,
                        finding.invoice_id,
                    ):
                        continue
                    if record["record_type"] == "invoice":
                        total += invoice_parse_invoice_row(number, record).tonnes
                    rows.append(
                        {
                            **record,
                            "movement_count": record.get("movement_count", ""),
                            "export_revision": "daily-" + batch.sha256,
                        }
                    )
        if self.store.head(principal, ERP_RESOURCE, batch.artifact_id) != batch:
            raise ValueError("Refresh the daily brief and choose a current exception")
        ref = invoice_import_invoice_export(
            self.store,
            principal,
            ERP_RESOURCE,
            "daily-invoice:" + batch.sha256 + ":" + key,
            write_table(rows, CSV),
            CSV,
            total,
            expected_invoice=artifact_id,
            expected_revision=head.logical_revision if head else None,
            original_sources=(batch,),
        )
        return DailyInvoiceSelection(
            invoice=InvoiceChoice(
                key=key,
                invoice_id=finding.invoice_id,
                supplier_id=finding.supplier_id,
                plant_id=plant,
                revision=ref,
            ),
            as_of=report.as_of,
        )

    def publish(
        self,
        principal: PrincipalContext,
        plant: str,
        cutoff: datetime,
        expected_revision: int | None,
        files: tuple[bytes, bytes, bytes],
    ) -> ArtifactRef:
        cutoff = cutoff.astimezone(UTC)
        artifact_id = self._id(plant)
        head = self.store.head(principal, ERP_RESOURCE, artifact_id)
        previous = self._read(principal, head, plant) if head else None
        hashes = tuple(hashlib.sha256(content).hexdigest() for content in files)
        if head and previous:
            if previous.as_of > cutoff:
                raise ValueError("An older posting cutoff cannot replace the current daily report")
            if previous.as_of == cutoff and tuple(ref.sha256 for ref in previous.sources) == hashes:
                return head
        if (head.logical_revision if head else None) != expected_revision:
            raise ToolRejected(
                "revision_conflict", "Read the current daily report and correct expected_revision."
            )

        # A corrected export can cover the same cutoff. An older version of those files
        # must not undo the correction, even if delivered again with the current revision.
        prior_ref, prior_report = head, previous
        while prior_ref and prior_report and prior_report.as_of == cutoff:
            before = self.store.manifest(principal, prior_ref).previous_revision
            if before is None:
                break
            prior_ref = self.store.reference(principal, ERP_RESOURCE, artifact_id, before)
            prior_report = self._read(principal, prior_ref, plant)
            if (
                prior_report.as_of == cutoff
                and tuple(ref.sha256 for ref in prior_report.sources) == hashes
            ):
                raise ValueError("A superseded daily batch cannot replace the corrected batch")

        facts = _checked_lines(plant, cutoff, files)
        findings = _findings(artifact_id, cutoff, facts, previous)
        source_refs = []
        for content, digest in zip(files, hashes, strict=True):
            source_id = "daily-receiving-source-" + digest
            ref = self.store.head(principal, ERP_RESOURCE, source_id)
            if ref is None:
                ref = self.store.put(principal, source_id, ERP_RESOURCE, source_id, content, CSV)
            if ref.sha256 != digest or ref.media_type != CSV:
                raise PermissionError("Daily receiving source differs from the submitted export")
            source_refs.append(ref)
        report = DailyReceivingReport(
            plant=plant,
            as_of=cutoff,
            invoices=source_refs[0],
            movements=source_refs[1],
            controls=source_refs[2],
            findings=findings,
        )
        raw = canonical_json(report.model_dump(mode="json")).encode()
        command_id = artifact_id + ":" + hashlib.sha256(raw).hexdigest()
        return self.store.put(
            principal,
            command_id,
            ERP_RESOURCE,
            artifact_id,
            raw,
            JSON,
            expected_revision=expected_revision,
            sources=report.sources,
        )


def _findings(
    artifact_id: str,
    cutoff: datetime,
    facts: dict[tuple[str, str, str], InvoiceLineFact],
    previous: DailyReceivingReport | None,
) -> tuple[DailyFinding, ...]:
    old = (
        {(r.supplier_id, r.invoice_id, r.line_id): r for r in previous.findings} if previous else {}
    )
    same_day = previous is not None and previous.day == cutoff.astimezone(_LOCAL).date()
    findings = []
    for key in sorted(facts.keys() | old.keys()):
        line = facts.get(key)
        prior = old.get(key)
        tracked = prior is not None and prior.status != "cleared"
        if line and cutoff > line.grace_deadline and Decimal(line.gap) > 0:
            status: Literal["open", "changed", "cleared", "needs_review"] = (
                "changed" if tracked and prior and prior.gap != line.gap else "open"
            )
        elif line and Decimal(line.gap) <= 0 and prior and (tracked or same_day):
            status = "cleared"
        elif tracked:
            status = "needs_review"
        else:
            continue
        if line is None and prior:
            # A vanished line carries its last known figures but no current source row.
            findings.append(
                DailyFinding.model_validate(
                    {
                        **prior.model_dump(),
                        "status": status,
                        "invoice_row": None,
                        "receipt_rows": {},
                    }
                )
            )
        elif line is not None:
            supplier, invoice_id, line_id = key
            finding_id = hashlib.sha256(canonical_json([artifact_id, *key]).encode()).hexdigest()
            findings.append(
                DailyFinding(
                    finding_id="daily-gap-" + finding_id,
                    supplier_id=supplier,
                    invoice_id=invoice_id,
                    line_id=line_id,
                    status=status,
                    gap=line.gap,
                    billed=line.billed,
                    net_received=line.net_received,
                    invoice_row=line.invoice_row,
                    receipt_rows=line.receipt_rows,
                )
            )
    return tuple(findings)
