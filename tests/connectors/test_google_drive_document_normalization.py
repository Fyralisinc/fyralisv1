from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveDocumentNormalizationError,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveRootCustodyReceiptV1,
    custody_google_drive_document_read_v1,
    custody_google_drive_root_capture_v1,
    normalize_google_drive_document_custody_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.evidence import DocumentBlockKind
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_provider_free_inventory import _authority, _config, _raw
from tests.connectors.test_source_http import mock_source

FIXTURE = Path(__file__).parent / "fixtures" / "google_drive" / "google_doc_structural_v1.json"


def _custody(
    document_raw: bytes | None = None,
) -> tuple[
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveRootCustodyReceiptV1,
    GoogleDriveInstallationAuthorityV1,
    InMemoryRawObjectStore,
]:
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    raw = FIXTURE.read_bytes() if document_raw is None else document_raw
    with (
        mock_source(_drive_responses()) as (drive_url, _),
        mock_source([(200, {}, raw)]) as (docs_url, _),
    ):
        configuration = _config(drive_url).model_copy(update={"docs_base_url": docs_url})
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        capture = client.capture_selected_root_consistently("folder-root")
        root_receipt = custody_google_drive_root_capture_v1(
            capture, authority, objects=objects, broker=broker
        )
        restarted = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        read = restarted.read_custodied_google_doc(root_receipt, objects, "doc-child")
    receipt = custody_google_drive_document_read_v1(
        read,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    return receipt, root_receipt, authority, objects


def test_trusted_content_receipt_normalizes_deterministically_without_claiming_effective_acl() -> (
    None
):
    receipt, root_receipt, authority, objects = _custody()

    first = normalize_google_drive_document_custody_v1(
        receipt, root_receipt, authority, objects=objects
    )
    replay = normalize_google_drive_document_custody_v1(
        receipt, root_receipt, authority, objects=objects
    )

    assert first == replay
    assert first.schema_version == "google-docs-structural-normalization-v1"
    assert first.file_id == "doc-child"
    assert first.title == "Caf\u00e9 launch plan"
    assert first.source_created_at.isoformat() == "2026-09-01T01:02:03.456000+00:00"
    assert first.source_updated_at.isoformat() == "2026-10-06T04:05:06.123000+00:00"
    assert first.source_locator == "https://docs.google.com/document/d/doc-child/edit"
    assert first.root_access_ceiling == authority.selected_roots[0].access_ceiling
    assert not hasattr(first, "entitlement")
    assert tuple(block.kind for block in first.blocks) == (
        DocumentBlockKind.HEADING,
        DocumentBlockKind.HEADING,
        DocumentBlockKind.HEADING,
        DocumentBlockKind.PARAGRAPH,
        DocumentBlockKind.LIST_ITEM,
        DocumentBlockKind.TABLE,
        DocumentBlockKind.HEADING,
        DocumentBlockKind.PARAGRAPH,
    )
    assert tuple(block.text for block in first.blocks) == (
        "Caf\u00e9 launch plan",
        "Plan",
        "Launch",
        "Ship the trusted ingestion path.",
        "Verify replay.",
        "Owner\tStatus\nPlatform\tReady \u2705",
        "Risks",
        "Rate limits need proof.",
    )
    assert first.blocks[4].attributes == (
        ("google_docs_list_id", "list-a"),
        ("google_docs_nesting_level", "1"),
    )
    assert first.blocks[5].source_locator is not None
    assert first.blocks[5].source_locator.endswith("?tab=t.0#range=61-95")
    assert first.normalization_digest == replay.normalization_digest


def test_normalizer_replays_exact_custody_and_current_authority_before_interpretation() -> None:
    receipt, root_receipt, authority, objects = _custody()

    class SubstitutedStore:
        def read(self, key: str) -> bytes:
            raw = objects.read(key)
            return raw + b" " if key == receipt.document.object_receipt.object_key else raw

    with pytest.raises(GoogleDriveAcquisitionError, match="integrity"):
        normalize_google_drive_document_custody_v1(
            receipt, root_receipt, authority, objects=SubstitutedStore()
        )
    with pytest.raises(GoogleDriveAcquisitionError, match="authority"):
        normalize_google_drive_document_custody_v1(
            receipt,
            root_receipt,
            authority.model_copy(update={"installation_generation": 4}),
            objects=objects,
        )


def test_raw_json_volatility_does_not_change_structural_content_identity() -> None:
    compact = FIXTURE.read_bytes()
    volatile = json.dumps(json.loads(compact), ensure_ascii=False, indent=2).encode()
    compact_receipt, compact_root, authority, compact_objects = _custody(compact)
    volatile_receipt, volatile_root, _, volatile_objects = _custody(volatile)

    normalized_compact = normalize_google_drive_document_custody_v1(
        compact_receipt, compact_root, authority, objects=compact_objects
    )
    normalized_volatile = normalize_google_drive_document_custody_v1(
        volatile_receipt, volatile_root, authority, objects=volatile_objects
    )

    assert normalized_compact.blocks == normalized_volatile.blocks
    assert (
        normalized_compact.structural_content_digest
        == normalized_volatile.structural_content_digest
    )
    assert normalized_compact.document_digest != normalized_volatile.document_digest
    assert normalized_compact.normalization_digest != normalized_volatile.normalization_digest


def test_normalizer_accepts_only_first_top_level_omitted_zero_start_index() -> None:
    value = json.loads(FIXTURE.read_bytes())
    content = value["tabs"][0]["documentTab"]["body"]["content"]
    del content[0]["startIndex"]
    receipt, root_receipt, authority, objects = _custody(_raw(value))
    with pytest.raises(GoogleDriveDocumentNormalizationError, match="structural range"):
        normalize_google_drive_document_custody_v1(
            receipt, root_receipt, authority, objects=objects
        )

    value = json.loads(FIXTURE.read_bytes())
    content = value["tabs"][0]["documentTab"]["body"]["content"]
    content.insert(0, {"endIndex": 1, "sectionBreak": {"sectionStyle": {}}})
    receipt, root_receipt, authority, objects = _custody(_raw(value))

    normalized = normalize_google_drive_document_custody_v1(
        receipt, root_receipt, authority, objects=objects
    )

    assert normalized.blocks

    del content[1]["startIndex"]
    receipt, root_receipt, authority, objects = _custody(_raw(value))
    with pytest.raises(GoogleDriveDocumentNormalizationError, match="structural range"):
        normalize_google_drive_document_custody_v1(
            receipt, root_receipt, authority, objects=objects
        )


def test_normalizer_rejects_unsupported_semantic_elements_instead_of_losing_content() -> None:
    value = json.loads(FIXTURE.read_bytes())
    value["tabs"][0]["documentTab"]["body"]["content"][1]["paragraph"]["elements"].append(
        {"inlineObjectElement": {"inlineObjectId": "drawing-1"}}
    )
    receipt, root_receipt, authority, objects = _custody(_raw(value))

    with pytest.raises(GoogleDriveDocumentNormalizationError, match="inlineObjectElement"):
        normalize_google_drive_document_custody_v1(
            receipt, root_receipt, authority, objects=objects
        )


def test_normalizer_rejects_empty_or_duplicate_native_ranges() -> None:
    value = json.loads(FIXTURE.read_bytes())
    content = value["tabs"][0]["documentTab"]["body"]["content"]
    content[1]["startIndex"] = content[0]["startIndex"]
    content[1]["endIndex"] = content[0]["endIndex"]
    receipt, root_receipt, authority, objects = _custody(_raw(value))

    with pytest.raises(GoogleDriveDocumentNormalizationError, match="duplicate structural range"):
        normalize_google_drive_document_custody_v1(
            receipt, root_receipt, authority, objects=objects
        )
