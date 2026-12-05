"""Versioned managed database-row identity without rewriting legacy page documents."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, model_validator

from fyralis.connectors.notion_documents import NotionDocumentAdaptationV1, _microseconds
from fyralis.ingestion import DocumentOccurrence
from fyralis.foundation import Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

from .managed_types import ManagedNotionAuthorityV2
from .types import canonical_notion_object_id

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def managed_notion_row_document_key_v2(data_source_id: str, row_id: str) -> str:
    return (
        f"notion:data_source:{canonical_notion_object_id(data_source_id)}:"
        f"page:{canonical_notion_object_id(row_id)}"
    )


class ManagedNotionDocumentAdaptationV2(Contract):
    schema_version: Literal["notion-managed-document-v2"] = "notion-managed-document-v2"
    data_source_id: str = Field(min_length=1)
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    capture_inventory_digest: Sha256Hex
    data_source_inventory_digest: Sha256Hex
    property_inventory_digest: Sha256Hex
    attachment_inventory_digest: Sha256Hex | None = None

    @model_validator(mode="after")
    def validate_row_identity(self) -> ManagedNotionDocumentAdaptationV2:
        attributes = dict(self.occurrence.attributes)
        row = self.primary_object_claim.reference_value
        if (
            self.occurrence.document_key
            != managed_notion_row_document_key_v2(self.data_source_id, row)
            or self.occurrence.mime_type != "application/vnd.notion.database-row"
            or self.primary_object_claim.reference_namespace != "notion.page.id"
            or self.primary_object_claim.object_kind != "document"
            or self.primary_object_claim.relationship != "document_is_notion_page"
            or attributes.get("notion_data_source_id") != self.data_source_id
            or attributes.get("notion_page_id") != row
        ):
            raise ValueError("Notion managed row document identity does not match its source claim")
        return self


def managed_notion_row_adaptation_v2(
    value: NotionDocumentAdaptationV1,
    *,
    authority: ManagedNotionAuthorityV2,
    data_source_id: str,
) -> ManagedNotionDocumentAdaptationV2:
    if (
        not authority.enabled
        or value.occurrence.tenant_id != authority.tenant_id
        or value.occurrence.source_instance_id != authority.source_instance_id
    ):
        raise ValueError("Notion managed row authority does not match the document source")
    if value.data_source_inventory_digest is None or value.property_inventory_digest is None:
        raise ValueError("Notion managed rows require complete data-source and property custody")
    data_source_id = canonical_notion_object_id(data_source_id)
    row_id = value.primary_object_claim.reference_value
    if data_source_id not in {item.data_source_id for item in authority.selected_data_sources}:
        raise ValueError("Notion data source is outside current managed authority")
    if row_id in {item.page_id for item in authority.selected_pages}:
        raise ValueError("Select a row through its data source or as a standalone page, not both")
    return ManagedNotionDocumentAdaptationV2(
        data_source_id=data_source_id,
        occurrence=value.occurrence.model_copy(
            update={
                "document_key": managed_notion_row_document_key_v2(data_source_id, row_id),
            }
        ),
        primary_object_claim=value.primary_object_claim,
        capture_inventory_digest=value.capture_inventory_digest,
        data_source_inventory_digest=value.data_source_inventory_digest,
        property_inventory_digest=value.property_inventory_digest,
        attachment_inventory_digest=value.attachment_inventory_digest,
    )


class ManagedNotionDocumentAdaptationV3(Contract):
    """A complete observed rich-property snapshot with the real provider edit timestamp."""

    schema_version: Literal["notion-managed-rich-document-v3"] = "notion-managed-rich-document-v3"
    data_source_id: str = Field(min_length=1)
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    capture_inventory_digest: Sha256Hex
    data_source_inventory_digest: Sha256Hex
    property_inventory_digest: Sha256Hex
    attachment_inventory_digest: Sha256Hex | None = None
    provider_revision_key: str = Field(min_length=1)
    observed_values_digest: Sha256Hex
    base_content_digest: Sha256Hex
    closing_capture_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    observed_at: AwareDatetime

    @model_validator(mode="after")
    def validate_rich_identity(self) -> ManagedNotionDocumentAdaptationV3:
        attrs = dict(self.occurrence.attributes)
        row = self.primary_object_claim.reference_value
        if (
            self.occurrence.document_key
            != managed_notion_row_document_key_v2(self.data_source_id, row)
            or self.occurrence.mime_type != "application/vnd.notion.database-row"
            or self.primary_object_claim.reference_namespace != "notion.page.id"
            or self.primary_object_claim.object_kind != "document"
            or self.primary_object_claim.relationship != "document_is_notion_page"
            or attrs.get("notion_page_id") != row
            or attrs.get("notion_data_source_id") != self.data_source_id
            or attrs.get("notion_rich_provider_revision") != self.provider_revision_key
            or attrs.get("notion_rich_observed_digest") != self.observed_values_digest
            or attrs.get("notion_rich_base_digest") != self.base_content_digest
            or attrs.get("notion_rich_capture_id") != self.closing_capture_id
            or not self.occurrence.revision_key.startswith("notion-rich-v3:")
            or self.occurrence.source_updated_at is None
            or self.provider_revision_key
            != self.occurrence.source_updated_at.isoformat(timespec="microseconds")
            or attrs.get("notion_rich_observed_at") != self.observed_at.isoformat()
            or self.occurrence.revision_order != _microseconds(self.observed_at)
        ):
            raise ValueError("Notion rich revision identity or observation is inconsistent")
        return self
