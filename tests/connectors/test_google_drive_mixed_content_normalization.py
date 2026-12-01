from __future__ import annotations

from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveMixedNormalizationStatusV1,
    GoogleDriveProviderFreeClientV1,
    custody_google_drive_file_read_v1,
    custody_google_drive_root_capture_v1,
    normalize_google_drive_mixed_file_custody_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.evidence import DocumentBlockKind
from tests.connectors.test_google_drive_file_content_custody import _capture_responses
from tests.connectors.test_google_drive_file_permission_custody import _sheet_permission_fence
from tests.connectors.test_google_drive_pdf_parser import _pdf
from tests.connectors.test_google_drive_provider_free_inventory import (
    _authority,
    _config,
    _file,
    _raw,
)
from tests.connectors.test_source_http import mock_source


def test_custodied_sheet_normalizes_with_exact_lineage() -> None:
    authority, objects, broker, root_receipt, fence = _sheet_permission_fence()
    file_receipt = custody_google_drive_file_read_v1(
        fence.file_read,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )

    normalized = normalize_google_drive_mixed_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )

    assert normalized.status is GoogleDriveMixedNormalizationStatusV1.NORMALIZED
    assert normalized.content_family == "google_sheet"
    assert normalized.title == "Child"
    assert tuple(block.kind for block in normalized.blocks) == (
        DocumentBlockKind.HEADING,
        DocumentBlockKind.HEADING,
        DocumentBlockKind.TABLE,
    )
    assert normalized.blocks[-1].text == "Metric\tValue\nIncidents\t2"
    assert normalized.content_digest == file_receipt.content.page_digest


def _custodied_blob(*, file_id: str, name: str, mime_type: str, content: bytes, content_type: str):  # type: ignore[no-untyped-def]
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    metadata = _file(file_id, name, mime_type, parent="folder-root")
    with mock_source(
        [
            *_capture_responses(file_id, mime_type),
            (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
            (200, {}, _raw(metadata)),
            (200, {"Content-Type": content_type}, content),
            (200, {}, _raw(metadata)),
        ]
    ) as (drive_url, _):
        configuration = _config(drive_url)
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        root_receipt = custody_google_drive_root_capture_v1(
            client.capture_selected_root_consistently("folder-root"),
            authority,
            objects=objects,
            broker=broker,
        )
        restarted = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        read = restarted.read_custodied_file(root_receipt, objects, file_id)
    file_receipt = custody_google_drive_file_read_v1(
        read, root_receipt, authority, objects=objects, broker=broker
    )
    return authority, objects, root_receipt, file_receipt


def test_custodied_pdf_normalizes_text_and_parks_image_only_bytes() -> None:
    authority, objects, root_receipt, file_receipt = _custodied_blob(
        file_id="pdf-child",
        name="Agreement.pdf",
        mime_type="application/pdf",
        content=_pdf("Signed agreement"),
        content_type="application/pdf",
    )
    parsed = normalize_google_drive_mixed_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    assert parsed.status is GoogleDriveMixedNormalizationStatusV1.NORMALIZED
    assert parsed.title == "Agreement.pdf"
    assert parsed.blocks[0].kind is DocumentBlockKind.HEADING
    assert parsed.blocks[1].text == "Signed agreement"

    authority, objects, root_receipt, file_receipt = _custodied_blob(
        file_id="pdf-child",
        name="Scanned.pdf",
        mime_type="application/pdf",
        content=_pdf(),
        content_type="application/pdf",
    )
    parked = normalize_google_drive_mixed_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    assert parked.status is GoogleDriveMixedNormalizationStatusV1.OCR_REQUIRED
    assert parked.blocks == ()


def test_custodied_utf8_text_normalizes_without_model_assistance() -> None:
    authority, objects, root_receipt, file_receipt = _custodied_blob(
        file_id="text-child",
        name="Meeting summary.md",
        mime_type="text/markdown",
        content=b"Decision: ship the Drive path.\nOwner: Platform",
        content_type="text/markdown; charset=utf-8",
    )
    normalized = normalize_google_drive_mixed_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    assert normalized.status is GoogleDriveMixedNormalizationStatusV1.NORMALIZED
    assert normalized.blocks[0].text == "Meeting summary.md"
    assert normalized.blocks[1].text.startswith("Decision: ship")
