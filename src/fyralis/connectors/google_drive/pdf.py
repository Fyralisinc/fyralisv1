from __future__ import annotations

import hashlib
import unicodedata
from enum import StrEnum
from io import BytesIO
from typing import Annotated, Literal

from pydantic import Field, model_validator
from pypdf import PdfReader
from pypdf import __version__ as pypdf_version
from pypdf.errors import PdfReadError

from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import Contract

from .content import GoogleDriveContentFamilyV1, GoogleDriveFileManifestV1


class GoogleDrivePdfParseStatusV1(StrEnum):
    PARSED = "parsed"
    OCR_REQUIRED = "ocr_required"
    ENCRYPTED = "encrypted"
    MALFORMED = "malformed"
    LIMIT_EXCEEDED = "limit_exceeded"


class GoogleDrivePdfLimitsV1(Contract):
    max_bytes: Annotated[int, Field(ge=1, le=2_000_000_000)] = 100_000_000
    max_pages: Annotated[int, Field(ge=1, le=100_000)] = 5_000
    max_page_characters: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_total_characters: Annotated[int, Field(ge=1, le=100_000_000)] = 20_000_000


class GoogleDrivePdfParseV1(Contract):
    schema_version: Literal["google-drive-pdf-parse-v1"] = "google-drive-pdf-parse-v1"
    manifest: GoogleDriveFileManifestV1
    raw_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    parser: Literal["pypdf"] = "pypdf"
    parser_version: str
    status: GoogleDrivePdfParseStatusV1
    page_count: Annotated[int, Field(ge=0)]
    extracted_characters: Annotated[int, Field(ge=0)]
    blocks: tuple[DocumentBlock, ...] = ()

    @model_validator(mode="after")
    def result_is_coherent(self) -> GoogleDrivePdfParseV1:
        if self.manifest.content_family is not GoogleDriveContentFamilyV1.PDF:
            raise ValueError("Google Drive PDF parse requires a PDF manifest")
        if (self.status is GoogleDrivePdfParseStatusV1.PARSED) != bool(self.blocks):
            raise ValueError("Google Drive PDF parse status and blocks do not match")
        return self


def parse_google_drive_pdf_v1(
    manifest: GoogleDriveFileManifestV1,
    raw_pdf: bytes,
    *,
    limits: GoogleDrivePdfLimitsV1 | None = None,
) -> GoogleDrivePdfParseV1:
    selected = limits or GoogleDrivePdfLimitsV1()
    digest = hashlib.sha256(raw_pdf).hexdigest()

    def result(
        status: GoogleDrivePdfParseStatusV1,
        *,
        pages: int = 0,
        characters: int = 0,
        blocks: tuple[DocumentBlock, ...] = (),
    ) -> GoogleDrivePdfParseV1:
        return GoogleDrivePdfParseV1(
            manifest=manifest,
            raw_digest=digest,
            parser_version=pypdf_version,
            status=status,
            page_count=pages,
            extracted_characters=characters,
            blocks=blocks,
        )

    if len(raw_pdf) > selected.max_bytes:
        return result(GoogleDrivePdfParseStatusV1.LIMIT_EXCEEDED)
    try:
        reader = PdfReader(BytesIO(raw_pdf), strict=True)
        if reader.is_encrypted:
            return result(GoogleDrivePdfParseStatusV1.ENCRYPTED)
        pages = len(reader.pages)
        if pages > selected.max_pages:
            return result(GoogleDrivePdfParseStatusV1.LIMIT_EXCEEDED, pages=pages)
        blocks: list[DocumentBlock] = []
        total = 0
        for index, page in enumerate(reader.pages, start=1):
            text = unicodedata.normalize("NFC", page.extract_text() or "").strip()
            if len(text) > selected.max_page_characters:
                return result(GoogleDrivePdfParseStatusV1.LIMIT_EXCEEDED, pages=pages)
            total += len(text)
            if total > selected.max_total_characters:
                return result(GoogleDrivePdfParseStatusV1.LIMIT_EXCEEDED, pages=pages)
            if text:
                blocks.append(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text=text,
                        native_block_id=f"google-drive:pdf:{manifest.file_id}:page:{index}",
                        source_locator=(
                            f"https://drive.google.com/file/d/{manifest.file_id}/view?page={index}"
                        ),
                        attributes=(("google_drive_pdf_page", str(index)),),
                    )
                )
    except (PdfReadError, ValueError, TypeError, KeyError):
        return result(GoogleDrivePdfParseStatusV1.MALFORMED)
    return result(
        (
            GoogleDrivePdfParseStatusV1.PARSED
            if blocks
            else GoogleDrivePdfParseStatusV1.OCR_REQUIRED
        ),
        pages=pages,
        characters=total,
        blocks=tuple(blocks),
    )
