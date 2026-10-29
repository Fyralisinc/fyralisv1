from __future__ import annotations

import hashlib
import json
import unicodedata
from enum import StrEnum
from io import BytesIO
from typing import Annotated
from urllib.parse import quote

from pydantic import Field, model_validator
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
)
from fyralis.foundation import AccessLabel, Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

from .gmail.types import (
    GmailAttachmentPayloadV1,
    GmailInstallationConfigV1,
    GmailMessageDossierV1,
    gmail_authority_digest_v1,
)
from .gmail_documents import GmailMessageDocumentV1


class GmailAttachmentStatusV1(StrEnum):
    SELECTED = "selected"
    UNSUPPORTED = "unsupported"
    MALFORMED = "malformed"
    ENCRYPTED = "encrypted"
    OCR_REQUIRED = "ocr_required"
    LIMIT_EXCEEDED = "limit_exceeded"
    EMPTY = "empty"


class GmailAttachmentLimitsV1(Contract):
    max_bytes: Annotated[int, Field(ge=1, le=1_000_000_000)] = 64_000_000
    max_characters: Annotated[int, Field(ge=1, le=100_000_000)] = 20_000_000
    max_pdf_pages: Annotated[int, Field(ge=1, le=100_000)] = 5_000
    max_pdf_page_characters: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000


class GmailAttachmentDocumentV1(Contract):
    status: GmailAttachmentStatusV1
    reason: str | None = None
    occurrence: DocumentOccurrence | None = None
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1 | None = None
    parent_document_key: str
    parent_reference_namespace: str
    parent_reference_value: str
    thread_reference_namespace: str
    thread_reference_value: str
    grounding_principal_id: str
    part_id: str
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    interpretation_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def selected_or_parked(self) -> GmailAttachmentDocumentV1:
        selected = self.status is GmailAttachmentStatusV1.SELECTED
        if selected != (self.occurrence is not None and self.primary_object_claim is not None):
            raise ValueError("Gmail attachment outcome does not match document payload")
        if selected == (self.reason is not None):
            raise ValueError("Gmail attachment outcome reason does not match status")
        if selected:
            assert self.occurrence is not None and self.primary_object_claim is not None
            attributes = dict(self.occurrence.attributes)
            blocks = self.occurrence.blocks
            content_blocks = blocks[3:]
            expected = {
                "content_authority": "untrusted_attachment_content",
                "gmail_attachment_part_id": self.part_id,
                "gmail_parent_document_key": self.parent_document_key,
                "gmail_parent_reference_namespace": self.parent_reference_namespace,
                "gmail_parent_reference_value": self.parent_reference_value,
                "gmail_thread_reference_namespace": self.thread_reference_namespace,
                "gmail_thread_reference_value": self.thread_reference_value,
                "source_primary_reference_namespace": (
                    self.primary_object_claim.reference_namespace
                ),
                "source_primary_reference_value": self.primary_object_claim.reference_value,
            }
            if (
                self.primary_object_claim.relationship != "document_is_gmail_attachment_occurrence"
                or self.primary_object_claim.object_kind != "document"
                or self.occurrence.raw_content_digest != self.content_digest
                or self.occurrence.entitlement.allowed_principal_ids
                != (self.grounding_principal_id,)
                or any(attributes.get(key) != value for key, value in expected.items())
                or len(blocks) < 4
                or dict(blocks[0].attributes).get("content_authority")
                != "untrusted_attachment_content"
                or blocks[1].text != f"Parent Gmail message: {attributes.get('gmail_message_id')}"
                or dict(blocks[1].attributes).get("content_authority") != "trusted_source_identity"
                or blocks[2].text != f"Gmail thread: {attributes.get('gmail_thread_id')}"
                or dict(blocks[2].attributes).get("content_authority") != "trusted_source_identity"
                or not content_blocks
                or any(
                    dict(block.attributes).get("content_authority")
                    != "untrusted_attachment_content"
                    for block in content_blocks
                )
            ):
                raise ValueError("Gmail attachment document lineage does not match")
        if self.interpretation_digest != _interpretation_digest(self):
            raise ValueError("Gmail attachment interpretation digest does not match")
        return self


def adapt_gmail_attachment_v1(
    payload: GmailAttachmentPayloadV1,
    dossier: GmailMessageDossierV1,
    parent: GmailMessageDocumentV1,
    configuration: GmailInstallationConfigV1,
    *,
    revision_order: int,
    limits: GmailAttachmentLimitsV1 | None = None,
) -> GmailAttachmentDocumentV1:
    """Interpret one exact attachment as untrusted child content or a typed parked child."""

    trusted = GmailAttachmentPayloadV1.model_validate(
        payload.model_dump(mode="python"), strict=True
    )
    message = GmailMessageDossierV1.model_validate(dossier.model_dump(mode="python"), strict=True)
    parent = GmailMessageDocumentV1.model_validate(parent.model_dump(mode="python"), strict=True)
    authority = GmailInstallationConfigV1.model_validate(
        configuration.model_dump(mode="python"), strict=True
    )
    selected = limits or GmailAttachmentLimitsV1()
    descriptor = trusted.descriptor
    if (
        descriptor not in message.attachments
        or parent.content_revision_sha256 != message.content_revision_sha256
        or dict(parent.occurrence.attributes)["gmail_authority_digest"]
        != gmail_authority_digest_v1(authority)
    ):
        raise ValueError("Gmail attachment lineage does not match parent message")
    status, content_blocks = _interpret(trusted, selected)
    parent_attributes = dict(parent.occurrence.attributes)
    locator = f"{parent.occurrence.source_locator}#part={quote(descriptor.part_id, safe='')}"
    title = descriptor.filename.strip() or f"Attachment {descriptor.part_id}"
    claim: SourceGroundedPrimaryObjectClaimV1 | None = None
    occurrence: DocumentOccurrence | None = None
    if status is GmailAttachmentStatusV1.SELECTED:
        reference = json.dumps(
            [
                int(parent_attributes["gmail_installation_generation"]),
                parent_attributes["gmail_mailbox_address"],
                parent_attributes["gmail_message_id"],
                descriptor.part_id,
                descriptor.attachment_id,
            ],
            separators=(",", ":"),
        )
        claim = SourceGroundedPrimaryObjectClaimV1(
            claim_kind="source_grounded_primary_object",
            relationship="document_is_gmail_attachment_occurrence",
            object_kind="document",
            reference_namespace="gmail.mailbox_attachment.identity.v1",
            reference_value=reference,
        )
        blocks = (
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                text=title,
                heading_level=1,
                native_block_id=f"gmail-attachment-{descriptor.part_id}-title",
                source_locator=locator,
                attributes=(("content_authority", "untrusted_attachment_content"),),
            ),
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=f"Parent Gmail message: {parent_attributes['gmail_message_id']}",
                native_block_id=f"gmail-attachment-{descriptor.part_id}-parent",
                source_locator=parent.occurrence.source_locator,
                attributes=(("content_authority", "trusted_source_identity"),),
            ),
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=f"Gmail thread: {parent_attributes['gmail_thread_id']}",
                native_block_id=f"gmail-attachment-{descriptor.part_id}-thread",
                source_locator=parent.occurrence.source_locator,
                attributes=(("content_authority", "trusted_source_identity"),),
            ),
            *content_blocks,
        )
        identity = hashlib.sha256(reference.encode()).hexdigest()
        occurrence = DocumentOccurrence(
            tenant_id=parent.occurrence.tenant_id,
            source_instance_id=parent.occurrence.source_instance_id,
            document_key=f"gmail:attachment:v1:{identity}",
            revision_key=f"gmail-attachment-content-v1:{descriptor.decoded_content_sha256}",
            revision_order=revision_order,
            title=title,
            source_locator=locator,
            mime_type=descriptor.mime_type,
            source_created_at=parent.occurrence.source_created_at,
            source_updated_at=parent.occurrence.source_updated_at,
            access=AccessLabel(tenant_id=parent.occurrence.tenant_id),
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.FINE_GRAINED,
                allowed_principal_ids=(parent.grounding_principal_id,),
                source_acl_version=f"gmail-grounding-only-v1:{parent.authority_digest}",
                observed_at=parent.occurrence.entitlement.observed_at,
            ),
            raw_content_digest=descriptor.decoded_content_sha256,
            blocks=blocks,
            attributes=tuple(
                sorted(
                    {
                        "content_authority": "untrusted_attachment_content",
                        "gmail_authority_digest": parent.authority_digest,
                        "gmail_attachment_id": descriptor.attachment_id,
                        "gmail_attachment_part_id": descriptor.part_id,
                        "gmail_connector_installation_id": parent_attributes[
                            "gmail_connector_installation_id"
                        ],
                        "gmail_installation_generation": parent_attributes[
                            "gmail_installation_generation"
                        ],
                        "gmail_mailbox_address": parent_attributes["gmail_mailbox_address"],
                        "gmail_message_id": parent_attributes["gmail_message_id"],
                        "gmail_thread_id": parent_attributes["gmail_thread_id"],
                        "gmail_parent_document_key": parent.occurrence.document_key,
                        "gmail_parent_reference_namespace": (
                            parent.primary_object_claim.reference_namespace
                        ),
                        "gmail_parent_reference_value": parent.primary_object_claim.reference_value,
                        "gmail_thread_reference_namespace": parent.thread_reference_namespace,
                        "gmail_thread_reference_value": parent.thread_reference_value,
                        "source_primary_claim_kind": claim.claim_kind,
                        "source_primary_object_kind": claim.object_kind,
                        "source_primary_reference_namespace": claim.reference_namespace,
                        "source_primary_reference_value": claim.reference_value,
                        "source_primary_relationship": claim.relationship,
                    }.items()
                )
            ),
        )
    provisional = GmailAttachmentDocumentV1.model_construct(
        status=status,
        reason=None if status is GmailAttachmentStatusV1.SELECTED else status.value,
        occurrence=occurrence,
        primary_object_claim=claim,
        parent_document_key=parent.occurrence.document_key,
        parent_reference_namespace=parent.primary_object_claim.reference_namespace,
        parent_reference_value=parent.primary_object_claim.reference_value,
        thread_reference_namespace=parent.thread_reference_namespace,
        thread_reference_value=parent.thread_reference_value,
        grounding_principal_id=parent.grounding_principal_id,
        part_id=descriptor.part_id,
        content_digest=descriptor.decoded_content_sha256,
        interpretation_digest="0" * 64,
    )
    return GmailAttachmentDocumentV1.model_validate(
        {
            **provisional.model_dump(mode="python"),
            "interpretation_digest": _interpretation_digest(provisional),
        },
        strict=True,
    )


def _interpret(
    payload: GmailAttachmentPayloadV1, limits: GmailAttachmentLimitsV1
) -> tuple[GmailAttachmentStatusV1, tuple[DocumentBlock, ...]]:
    descriptor = payload.descriptor
    if len(payload.content) > limits.max_bytes:
        return GmailAttachmentStatusV1.LIMIT_EXCEEDED, ()
    locator = f"gmail-attachment://{quote(descriptor.part_id, safe='')}"
    if descriptor.mime_type.startswith("text/") or descriptor.mime_type in {
        "application/json",
        "application/xml",
        "application/csv",
    }:
        try:
            text = unicodedata.normalize("NFC", payload.content.decode("utf-8")).strip()
        except UnicodeDecodeError:
            return GmailAttachmentStatusV1.MALFORMED, ()
        if not text:
            return GmailAttachmentStatusV1.EMPTY, ()
        if len(text) > limits.max_characters:
            return GmailAttachmentStatusV1.LIMIT_EXCEEDED, ()
        return GmailAttachmentStatusV1.SELECTED, (
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=text,
                native_block_id=f"gmail-attachment-{descriptor.part_id}-text",
                source_locator=locator,
                attributes=(("content_authority", "untrusted_attachment_content"),),
            ),
        )
    if descriptor.mime_type != "application/pdf":
        return GmailAttachmentStatusV1.UNSUPPORTED, ()
    try:
        reader = PdfReader(BytesIO(payload.content), strict=True)
        if reader.is_encrypted:
            return GmailAttachmentStatusV1.ENCRYPTED, ()
        if len(reader.pages) > limits.max_pdf_pages:
            return GmailAttachmentStatusV1.LIMIT_EXCEEDED, ()
        blocks: list[DocumentBlock] = []
        total = 0
        for number, page in enumerate(reader.pages, start=1):
            text = unicodedata.normalize("NFC", page.extract_text() or "").strip()
            if len(text) > limits.max_pdf_page_characters:
                return GmailAttachmentStatusV1.LIMIT_EXCEEDED, ()
            total += len(text)
            if total > limits.max_characters:
                return GmailAttachmentStatusV1.LIMIT_EXCEEDED, ()
            if text:
                blocks.append(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text=text,
                        native_block_id=f"gmail-attachment-{descriptor.part_id}-page-{number}",
                        source_locator=f"{locator}?page={number}",
                        attributes=(("content_authority", "untrusted_attachment_content"),),
                    )
                )
    except (PdfReadError, ValueError, TypeError, KeyError):
        return GmailAttachmentStatusV1.MALFORMED, ()
    return (
        (GmailAttachmentStatusV1.SELECTED, tuple(blocks))
        if blocks
        else (GmailAttachmentStatusV1.OCR_REQUIRED, ())
    )


def _interpretation_digest(value: GmailAttachmentDocumentV1) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json", exclude={"interpretation_digest"}),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
