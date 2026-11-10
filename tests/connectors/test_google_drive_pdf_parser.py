from __future__ import annotations

from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from fyralis.connectors import (
    GoogleDriveDiscoveredFileV1,
    GoogleDrivePdfParseStatusV1,
    classify_google_drive_file_v1,
    parse_google_drive_pdf_v1,
)


def _manifest():  # type: ignore[no-untyped-def]
    return classify_google_drive_file_v1(
        "root-1",
        GoogleDriveDiscoveredFileV1(
            file_id="pdf-1",
            parent_file_id="root-1",
            shared_drive_id=None,
            name="Agreement.pdf",
            mime_type="application/pdf",
            created_time="2026-10-01T00:00:00Z",
            modified_time="2026-10-28T00:00:00Z",
            depth=1,
        ),
    )


def _pdf(text: str | None = None, *, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    if text is not None:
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
        stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("secret")
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_parser_extracts_page_text_deterministically() -> None:
    first = parse_google_drive_pdf_v1(_manifest(), _pdf("Signed agreement"))
    replay = parse_google_drive_pdf_v1(_manifest(), _pdf("Signed agreement"))

    assert first.status is GoogleDrivePdfParseStatusV1.PARSED
    assert first == replay
    assert first.blocks[0].text == "Signed agreement"
    assert first.blocks[0].source_locator.endswith("/view?page=1")


def test_pdf_parser_returns_typed_noncanonical_outcomes() -> None:
    assert (
        parse_google_drive_pdf_v1(_manifest(), _pdf()).status
        is GoogleDrivePdfParseStatusV1.OCR_REQUIRED
    )
    assert (
        parse_google_drive_pdf_v1(_manifest(), _pdf(encrypted=True)).status
        is GoogleDrivePdfParseStatusV1.ENCRYPTED
    )
    assert (
        parse_google_drive_pdf_v1(_manifest(), b"not a pdf").status
        is GoogleDrivePdfParseStatusV1.MALFORMED
    )
