from __future__ import annotations

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveProviderFreeClientV1,
    custody_google_drive_document_read_v1,
    custody_google_drive_root_capture_v1,
    replay_google_drive_document_custody_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_provider_free_inventory import _authority, _config
from tests.connectors.test_google_drive_raw_custody import _docs_responses
from tests.connectors.test_source_http import mock_source


def test_document_fence_is_custodied_and_replayed_from_exact_root_authority() -> None:
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with (
        mock_source(_drive_responses()) as (drive_url, _),
        mock_source(_docs_responses()) as (docs_url, _),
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
    assert (
        custody_google_drive_document_read_v1(
            read,
            root_receipt,
            authority,
            objects=objects,
            broker=broker,
        )
        == receipt
    )
    assert (
        replay_google_drive_document_custody_v1(receipt, root_receipt, authority, objects=objects)
        == read
    )
    assert objects.write_count == 8
    assert broker.publish_count == 8

    class SubstitutedStore:
        def read(self, key: str) -> bytes:
            raw = objects.read(key)
            return raw + b" " if key == receipt.document.object_receipt.object_key else raw

    with pytest.raises(GoogleDriveAcquisitionError, match="integrity"):
        replay_google_drive_document_custody_v1(
            receipt, root_receipt, authority, objects=SubstitutedStore()
        )


def test_document_custody_rejects_unrelated_root_receipt_before_writes() -> None:
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with (
        mock_source(_drive_responses()) as (drive_url, _),
        mock_source(_docs_responses()) as (docs_url, _),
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
        client_with_custody = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        read = client_with_custody.read_custodied_google_doc(root_receipt, objects, "doc-child")

    wrong = root_receipt.model_copy(update={"root_file_id": "other-root"})
    with pytest.raises(GoogleDriveAcquisitionError):
        custody_google_drive_document_read_v1(
            read, wrong, authority, objects=objects, broker=broker
        )
    assert objects.write_count == 5
    assert broker.publish_count == 5
