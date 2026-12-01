from __future__ import annotations

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveContentFamilyV1,
    GoogleDriveProviderFreeClientV1,
    custody_google_drive_file_read_v1,
    custody_google_drive_root_capture_v1,
    replay_google_drive_file_custody_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_google_drive_provider_free_inventory import (
    _authority,
    _config,
    _file,
    _raw,
)
from tests.connectors.test_source_http import mock_source


def _capture_responses(file_id: str, mime_type: str) -> list[tuple[int, dict[str, str], bytes]]:
    return [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-10"})),
        (
            200,
            {},
            _raw(
                _file(
                    "folder-root",
                    "Root",
                    "application/vnd.google-apps.folder",
                    parent=None,
                )
            ),
        ),
        (
            200,
            {},
            _raw({"files": [_file(file_id, "Child", mime_type, parent="folder-root")]}),
        ),
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#changeList",
                    "changes": [],
                    "newStartPageToken": "token-11",
                }
            ),
        ),
    ]


def _sheet_payload() -> dict[str, object]:
    return {
        "spreadsheetId": "sheet-child",
        "properties": {"title": "Child", "locale": "en_US", "timeZone": "UTC"},
        "sheets": [
            {
                "properties": {
                    "sheetId": 0,
                    "title": "Summary",
                    "index": 0,
                    "gridProperties": {"rowCount": 2, "columnCount": 2},
                },
                "data": [
                    {
                        "startRow": 0,
                        "startColumn": 0,
                        "rowData": [
                            {"values": [{"formattedValue": "Metric"}, {"formattedValue": "Value"}]},
                            {"values": [{"formattedValue": "Incidents"}, {"formattedValue": "2"}]},
                        ],
                    }
                ],
            }
        ],
    }


def test_sheet_read_is_inventory_fenced_custodied_and_replayable() -> None:
    mime_type = "application/vnd.google-apps.spreadsheet"
    metadata = _file("sheet-child", "Child", mime_type, parent="folder-root")
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with (
        mock_source(
            [
                *_capture_responses("sheet-child", mime_type),
                (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
                (200, {}, _raw(metadata)),
                (200, {}, _raw(metadata)),
            ]
        ) as (drive_url, drive_requests),
        mock_source([(200, {"Content-Type": "application/json"}, _raw(_sheet_payload()))]) as (
            sheets_url,
            sheets_requests,
        ),
    ):
        configuration = _config(drive_url).model_copy(update={"sheets_base_url": sheets_url})
        capturing = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        root_receipt = custody_google_drive_root_capture_v1(
            capturing.capture_selected_root_consistently("folder-root"),
            authority,
            objects=objects,
            broker=broker,
        )
        reader = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        read = reader.read_custodied_file(root_receipt, objects, "sheet-child")

    assert read.content_family == GoogleDriveContentFamilyV1.GOOGLE_SHEET
    assert read.content == _sheet_payload()
    assert sheets_requests[0][0].startswith("/v4/spreadsheets/sheet-child?")
    assert "includeGridData=true" in sheets_requests[0][0]
    assert drive_requests[-3][0] == "/drive/v3/about?fields=user%28permissionId%29"

    receipt = custody_google_drive_file_read_v1(
        read, root_receipt, authority, objects=objects, broker=broker
    )
    assert (
        replay_google_drive_file_custody_v1(receipt, root_receipt, authority, objects=objects)
        == read
    )
    assert objects.write_count == 8
    assert broker.publish_count == 8


def test_pdf_read_uses_exact_media_bytes_and_rejects_tampering() -> None:
    mime_type = "application/pdf"
    metadata = _file("pdf-child", "Child", mime_type, parent="folder-root")
    pdf_bytes = b"%PDF-1.7\nsynthetic exact provider bytes\n%%EOF"
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with mock_source(
        [
            *_capture_responses("pdf-child", mime_type),
            (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
            (200, {}, _raw(metadata)),
            (200, {"Content-Type": "application/pdf"}, pdf_bytes),
            (200, {}, _raw(metadata)),
        ]
    ) as (drive_url, requests):
        configuration = _config(drive_url)
        capturing = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        root_receipt = custody_google_drive_root_capture_v1(
            capturing.capture_selected_root_consistently("folder-root"),
            authority,
            objects=objects,
            broker=broker,
        )
        reader = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        read = reader.read_custodied_file(root_receipt, objects, "pdf-child")

    assert read.content_family == GoogleDriveContentFamilyV1.PDF
    assert read.content_raw == pdf_bytes
    assert requests[-2][0] == ("/drive/v3/files/pdf-child?alt=media&supportsAllDrives=true")
    receipt = custody_google_drive_file_read_v1(
        read, root_receipt, authority, objects=objects, broker=broker
    )
    assert (
        replay_google_drive_file_custody_v1(receipt, root_receipt, authority, objects=objects)
        == read
    )
    with pytest.raises(GoogleDriveAcquisitionError, match="classification"):
        replay_google_drive_file_custody_v1(
            receipt.model_copy(update={"content_family": "text"}),
            root_receipt,
            authority,
            objects=objects,
        )

    class TamperedStore:
        def read(self, key: str) -> bytes:
            raw = objects.read(key)
            return raw + b"tamper" if key == receipt.content.object_receipt.object_key else raw

    with pytest.raises(GoogleDriveAcquisitionError, match="integrity"):
        replay_google_drive_file_custody_v1(
            receipt, root_receipt, authority, objects=TamperedStore()
        )


def test_unsupported_files_are_rejected_before_content_http() -> None:
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    mime_type = "application/zip"
    with mock_source(_capture_responses("archive-child", mime_type)) as (drive_url, requests):
        configuration = _config(drive_url)
        capturing = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        root_receipt = custody_google_drive_root_capture_v1(
            capturing.capture_selected_root_consistently("folder-root"),
            authority,
            objects=objects,
            broker=broker,
        )
        reader = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        request_count = len(requests)
        with pytest.raises(GoogleDriveAcquisitionError, match="not content-acquirable"):
            reader.read_custodied_file(root_receipt, objects, "archive-child")

    assert len(requests) == request_count
