from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from typing import Annotated, cast
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from fyralis.connectors.documents import DocumentNormalizationPolicy, normalize_document
from fyralis.connectors.notion.coverage import (
    SUPPORTED_PROPERTY_TYPES,
    UNSUPPORTED_BLOCK_TYPES,
    UNSUPPORTED_PROPERTY_TYPES,
    NotionUnsupportedCoverage,
    validate_notion_row_property_coverage_v1,
)
from fyralis.connectors.notion.data_source_inventory import (
    NotionDataSourceCaptureInventoryV1,
    NotionDataSourceRowCaptureInventoryV1,
    NotionPreparedDataSourceCaptureV1,
    NotionPreparedDataSourcePropertyCaptureV1,
    build_notion_data_source_capture_inventory_v1,
    build_notion_data_source_row_capture_inventory_v1,
)
from fyralis.connectors.notion.governed import NotionResourcePageV1
from fyralis.connectors.notion.inventory import (
    NotionAttachmentDispositionV1,
    NotionAttachmentInventoryEntryV1,
    NotionAttachmentInventoryV1,
    NotionDocumentCaptureInventoryV1,
    build_notion_attachment_inventory_v1,
    build_notion_document_capture_inventory_v1,
)
from fyralis.connectors.notion.rich_values import (
    notion_file_column_value_v1,
    notion_formula_value_v1,
)
from fyralis.connectors.notion.row_attachments import (
    NotionDataSourceAttachmentInventoryV1,
    build_notion_data_source_attachment_inventory_v1,
)
from fyralis.connectors.notion.types import (
    NotionDataSourceAuthorityV1,
    NotionInstallationAuthorityV1,
    canonical_notion_object_id,
)
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    NormalizedDocumentRevision,
    PriorDocumentSection,
)
from fyralis.foundation import Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class NotionDocumentAdaptationV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    capture_inventory_digest: Sha256Hex
    data_source_inventory_digest: Sha256Hex | None = None
    property_inventory_digest: Sha256Hex | None = None
    attachment_inventory_digest: Sha256Hex | None = None

    @model_validator(mode="after")
    def claim_matches_document(self) -> NotionDocumentAdaptationV1:
        expected = f"notion:page:{self.primary_object_claim.reference_value}"
        is_data_source_row = self.occurrence.mime_type == "application/vnd.notion.database-row"
        has_data_source_receipts = (
            self.data_source_inventory_digest is not None
            and self.property_inventory_digest is not None
        )
        if (
            self.occurrence.document_key != expected
            or is_data_source_row != has_data_source_receipts
            or (self.data_source_inventory_digest is None)
            != (self.property_inventory_digest is None)
        ):
            raise ValueError("Notion document occurrence and primary claim do not match")
        return self


class NotionPageTombstoneV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    capture_inventory_digest: Sha256Hex

    @model_validator(mode="after")
    def valid_tombstone(self) -> NotionPageTombstoneV1:
        expected = f"notion:page:{self.primary_object_claim.reference_value}"
        if (
            not self.occurrence.is_deleted
            or self.occurrence.blocks
            or self.occurrence.document_key != expected
            or self.occurrence.entitlement.capability is not EntitlementCapability.UNAVAILABLE
            or self.occurrence.raw_content_digest != self.capture_inventory_digest
            or self.primary_object_claim.relationship != "document_is_notion_page"
            or self.primary_object_claim.object_kind != "document"
            or self.primary_object_claim.reference_namespace != "notion.page.id"
        ):
            raise ValueError("Notion tombstone occurrence and primary claim do not match")
        return self


_NOTION_DOCUMENT_POLICY_V1 = DocumentNormalizationPolicy(
    policy_id="notion-native-stable-v1",
    stable_native_boundaries=True,
    max_native_blocks_per_section=64,
)


def normalize_notion_document_v1(
    occurrence: DocumentOccurrence,
    *,
    prior_sections: tuple[PriorDocumentSection, ...] = (),
) -> NormalizedDocumentRevision:
    return normalize_document(
        occurrence,
        prior_sections=prior_sections,
        policy=_NOTION_DOCUMENT_POLICY_V1,
    )


def adapt_notion_page_tombstone_v1(
    metadata_page: NotionResourcePageV1,
    *,
    authority: NotionInstallationAuthorityV1,
    entitlement: DocumentEntitlement,
    predecessor_revision_key: str,
) -> NotionPageTombstoneV1:
    """Adapt explicit archived/trashed metadata; absence and access errors are never tombstones."""
    if type(metadata_page) is not NotionResourcePageV1:
        raise TypeError("Notion tombstone adapter requires an exact metadata page")
    if type(authority) is not NotionInstallationAuthorityV1:
        raise TypeError("Notion tombstone adapter requires trusted installation authority")
    if type(entitlement) is not DocumentEntitlement:
        raise TypeError("Notion tombstone adapter requires trusted document entitlement")
    trusted = NotionInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    trusted_entitlement = DocumentEntitlement.model_validate(
        entitlement.model_dump(mode="python"), strict=True
    )
    if metadata_page.installation_generation != trusted.installation_generation:
        raise ValueError("Notion tombstone does not match current installation generation")
    if not trusted.enabled:
        raise ValueError("Notion current installation is disabled")
    if (
        metadata_page.resource_kind != "notion_page_metadata"
        or metadata_page.request_cursor is not None
        or metadata_page.next_cursor is not None
        or not metadata_page.complete
        or metadata_page.delivery_partition is None
        or metadata_page.delivery_order is None
        or metadata_page.delivery_authority_digest != _authority_digest(trusted)
        or hashlib.sha256(metadata_page.raw_response).hexdigest() != metadata_page.raw_digest
    ):
        raise ValueError("Notion tombstone metadata custody is invalid")
    metadata = _object(metadata_page.raw_response, "page metadata")
    if metadata.get("object") != "page":
        raise ValueError("Notion tombstone metadata is malformed")
    page_id = canonical_notion_object_id(_string(metadata.get("id"), "page ID"))
    if metadata_page.resource_id != f"page/{page_id}/metadata":
        raise ValueError("Notion tombstone resource identity does not match")
    selected = next((page for page in trusted.selected_pages if page.page_id == page_id), None)
    if selected is None:
        raise ValueError("Notion tombstone is outside current selected-page authority")
    if metadata.get("archived") is not True and metadata.get("in_trash") is not True:
        raise ValueError("Notion page metadata is not an explicit tombstone")
    updated_at = _instant(metadata.get("last_edited_time"), "last edited time")
    if (
        trusted_entitlement.capability is not EntitlementCapability.UNAVAILABLE
        or trusted_entitlement.observed_at < updated_at
    ):
        raise ValueError("Notion tombstone requires a current unavailable entitlement")
    title = unicodedata.normalize("NFC", _title(metadata) or selected.display_name).strip()
    locator = metadata.get("url")
    if type(locator) is not str or not locator.strip():
        locator = f"notion://{trusted.workspace_id}/{page_id}"
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_notion_page",
        object_kind="document",
        reference_namespace="notion.page.id",
        reference_value=page_id,
    )
    revision_key = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
    return NotionPageTombstoneV1(
        occurrence=DocumentOccurrence(
            tenant_id=trusted.tenant_id,
            source_instance_id=trusted.source_instance_id,
            document_key=f"notion:page:{page_id}",
            revision_key=revision_key,
            predecessor_revision_key=predecessor_revision_key,
            revision_order=_microseconds(updated_at),
            title=title,
            source_locator=locator,
            mime_type="application/vnd.notion.document",
            source_updated_at=updated_at,
            access=selected.access,
            entitlement=trusted_entitlement,
            is_deleted=True,
            raw_content_digest=metadata_page.raw_digest,
            blocks=(),
            attributes=(
                ("notion_capture_inventory_digest", metadata_page.raw_digest),
                ("notion_page_id", page_id),
                ("source_primary_claim_kind", claim.claim_kind),
                ("source_primary_object_kind", claim.object_kind),
                ("source_primary_reference_namespace", claim.reference_namespace),
                ("source_primary_reference_value", claim.reference_value),
                ("source_primary_relationship", claim.relationship),
            ),
        ),
        primary_object_claim=claim,
        capture_inventory_digest=metadata_page.raw_digest,
    )


def adapt_notion_data_source_row_tombstone_v1(
    metadata_page: NotionResourcePageV1,
    *,
    authority: NotionDataSourceAuthorityV1,
    entitlement: DocumentEntitlement,
    predecessor_revision_key: str,
) -> NotionPageTombstoneV1:
    """Adapt only explicit archived/trashed metadata for a selected data-source row."""
    if type(metadata_page) is not NotionResourcePageV1:
        raise TypeError("Notion row tombstone requires an exact metadata page")
    if type(authority) is not NotionDataSourceAuthorityV1:
        raise TypeError("Notion row tombstone requires trusted data-source authority")
    if type(entitlement) is not DocumentEntitlement:
        raise TypeError("Notion row tombstone requires trusted document entitlement")
    trusted = NotionDataSourceAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    trusted_entitlement = DocumentEntitlement.model_validate(
        entitlement.model_dump(mode="python"), strict=True
    )
    if not trusted.enabled:
        raise ValueError("Notion row tombstone current installation is disabled")
    if (
        metadata_page.installation_generation != trusted.installation_generation
        or metadata_page.resource_kind != "notion_data_source_page_metadata"
        or metadata_page.request_cursor is not None
        or metadata_page.next_cursor is not None
        or not metadata_page.complete
        or metadata_page.delivery_partition is None
        or metadata_page.delivery_order is None
        or metadata_page.delivery_authority_digest != _data_source_authority_digest(trusted)
        or hashlib.sha256(metadata_page.raw_response).hexdigest() != metadata_page.raw_digest
    ):
        raise ValueError("Notion row tombstone metadata custody is invalid")
    metadata = _object(metadata_page.raw_response, "row metadata")
    if metadata.get("object") != "page":
        raise ValueError("Notion row tombstone metadata is malformed")
    page_id = canonical_notion_object_id(_string(metadata.get("id"), "row page ID"))
    parent = metadata.get("parent")
    if type(parent) is not dict or parent.get("type") != "data_source_id":
        raise ValueError("Notion row tombstone parent is malformed")
    data_source_id = canonical_notion_object_id(
        _string(parent.get("data_source_id"), "row data-source ID")
    )
    if metadata_page.resource_id != (f"data_source/{data_source_id}/page/{page_id}/metadata"):
        raise ValueError("Notion row tombstone resource identity does not match")
    selected = next(
        (item for item in trusted.selected_data_sources if item.data_source_id == data_source_id),
        None,
    )
    if selected is None:
        raise ValueError("Notion row tombstone is outside current data-source authority")
    if metadata.get("archived") is not True and metadata.get("in_trash") is not True:
        raise ValueError("Notion row metadata is not an explicit tombstone")
    updated_at = _instant(metadata.get("last_edited_time"), "last edited time")
    if (
        trusted_entitlement.capability is not EntitlementCapability.UNAVAILABLE
        or trusted_entitlement.observed_at < updated_at
    ):
        raise ValueError("Notion row tombstone requires a current unavailable entitlement")
    title = unicodedata.normalize("NFC", _title(metadata) or selected.display_name).strip()
    locator = metadata.get("url")
    if type(locator) is not str or not locator.strip():
        locator = f"notion://{trusted.workspace_id}/{page_id}"
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_notion_page",
        object_kind="document",
        reference_namespace="notion.page.id",
        reference_value=page_id,
    )
    return NotionPageTombstoneV1(
        occurrence=DocumentOccurrence(
            tenant_id=trusted.tenant_id,
            source_instance_id=trusted.source_instance_id,
            document_key=f"notion:page:{page_id}",
            revision_key=updated_at.astimezone(UTC).isoformat(timespec="microseconds"),
            predecessor_revision_key=predecessor_revision_key,
            revision_order=_microseconds(updated_at),
            title=title,
            source_locator=locator,
            mime_type="application/vnd.notion.database-row",
            source_updated_at=updated_at,
            access=selected.access,
            entitlement=trusted_entitlement,
            is_deleted=True,
            raw_content_digest=metadata_page.raw_digest,
            blocks=(),
            attributes=tuple(
                sorted(
                    (
                        ("notion_capture_inventory_digest", metadata_page.raw_digest),
                        ("notion_data_source_id", data_source_id),
                        ("notion_page_id", page_id),
                        ("source_primary_claim_kind", claim.claim_kind),
                        ("source_primary_object_kind", claim.object_kind),
                        ("source_primary_reference_namespace", claim.reference_namespace),
                        ("source_primary_reference_value", claim.reference_value),
                        ("source_primary_relationship", claim.relationship),
                    )
                )
            ),
        ),
        primary_object_claim=claim,
        capture_inventory_digest=metadata_page.raw_digest,
    )


def adapt_notion_document_capture_v1(
    inventory: NotionDocumentCaptureInventoryV1,
    opening_metadata: NotionResourcePageV1,
    block_pages: tuple[NotionResourcePageV1, ...],
    closing_metadata: NotionResourcePageV1,
    *,
    authority: NotionInstallationAuthorityV1,
    entitlement: DocumentEntitlement,
    predecessor_revision_key: str | None = None,
    attachment_inventory: NotionAttachmentInventoryV1 | None = None,
    attachment_pages: tuple[NotionResourcePageV1, ...] = (),
) -> NotionDocumentAdaptationV1:
    """Adapt one verified complete capture into the canonical document contract."""
    if type(inventory) is not NotionDocumentCaptureInventoryV1:
        raise TypeError("Notion document adapter requires an exact inventory contract")
    if type(block_pages) is not tuple:
        raise TypeError("Notion document adapter requires an exact tuple of block pages")
    if type(authority) is not NotionInstallationAuthorityV1:
        raise TypeError("Notion document adapter requires trusted installation authority")
    if type(entitlement) is not DocumentEntitlement:
        raise TypeError("Notion document adapter requires trusted document entitlement")
    verified_inventory = NotionDocumentCaptureInventoryV1.model_validate(
        inventory.model_dump(mode="python"), strict=True
    )
    trusted = NotionInstallationAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    trusted_entitlement = DocumentEntitlement.model_validate(
        entitlement.model_dump(mode="python"), strict=True
    )
    if type(attachment_pages) is not tuple:
        raise TypeError("Notion document adapter requires an exact tuple of attachment pages")
    if not trusted.enabled:
        raise ValueError("Notion current installation is disabled")
    if verified_inventory.installation_generation != trusted.installation_generation:
        raise ValueError("Notion inventory does not match the current installation generation")
    selected = next(
        (page for page in trusted.selected_pages if page.page_id == verified_inventory.page_id),
        None,
    )
    if selected is None:
        raise ValueError("Notion inventory page is outside current selected-page authority")
    rebuilt = build_notion_document_capture_inventory_v1(
        opening_metadata,
        block_pages,
        closing_metadata,
        installation_generation=trusted.installation_generation,
        page_id=verified_inventory.page_id,
        max_depth=verified_inventory.max_depth,
    )
    if rebuilt != verified_inventory:
        raise ValueError("Notion inventory does not match the supplied raw capture")
    verified_attachments: NotionAttachmentInventoryV1 | None = None
    if attachment_inventory is not None:
        if type(attachment_inventory) is not NotionAttachmentInventoryV1:
            raise TypeError("Notion document adapter requires an exact attachment inventory")
        verified_attachments = NotionAttachmentInventoryV1.model_validate(
            attachment_inventory.model_dump(mode="python"), strict=True
        )
        rebuilt_attachments = build_notion_attachment_inventory_v1(
            verified_inventory, block_pages, attachment_pages
        )
        if rebuilt_attachments != verified_attachments:
            raise ValueError("Notion attachment inventory does not match supplied custody")
    elif attachment_pages:
        raise ValueError("Notion attachment pages require an accepted attachment inventory")

    metadata = _object(opening_metadata.raw_response, "page metadata")
    created_at = _instant(metadata.get("created_time"), "created time")
    updated_at = _instant(metadata.get("last_edited_time"), "last edited time")
    revision_key = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
    if revision_key != verified_inventory.revision_key:
        raise ValueError("Notion metadata revision does not match its inventory")
    if (
        trusted_entitlement.source_acl_version is None
        or not trusted_entitlement.source_acl_version.strip()
    ):
        raise ValueError("Notion trusted entitlement requires a source ACL version")
    if trusted_entitlement.observed_at < updated_at:
        raise ValueError("Notion trusted entitlement predates the captured page revision")

    title = unicodedata.normalize("NFC", _title(metadata) or selected.display_name).strip()
    locator = metadata.get("url")
    if type(locator) is not str or not locator.strip():
        locator = f"notion://{trusted.workspace_id}/{verified_inventory.page_id}"
    editor = metadata.get("last_edited_by")
    author_locator = None
    if type(editor) is dict:
        editor_id = editor.get("id")
        if type(editor_id) is str and editor_id.strip():
            author_locator = f"notion:user:{editor_id}"
    blocks = (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=title,
            native_block_id=f"notion-title:{verified_inventory.page_id}",
            heading_level=1,
            source_locator=locator,
        ),
        *_document_blocks(
            verified_inventory.page_id,
            block_pages,
            locator=locator,
            attachment_inventory=verified_attachments,
            attachment_pages=attachment_pages,
        ),
    )
    if len(blocks) == 1:
        raise ValueError("Notion page has no supported nonempty document content")
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_notion_page",
        object_kind="document",
        reference_namespace="notion.page.id",
        reference_value=verified_inventory.page_id,
    )
    primary_attributes = (
        ("source_primary_claim_kind", claim.claim_kind),
        ("source_primary_object_kind", claim.object_kind),
        ("source_primary_reference_namespace", claim.reference_namespace),
        ("source_primary_reference_value", claim.reference_value),
        ("source_primary_relationship", claim.relationship),
    )
    raw_content_digest = verified_inventory.inventory_digest
    capture_attributes: tuple[tuple[str, str], ...] = (
        ("notion_capture_inventory_digest", verified_inventory.inventory_digest),
    )
    attachment_attributes: tuple[tuple[str, str], ...] = ()
    if verified_attachments is not None:
        semantic_basis = {
            "blocks": [block.model_dump(mode="json") for block in blocks],
            "page_id": verified_inventory.page_id,
            "revision_key": verified_inventory.revision_key,
        }
        raw_content_digest = hashlib.sha256(
            json.dumps(
                semantic_basis, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        capture_attributes = (("notion_semantic_content_digest", raw_content_digest),)
        attachment_attributes = (
            ("notion_attachment_count", str(len(verified_attachments.entries))),
        )
    occurrence = DocumentOccurrence(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        document_key=f"notion:page:{verified_inventory.page_id}",
        revision_key=verified_inventory.revision_key,
        predecessor_revision_key=predecessor_revision_key,
        revision_order=_microseconds(updated_at),
        title=title,
        source_locator=locator,
        mime_type="application/vnd.notion.document",
        source_created_at=created_at,
        source_updated_at=updated_at,
        author_locator=author_locator,
        access=selected.access,
        entitlement=trusted_entitlement,
        raw_content_digest=raw_content_digest,
        blocks=blocks,
        attributes=tuple(
            sorted(
                (
                    ("notion_page_id", verified_inventory.page_id),
                    *capture_attributes,
                    *attachment_attributes,
                    *primary_attributes,
                    *_rich_representation_attributes(blocks),
                )
            )
        ),
    )
    return NotionDocumentAdaptationV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        capture_inventory_digest=verified_inventory.inventory_digest,
        attachment_inventory_digest=(
            verified_attachments.inventory_digest if verified_attachments is not None else None
        ),
    )


def adapt_notion_data_source_row_capture_v1(
    row_inventory: NotionDataSourceRowCaptureInventoryV1,
    data_source_inventory: NotionDataSourceCaptureInventoryV1,
    query_pages: tuple[NotionResourcePageV1, ...] | NotionPreparedDataSourceCaptureV1,
    block_pages: tuple[NotionResourcePageV1, ...],
    closing_metadata: NotionResourcePageV1,
    *,
    authority: NotionDataSourceAuthorityV1,
    entitlement: DocumentEntitlement,
    property_capture: NotionPreparedDataSourcePropertyCaptureV1,
    attachment_inventory: NotionDataSourceAttachmentInventoryV1 | None = None,
    attachment_pages: tuple[NotionResourcePageV1, ...] = (),
    predecessor_revision_key: str | None = None,
) -> NotionDocumentAdaptationV1:
    """Adapt one revision-fenced data-source row through the canonical document contract."""
    if type(row_inventory) is not NotionDataSourceRowCaptureInventoryV1:
        raise TypeError("Notion row adapter requires an exact row inventory")
    if type(data_source_inventory) is not NotionDataSourceCaptureInventoryV1:
        raise TypeError("Notion row adapter requires an exact data-source inventory")
    if (
        type(query_pages) not in (tuple, NotionPreparedDataSourceCaptureV1)
        or type(block_pages) is not tuple
    ):
        raise TypeError("Notion row adapter requires exact page tuples")
    if type(authority) is not NotionDataSourceAuthorityV1:
        raise TypeError("Notion row adapter requires trusted data-source authority")
    if type(entitlement) is not DocumentEntitlement:
        raise TypeError("Notion row adapter requires trusted document entitlement")
    if type(property_capture) is not NotionPreparedDataSourcePropertyCaptureV1:
        raise TypeError("Notion row adapter requires verified property custody")
    trusted = NotionDataSourceAuthorityV1.model_validate(
        authority.model_dump(mode="python"), strict=True
    )
    trusted_entitlement = DocumentEntitlement.model_validate(
        entitlement.model_dump(mode="python"), strict=True
    )
    prepared_query = query_pages if type(query_pages) is NotionPreparedDataSourceCaptureV1 else None
    if prepared_query is not None:
        if data_source_inventory is not prepared_query.inventory:
            raise ValueError("prepared Notion custody requires its exact verified inventory")
        verified_data_source = prepared_query.inventory
    else:
        verified_data_source = NotionDataSourceCaptureInventoryV1.model_validate(
            data_source_inventory.model_dump(mode="python"), strict=True
        )
    verified_row = NotionDataSourceRowCaptureInventoryV1.model_validate(
        row_inventory.model_dump(mode="python"), strict=True
    )
    if (
        not trusted.enabled
        or verified_row.installation_generation != trusted.installation_generation
    ):
        raise ValueError("Notion row does not match the current enabled installation")
    selected = next(
        (
            item
            for item in trusted.selected_data_sources
            if item.data_source_id == verified_row.data_source_id
        ),
        None,
    )
    if selected is None:
        raise ValueError("Notion row is outside current selected data-source authority")
    if type(query_pages) is tuple:
        rebuilt_data_source = build_notion_data_source_capture_inventory_v1(
            query_pages, authority=trusted, data_source_id=verified_row.data_source_id
        )
    else:
        assert prepared_query is not None
        rebuilt_data_source = prepared_query.inventory
    if (type(query_pages) is tuple and rebuilt_data_source != verified_data_source) or (
        type(query_pages) is NotionPreparedDataSourceCaptureV1
        and rebuilt_data_source is not verified_data_source
    ):
        raise ValueError("Notion data-source inventory does not match supplied custody")
    rebuilt_row = build_notion_data_source_row_capture_inventory_v1(
        verified_data_source,
        query_pages,
        block_pages,
        closing_metadata,
        authority=trusted,
        row_page_id=verified_row.row_page_id,
        max_depth=verified_row.max_depth,
    )
    if rebuilt_row != verified_row:
        raise ValueError("Notion row inventory does not match supplied custody")
    property_inventory = property_capture.inventory
    if (
        property_inventory.installation_generation != verified_row.installation_generation
        or property_inventory.data_source_id != verified_row.data_source_id
        or property_inventory.row_page_id != verified_row.row_page_id
        or property_inventory.revision_key != verified_row.revision_key
        or property_inventory.data_source_inventory_digest
        != verified_row.data_source_inventory_digest
        or property_inventory.capture_authority_digest != verified_row.capture_authority_digest
        or property_inventory.delivery_partition != verified_row.delivery_partition
        or property_inventory.opening_query_delivery_order
        != verified_row.opening_query_delivery_order
        or property_inventory.query_terminal_delivery_order
        != verified_row.query_terminal_delivery_order
        or property_inventory.opening_row_digest != verified_row.opening_row_digest
        or property_inventory.closing_metadata_delivery_order
        != verified_row.closing_metadata_delivery_order
        or property_inventory.closing_metadata_digest != verified_row.closing_metadata_digest
    ):
        raise ValueError("Notion property custody does not match the row inventory")
    block_orders = {value[2] for value in verified_row.block_page_digests}
    property_orders = {value[4] for value in property_inventory.property_page_digests}
    if block_orders & property_orders:
        raise ValueError("Notion descendant delivery offsets overlap")
    row = _query_row(
        query_pages,
        data_source_id=verified_row.data_source_id,
        row_page_id=verified_row.row_page_id,
    )
    created_at = _instant(row.get("created_time"), "created time")
    updated_at = _instant(row.get("last_edited_time"), "last edited time")
    if (
        trusted_entitlement.source_acl_version is None
        or not trusted_entitlement.source_acl_version.strip()
        or trusted_entitlement.observed_at < updated_at
    ):
        raise ValueError("Notion row requires a current trusted entitlement")
    verified_attachments = None
    if attachment_inventory is not None:
        if type(attachment_inventory) is not NotionDataSourceAttachmentInventoryV1:
            raise TypeError("Notion row adapter requires its exact attachment inventory")
        verified_attachments = NotionDataSourceAttachmentInventoryV1.model_validate(
            attachment_inventory.model_dump(mode="python"), strict=True
        )
        if (
            build_notion_data_source_attachment_inventory_v1(
                verified_row, block_pages, attachment_pages
            )
            != verified_attachments
        ):
            raise ValueError("Notion row attachment inventory differs from actual custody")
    elif attachment_pages:
        raise ValueError("Notion row attachment bytes require verified inventory")
    coverage_error: NotionUnsupportedCoverage | None = None
    try:
        properties = _stable_row_properties(row, property_capture=property_capture)
    except NotionUnsupportedCoverage as error:
        coverage_error = error
        properties = {}
    title = unicodedata.normalize(
        "NFC", _stable_row_title(properties) or selected.display_name
    ).strip()
    locator = row.get("url")
    if type(locator) is not str or not locator.strip():
        locator = f"notion://{trusted.workspace_id}/{verified_row.row_page_id}"
    try:
        rendered_body = _document_blocks(
            verified_row.row_page_id,
            block_pages,
            locator=locator,
            attachment_inventory=verified_attachments,
            attachment_pages=attachment_pages,
            data_source_id=verified_row.data_source_id,
        )
    except NotionUnsupportedCoverage as error:
        coverage_error = coverage_error or error
        rendered_body = ()
    if coverage_error is not None:
        raise coverage_error
    blocks = (
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=title,
            native_block_id=f"notion-title:{verified_row.row_page_id}",
            heading_level=1,
            source_locator=locator,
        ),
        DocumentBlock(
            kind=DocumentBlockKind.CODE,
            text=json.dumps(properties, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            native_block_id=f"notion-properties:{verified_row.row_page_id}",
            source_locator=locator,
            attributes=(("language", "json"),),
        ),
        *rendered_body,
    )
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_notion_page",
        object_kind="document",
        reference_namespace="notion.page.id",
        reference_value=verified_row.row_page_id,
    )
    editor = row.get("last_edited_by")
    author_locator = None
    if type(editor) is dict:
        editor_id = editor.get("id")
        if type(editor_id) is str and editor_id.strip():
            author_locator = f"notion:user:{editor_id}"
    semantic_content_digest = hashlib.sha256(
        json.dumps(
            {
                "blocks": [block.model_dump(mode="json") for block in blocks],
                "data_source_id": verified_row.data_source_id,
                "revision_key": verified_row.revision_key,
                "row_page_id": verified_row.row_page_id,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    occurrence = DocumentOccurrence(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        document_key=f"notion:page:{verified_row.row_page_id}",
        revision_key=verified_row.revision_key,
        predecessor_revision_key=predecessor_revision_key,
        revision_order=_microseconds(updated_at),
        title=title,
        source_locator=locator,
        mime_type="application/vnd.notion.database-row",
        source_created_at=created_at,
        source_updated_at=updated_at,
        author_locator=author_locator,
        access=selected.access,
        entitlement=trusted_entitlement,
        raw_content_digest=semantic_content_digest,
        blocks=blocks,
        attributes=tuple(
            sorted(
                (
                    *_rich_representation_attributes(blocks, properties),
                    *(
                        (
                            ("notion_attachment_count", str(len(verified_attachments.entries))),
                            (
                                "notion_binary_attachment_count",
                                str(
                                    sum(
                                        entry.disposition is NotionAttachmentDispositionV1.BINARY
                                        for entry in verified_attachments.entries
                                    )
                                ),
                            ),
                        )
                        if verified_attachments is not None
                        else ()
                    ),
                    ("notion_data_source_id", verified_row.data_source_id),
                    ("notion_page_id", verified_row.row_page_id),
                    ("notion_semantic_content_digest", semantic_content_digest),
                    ("source_primary_claim_kind", claim.claim_kind),
                    ("source_primary_object_kind", claim.object_kind),
                    ("source_primary_reference_namespace", claim.reference_namespace),
                    ("source_primary_reference_value", claim.reference_value),
                    ("source_primary_relationship", claim.relationship),
                )
            )
        ),
    )
    return NotionDocumentAdaptationV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        capture_inventory_digest=verified_row.inventory_digest,
        data_source_inventory_digest=verified_data_source.inventory_digest,
        property_inventory_digest=property_inventory.inventory_digest,
        attachment_inventory_digest=None
        if verified_attachments is None
        else verified_attachments.inventory_digest,
    )


def _rich_representation_attributes(
    blocks: tuple[DocumentBlock, ...], properties: dict[str, object] | None = None
) -> tuple[tuple[str, str], ...]:
    attributes: list[tuple[str, str]] = []
    reference_count = sum(
        dict(block.attributes).get("notion_representation") == "reference_only" for block in blocks
    )
    if reference_count:
        attributes.extend(
            (
                ("notion_reference_only_block_count", str(reference_count)),
                ("notion_media_text_extraction", "not_performed"),
            )
        )
    kinds = {raw.get("type") for raw in (properties or {}).values() if type(raw) is dict}
    if "relation" in kinds:
        attributes.append(("notion_relation_representation", "reference_only"))
    if "files" in kinds:
        attributes.extend(
            (
                ("notion_files_column_representation", "reference_only"),
                ("notion_files_column_byte_custody", "not_performed"),
                ("notion_files_column_text_extraction", "not_performed"),
            )
        )
    if "formula" in kinds:
        attributes.append(("notion_formula_evaluation", "provider_returned"))
    if "rollup" in kinds:
        attributes.append(("notion_rollup_evaluation", "provider_final_complete"))
    return tuple(attributes)


def _document_blocks(
    page_id: str,
    pages: tuple[NotionResourcePageV1, ...],
    *,
    locator: str,
    attachment_inventory: NotionAttachmentInventoryV1
    | NotionDataSourceAttachmentInventoryV1
    | None,
    attachment_pages: tuple[NotionResourcePageV1, ...],
    data_source_id: str | None = None,
) -> tuple[DocumentBlock, ...]:
    grouped: dict[str, dict[str | None, NotionResourcePageV1]] = {}
    for page in pages:
        chain = grouped.setdefault(page.resource_id, {})
        if page.request_cursor in chain:
            raise ValueError("Notion block page chain is ambiguous")
        chain[page.request_cursor] = page

    result: list[DocumentBlock] = []
    unsupported: list[NotionUnsupportedCoverage] = []
    attachment_entries = (
        {entry.block_id: entry for entry in attachment_inventory.entries}
        if attachment_inventory is not None
        else {}
    )
    attachment_bytes = {
        page.resource_id.rsplit("/", 1)[-1]: page.raw_response for page in attachment_pages
    }

    def visit(parent_id: str, depth: int) -> None:
        resource_id = (
            f"page/{page_id}/depth/{depth}/block/{parent_id}"
            if data_source_id is None
            else f"data_source/{data_source_id}/page/{page_id}/depth/{depth}/block/{parent_id}"
        )
        chain = dict(grouped.get(resource_id, {}))
        cursor: str | None = None
        while cursor in chain:
            page = chain.pop(cursor)
            payload = _object(page.raw_response, "block page")
            values = payload.get("results")
            if type(values) is not list:
                raise ValueError("Notion block page results are malformed")
            for value in values:
                if type(value) is not dict:
                    raise ValueError("Notion block is malformed")
                block_id = _string(value.get("id"), "block ID")
                try:
                    rendered = _render_block(
                        value,
                        parent_id=None if parent_id == page_id else parent_id,
                        locator=f"{locator}#{block_id}",
                        attachment_entry=attachment_entries.get(block_id),
                        attachment_bytes=attachment_bytes.get(block_id),
                        row_attachment=data_source_id is not None,
                    )
                except NotionUnsupportedCoverage as error:
                    unsupported.append(error)
                    rendered = None
                if rendered is not None:
                    result.append(rendered)
                has_children = value.get("has_children")
                if type(has_children) is not bool:
                    raise ValueError("Notion block child marker is malformed")
                if has_children:
                    visit(block_id, depth + 1)
            cursor = page.next_cursor
            if cursor is None:
                break
        if chain:
            raise ValueError("Notion block page chain is incomplete")

    visit(page_id, 1)
    if unsupported:
        raise unsupported[0]
    return tuple(result)


def _query_row(
    pages: tuple[NotionResourcePageV1, ...] | NotionPreparedDataSourceCaptureV1,
    *,
    data_source_id: str,
    row_page_id: str,
) -> dict[str, object]:
    if type(pages) is NotionPreparedDataSourceCaptureV1:
        if pages.inventory.data_source_id != data_source_id:
            raise ValueError("Notion prepared data source does not match row request")
        row, _delivery_order = pages.opening_row(row_page_id)
        return row
    pages = cast(tuple[NotionResourcePageV1, ...], pages)
    found: dict[str, object] | None = None
    for page in pages:
        payload = _object(page.raw_response, "data-source query page")
        values = payload.get("results")
        if type(values) is not list:
            raise ValueError("Notion data-source query results are malformed")
        for value in values:
            if type(value) is not dict or value.get("object") != "page":
                raise ValueError("Notion data-source row is malformed")
            parent = value.get("parent")
            if type(parent) is not dict or parent.get("data_source_id") != data_source_id:
                raise ValueError("Notion data-source row parent is malformed")
            if canonical_notion_object_id(_string(value.get("id"), "row page ID")) == row_page_id:
                if found is not None:
                    raise ValueError("Notion data-source row is duplicated")
                found = value
    if found is None:
        raise ValueError("Notion data-source row is absent")
    return found


def _stable_row_properties(
    row: dict[str, object], *, property_capture: NotionPreparedDataSourcePropertyCaptureV1
) -> dict[str, object]:
    properties = row.get("properties")
    if type(properties) is not dict or not properties:
        raise ValueError("Notion row properties are malformed")
    unsupported: NotionUnsupportedCoverage | None = None
    try:
        validate_notion_row_property_coverage_v1(properties)
    except NotionUnsupportedCoverage as error:
        unsupported = error
    stable: dict[str, object] = {}
    for name, raw in sorted(properties.items()):
        if type(name) is not str or not name.strip() or type(raw) is not dict:
            raise ValueError("Notion row property is malformed")
        property_type = raw.get("type")
        if type(property_type) is not str:
            raise ValueError("Notion row property type is malformed")
        if property_type not in raw or type(raw.get("id")) is not str:
            raise ValueError("Notion row property identity or value is missing")
        if (
            property_type in UNSUPPORTED_PROPERTY_TYPES
            and property_type not in SUPPORTED_PROPERTY_TYPES
        ):
            continue
        if property_type not in SUPPORTED_PROPERTY_TYPES:
            raise ValueError("Unknown Notion row property type")
        if property_type in {"people", "rich_text", "title", "relation", "rollup"}:
            property_id = raw.get("id")
            if type(property_id) is not str:
                raise ValueError("Notion row property identity is malformed")
            captured_values = list(property_capture.property_value(property_id, property_type))
            if property_type in {"title", "rich_text"}:
                _rich_text(captured_values)
            value: object = captured_values
            if property_type == "rollup":
                if len(captured_values) != 1:
                    raise ValueError("Notion rollup lacks one final result")
                value = captured_values[0]
        elif property_type == "files":
            if set(raw) != {"id", "type", "files"}:
                raise ValueError("Notion files property envelope is malformed")
            value = notion_file_column_value_v1(
                raw["files"], row_id=_string(row.get("id"), "row ID"), property_id=raw["id"]
            )
        elif property_type == "formula":
            try:
                value = notion_formula_value_v1(raw[property_type])
            except NotionUnsupportedCoverage as error:
                unsupported = unsupported or error
                continue
        else:
            if property_type not in raw:
                raise ValueError("Notion row property value is missing")
            value = raw[property_type]
        stable[unicodedata.normalize("NFC", name)] = {
            "type": property_type,
            "value": _without_transport_volatility(value),
        }
    if unsupported is not None:
        raise unsupported
    return stable


def _stable_row_title(properties: dict[str, object]) -> str | None:
    for name in sorted(properties):
        raw = properties[name]
        if type(raw) is not dict or raw.get("type") != "title":
            continue
        title = unicodedata.normalize("NFC", _rich_text(raw.get("value"))).strip()
        if title:
            return title
    return None


def _without_transport_volatility(value: object) -> object:
    if type(value) is dict:
        return {
            key: _without_transport_volatility(item)
            for key, item in sorted(value.items())
            if key != "avatar_url"
        }
    if type(value) is list:
        return [_without_transport_volatility(item) for item in value]
    return value


def _render_block(
    value: dict[str, object],
    *,
    parent_id: str | None,
    locator: str,
    attachment_entry: NotionAttachmentInventoryEntryV1 | None = None,
    attachment_bytes: bytes | None = None,
    row_attachment: bool = False,
) -> DocumentBlock | None:
    block_id = _string(value.get("id"), "block ID")
    block_type = _string(value.get("type"), "block type")
    payload = value.get(block_type)
    if type(payload) is not dict:
        raise ValueError("Notion block payload is malformed")
    kind: DocumentBlockKind
    heading_level: int | None = None
    if block_type.startswith("heading_"):
        suffix = block_type.removeprefix("heading_")
        if suffix not in {"1", "2", "3", "4"}:
            raise ValueError("unsupported Notion heading level")
        kind = DocumentBlockKind.HEADING
        heading_level = min(int(suffix) + 1, 6)
        text = _rich_text(payload.get("rich_text"))
    elif block_type in {"paragraph", "toggle"}:
        kind = DocumentBlockKind.PARAGRAPH
        text = _rich_text(payload.get("rich_text"))
    elif block_type == "child_page":
        kind = DocumentBlockKind.PARAGRAPH
        text = _string(payload.get("title"), "child-page title")
    elif block_type in {"bulleted_list_item", "numbered_list_item", "to_do"}:
        kind = DocumentBlockKind.LIST_ITEM
        text = _rich_text(payload.get("rich_text"))
        if block_type == "to_do" and text:
            text = f"[{'x' if payload.get('checked') is True else ' '}] {text}"
    elif block_type == "table_row":
        cells = payload.get("cells")
        if type(cells) is not list:
            raise ValueError("Notion table row cells are malformed")
        kind = DocumentBlockKind.TABLE
        text = " | ".join(_rich_text(cell) for cell in cells)
    elif block_type in {"code", "quote", "callout"}:
        kind = DocumentBlockKind(block_type)
        text = _rich_text(payload.get("rich_text"))
    elif block_type == "divider":
        kind = DocumentBlockKind.SEPARATOR
        text = ""
    elif block_type == "file":
        if attachment_entry is None:
            source_type = payload.get("type")
            if source_type not in {"file", "external", "file_upload"}:
                raise ValueError("Notion attachment source is malformed")
            source = payload.get(source_type)
            if (
                type(source) is not dict
                or type(source.get("id" if source_type == "file_upload" else "url")) is not str
            ):
                raise ValueError("Notion attachment source payload is malformed")
            raise NotionUnsupportedCoverage("attachment", "file")
        if attachment_entry.disposition is NotionAttachmentDispositionV1.BINARY:
            if not row_attachment:
                return None  # Preserve historical standalone binary rendering.
            kind = DocumentBlockKind.PARAGRAPH
            text = (
                f"{_rich_text(payload.get('caption', []))}\n"
                f"Binary file reference: {attachment_entry.file_name}\n"
                f"SHA-256: {attachment_entry.raw_digest}"
            )
        else:
            if attachment_bytes is None:
                raise ValueError("Notion promoted attachment bytes are missing")
            try:
                text = attachment_bytes.decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError("Notion promoted attachment is not UTF-8") from error
            if row_attachment:
                text = (
                    f"{_rich_text(payload.get('caption', []))}\n"
                    f"UTF-8 file: {attachment_entry.file_name}\n"
                    f"SHA-256: {attachment_entry.raw_digest}\n\n{text}"
                )
            kind = DocumentBlockKind.CODE
    elif block_type in {"table", "column_list", "column", "synced_block"}:
        return None
    elif block_type == "equation":
        kind = DocumentBlockKind.CODE
        text = _string(payload.get("expression"), "equation expression")
    elif block_type in {"bookmark", "embed", "link_preview"}:
        kind = DocumentBlockKind.PARAGRAPH
        reference = _reference_url(payload.get("url"))
        caption = _rich_text(payload.get("caption", []))
        text = f"{caption}\nReference: {reference}".strip()
    elif block_type in {"audio", "video", "image", "pdf"}:
        kind = DocumentBlockKind.PARAGRAPH
        source_type = payload.get("type")
        if source_type not in {"file", "external", "file_upload"}:
            raise ValueError("Notion media source type is malformed")
        source = payload.get(source_type)
        if type(source) is not dict:
            raise ValueError("Notion media source is malformed")
        if source_type == "external":
            reference = _reference_url(source.get("url"))
        elif source_type == "file":
            _reference_url(source.get("url"))
            # The temporary signed URL is raw transport custody, not durable reference identity.
            reference = f"notion:block:{block_id}"
        else:
            reference = "notion:file_upload:" + canonical_notion_object_id(
                _string(source.get("id"), "file upload ID")
            )
        caption = _rich_text(payload.get("caption", []))
        text = f"{caption}\n{block_type} reference: {reference}".strip()
    elif block_type in UNSUPPORTED_BLOCK_TYPES:
        if block_type == "equation" and type(payload.get("expression")) is not str:
            raise ValueError("Notion equation expression is malformed")
        if (
            block_type in {"bookmark", "embed", "link_preview"}
            and type(payload.get("url")) is not str
        ):
            raise ValueError("Notion linked block URL is malformed")
        if block_type == "child_database" and type(payload.get("title")) is not str:
            raise ValueError("Notion child database title is malformed")
        if block_type in {"audio", "video", "image", "pdf"}:
            source_type = payload.get("type")
            if (
                source_type not in {"file", "external", "file_upload"}
                or type(payload.get(source_type)) is not dict
            ):
                raise ValueError("Notion media source is malformed")
            source = payload[source_type]
            if type(source.get("id" if source_type == "file_upload" else "url")) is not str:
                raise ValueError("Notion media source identity is malformed")
        raise NotionUnsupportedCoverage("block", block_type)
    else:
        raise ValueError("Unknown Notion block type")
    text = unicodedata.normalize("NFC", text).strip()
    if not text and kind is not DocumentBlockKind.SEPARATOR:
        return None
    attributes = [("notion_block_type", block_type)]
    if block_type in {"bookmark", "embed", "link_preview", "audio", "video", "image", "pdf"}:
        attributes.append(("notion_representation", "reference_only"))
    if block_type == "equation":
        attributes.append(("language", "latex"))
    if block_type == "file":
        assert attachment_entry is not None
        if row_attachment:
            attributes.append(("notion_attachment_disposition", attachment_entry.disposition.value))
            if attachment_entry.disposition is NotionAttachmentDispositionV1.BINARY:
                attributes.append(("notion_representation", "reference_only"))
        attributes.extend(
            [
                ("notion_attachment_digest", attachment_entry.raw_digest),
                ("notion_attachment_name", attachment_entry.file_name),
            ]
        )
    return DocumentBlock(
        kind=kind,
        text=text,
        native_block_id=block_id,
        parent_native_block_id=parent_id,
        heading_level=heading_level,
        source_locator=locator,
        attributes=tuple(sorted(attributes)),
    )


def render_notion_file_reference_v1(
    value: dict[str, object], *, parent_id: str | None, locator: str
) -> DocumentBlock:
    """Bounded preview metadata only; this never constructs or asserts byte custody."""
    block_id = canonical_notion_object_id(_string(value.get("id"), "file block ID"))
    payload = value.get("file")
    if value.get("type") != "file" or type(payload) is not dict:
        raise ValueError("Notion file reference declaration is malformed")
    source_type = payload.get("type")
    if source_type not in {"file", "external", "file_upload"}:
        raise ValueError("Notion file reference source is malformed")
    if source_type != "file":
        source = payload.get(source_type)
        if type(source) is not dict:
            raise ValueError("Notion file reference source payload is malformed")
        if source_type == "external":
            _reference_url(source.get("url"))
        else:
            canonical_notion_object_id(_string(source.get("id"), "file upload ID"))
        raise NotionUnsupportedCoverage("attachment", "file")
    hosted = payload.get("file")
    if type(hosted) is not dict:
        raise ValueError("Notion hosted file declaration is malformed")
    _reference_url(hosted.get("url"))
    name = _string(payload.get("name"), "file name")
    if len(name) > 4096:
        raise ValueError("Notion file name exceeds its native bound")
    caption = _rich_text(payload.get("caption", []))
    return DocumentBlock(
        kind=DocumentBlockKind.PARAGRAPH,
        text=(
            f"{caption}\nFile reference: {name}\nNotion block: {block_id}\nFile bytes not verified"
        ).strip(),
        native_block_id=block_id,
        parent_native_block_id=parent_id,
        source_locator=locator,
        attributes=(
            ("notion_block_type", "file"),
            ("notion_representation", "reference_only"),
            ("notion_file_bytes", "not_verified"),
        ),
    )


def _reference_url(value: object) -> str:
    url = _string(value, "reference URL")
    parsed = urlsplit(url)
    _ = parsed.port  # Validate port syntax without fetching or restricting reference origins.
    if any(character.isspace() for character in url):
        raise ValueError("Notion reference URL is malformed")
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise ValueError("Notion reference URL is malformed")
    return url


def _object(raw: bytes, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        value: dict[str, object] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError(f"Notion {label} contains a duplicate field")
            value[key] = item
        return value

    try:
        decoded = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Notion {label} is malformed") from error
    if type(decoded) is not dict:
        raise ValueError(f"Notion {label} is malformed")
    return cast(dict[str, object], decoded)


def _rich_text(value: object) -> str:
    if type(value) is not list:
        raise ValueError("Notion rich text is malformed")
    parts: list[str] = []
    for item in value:
        if type(item) is not dict or type(item.get("plain_text")) is not str:
            raise ValueError("Notion rich text is malformed")
        parts.append(item["plain_text"])
    return "".join(parts)


def _title(metadata: dict[str, object]) -> str | None:
    properties = metadata.get("properties")
    if type(properties) is not dict:
        raise ValueError("Notion page properties are malformed")
    for key in sorted(properties):
        value = properties[key]
        if type(value) is not dict or "title" not in value:
            continue
        title = unicodedata.normalize("NFC", _rich_text(value["title"])).strip()
        if title:
            return title
    return None


def _string(value: object, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError(f"Notion {label} is malformed")
    return value


def _instant(value: object, label: str) -> datetime:
    raw = _string(value, label)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"Notion {label} is malformed") from error
    if parsed.tzinfo is None:
        raise ValueError(f"Notion {label} is timezone-naive")
    return parsed


def _microseconds(value: datetime) -> int:
    instant = value.astimezone(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    delta = instant - epoch
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def _authority_digest(authority: NotionInstallationAuthorityV1) -> str:
    return hashlib.sha256(
        json.dumps(
            authority.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def _data_source_authority_digest(authority: NotionDataSourceAuthorityV1) -> str:
    return hashlib.sha256(
        json.dumps(
            authority.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
