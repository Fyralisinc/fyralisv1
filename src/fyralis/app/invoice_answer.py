"""Pin and render invoice answers from the authorized ERP source rows."""

import re
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from fyralis.connectors import jagadamba_invoice
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore

_READ_PROMPT = re.compile(
    r"^(?:which |how much |how many |why (?:does|is|are|was|were) |"
    r"what (?:is|are|was|were|made|makes) |(?:please )?(?:show|explain|list) )",
    re.IGNORECASE,
)
_READ_SUBJECT = re.compile(
    r"\b(?:receipts?|received|receiving|billed|billing|quantity|quantities|gap|difference)\b",
    re.IGNORECASE,
)


def asks_for_invoice_breakdown(question: str) -> bool:
    question = question.strip()
    return bool(_READ_PROMPT.match(question) and _READ_SUBJECT.search(question))


class InvoiceAskContext(Contract):
    invoice: Annotated[str, Field(pattern=r"^invoice-[0-9a-f]{64}$")]
    revision: Annotated[int, Field(ge=1)] | None = None
    as_of: AwareDatetime
    line_id: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    calculation_version: Literal[1] = 1


class InvoiceAnswerSource(Contract):
    line_id: str
    row: int
    receipt_id: str | None = None


class InvoiceAskAnswer(Contract):
    context: InvoiceAskContext
    source: ArtifactRef
    sheet: str | None
    rows: tuple[InvoiceAnswerSource, ...]
    answer: str
    coverage: str


class InvoiceAnswerReader:
    def __init__(self, artifacts: ArtifactStore):
        self.artifacts = artifacts

    def read(self, principal: PrincipalContext, context: InvoiceAskContext) -> InvoiceAskAnswer:
        ref = jagadamba_invoice.resolve_invoice(
            self.artifacts, principal, context.invoice, context.revision
        )
        facts = jagadamba_invoice.invoice_facts(self.artifacts, principal, ref, context.as_of)
        if facts.calculation_version != context.calculation_version:
            raise ValueError("The selected invoice calculation version is unavailable")
        context = context.model_copy(update={"revision": ref.logical_revision})
        snapshot = jagadamba_invoice.load_invoice(self.artifacts, principal, ref)
        lines = [line for line in facts.lines if context.line_id in {None, line.line_id}]
        if context.line_id is not None and not lines:
            raise ValueError("The selected line is unavailable at that posting cutoff")
        # A compact answer can always be traced to its exact source rows.
        shown = lines[:12]
        movements_by_line: dict[str, dict[str, jagadamba_invoice.InvoiceExportRow]] = {}
        for entry in snapshot.rows:
            if entry.receipt_id is not None:
                movements_by_line.setdefault(entry.line_id, {})[entry.receipt_id] = entry
        sources = []
        paragraphs = []
        limited = len(shown) != len(lines)
        for line in shown:
            billed, received, gap = line.billed, line.net_received, Decimal(line.gap)
            if gap > 0:
                difference = f"{gap:f} t billed above receipts"
            elif gap < 0:
                difference = f"{-gap:f} t received above billed quantity"
            else:
                difference = "no difference"
            sources.append(InvoiceAnswerSource(line_id=line.line_id, row=line.invoice_row))
            shown_receipts = list(line.receipt_rows.items())[:16]
            limited |= len(shown_receipts) != len(line.receipt_rows)
            entries = []
            for receipt_id, row in shown_receipts:
                receipt = movements_by_line[line.line_id][receipt_id]
                entries.append(
                    f"{receipt_id} ({receipt.record_type}, {receipt.quantity:f} {receipt.unit}, "
                    f"row {row})"
                )
                sources.append(
                    InvoiceAnswerSource(line_id=line.line_id, row=row, receipt_id=receipt_id)
                )
            paragraph = (
                f"On invoice {facts.invoice_id}, line {line.line_id} shows {billed} t billed "
                f"(row {line.invoice_row}), {received} t net received, {difference}."
            )
            if entries:
                paragraph += " Receipt entries include " + ", ".join(entries) + "."
            paragraphs.append(paragraph)
        coverage = (
            f"Accepted ERP export {snapshot.export_revision}, revision {ref.logical_revision}."
        )
        if facts.receipt_covered_through is not None:
            coverage += (
                " Receiving controls cover postings through "
                f"{facts.receipt_covered_through.isoformat()}."
                f" The figures are as of {facts.as_of.isoformat()}."
            )
        else:
            coverage += " This export supplies no independent receiving cutoff."
        if limited:
            coverage += " The answer shows the first entries. Open the original for all rows."
        return InvoiceAskAnswer(
            context=context,
            source=facts.source.original,
            sheet=facts.source.sheet,
            rows=tuple(sources),
            answer="\n\n".join(paragraphs)
            or "No invoice lines were posted by the selected cutoff.",
            coverage=coverage,
        )
