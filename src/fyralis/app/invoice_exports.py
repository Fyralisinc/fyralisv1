"""Product-facing operations over the installed invoice export workspace."""

from datetime import datetime

from fyralis.connectors import jagadamba_invoice
from fyralis.foundation import PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore, InvoiceFacts, InvoicePage


class InvoiceExports:
    managed_resources = frozenset(
        {
            jagadamba_invoice.ERP_RESOURCE,
            jagadamba_invoice.REPORTS_RESOURCE,
        }
    )

    def __init__(self, artifacts: ArtifactStore):
        self.artifacts = artifacts

    def accept(
        self,
        principal: PrincipalContext,
        command_id: str,
        content: bytes,
        media_type: str,
        expected_total: str,
        *,
        sheet: str | None,
        expected_revision: int | None,
        expected_invoice: str | None,
    ) -> ArtifactRef:
        return jagadamba_invoice.import_invoice_export(
            self.artifacts,
            principal,
            jagadamba_invoice.ERP_RESOURCE,
            command_id,
            content,
            media_type,
            expected_total,
            sheet=sheet,
            expected_revision=expected_revision,
            expected_invoice=expected_invoice,
        )

    def page(self, principal: PrincipalContext, offset: int, limit: int) -> InvoicePage:
        return jagadamba_invoice.list_invoices(
            self.artifacts, principal, jagadamba_invoice.ERP_RESOURCE, offset=offset, limit=limit
        )

    def detail(
        self, principal: PrincipalContext, invoice_id: str, cutoff: datetime, revision: int | None
    ) -> tuple[InvoiceFacts, tuple[jagadamba_invoice.InvoiceFinding, ...]]:
        ref = jagadamba_invoice.resolve_invoice(self.artifacts, principal, invoice_id, revision)
        return (
            jagadamba_invoice.invoice_facts(self.artifacts, principal, ref, cutoff),
            jagadamba_invoice.invoice_findings(self.artifacts, principal, ref, cutoff),
        )
