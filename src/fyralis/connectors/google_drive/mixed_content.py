from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import AccessLabel, Contract, SourceInstanceId, TenantId

from .content import classify_google_drive_file_v1
from .custody import (
    replay_google_drive_file_custody_v1,
    replay_google_drive_root_custody_v1,
)
from .pdf import GoogleDrivePdfLimitsV1, GoogleDrivePdfParseStatusV1, parse_google_drive_pdf_v1
from .sheets import GoogleDriveSheetLimitsV1, normalize_google_drive_sheet_response_v1
from .types import (
    GoogleDriveFileCustodyReceiptV1,
    GoogleDriveId,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
    NonBlank,
    PositiveInteger,
)

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveMixedNormalizationStatusV1(StrEnum):
    NORMALIZED = "normalized"
    OCR_REQUIRED = "ocr_required"
    ENCRYPTED = "encrypted"
    MALFORMED = "malformed"
    LIMIT_EXCEEDED = "limit_exceeded"
    EMPTY = "empty"


class GoogleDriveMixedContentLimitsV1(Contract):
    max_text_characters: Annotated[int, Field(ge=1, le=100_000_000)] = 20_000_000
    sheet: GoogleDriveSheetLimitsV1 = Field(default_factory=GoogleDriveSheetLimitsV1)
    pdf: GoogleDrivePdfLimitsV1 = Field(default_factory=GoogleDrivePdfLimitsV1)


class GoogleDriveMixedContentNormalizationV1(Contract):
    """Deterministic structure from exact file custody; never an access or Evidence claim."""

    schema_version: Literal["google-drive-mixed-content-normalization-v1"] = (
        "google-drive-mixed-content-normalization-v1"
    )
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: NonBlank
    installation_generation: PositiveInteger
    authority_digest: Sha256Hex
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    stable_inventory_digest: Sha256Hex
    inventory_digest: Sha256Hex
    root_receipt_digest: Sha256Hex
    file_custody_digest: Sha256Hex
    metadata_digest: Sha256Hex
    content_digest: Sha256Hex
    content_family: Literal["google_sheet", "pdf", "text"]
    status: GoogleDriveMixedNormalizationStatusV1
    title: NonBlank
    source_locator: NonBlank
    source_created_at: datetime
    source_updated_at: datetime
    root_access_ceiling: AccessLabel
    interpreter: NonBlank
    interpreter_version: NonBlank
    blocks: tuple[DocumentBlock, ...]
    structural_content_digest: Sha256Hex
    normalization_digest: Sha256Hex

    @model_validator(mode="after")
    def lineage_status_and_digests_match(self) -> GoogleDriveMixedContentNormalizationV1:
        if self.root_access_ceiling.tenant_id != self.tenant_id:
            raise ValueError("Google Drive mixed-content access ceiling tenant does not match")
        if self.source_created_at.tzinfo is None or self.source_updated_at.tzinfo is None:
            raise ValueError("Google Drive mixed-content timestamps must be timezone-aware")
        if (self.status is GoogleDriveMixedNormalizationStatusV1.NORMALIZED) != bool(self.blocks):
            raise ValueError("Google Drive mixed-content status and blocks do not match")
        if self.structural_content_digest != _digest(
            [block.model_dump(mode="json") for block in self.blocks]
        ):
            raise ValueError("Google Drive mixed-content structural digest does not match")
        if self.normalization_digest != _normalization_digest(self):
            raise ValueError("Google Drive mixed-content normalization digest does not match")
        return self


def normalize_google_drive_mixed_file_custody_v1(
    receipt: GoogleDriveFileCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    *,
    objects: object,
    limits: GoogleDriveMixedContentLimitsV1 | None = None,
) -> GoogleDriveMixedContentNormalizationV1:
    """Replay exact raw custody and interpret one supported non-Docs Drive file."""
    if type(receipt) is not GoogleDriveFileCustodyReceiptV1:
        raise TypeError("Google Drive mixed normalizer requires exact file custody")
    if type(root_receipt) is not GoogleDriveRootCustodyReceiptV1:
        raise TypeError("Google Drive mixed normalizer requires exact root custody")
    if type(authority) is not GoogleDriveInstallationAuthorityV1:
        raise TypeError("Google Drive mixed normalizer requires exact installation authority")
    selected = limits or GoogleDriveMixedContentLimitsV1()
    stable = replay_google_drive_root_custody_v1(root_receipt, authority, objects=objects)
    read = replay_google_drive_file_custody_v1(receipt, root_receipt, authority, objects=objects)
    discovered = next(
        (item for item in stable.inventory.files if item.file_id == receipt.file_id), None
    )
    if discovered is None:
        raise ValueError("Google Drive mixed-content inventory lineage is incomplete")
    manifest = classify_google_drive_file_v1(stable.inventory.root_file_id, discovered)
    root = next(
        (
            item
            for item in authority.selected_roots
            if item.root_file_id == receipt.selected_root_file_id
        ),
        None,
    )
    if root is None:
        raise ValueError("Google Drive mixed-content root is no longer selected")

    metadata = read.metadata
    raw_title = metadata.get("name")
    if type(raw_title) is not str or not raw_title.strip():
        raise ValueError("Google Drive mixed-content title is malformed")
    title = unicodedata.normalize("NFC", raw_title)
    status = GoogleDriveMixedNormalizationStatusV1.NORMALIZED
    blocks: tuple[DocumentBlock, ...]
    if receipt.content_family == "google_sheet":
        sheet = normalize_google_drive_sheet_response_v1(
            manifest, read.content_raw, limits=selected.sheet
        )
        title = sheet.title
        blocks = sheet.blocks
        locator = f"https://docs.google.com/spreadsheets/d/{receipt.file_id}/edit"
        interpreter = "google-sheets-structured"
        interpreter_version = "v1"
    elif receipt.content_family == "pdf":
        parsed = parse_google_drive_pdf_v1(manifest, read.content_raw, limits=selected.pdf)
        locator = f"https://drive.google.com/file/d/{receipt.file_id}/view"
        interpreter = parsed.parser
        interpreter_version = parsed.parser_version
        if parsed.status is GoogleDrivePdfParseStatusV1.PARSED:
            blocks = (_title_block(receipt.file_id, title, locator), *parsed.blocks)
        else:
            blocks = ()
            status = GoogleDriveMixedNormalizationStatusV1(parsed.status.value)
    else:
        locator = f"https://drive.google.com/file/d/{receipt.file_id}/view"
        interpreter = "utf-8-text"
        interpreter_version = "v1"
        try:
            text = unicodedata.normalize("NFC", read.content_raw.decode("utf-8")).strip()
        except UnicodeDecodeError:
            text = ""
            status = GoogleDriveMixedNormalizationStatusV1.MALFORMED
        if len(text) > selected.max_text_characters:
            text = ""
            status = GoogleDriveMixedNormalizationStatusV1.LIMIT_EXCEEDED
        if status is GoogleDriveMixedNormalizationStatusV1.NORMALIZED and not text:
            status = GoogleDriveMixedNormalizationStatusV1.EMPTY
        blocks = (
            (
                _title_block(receipt.file_id, title, locator),
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=text,
                    native_block_id=f"google-drive:text:{receipt.file_id}:body",
                    source_locator=locator,
                ),
            )
            if status is GoogleDriveMixedNormalizationStatusV1.NORMALIZED
            else ()
        )

    provisional = GoogleDriveMixedContentNormalizationV1.model_construct(
        tenant_id=receipt.tenant_id,
        source_instance_id=receipt.source_instance_id,
        connector_installation_id=receipt.connector_installation_id,
        installation_generation=receipt.installation_generation,
        authority_digest=receipt.authority_digest,
        selected_root_file_id=receipt.selected_root_file_id,
        file_id=receipt.file_id,
        stable_inventory_digest=receipt.stable_inventory_digest,
        inventory_digest=receipt.inventory_digest,
        root_receipt_digest=receipt.root_receipt_digest,
        file_custody_digest=_contract_digest_value(receipt),
        metadata_digest=receipt.metadata_digest,
        content_digest=receipt.content.page_digest,
        content_family=receipt.content_family,
        status=status,
        title=title,
        source_locator=locator,
        source_created_at=_instant(metadata["createdTime"]),
        source_updated_at=_instant(metadata["modifiedTime"]),
        root_access_ceiling=root.access_ceiling,
        interpreter=interpreter,
        interpreter_version=interpreter_version,
        blocks=blocks,
        structural_content_digest=_digest([block.model_dump(mode="json") for block in blocks]),
        normalization_digest="0" * 64,
    )
    return GoogleDriveMixedContentNormalizationV1.model_validate(
        {
            **provisional.model_dump(mode="python"),
            "normalization_digest": _normalization_digest(provisional),
        },
        strict=True,
    )


def _title_block(file_id: str, title: str, locator: str) -> DocumentBlock:
    return DocumentBlock(
        kind=DocumentBlockKind.HEADING,
        text=title,
        native_block_id=f"google-drive:file:{file_id}:title",
        heading_level=1,
        source_locator=locator,
    )


def _instant(value: object) -> datetime:
    if type(value) is not str:
        raise ValueError("Google Drive mixed-content timestamp is malformed")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("Google Drive mixed-content timestamp is malformed") from error
    if parsed.tzinfo is None:
        raise ValueError("Google Drive mixed-content timestamp is malformed")
    return parsed


def _contract_digest_value(value: Contract) -> str:
    return _digest(value.model_dump(mode="json"))


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _normalization_digest(value: GoogleDriveMixedContentNormalizationV1) -> str:
    return _digest(value.model_dump(mode="json", exclude={"normalization_digest"}))
