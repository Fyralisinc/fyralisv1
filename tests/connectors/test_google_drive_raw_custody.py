from __future__ import annotations

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveRootCustodyReceiptV1,
    custody_google_drive_root_capture_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_google_drive_inventory_document_read import (
    _drive_responses,
)
from tests.connectors.test_google_drive_provider_free_inventory import _authority, _config, _raw
from tests.connectors.test_source_http import mock_source


def _docs_responses() -> list[tuple[int, dict[str, str], bytes]]:
    return [
        (
            200,
            {},
            _raw(
                {
                    "documentId": "doc-child",
                    "title": "Child",
                    "tabs": [{"tabProperties": {"tabId": "t.0"}, "documentTab": {"body": {}}}],
                }
            ),
        )
    ]


def test_exact_root_capture_restarts_into_descendant_read_authority() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with (
        mock_source(_drive_responses()) as (drive_url, _),
        mock_source(_docs_responses()) as (docs_url, _),
    ):
        authority = _authority()
        configuration = _config(drive_url).model_copy(update={"docs_base_url": docs_url})
        first = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        capture = first.capture_selected_root_consistently("folder-root")
        receipt = custody_google_drive_root_capture_v1(
            capture, authority, objects=objects, broker=broker
        )
        assert (
            custody_google_drive_root_capture_v1(capture, authority, objects=objects, broker=broker)
            == receipt
        )
        reloaded = GoogleDriveRootCustodyReceiptV1.model_validate_json(
            receipt.model_dump_json(), strict=True
        )

        restarted = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda root_file_id: (
                reloaded if root_file_id == "folder-root" else None
            ),
        )
        result = restarted.read_custodied_google_doc(reloaded, objects, "doc-child")

    assert objects.write_count == len(capture.pages) == 5
    assert broker.publish_count == len(capture.pages)
    assert result.file_id == "doc-child"
    assert result.inventory_digest is not None
    assert receipt.stable_inventory_digest == capture.stable_inventory_digest


def test_custody_replay_rejects_substituted_bytes_and_changed_authority() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with mock_source(_drive_responses()[:5]) as (drive_url, _):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _config(drive_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        capture = client.capture_selected_root_consistently("folder-root")
        receipt = custody_google_drive_root_capture_v1(
            capture, authority, objects=objects, broker=broker
        )

    class SubstitutedStore:
        def read(self, key: str) -> bytes:
            return objects.read(key) + b" "

    with mock_source([]) as (base_url, requests):
        untrusted = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="receipt is not current"):
            untrusted.read_custodied_google_doc(receipt, objects, "doc-child")

        restarted = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: receipt,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="integrity"):
            restarted.read_custodied_google_doc(receipt, SubstitutedStore(), "doc-child")

        changed = authority.model_copy(update={"installation_generation": 4})
        changed_client = GoogleDriveProviderFreeClientV1(
            _config(base_url).model_copy(update={"authority": changed}),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: changed,
            current_custody=lambda _: receipt,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="authority"):
            changed_client.read_custodied_google_doc(receipt, objects, "doc-child")

    assert requests == []


def test_custody_currentness_is_rechecked_after_the_document_read() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with mock_source(_drive_responses()[:5]) as (capture_url, _):
        authority = _authority()
        capture = GoogleDriveProviderFreeClientV1(
            _config(capture_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        ).capture_selected_root_consistently("folder-root")
        receipt = custody_google_drive_root_capture_v1(
            capture, authority, objects=objects, broker=broker
        )

    calls = 0

    def current_custody(_: str) -> GoogleDriveRootCustodyReceiptV1 | None:
        nonlocal calls
        calls += 1
        return receipt if calls == 1 else None

    with (
        mock_source(_drive_responses()[5:]) as (drive_url, _),
        mock_source(_docs_responses()) as (docs_url, _),
    ):
        configuration = _config(drive_url).model_copy(update={"docs_base_url": docs_url})
        restarted = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=current_custody,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="custody changed during read"):
            restarted.read_custodied_google_doc(receipt, objects, "doc-child")


def test_partial_raw_writes_are_idempotent_on_retry() -> None:
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with mock_source(_drive_responses()[:5]) as (drive_url, _):
        authority = _authority()
        capture = GoogleDriveProviderFreeClientV1(
            _config(drive_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        ).capture_selected_root_consistently("folder-root")

    class InterruptedStore:
        calls = 0

        def put_if_absent(self, key: str, content: bytes, content_digest: str) -> object:
            self.calls += 1
            if self.calls == 3:
                raise RuntimeError("synthetic interruption")
            return objects.put_if_absent(key, content, content_digest)

    with pytest.raises(RuntimeError, match="synthetic interruption"):
        custody_google_drive_root_capture_v1(
            capture, authority, objects=InterruptedStore(), broker=broker
        )
    assert objects.write_count == 2
    assert broker.publish_count == 2

    receipt = custody_google_drive_root_capture_v1(
        capture, authority, objects=objects, broker=broker
    )
    assert objects.write_count == len(receipt.pages) == 5
    assert broker.publish_count == len(receipt.pages)
