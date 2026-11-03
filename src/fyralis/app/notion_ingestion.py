from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from fyralis.app.notion_documents import (
    NotionDocumentProjectionReceiptV1,
    NotionDocumentProjectionService,
)
from fyralis.connectors import (
    AcquisitionInstallationV1,
    NotionInstallationAuthorityV1,
    PostgresAcquisitionState,
    RawCustodyReceiptV3,
    RawObjectReader,
    adapt_notion_document_capture_v1,
    canonical_notion_object_id,
    prepare_notion_document_capture_from_v3_receipts,
)
from fyralis.evidence import DocumentEntitlement, DocumentEvidenceWriter
from fyralis.foundation import PrincipalContext


@dataclass(frozen=True, slots=True)
class NotionPageIngestionService:
    """Compose durable V3 page custody through the existing aggregate document authority."""

    acquisition: PostgresAcquisitionState
    objects: RawObjectReader
    evidence: DocumentEvidenceWriter
    projection: NotionDocumentProjectionService

    def project_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: NotionInstallationAuthorityV1,
        page_id: str,
        entitlement: DocumentEntitlement,
        principal: PrincipalContext,
    ) -> NotionDocumentProjectionReceiptV1:
        if installation.source_type != "notion":
            raise ValueError("Notion page ingestion requires a Notion installation")
        if type(authority) is not NotionInstallationAuthorityV1:
            raise TypeError("Notion page ingestion requires exact trusted authority")
        trusted = NotionInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        canonical_page_id = canonical_notion_object_id(page_id)
        if (
            installation.tenant_id != trusted.tenant_id
            or installation.source_instance_id != trusted.source_instance_id
            or installation.connector_installation_id != trusted.connector_installation_id
            or installation.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Notion page installation does not match trusted authority")
        attempts = self.acquisition.completed_attempts_between_latest_fences(
            installation,
            resource_id_prefix=f"page/{canonical_page_id}/",
            fence_resource_id=f"page/{canonical_page_id}/metadata",
        )
        receipts: list[RawCustodyReceiptV3] = []
        for attempt in attempts:
            if not isinstance(attempt.receipt, RawCustodyReceiptV3):
                raise ValueError("Notion page ingestion requires complete V3 custody receipts")
            receipts.append(attempt.receipt)
        prepared = prepare_notion_document_capture_from_v3_receipts(
            tuple(receipts),
            objects=self.objects,
            authority=trusted,
            page_id=canonical_page_id,
        )
        document_key = f"notion:page:{canonical_page_id}"
        lineage = self.evidence.current_document_lineage(
            trusted.tenant_id,
            trusted.source_instance_id,
            document_key,
        )
        predecessor_revision_key = (
            None
            if lineage is None
            else lineage.predecessor_revision_key
            if lineage.current_revision_key == prepared.inventory.revision_key
            else lineage.current_revision_key
        )
        opening, blocks, closing = prepared.document_pages()
        adaptation = adapt_notion_document_capture_v1(
            prepared.inventory,
            opening,
            blocks,
            closing,
            authority=trusted,
            entitlement=entitlement,
            predecessor_revision_key=predecessor_revision_key,
            attachment_inventory=prepared.attachment_inventory,
            attachment_pages=prepared.attachment_pages(),
        )
        return self.projection.project(
            adaptation,
            principal=principal,
            command_id=_projection_command_id(adaptation.model_dump(mode="json")),
        )


def _projection_command_id(adaptation: object) -> str:
    payload = json.dumps(
        adaptation,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return f"notion-v3-page:{hashlib.sha256(payload).hexdigest()}"


__all__ = ["NotionPageIngestionService"]
