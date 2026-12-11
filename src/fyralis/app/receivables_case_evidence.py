"""Project a signed collections case from its durable Preferences and ERP records."""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import cast

from fyralis.app.collection_promises import CollectionProgress, CollectionSource
from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentCommandConflict,
    DocumentEntitlement,
    DocumentHeadConflict,
    DocumentIngestReceipt,
    DocumentManifest,
    DocumentOccurrence,
    DocumentRevisionConflict,
    EntitlementCapability,
    Evidence,
    EvidenceLedger,
    NormalizedDocumentRevision,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, EvidenceId, PrincipalContext, SourceInstanceId
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    NativeIdentityClaim,
    ObjectKind,
    ObjectRegistry,
    SourceReferenceInput,
    admit_native_identity,
)
from fyralis.tools import PostgresToolAuthority, ToolRef

SOURCE = SourceInstanceId("fyralis:jagadamba-receivables-case:v1")
RESOURCE = "erp-receivables"
ERP_ATTRIBUTE = "tracked_receivables_invoice"


def observation_key(case_key: str, case_revision: str) -> str:
    return f"{case_key}:observation:{case_revision}"


class ReceivablesCaseEvidence:
    def __init__(
        self,
        ledger: EvidenceLedger,
        authority: PostgresToolAuthority,
        clock: Callable[[], datetime],
        objects: ObjectRegistry,
    ) -> None:
        self.ledger = ledger
        self.authority = authority
        self.clock = clock
        self.objects = objects

    def _can_publish(self, principal: PrincipalContext) -> bool:
        grant = self.authority.grant(principal, ToolRef(tool_id="artifact.preview", version=1))
        if (
            grant is None
            or grant.revoked
            or grant.effect != "read"
            or RESOURCE not in grant.resource_ids
            or grant.valid_until <= self.clock()
        ):
            return False
        connection = self.authority.connection(principal.tenant_id, grant.connection_id)
        return bool(
            connection
            and connection.active
            and connection.provider == "local_workspace"
            and connection.generation == grant.connection_generation
        )

    def receipt(self, principal: PrincipalContext, identifier: str) -> Evidence:
        if not self._can_publish(principal):
            raise PermissionError(
                "An active receivables source grant is required to link a receipt."
            )
        item = self.ledger.get(principal.tenant_id, EvidenceId(identifier), principal)
        if (
            item is None
            or not str(item.candidate.source_instance_id).startswith("whatsapp:")
            or not item.candidate.source_locator.startswith("fyralis://whatsapp/")
        ):
            raise PermissionError("Select a readable WhatsApp source for the reviewed receipt.")
        return item

    def publish(
        self,
        principal: PrincipalContext,
        case: CollectionProgress,
        source: CollectionSource,
        preference_revision: int,
    ) -> DocumentIngestReceipt | None:
        if source.label is None or not self._can_publish(principal):
            return None
        if source.original.resource_id != RESOURCE or case.source != source.original:
            raise ValueError("Case evidence must cite its exact accepted receivables original.")
        promise = case.promise
        self.publish_invoice(
            principal, source, (promise.dealer_id, promise.currency, promise.invoice_id)
        )
        key = json.dumps(
            [str(principal.principal_id), promise.dealer_id, promise.currency, promise.invoice_id],
            separators=(",", ":"),
        )
        invoice = f"Invoice {promise.invoice_id} for {promise.dealer_id} in {promise.currency}"
        title = f"{invoice}. Receivables case"
        locator = f"workspace-artifact:{RESOURCE}:{source.original.artifact_id}:{source.original.logical_revision}"
        amount = promise.amount.rstrip("0").rstrip(".") if "." in promise.amount else promise.amount
        staff = (
            f"{invoice}. Confirmed staff report recorded at {promise.recorded_at.isoformat()}. "
            f"The dealer promised {promise.currency} {amount} by {promise.due_date.isoformat()}. "
            f"Staff note: {promise.note}"
        )
        if promise.follow_up_note:
            staff += f"\nConfirmed contact note: {promise.follow_up_note}."
        staff += f"\nNext follow-up date: {case.next_follow_up.isoformat()}."
        quoted_rows = ", ".join(map(str, case.source_rows)) or "none"
        erp = (
            f"{invoice}. Finance export revision {case.snapshot_revision} as of {source.as_of.isoformat()}. "
            f"ERP verified {promise.currency} {case.verified_amount} toward this promise. "
            f"Collection status: {case.state}. Supporting rows in the accepted original: {quoted_rows}. "
            f"Original digest: {source.original.sha256}."
        )
        matched = [
            row
            for row in source.rows
            if row.kind == "allocation"
            and row.invoice_id == promise.invoice_id
            and row.source_row in case.source_rows
        ]
        if matched:
            erp += "\nLatest supporting allocations: " + " ".join(
                f"{row.allocation_id}, {promise.currency} {row.amount} on {row.date} (row {row.source_row})."
                for row in sorted(matched, key=lambda entry: (entry.date, entry.source_row))[-12:]
            )
        blocks = [
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                heading_level=1,
                text=title,
                native_block_id="case-heading",
                source_locator=locator,
            ),
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=erp,
                native_block_id="erp-postings",
                source_locator=locator,
            ),
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=staff,
                native_block_id="signed-operator-note",
                source_locator=f"fyralis://collections-case/{hashlib.sha256(key.encode()).hexdigest()}",
            ),
        ]
        if promise.receipt_evidence_id:
            try:
                receipt = self.receipt(principal, promise.receipt_evidence_id)
            except PermissionError:
                pass
            else:
                blocks.append(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text=(
                            f"{invoice}. The operator associated reviewed WhatsApp receipt Evidence "
                            f"{receipt.evidence_id} with the invoice. This association records the reported instrument. "
                            "Finance postings verify cleared cash."
                        ),
                        native_block_id="receipt-link",
                        source_locator=receipt.candidate.source_locator,
                    )
                )
        return self._write(
            principal,
            source,
            key,
            title,
            locator,
            tuple(blocks),
            preference_revision,
            identity=(promise.dealer_id, promise.currency, promise.invoice_id),
        )

    def accepted_export(self, principal: PrincipalContext, source: CollectionSource) -> None:
        if (
            source.label is None
            or source.original.resource_id != RESOURCE
            or not self._can_publish(principal)
        ):
            return
        for key in self.ledger.current_document_keys_by_attribute(
            principal.tenant_id,
            SOURCE,
            ERP_ATTRIBUTE,
            "true",
        ):
            dealer, currency, invoice = json.loads(key)
            self.publish_invoice(principal, source, (dealer, currency, invoice))

    def publish_invoice(
        self, principal: PrincipalContext, source: CollectionSource, identity: tuple[str, str, str]
    ) -> DocumentIngestReceipt | None:
        dealer, currency, invoice = identity
        key = json.dumps(identity, separators=(",", ":"))
        title = f"Invoice {invoice} for {dealer} in {currency}. Accepted ERP export"
        locator = f"workspace-artifact:{RESOURCE}:{source.original.artifact_id}:{source.original.logical_revision}"
        rows = [row for row in source.rows if row.dealer_id == dealer and row.currency == currency]
        cutoff = max((row.date for row in rows if row.kind == "control"), default=None)
        balance = next(
            (
                row
                for row in rows
                if row.kind == "balance" and row.invoice_id == invoice and row.date == cutoff
            ),
            None,
        )
        controls = {row.date: row for row in rows if row.kind == "payment_control"}
        allocations = sorted(
            (
                row
                for row in rows
                if row.kind == "allocation" and row.invoice_id == invoice and row.date in controls
            ),
            key=lambda row: (row.date, row.source_row),
        )
        balance_text = (
            f"Outstanding {currency} {balance.amount}, row {balance.source_row}."
            if balance
            else "This invoice has no balance row at the current controlled cutoff."
        )
        posting_text = "\n".join(
            f"{row.date}: {currency} {row.amount}, allocation {row.allocation_id}, "
            f"row {row.source_row}, daily control row {controls[row.date].source_row}."
            for row in allocations[-12:]
        )
        text = (
            f"{title} Revision {source.snapshot.logical_revision} as of {source.as_of.isoformat()}. "
            f"{balance_text} {len(allocations)} allocations for this invoice have dated controls. "
            f"Latest postings are shown below. The original export carries the full history. "
            f"Original digest: {source.original.sha256}.\n{posting_text}"
        )
        blocks = (
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=text,
                native_block_id="accepted-erp",
                source_locator=locator,
            ),
        )
        return self._write(principal, source, key, title, locator, blocks, 0, erp=True)

    def _write(
        self,
        principal: PrincipalContext,
        source: CollectionSource,
        key: str,
        title: str,
        locator: str,
        blocks: tuple[DocumentBlock, ...],
        preference_revision: int,
        *,
        erp: bool = False,
        identity: tuple[str, str, str] | None = None,
    ) -> DocumentIngestReceipt | None:
        digest = hashlib.sha256(
            json.dumps([block.model_dump(mode="json") for block in blocks], sort_keys=True).encode()
        ).hexdigest()
        self.ledger.register_source(
            SourceDescriptor(
                tenant_id=principal.tenant_id,
                source_instance_id=SOURCE,
                descriptor_version=1,
                source_type="jagadamba_receivables_case",
                semantic_role="Invoice case from Finance postings and confirmed operator reports",
                authority_notes="ERP postings verify money. Staff reports and receipt links preserve attribution.",
                freshness_notes="Each projection cites the accepted export and current signed case.",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        for _ in range(3):
            head = self.ledger.current_document_lineage(principal.tenant_id, SOURCE, key)
            prior = head.current_revision_key if head else None
            sequence = 1
            if prior:
                old_seq, old_pref, old_erp, old_digest = prior.split(":", 3)
                if (
                    int(old_pref) > preference_revision
                    or int(old_erp) > source.snapshot.logical_revision
                ):
                    return None
                sequence = int(old_seq) + 1
            current_matches = prior is not None and old_digest == digest
            revision = (
                prior
                if current_matches
                else f"{sequence}:{preference_revision}:{source.snapshot.logical_revision}:{digest}"
            )
            occurrence = DocumentOccurrence(
                tenant_id=principal.tenant_id,
                source_instance_id=SOURCE,
                document_key=key,
                revision_key=cast(str, revision),
                predecessor_revision_key=prior,
                revision_order=sequence,
                title=title,
                source_locator=locator,
                mime_type="text/plain",
                access=cast(AccessLabel, source.label),
                entitlement=DocumentEntitlement(
                    capability=EntitlementCapability.FINE_GRAINED,
                    tenant_visible=erp,
                    allowed_principal_ids=() if erp else (str(principal.principal_id),),
                    observed_at=self.clock(),
                ),
                raw_content_digest=digest,
                blocks=tuple(blocks),
                attributes=((ERP_ATTRIBUTE, "true"),) if erp else (),
            )
            try:
                accepted = None
                if not current_matches:
                    accepted = self.ledger.append_document_revision(
                        normalize_document(
                            occurrence,
                            prior_sections=self.ledger.prior_document_sections(
                                principal.tenant_id,
                                SOURCE,
                                key,
                                prior,
                            ),
                        ),
                        "receivables-case:"
                        + hashlib.sha256((key + cast(str, revision)).encode()).hexdigest(),
                    )
                if not erp:
                    # A superseded current view may disappear while its dated observation
                    # remains valid as the original basis for an explicit State revision.
                    history_key = observation_key(key, cast(str, revision))
                    historical = normalize_document(
                        occurrence.model_copy(
                            update={
                                "document_key": history_key,
                                "predecessor_revision_key": None,
                                "revision_order": 1,
                                "title": f"{title}. Dated observation",
                            }
                        )
                    )
                    manifest = self.ledger.document_manifest(
                        principal.tenant_id, SOURCE, history_key, principal
                    )
                    if manifest is None:
                        self.ledger.append_document_revision(
                            historical,
                            "receivables-observation:"
                            + hashlib.sha256(history_key.encode()).hexdigest(),
                        )
                        manifest = self.ledger.document_manifest(
                            principal.tenant_id, SOURCE, history_key, principal
                        )
                    if manifest is None:
                        raise PermissionError(
                            "The signed invoice observation is unavailable for identity admission."
                        )
                    self._bind_observation(
                        principal, cast(tuple[str, str, str], identity), historical, manifest
                    )
                return accepted
            except (DocumentCommandConflict, DocumentHeadConflict, DocumentRevisionConflict):
                continue
        raise DocumentHeadConflict(
            "The collections case changed while publishing. Read the current case again."
        )

    def _bind_observation(
        self,
        principal: PrincipalContext,
        identity: tuple[str, str, str],
        normalized: NormalizedDocumentRevision,
        manifest: DocumentManifest,
    ) -> None:
        dealer, currency, invoice = identity
        name = f"Invoice {invoice} for {dealer} in {currency}"
        ref = SourceReferenceInput(
            source_instance_id=SOURCE,
            namespace="erp.receivables.invoice",
            value=json.dumps(identity, separators=(",", ":")),
        )
        for section in manifest.sections:
            evidence = self.ledger.get(principal.tenant_id, section.evidence_id, principal)
            if evidence is None:
                raise PermissionError("The signed invoice observation lost its source access.")
            start = evidence.candidate.content.find(name)
            if start < 0:
                continue
            request = BindEvidenceRequest(
                tenant_id=principal.tenant_id,
                evidence_id=evidence.evidence_id,
                principal=principal,
                mention=Mention(text=name, start=start, end=start + len(name)),
                resolver_version="receivables-native-invoice-v1",
                source_reference=ref,
            )
            if self.objects.current_binding(request) is not None:
                continue
            result = admit_native_identity(
                self.objects,
                evidence,
                principal,
                NativeIdentityClaim(
                    kind=ObjectKind.DOCUMENT, canonical_name=name, source_reference=ref
                ),
                f"receivables-identity:{evidence.evidence_id}",
                source_proof=normalized,
            )
            bound = self.objects.bind(request, f"receivables-bind:{evidence.evidence_id}")
            if bound.binding is None or bound.binding.object_ids != (result.object.object_id,):
                raise ValueError(
                    "The exact receivables invoice did not resolve to its native identity."
                )
