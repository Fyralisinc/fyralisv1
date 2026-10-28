from __future__ import annotations

import pytest

from fyralis.connectors import (
    GoogleDriveContentDispositionV1,
    GoogleDriveContentFamilyV1,
    GoogleDriveDiscoveredFileV1,
    GoogleDriveRootInventoryV1,
    classify_google_drive_file_v1,
    classify_google_drive_inventory_v1,
)


def _file(mime_type: str, *, name: str = "Quarterly report") -> GoogleDriveDiscoveredFileV1:
    return GoogleDriveDiscoveredFileV1(
        file_id="file-1",
        parent_file_id="folder-1",
        shared_drive_id=None,
        name=name,
        mime_type=mime_type,
        created_time="2026-10-01T00:00:00.000Z",
        modified_time="2026-10-28T00:00:00.000Z",
        depth=2,
    )


@pytest.mark.parametrize(
    ("mime_type", "family", "disposition"),
    (
        (
            "application/vnd.google-apps.document",
            GoogleDriveContentFamilyV1.GOOGLE_DOC,
            GoogleDriveContentDispositionV1.STRUCTURED_API,
        ),
        (
            "application/vnd.google-apps.spreadsheet",
            GoogleDriveContentFamilyV1.GOOGLE_SHEET,
            GoogleDriveContentDispositionV1.STRUCTURED_API,
        ),
        (
            "application/pdf",
            GoogleDriveContentFamilyV1.PDF,
            GoogleDriveContentDispositionV1.BLOB_DOWNLOAD,
        ),
        (
            "text/plain",
            GoogleDriveContentFamilyV1.TEXT,
            GoogleDriveContentDispositionV1.BLOB_DOWNLOAD,
        ),
        (
            "application/vnd.google-apps.folder",
            GoogleDriveContentFamilyV1.FOLDER,
            GoogleDriveContentDispositionV1.CONTROL_ONLY,
        ),
        (
            "application/vnd.google-apps.shortcut",
            GoogleDriveContentFamilyV1.SHORTCUT,
            GoogleDriveContentDispositionV1.CONTROL_ONLY,
        ),
        (
            "application/zip",
            GoogleDriveContentFamilyV1.UNSUPPORTED,
            GoogleDriveContentDispositionV1.UNSUPPORTED,
        ),
    ),
)
def test_drive_file_classification_is_explicit_and_deterministic(
    mime_type: str,
    family: GoogleDriveContentFamilyV1,
    disposition: GoogleDriveContentDispositionV1,
) -> None:
    first = classify_google_drive_file_v1("root-1", _file(mime_type))
    replay = classify_google_drive_file_v1("root-1", _file(mime_type))

    assert first == replay
    assert first.schema_version == "google-drive-file-manifest-v1"
    assert first.selected_root_file_id == "root-1"
    assert first.content_family is family
    assert first.disposition is disposition
    assert first.file_id == "file-1"
    assert first.mime_type == mime_type


def test_unknown_drive_mime_is_visible_instead_of_silently_dropped() -> None:
    manifest = classify_google_drive_file_v1(
        "root-1", _file("application/x-company-special", name="opaque.bin")
    )

    assert manifest.content_family is GoogleDriveContentFamilyV1.UNSUPPORTED
    assert manifest.disposition is GoogleDriveContentDispositionV1.UNSUPPORTED
    assert manifest.unsupported_reason == "unsupported_mime_type"


def test_supported_drive_content_has_no_unsupported_reason() -> None:
    manifest = classify_google_drive_file_v1("root-1", _file("application/pdf"))

    assert manifest.unsupported_reason is None


def test_inventory_classification_reports_every_file_and_unsupported_mime() -> None:
    files = (
        _file("application/pdf").model_copy(update={"parent_file_id": "root-1", "depth": 1}),
        _file("application/vnd.google-apps.spreadsheet").model_copy(
            update={"file_id": "file-2", "parent_file_id": "root-1", "depth": 1}
        ),
        _file("application/x-company-special").model_copy(
            update={"file_id": "file-3", "parent_file_id": "root-1", "depth": 1}
        ),
    )
    root = _file("application/vnd.google-apps.folder").model_copy(
        update={"file_id": "root-1", "parent_file_id": None, "depth": 0}
    )
    inventory = GoogleDriveRootInventoryV1(
        authority_digest="a" * 64,
        root_file_id="root-1",
        files=tuple(sorted((root, *files), key=lambda value: value.file_id)),
        page_count=1,
        file_count=4,
        folder_count=1,
    )

    coverage = classify_google_drive_inventory_v1(inventory)

    assert tuple(item.file_id for item in coverage.files) == (
        "file-1",
        "file-2",
        "file-3",
        "root-1",
    )
    assert coverage.counts == (
        ("folder", 1),
        ("google_sheet", 1),
        ("pdf", 1),
        ("unsupported", 1),
    )
    assert coverage.unsupported_mime_types == (("application/x-company-special", 1),)
