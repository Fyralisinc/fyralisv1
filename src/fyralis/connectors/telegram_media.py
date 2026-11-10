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

from fyralis.connectors.telegram.types import TelegramMediaDescriptorV1
from fyralis.connectors.telegram_documents import TelegramMessageDocumentV1
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
)
from fyralis.foundation import AccessLabel, Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1


class TelegramMediaCaptureStateV1(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    ENCRYPTED = "encrypted"


class TelegramMediaStatusV1(StrEnum):
    SELECTED = "selected"
    PROTECTED = "protected"
    UNAVAILABLE = "unavailable"
    UNSUPPORTED = "unsupported"
    ENCRYPTED = "encrypted"
    OCR_REQUIRED = "ocr_required"
    LIMIT_EXCEEDED = "limit_exceeded"
    MALFORMED = "malformed"
    EMPTY = "empty"


class TelegramMediaLimitsV1(Contract):
    max_bytes: Annotated[int, Field(ge=1, le=1_000_000_000)] = 64_000_000
    max_characters: Annotated[int, Field(ge=1, le=100_000_000)] = 20_000_000
    max_pdf_pages: Annotated[int, Field(ge=1, le=100_000)] = 5_000
    max_pdf_page_characters: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000


class TelegramMediaCaptureV1(Contract):
    descriptor: TelegramMediaDescriptorV1
    state: TelegramMediaCaptureStateV1
    content: bytes
    content_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def digest_and_state_match(self) -> TelegramMediaCaptureV1:
        if hashlib.sha256(self.content).hexdigest() != self.content_sha256:
            raise ValueError("Telegram media content digest does not match")
        if self.state is not TelegramMediaCaptureStateV1.AVAILABLE and self.content:
            raise ValueError("Unavailable Telegram media cannot contain payload bytes")
        return self


class TelegramMediaDocumentV1(Contract):
    status: TelegramMediaStatusV1
    reason: str | None = None
    occurrence: DocumentOccurrence | None = None
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1 | None = None
    parent_document_key: Annotated[str, Field(min_length=1, max_length=4096)]
    parent_message_id: Annotated[int, Field(ge=1)]
    media_ordinal: Annotated[int, Field(ge=0)]
    provider_file_id: Annotated[str, Field(min_length=1, max_length=4096)]
    grounding_principal_id: Annotated[str, Field(min_length=1, max_length=4096)]
    content_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    interpretation_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]

    @model_validator(mode="after")
    def selected_or_parked(self) -> TelegramMediaDocumentV1:
        selected = self.status is TelegramMediaStatusV1.SELECTED
        if selected != (self.occurrence is not None and self.primary_object_claim is not None):
            raise ValueError("Telegram media outcome does not match document payload")
        if selected == (self.reason is not None):
            raise ValueError("Telegram media outcome reason does not match status")
        if selected:
            assert self.occurrence is not None and self.primary_object_claim is not None
            attributes = dict(self.occurrence.attributes)
            if (
                self.primary_object_claim.relationship != "document_is_telegram_media_occurrence"
                or self.primary_object_claim.object_kind != "document"
                or self.occurrence.raw_content_digest != self.content_digest
                or self.occurrence.entitlement.allowed_principal_ids
                != (self.grounding_principal_id,)
                or attributes.get("telegram_parent_document_key") != self.parent_document_key
                or attributes.get("telegram_parent_message_id") != str(self.parent_message_id)
                or attributes.get("telegram_media_ordinal") != str(self.media_ordinal)
                or attributes.get("telegram_provider_file_id") != self.provider_file_id
            ):
                raise ValueError("Telegram media document lineage does not match")
        if self.interpretation_digest != _interpretation_digest(self):
            raise ValueError("Telegram media interpretation digest does not match")
        return self


def adapt_telegram_media_v1(
    capture: TelegramMediaCaptureV1,
    parent: TelegramMessageDocumentV1,
    *,
    revision_order: int,
    limits: TelegramMediaLimitsV1 | None = None,
) -> TelegramMediaDocumentV1:
    """Interpret exact safe media bytes as a child document; park every other outcome."""

    payload = TelegramMediaCaptureV1.model_validate(capture.model_dump(mode="python"), strict=True)
    message = TelegramMessageDocumentV1.model_validate(
        parent.model_dump(mode="python"), strict=True
    )
    if type(revision_order) is not int or revision_order < 0:
        raise ValueError("Telegram media revision order must be nonnegative")
    descriptor = payload.descriptor
    if descriptor not in message.media_descriptors:
        raise ValueError("Telegram media lineage differs from parent message")
    selected_limits = limits or TelegramMediaLimitsV1()
    content_blocks: tuple[DocumentBlock, ...]
    if message.has_protected_content and payload.content:
        raise ValueError("Telegram protected media bytes must not enter interpretation")
    if message.has_protected_content:
        status, content_blocks = TelegramMediaStatusV1.PROTECTED, ()
    elif payload.state is TelegramMediaCaptureStateV1.UNAVAILABLE:
        status, content_blocks = TelegramMediaStatusV1.UNAVAILABLE, ()
    elif payload.state is TelegramMediaCaptureStateV1.ENCRYPTED:
        status, content_blocks = TelegramMediaStatusV1.ENCRYPTED, ()
    else:
        status, content_blocks = _interpret(payload, selected_limits)

    occurrence = None
    claim = None
    if status is TelegramMediaStatusV1.SELECTED:
        parent_attributes = dict(message.occurrence.attributes)
        reference = json.dumps(
            [
                int(parent_attributes["telegram_installation_generation"]),
                int(parent_attributes["telegram_account_user_id"]),
                int(parent_attributes["telegram_chat_id"]),
                message.message_id,
                descriptor.ordinal,
                descriptor.provider_file_id,
            ],
            separators=(",", ":"),
        )
        claim = SourceGroundedPrimaryObjectClaimV1(
            claim_kind="source_grounded_primary_object",
            relationship="document_is_telegram_media_occurrence",
            object_kind="document",
            reference_namespace="telegram.media.identity.v1",
            reference_value=reference,
        )
        identity = hashlib.sha256(reference.encode()).hexdigest()
        locator = (
            f"{message.occurrence.source_locator}#media="
            f"{descriptor.ordinal}:{quote(descriptor.provider_file_id, safe='')}"
        )
        title = (descriptor.file_name or f"Telegram media {descriptor.ordinal}").strip()
        occurrence = DocumentOccurrence(
            tenant_id=message.occurrence.tenant_id,
            source_instance_id=message.occurrence.source_instance_id,
            document_key=f"telegram:media:v1:{identity}",
            revision_key=f"telegram-media-v1:{payload.content_sha256}",
            revision_order=revision_order,
            title=title,
            source_locator=locator,
            mime_type=descriptor.mime_type or "application/octet-stream",
            source_created_at=message.occurrence.source_created_at,
            source_updated_at=message.occurrence.source_updated_at,
            access=AccessLabel(tenant_id=message.occurrence.tenant_id),
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.FINE_GRAINED,
                allowed_principal_ids=(message.grounding_principal_id,),
                source_acl_version=f"telegram-grounding-only-v1:{message.authority_digest}",
                observed_at=message.occurrence.entitlement.observed_at,
            ),
            raw_content_digest=payload.content_sha256,
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.HEADING,
                    text=title,
                    heading_level=1,
                    native_block_id=f"telegram-media-{descriptor.ordinal}-title",
                    source_locator=locator,
                    attributes=(("content_authority", "untrusted_media_content"),),
                ),
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=f"Parent Telegram message: {message.message_id}",
                    native_block_id=f"telegram-media-{descriptor.ordinal}-parent",
                    source_locator=message.occurrence.source_locator,
                    attributes=(("content_authority", "trusted_source_identity"),),
                ),
                *content_blocks,
            ),
            attributes=tuple(
                sorted(
                    {
                        "content_authority": "untrusted_media_content",
                        "source_primary_claim_kind": claim.claim_kind,
                        "source_primary_object_kind": claim.object_kind,
                        "source_primary_reference_namespace": claim.reference_namespace,
                        "source_primary_reference_value": claim.reference_value,
                        "source_primary_relationship": claim.relationship,
                        "telegram_authority_digest": message.authority_digest,
                        "telegram_media_ordinal": str(descriptor.ordinal),
                        "telegram_parent_document_key": message.occurrence.document_key,
                        "telegram_parent_message_id": str(message.message_id),
                        "telegram_provider_file_id": descriptor.provider_file_id,
                    }.items()
                )
            ),
        )
    provisional = TelegramMediaDocumentV1.model_construct(
        status=status,
        reason=None if status is TelegramMediaStatusV1.SELECTED else status.value,
        occurrence=occurrence,
        primary_object_claim=claim,
        parent_document_key=message.occurrence.document_key,
        parent_message_id=message.message_id,
        media_ordinal=descriptor.ordinal,
        provider_file_id=descriptor.provider_file_id,
        grounding_principal_id=message.grounding_principal_id,
        content_digest=payload.content_sha256,
        interpretation_digest="0" * 64,
    )
    return TelegramMediaDocumentV1.model_validate(
        {
            **provisional.model_dump(mode="python"),
            "interpretation_digest": _interpretation_digest(provisional),
        },
        strict=True,
    )


def _interpret(
    payload: TelegramMediaCaptureV1, limits: TelegramMediaLimitsV1
) -> tuple[TelegramMediaStatusV1, tuple[DocumentBlock, ...]]:
    descriptor = payload.descriptor
    if len(payload.content) > limits.max_bytes:
        return TelegramMediaStatusV1.LIMIT_EXCEEDED, ()
    locator = f"telegram-media://{quote(descriptor.provider_file_id, safe='')}"
    mime = descriptor.mime_type or "application/octet-stream"
    if descriptor.kind == "document" and (
        mime.startswith("text/") or mime in {"application/json", "application/xml", "text/csv"}
    ):
        try:
            text = unicodedata.normalize("NFC", payload.content.decode("utf-8")).strip()
        except UnicodeDecodeError:
            return TelegramMediaStatusV1.MALFORMED, ()
        if not text:
            return TelegramMediaStatusV1.EMPTY, ()
        if len(text) > limits.max_characters:
            return TelegramMediaStatusV1.LIMIT_EXCEEDED, ()
        return TelegramMediaStatusV1.SELECTED, (
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text=text,
                native_block_id=f"telegram-media-{descriptor.ordinal}-text",
                source_locator=locator,
                attributes=(("content_authority", "untrusted_media_content"),),
            ),
        )
    if descriptor.kind != "document" or mime != "application/pdf":
        return TelegramMediaStatusV1.UNSUPPORTED, ()
    try:
        reader = PdfReader(BytesIO(payload.content), strict=True)
        if reader.is_encrypted:
            return TelegramMediaStatusV1.ENCRYPTED, ()
        if len(reader.pages) > limits.max_pdf_pages:
            return TelegramMediaStatusV1.LIMIT_EXCEEDED, ()
        blocks: list[DocumentBlock] = []
        total = 0
        for page_number, page in enumerate(reader.pages, start=1):
            text = unicodedata.normalize("NFC", page.extract_text() or "").strip()
            if len(text) > limits.max_pdf_page_characters:
                return TelegramMediaStatusV1.LIMIT_EXCEEDED, ()
            total += len(text)
            if total > limits.max_characters:
                return TelegramMediaStatusV1.LIMIT_EXCEEDED, ()
            if text:
                blocks.append(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text=text,
                        native_block_id=f"telegram-media-{descriptor.ordinal}-page-{page_number}",
                        source_locator=f"{locator}?page={page_number}",
                        attributes=(("content_authority", "untrusted_media_content"),),
                    )
                )
    except (PdfReadError, ValueError, TypeError, KeyError):
        return TelegramMediaStatusV1.MALFORMED, ()
    return (
        (TelegramMediaStatusV1.SELECTED, tuple(blocks))
        if blocks
        else (TelegramMediaStatusV1.OCR_REQUIRED, ())
    )


def _interpretation_digest(value: TelegramMediaDocumentV1) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json", exclude={"interpretation_digest"}),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
