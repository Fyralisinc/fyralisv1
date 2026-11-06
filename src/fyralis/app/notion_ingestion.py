from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import cast

from fyralis.app.notion_documents import (
    NotionDocumentProjectionReceiptV1,
    NotionDocumentProjectionService,
)
from fyralis.connectors import (
    AcquisitionInstallationV1,
    AcquisitionWindowUnavailable,
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    PostgresAcquisitionState,
    RawCustodyReceiptV3,
    RawObjectReader,
    adapt_notion_data_source_row_capture_v1,
    adapt_notion_document_capture_v1,
    canonical_notion_object_id,
    load_notion_v3_capture_receipts,
    prepare_notion_data_source_capture_from_v3,
    prepare_notion_document_capture_from_v3_receipts,
)
from fyralis.connectors.notion_documents import (
    NotionDocumentNoContent,
    NotionUnsupportedRowProperty,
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
        if not trusted.enabled or canonical_page_id not in {
            item.page_id for item in trusted.selected_pages
        }:
            raise ValueError("Notion page is outside current enabled authority")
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
        try:
            prepared = prepare_notion_document_capture_from_v3_receipts(
                tuple(receipts),
                objects=self.objects,
                authority=trusted,
                page_id=canonical_page_id,
            )
        except ValueError as error:
            if str(error) != "Notion block resource lacks a terminal page chain":
                raise
            raise AcquisitionWindowUnavailable(
                "Notion page family lacks complete accessible block custody"
            ) from error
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


@dataclass(frozen=True, slots=True)
class NotionDataSourceIngestionService:
    """Compose one closed V3 data-source cycle through the aggregate document authority."""

    acquisition: PostgresAcquisitionState
    objects: RawObjectReader
    evidence: DocumentEvidenceWriter
    projection: NotionDocumentProjectionService

    def project_latest(
        self,
        *,
        installation: AcquisitionInstallationV1,
        authority: NotionDataSourceAuthorityV1,
        data_source_id: str,
        entitlements: Mapping[str, DocumentEntitlement] | DocumentEntitlement,
        principal: PrincipalContext,
    ) -> tuple[NotionDocumentProjectionReceiptV1, ...]:
        if installation.source_type != "notion":
            raise ValueError("Notion data-source ingestion requires a Notion installation")
        if type(authority) is not NotionDataSourceAuthorityV1:
            raise TypeError("Notion data-source ingestion requires exact trusted authority")
        trusted = NotionDataSourceAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        canonical_data_source_id = canonical_notion_object_id(data_source_id)
        if not trusted.enabled or canonical_data_source_id not in {
            item.data_source_id for item in trusted.selected_data_sources
        }:
            raise ValueError("Notion data source is outside current enabled authority")
        if (
            installation.tenant_id != trusted.tenant_id
            or installation.source_instance_id != trusted.source_instance_id
            or installation.connector_installation_id != trusted.connector_installation_id
            or installation.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Notion data-source installation does not match trusted authority")
        attempts = self.acquisition.completed_attempts_before_latest_cycle_start(
            installation,
            resource_id_prefix=f"data_source/{canonical_data_source_id}/",
            cycle_resource_id=f"data_source/{canonical_data_source_id}/query",
        )
        receipts: list[RawCustodyReceiptV3] = []
        for attempt in attempts:
            if not isinstance(attempt.receipt, RawCustodyReceiptV3):
                raise ValueError(
                    "Notion data-source ingestion requires complete V3 custody receipts"
                )
            receipts.append(attempt.receipt)
        captures = load_notion_v3_capture_receipts(tuple(receipts), objects=self.objects)
        prepared = prepare_notion_data_source_capture_from_v3(
            captures,
            authority=trusted,
            data_source_id=canonical_data_source_id,
        )
        expected_rows = set(prepared.inventory.row_page_ids)
        if type(entitlements) is DocumentEntitlement:
            inherited = DocumentEntitlement.model_validate(
                entitlements.model_dump(mode="python"), strict=True
            )
            supplied_entitlements = {row_id: inherited for row_id in expected_rows}
        else:
            supplied_entitlements = {}
            for row_id, entitlement in cast(
                Mapping[str, DocumentEntitlement], entitlements
            ).items():
                canonical_row_id = canonical_notion_object_id(row_id)
                if canonical_row_id in supplied_entitlements:
                    raise ValueError("Notion row entitlements contain a duplicate canonical row")
                if type(entitlement) is not DocumentEntitlement:
                    raise TypeError("Notion row entitlement must be exact")
                supplied_entitlements[canonical_row_id] = DocumentEntitlement.model_validate(
                    entitlement.model_dump(mode="python"), strict=True
                )
            if set(supplied_entitlements) != expected_rows:
                raise ValueError("Notion entitlements must cover exactly every returned row")

        projected: list[NotionDocumentProjectionReceiptV1] = []
        for row_id in sorted(expected_rows):
            row = prepared.row_capture(row_id)
            if row.unsupported_paginated_property:
                continue
            if row.property_capture is None:
                raise ValueError("Notion row lacks complete required property custody")
            document_key = f"notion:page:{row_id}"
            lineage = self.evidence.current_document_lineage(
                trusted.tenant_id,
                trusted.source_instance_id,
                document_key,
            )
            predecessor_revision_key = (
                None
                if lineage is None
                else lineage.predecessor_revision_key
                if lineage.current_revision_key == row.inventory.revision_key
                else lineage.current_revision_key
            )
            try:
                adaptation = adapt_notion_data_source_row_capture_v1(
                    row.inventory,
                    prepared.inventory,
                    prepared.query,
                    row.block_pages,
                    row.closing_metadata,
                    authority=trusted,
                    entitlement=supplied_entitlements[row_id],
                    property_capture=row.property_capture,
                    predecessor_revision_key=predecessor_revision_key,
                )
            except (NotionDocumentNoContent, NotionUnsupportedRowProperty):
                continue
            projected.append(
                self.projection.project(
                    adaptation,
                    principal=principal,
                    command_id=_projection_command_id(adaptation.model_dump(mode="json")),
                )
            )
        return tuple(projected)


def _projection_command_id(adaptation: object) -> str:
    payload = json.dumps(
        adaptation,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return f"notion-v3-page:{hashlib.sha256(payload).hexdigest()}"


__all__ = ["NotionDataSourceIngestionService", "NotionPageIngestionService"]
