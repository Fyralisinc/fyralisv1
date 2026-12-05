"""Read the exact Finance-reviewed WhatsApp sources for a Jagadamba invoice."""

from __future__ import annotations

import hashlib
from typing import Any, Literal, Protocol, cast

from fyralis.connectors.operations.jagadamba_invoice import InvoiceQuery, resolve_invoice
from fyralis.connectors.operations.local_formats import _resource
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ArtifactStore, ToolBinding, ToolContext, ToolRef

REVIEW_INVOICE_MEDIA = ToolRef(tool_id="invoice.reviewed_media", version=1)


class ReviewReader(Protocol):
    def reviewed_for_invoice(
        self, principal: PrincipalContext, invoice_key: str
    ) -> list[dict[str, Any]]: ...

    def read_original(self, principal: PrincipalContext, event_id: str) -> bytes: ...


class InvoiceMediaSource(Contract):
    event_id: str
    evidence_id: str
    revision: int
    media_kind: Literal["pdf", "image", "audio"]
    sender: str
    source_locator: str
    original_sha256: str
    confirmed_reading: str


class ReviewedInvoiceMedia(Contract):
    invoice_revision: ArtifactRef
    ready: bool
    document_reviewed: bool = False
    missing: tuple[str, ...]
    sources: tuple[InvoiceMediaSource, ...]


def reviewed_media_bindings(
    connection_id: str, store: ArtifactStore, review: ReviewReader
) -> tuple[ToolBinding, ...]:
    def invoice(ctx: ToolContext, query: InvoiceQuery) -> ArtifactRef:
        return resolve_invoice(store, ctx.principal, query.invoice, query.invoice_revision)

    def sources(ctx: ToolContext, ref: ArtifactRef) -> tuple[InvoiceMediaSource, ...]:
        items = review.reviewed_for_invoice(ctx.principal, ref.artifact_id.removeprefix("invoice-"))
        return tuple(
            InvoiceMediaSource(
                event_id=item["event_id"],
                evidence_id=item["evidence_id"],
                revision=item["revision"],
                media_kind=item["media_kind"],
                sender=item["sender_jid"],
                source_locator=item["source_locator"],
                original_sha256=item["object_digest"],
                confirmed_reading=item["value"],
            )
            for item in items
        )

    def invoke(ctx: ToolContext, value: Contract) -> ReviewedInvoiceMedia:
        ref = invoice(ctx, cast(InvoiceQuery, value))
        reviewed = sources(ctx, ref)
        for entry in reviewed:
            original = review.read_original(ctx.principal, entry.event_id)
            if hashlib.sha256(original).hexdigest() != entry.original_sha256:
                raise PermissionError("Reviewed media no longer matches the original digest")
        kinds = {entry.media_kind for entry in reviewed}
        missing = tuple(
            label
            for modes, label in (({"pdf", "image"}, "invoice original"), ({"audio"}, "voice note"))
            if not (modes & kinds)
        )
        return ReviewedInvoiceMedia(
            invoice_revision=ref,
            ready=not missing,
            document_reviewed=bool(kinds & {"image", "pdf"}),
            missing=missing,
            sources=reviewed,
        )

    def authorize(ctx: ToolContext, _: Contract, value: Contract) -> bool:
        result = cast(ReviewedInvoiceMedia, value)
        try:
            store.manifest(ctx.principal, result.invoice_revision)
            current = sources(ctx, result.invoice_revision)
            return all(entry in current for entry in result.sources)
        except (PermissionError, KeyError, ValueError):
            return False

    return (
        ToolBinding(
            REVIEW_INVOICE_MEDIA,
            "Read Finance-reviewed evidence. /document_reviewed confirms a linked original "
            "photo or PDF. /ready also requires a reviewed voice note.",
            "read",
            connection_id,
            InvoiceQuery,
            ReviewedInvoiceMedia,
            lambda ctx, value: _resource(ctx, store, (invoice(ctx, cast(InvoiceQuery, value)),)),
            invoke,
            authorize_output=authorize,
            output_is_current=lambda ctx, args, value: (
                authorize(ctx, args, value)
                and store.is_current(
                    ctx.principal, cast(ReviewedInvoiceMedia, value).invoice_revision
                )
            ),
            authoritative_output_currentness=True,
        ),
    )
