from __future__ import annotations

from collections import Counter
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract

from .types import (
    GoogleDriveDiscoveredFileV1,
    GoogleDriveId,
    GoogleDriveRootInventoryV1,
    NonBlank,
    _drive_id,
)

GOOGLE_DOC_MIME_TYPE = "application/vnd.google-apps.document"
GOOGLE_SHEET_MIME_TYPE = "application/vnd.google-apps.spreadsheet"
GOOGLE_FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"
GOOGLE_SHORTCUT_MIME_TYPE = "application/vnd.google-apps.shortcut"
PDF_MIME_TYPE = "application/pdf"
TEXT_MIME_TYPES = frozenset(
    {
        "application/csv",
        "application/json",
        "application/xml",
        "text/csv",
        "text/markdown",
        "text/plain",
        "text/tab-separated-values",
        "text/xml",
    }
)


class GoogleDriveContentFamilyV1(StrEnum):
    GOOGLE_DOC = "google_doc"
    GOOGLE_SHEET = "google_sheet"
    PDF = "pdf"
    TEXT = "text"
    FOLDER = "folder"
    SHORTCUT = "shortcut"
    UNSUPPORTED = "unsupported"


class GoogleDriveContentDispositionV1(StrEnum):
    STRUCTURED_API = "structured_api"
    BLOB_DOWNLOAD = "blob_download"
    CONTROL_ONLY = "control_only"
    UNSUPPORTED = "unsupported"


class GoogleDriveFileManifestV1(Contract):
    """One inventory file classified without acquiring or interpreting its content."""

    schema_version: Literal["google-drive-file-manifest-v1"] = "google-drive-file-manifest-v1"
    selected_root_file_id: GoogleDriveId
    file_id: GoogleDriveId
    parent_file_id: GoogleDriveId | None
    shared_drive_id: GoogleDriveId | None
    name: NonBlank
    mime_type: NonBlank
    created_time: NonBlank
    modified_time: NonBlank
    depth: Annotated[int, Field(ge=0, le=1_000)]
    content_family: GoogleDriveContentFamilyV1
    disposition: GoogleDriveContentDispositionV1
    unsupported_reason: Literal["unsupported_mime_type"] | None = None

    @model_validator(mode="after")
    def classification_is_coherent(self) -> GoogleDriveFileManifestV1:
        _drive_id(self.selected_root_file_id)
        unsupported = self.content_family is GoogleDriveContentFamilyV1.UNSUPPORTED
        if unsupported != (self.disposition is GoogleDriveContentDispositionV1.UNSUPPORTED):
            raise ValueError("Google Drive file classification is inconsistent")
        if unsupported != (self.unsupported_reason is not None):
            raise ValueError("Google Drive unsupported reason is inconsistent")
        return self


class GoogleDriveInventoryCoverageV1(Contract):
    """Complete, non-semantic MIME coverage for one exact root inventory."""

    schema_version: Literal["google-drive-inventory-coverage-v1"] = (
        "google-drive-inventory-coverage-v1"
    )
    authority_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    selected_root_file_id: GoogleDriveId
    files: tuple[GoogleDriveFileManifestV1, ...]
    counts: tuple[tuple[str, int], ...]
    unsupported_mime_types: tuple[tuple[str, int], ...]

    @model_validator(mode="after")
    def coverage_is_complete(self) -> GoogleDriveInventoryCoverageV1:
        if tuple(item.file_id for item in self.files) != tuple(
            sorted(item.file_id for item in self.files)
        ):
            raise ValueError("Google Drive coverage files must be sorted")
        if any(item.selected_root_file_id != self.selected_root_file_id for item in self.files):
            raise ValueError("Google Drive coverage root lineage does not match")
        expected_counts = tuple(
            sorted(Counter(item.content_family.value for item in self.files).items())
        )
        expected_unsupported = tuple(
            sorted(
                Counter(
                    item.mime_type
                    for item in self.files
                    if item.content_family is GoogleDriveContentFamilyV1.UNSUPPORTED
                ).items()
            )
        )
        if self.counts != expected_counts or self.unsupported_mime_types != expected_unsupported:
            raise ValueError("Google Drive coverage counts do not match files")
        return self


def classify_google_drive_file_v1(
    selected_root_file_id: str, discovered: GoogleDriveDiscoveredFileV1
) -> GoogleDriveFileManifestV1:
    """Classify every discovered file explicitly; unknown MIME types remain visible."""
    if type(discovered) is not GoogleDriveDiscoveredFileV1:
        raise TypeError("Google Drive classification requires an exact discovered file")
    trusted = GoogleDriveDiscoveredFileV1.model_validate(
        discovered.model_dump(mode="python"), strict=True
    )
    family, disposition = _classification(trusted.mime_type)
    return GoogleDriveFileManifestV1(
        selected_root_file_id=selected_root_file_id,
        file_id=trusted.file_id,
        parent_file_id=trusted.parent_file_id,
        shared_drive_id=trusted.shared_drive_id,
        name=trusted.name,
        mime_type=trusted.mime_type,
        created_time=trusted.created_time,
        modified_time=trusted.modified_time,
        depth=trusted.depth,
        content_family=family,
        disposition=disposition,
        unsupported_reason=(
            "unsupported_mime_type" if family is GoogleDriveContentFamilyV1.UNSUPPORTED else None
        ),
    )


def classify_google_drive_inventory_v1(
    inventory: GoogleDriveRootInventoryV1,
) -> GoogleDriveInventoryCoverageV1:
    """Classify the complete inventory so unsupported content is measurable."""
    if type(inventory) is not GoogleDriveRootInventoryV1:
        raise TypeError("Google Drive coverage requires an exact root inventory")
    files = tuple(
        classify_google_drive_file_v1(inventory.root_file_id, item) for item in inventory.files
    )
    counts = tuple(sorted(Counter(item.content_family.value for item in files).items()))
    unsupported = tuple(
        sorted(
            Counter(
                item.mime_type
                for item in files
                if item.content_family is GoogleDriveContentFamilyV1.UNSUPPORTED
            ).items()
        )
    )
    return GoogleDriveInventoryCoverageV1(
        authority_digest=inventory.authority_digest,
        selected_root_file_id=inventory.root_file_id,
        files=files,
        counts=counts,
        unsupported_mime_types=unsupported,
    )


def _classification(
    mime_type: str,
) -> tuple[GoogleDriveContentFamilyV1, GoogleDriveContentDispositionV1]:
    if mime_type == GOOGLE_DOC_MIME_TYPE:
        return (
            GoogleDriveContentFamilyV1.GOOGLE_DOC,
            GoogleDriveContentDispositionV1.STRUCTURED_API,
        )
    if mime_type == GOOGLE_SHEET_MIME_TYPE:
        return (
            GoogleDriveContentFamilyV1.GOOGLE_SHEET,
            GoogleDriveContentDispositionV1.STRUCTURED_API,
        )
    if mime_type == PDF_MIME_TYPE:
        return GoogleDriveContentFamilyV1.PDF, GoogleDriveContentDispositionV1.BLOB_DOWNLOAD
    if mime_type in TEXT_MIME_TYPES or mime_type.startswith("text/"):
        return GoogleDriveContentFamilyV1.TEXT, GoogleDriveContentDispositionV1.BLOB_DOWNLOAD
    if mime_type == GOOGLE_FOLDER_MIME_TYPE:
        return GoogleDriveContentFamilyV1.FOLDER, GoogleDriveContentDispositionV1.CONTROL_ONLY
    if mime_type == GOOGLE_SHORTCUT_MIME_TYPE:
        return GoogleDriveContentFamilyV1.SHORTCUT, GoogleDriveContentDispositionV1.CONTROL_ONLY
    return GoogleDriveContentFamilyV1.UNSUPPORTED, GoogleDriveContentDispositionV1.UNSUPPORTED
