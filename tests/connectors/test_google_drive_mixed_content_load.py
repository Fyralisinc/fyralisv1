from __future__ import annotations

import hashlib
import json
import os
import resource
import sys
from io import BytesIO
from pathlib import Path
from time import monotonic

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from fyralis.connectors import (
    GoogleDriveDiscoveredFileV1,
    GoogleDriveMixedNormalizationStatusV1,
    classify_google_drive_file_v1,
    normalize_google_drive_sheet_response_v1,
    parse_google_drive_pdf_v1,
)
from tests.connectors.test_google_drive_mixed_content_normalization import _custodied_blob

ROOT = Path(__file__).resolve().parents[2]
RECEIPT = ROOT / "artifacts/evaluation/google-drive-mixed-content-load-v1/local.json"


def _sheet_payload(*, rows: int, columns: int) -> bytes:
    return json.dumps(
        {
            "spreadsheetId": "sheet-load",
            "properties": {
                "title": "Representative planning workbook",
                "locale": "en_US",
                "timeZone": "UTC",
            },
            "sheets": [
                {
                    "properties": {
                        "sheetId": 0,
                        "title": "Operating data",
                        "index": 0,
                        "gridProperties": {"rowCount": rows, "columnCount": columns},
                    },
                    "data": [
                        {
                            "startRow": 0,
                            "startColumn": 0,
                            "rowData": [
                                {
                                    "values": [
                                        {"formattedValue": f"r{row:05d}-c{column:02d}"}
                                        for column in range(columns)
                                    ]
                                }
                                for row in range(rows)
                            ],
                        }
                    ],
                }
            ],
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def _manifest(*, file_id: str, name: str, mime_type: str):  # type: ignore[no-untyped-def]
    return classify_google_drive_file_v1(
        "folder-root",
        GoogleDriveDiscoveredFileV1(
            file_id=file_id,
            parent_file_id="folder-root",
            shared_drive_id=None,
            name=name,
            mime_type=mime_type,
            created_time="2026-10-01T00:00:00Z",
            modified_time="2026-10-29T00:00:00Z",
            depth=1,
        ),
    )


def _pdf(*, pages: int, text: str | None) -> bytes:
    writer = PdfWriter()
    for page_number in range(1, pages + 1):
        page = writer.add_blank_page(width=612, height=792)
        if text is None:
            continue
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text} page {page_number}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def _exercise(*, sheet_rows: int, sheet_columns: int, pdf_pages: int, text_characters: int):
    started = monotonic()
    digest = hashlib.sha256()

    sheet_payload = _sheet_payload(rows=sheet_rows, columns=sheet_columns)
    sheet_manifest = _manifest(
        file_id="sheet-load",
        name="Planning.xlsx",
        mime_type="application/vnd.google-apps.spreadsheet",
    )
    sheet = normalize_google_drive_sheet_response_v1(sheet_manifest, sheet_payload)
    sheet_replay = normalize_google_drive_sheet_response_v1(sheet_manifest, sheet_payload)
    assert sheet == sheet_replay
    digest.update(sheet.normalization_digest.encode())

    pdf_payload = _pdf(pages=pdf_pages, text="Signed operating agreement")
    pdf_manifest = _manifest(file_id="pdf-load", name="Agreement.pdf", mime_type="application/pdf")
    pdf = parse_google_drive_pdf_v1(pdf_manifest, pdf_payload)
    pdf_replay = parse_google_drive_pdf_v1(pdf_manifest, pdf_payload)
    assert pdf == pdf_replay
    digest.update(pdf.raw_digest.encode())

    text_payload = ("decision owner checkpoint\n" * (text_characters // 26 + 1)).encode()[
        :text_characters
    ]
    authority, objects, root_receipt, file_receipt = _custodied_blob(
        file_id="text-child",
        name="Operating log.md",
        mime_type="text/markdown",
        content=text_payload,
        content_type="text/markdown; charset=utf-8",
    )
    from fyralis.connectors import normalize_google_drive_mixed_file_custody_v1

    text = normalize_google_drive_mixed_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    text_replay = normalize_google_drive_mixed_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    assert text == text_replay
    digest.update(text.normalization_digest.encode())

    image_pdf = _pdf(pages=max(1, pdf_pages // 10), text=None)
    image_manifest = _manifest(
        file_id="image-pdf-load", name="Scanned.pdf", mime_type="application/pdf"
    )
    parked = parse_google_drive_pdf_v1(image_manifest, image_pdf)
    parked_replay = parse_google_drive_pdf_v1(image_manifest, image_pdf)
    assert parked == parked_replay
    digest.update(parked.raw_digest.encode())

    maximum_rss_native = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    maximum_rss_bytes = (
        maximum_rss_native if sys.platform == "darwin" else maximum_rss_native * 1024
    )
    return {
        "aggregate_digest": digest.hexdigest(),
        "elapsed_milliseconds": round((monotonic() - started) * 1_000),
        "maximum_rss_bytes": maximum_rss_bytes,
        "sheet_nonempty_cells": sheet.nonempty_cell_count,
        "sheet_blocks": len(sheet.blocks),
        "pdf_pages": pdf.page_count,
        "pdf_extracted_characters": pdf.extracted_characters,
        "text_characters": len(text.blocks[-1].text),
        "normalized_files": 3,
        "parked_files": 1,
        "parked_status": parked.status.value,
        "raw_object_writes_for_text": objects.write_count,
        "text_status": text.status.value,
    }


def test_mixed_content_representative_shape_is_deterministic() -> None:
    observed = _exercise(
        sheet_rows=1_000,
        sheet_columns=8,
        pdf_pages=20,
        text_characters=500_000,
    )

    assert observed["sheet_nonempty_cells"] == 8_000
    assert observed["pdf_pages"] == 20
    assert observed["text_characters"] == 500_000
    assert observed["normalized_files"] == 3
    assert observed["parked_files"] == 1
    assert observed["parked_status"] == GoogleDriveMixedNormalizationStatusV1.OCR_REQUIRED.value
    assert observed["text_status"] == GoogleDriveMixedNormalizationStatusV1.NORMALIZED.value
    assert observed["raw_object_writes_for_text"] == 8


@pytest.mark.skipif(
    os.environ.get("FYRALIS_GOOGLE_DRIVE_MIXED_LOAD") != "1",
    reason="set FYRALIS_GOOGLE_DRIVE_MIXED_LOAD=1 for the representative Drive load gate",
)
def test_representative_mixed_content_stays_within_local_resource_ceiling() -> None:
    observed = _exercise(
        sheet_rows=10_000,
        sheet_columns=12,
        pdf_pages=250,
        text_characters=5_000_000,
    )

    assert observed["aggregate_digest"] == (
        "a806057e6e9c3cfcdbdde41e1523cf5ac1fbe96cf0ce07c710dc5934ddb64a8e"
    )
    assert observed["sheet_nonempty_cells"] == 120_000
    assert observed["pdf_pages"] == 250
    assert observed["text_characters"] == 5_000_000
    assert observed["normalized_files"] == 3
    assert observed["parked_files"] == 1
    assert observed["parked_status"] == "ocr_required"
    assert observed["elapsed_milliseconds"] < 60_000
    assert observed["maximum_rss_bytes"] < 805_306_368


def test_committed_load_receipt_is_content_free_and_narrow() -> None:
    receipt = json.loads(RECEIPT.read_bytes())
    receipt_digest = receipt.pop("receipt_digest")

    assert receipt["schema_version"] == "google-drive-mixed-content-load-receipt-v1"
    assert (
        receipt_digest
        == hashlib.sha256(
            json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )
    assert receipt["provider_free"] is True
    assert receipt["network_access_performed"] is False
    assert receipt["physical_model_calls"] == 0
    assert receipt["authorizes_live_google"] is False
    assert receipt["authorizes_production_capacity"] is False
    assert receipt["workload"] == {
        "pdf_pages": 250,
        "sheet_columns": 12,
        "sheet_rows": 10_000,
        "text_characters": 5_000_000,
    }
    assert receipt["observed"]["normalized_files"] == 3
    assert receipt["observed"]["parked_files"] == 1
    assert receipt["observed"]["parked_status"] == "ocr_required"
    assert receipt["observed"]["aggregate_digest"] == (
        "a806057e6e9c3cfcdbdde41e1523cf5ac1fbe96cf0ce07c710dc5934ddb64a8e"
    )
    serialized = json.dumps(receipt, sort_keys=True)
    assert "decision owner checkpoint" not in serialized
    assert "Signed operating agreement" not in serialized
