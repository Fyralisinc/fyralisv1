from __future__ import annotations

import json

import pytest

from fyralis.connectors import (
    GoogleDriveDiscoveredFileV1,
    GoogleDriveFileManifestV1,
    GoogleDriveSheetLimitsV1,
    GoogleDriveSheetNormalizationError,
    classify_google_drive_file_v1,
    normalize_google_drive_sheet_response_v1,
)
from fyralis.evidence import DocumentBlockKind


def _manifest() -> GoogleDriveFileManifestV1:
    return classify_google_drive_file_v1(
        "root-1",
        GoogleDriveDiscoveredFileV1(
            file_id="sheet-1",
            parent_file_id="root-1",
            shared_drive_id=None,
            name="Planning café",
            mime_type="application/vnd.google-apps.spreadsheet",
            created_time="2026-10-01T00:00:00.000Z",
            modified_time="2026-10-28T00:00:00.000Z",
            depth=1,
        ),
    )


def _payload() -> bytes:
    return json.dumps(
        {
            "spreadsheetId": "sheet-1",
            "properties": {
                "title": "Planning cafe\u0301",
                "locale": "en_US",
                "timeZone": "Asia/Kathmandu",
            },
            "sheets": [
                {
                    "properties": {
                        "sheetId": 20,
                        "title": "Budget",
                        "index": 1,
                        "gridProperties": {"rowCount": 100, "columnCount": 8},
                    },
                    "data": [
                        {
                            "startRow": 0,
                            "startColumn": 0,
                            "rowData": [
                                {
                                    "values": [
                                        {"formattedValue": "Team"},
                                        {"formattedValue": "Spend"},
                                    ]
                                },
                                {
                                    "values": [
                                        {"formattedValue": "Platform"},
                                        {
                                            "userEnteredValue": {"formulaValue": "=SUM(C2:C4)"},
                                            "effectiveValue": {"numberValue": 1234.5},
                                            "formattedValue": "$1,234.50",
                                        },
                                    ]
                                },
                            ],
                        }
                    ],
                },
                {
                    "properties": {
                        "sheetId": 10,
                        "title": "Roadmap",
                        "index": 0,
                        "gridProperties": {"rowCount": 50, "columnCount": 4},
                    },
                    "data": [
                        {
                            "startRow": 0,
                            "startColumn": 0,
                            "rowData": [
                                {"values": [{"formattedValue": "Milestone"}]},
                                {"values": [{"formattedValue": "Launch \ud83d\ude80"}]},
                            ],
                        }
                    ],
                },
            ],
        },
        ensure_ascii=True,
        separators=(",", ":"),
    ).encode()


def test_sheet_response_normalizes_deterministically_with_coordinates_and_formulas() -> None:
    first = normalize_google_drive_sheet_response_v1(_manifest(), _payload())
    replay = normalize_google_drive_sheet_response_v1(_manifest(), _payload())

    assert first == replay
    assert first.title == "Planning café"
    assert first.locale == "en_US"
    assert first.time_zone == "Asia/Kathmandu"
    assert tuple(block.kind for block in first.blocks) == (
        DocumentBlockKind.HEADING,
        DocumentBlockKind.HEADING,
        DocumentBlockKind.TABLE,
        DocumentBlockKind.HEADING,
        DocumentBlockKind.TABLE,
    )
    assert first.blocks[1].text == "Roadmap"
    assert first.blocks[2].text == "Milestone\nLaunch 🚀"
    assert first.blocks[2].source_locator == (
        "https://docs.google.com/spreadsheets/d/sheet-1/edit#gid=10&range=A1:A2"
    )
    assert first.blocks[4].text == "Team\tSpend\nPlatform\t$1,234.50"
    assert dict(first.blocks[4].attributes)["google_sheets_formulas"] == "B2==SUM(C2:C4)"


def test_sheet_response_rejects_identity_mismatch_and_duplicate_sheet_index() -> None:
    mismatch = json.loads(_payload())
    mismatch["spreadsheetId"] = "other-sheet"
    with pytest.raises(GoogleDriveSheetNormalizationError, match="identity"):
        normalize_google_drive_sheet_response_v1(_manifest(), json.dumps(mismatch).encode())

    duplicated = json.loads(_payload())
    duplicated["sheets"][1]["properties"]["index"] = 1
    with pytest.raises(GoogleDriveSheetNormalizationError, match="index"):
        normalize_google_drive_sheet_response_v1(_manifest(), json.dumps(duplicated).encode())


def test_sheet_response_fails_closed_on_cell_and_character_bounds() -> None:
    with pytest.raises(GoogleDriveSheetNormalizationError, match="cell bound"):
        normalize_google_drive_sheet_response_v1(
            _manifest(), _payload(), limits=GoogleDriveSheetLimitsV1(max_nonempty_cells=3)
        )
    with pytest.raises(GoogleDriveSheetNormalizationError, match="character bound"):
        normalize_google_drive_sheet_response_v1(
            _manifest(), _payload(), limits=GoogleDriveSheetLimitsV1(max_cell_characters=5)
        )
    with pytest.raises(GoogleDriveSheetNormalizationError, match="scanned cell bound"):
        normalize_google_drive_sheet_response_v1(
            _manifest(), _payload(), limits=GoogleDriveSheetLimitsV1(max_cells_scanned=3)
        )
    with pytest.raises(GoogleDriveSheetNormalizationError, match="response byte bound"):
        normalize_google_drive_sheet_response_v1(
            _manifest(), _payload(), limits=GoogleDriveSheetLimitsV1(max_response_bytes=10)
        )


def test_sheet_sparse_rows_preserve_provider_coordinates() -> None:
    payload = json.loads(_payload())
    data = payload["sheets"][1]["data"][0]
    data["startRow"] = 10
    data["rowData"] = [
        {"values": []},
        {"values": [{"formattedValue": "Only value"}]},
    ]

    normalized = normalize_google_drive_sheet_response_v1(_manifest(), json.dumps(payload).encode())

    assert normalized.blocks[2].text == "Only value"
    assert normalized.blocks[2].source_locator is not None
    assert normalized.blocks[2].source_locator.endswith("&range=A12:A12")


def test_sheet_does_not_silently_drop_nonempty_unformatted_cells() -> None:
    payload = json.loads(_payload())
    payload["sheets"][1]["data"][0]["rowData"][0]["values"][0] = {
        "effectiveValue": {"stringValue": "hidden"}
    }

    with pytest.raises(GoogleDriveSheetNormalizationError, match="no formatted value"):
        normalize_google_drive_sheet_response_v1(_manifest(), json.dumps(payload).encode())
