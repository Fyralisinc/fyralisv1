from __future__ import annotations

import hashlib

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveProviderFreeClientV1,
    custody_google_drive_document_read_v1,
    custody_google_drive_permission_fence_v1,
    custody_google_drive_root_capture_v1,
    replay_google_drive_permission_custody_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_permission_fence import _permission
from tests.connectors.test_google_drive_provider_free_inventory import _authority, _config, _raw
from tests.connectors.test_google_drive_raw_custody import _docs_responses
from tests.connectors.test_source_http import mock_source


def _captured_fence(
    *, deleted_user: bool = False, document_raw: bytes | None = None
) -> tuple[object, object, object, object, object]:
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    root_responses = _drive_responses()[:5]
    document_responses = _drive_responses()[5:]
    with mock_source(root_responses) as (root_url, _):
        root_client = GoogleDriveProviderFreeClientV1(
            _config(root_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        root_capture = root_client.capture_selected_root_consistently("folder-root")
        root_receipt = custody_google_drive_root_capture_v1(
            root_capture, authority, objects=objects, broker=broker
        )

    user = _permission("user-1", "user", "reader", inherited=False)
    user["deleted"] = deleted_user
    group = _permission("group-1", "group", "reader", inherited=True)
    first_permission_page = (
        200,
        {},
        _raw(
            {
                "kind": "drive#permissionList",
                "permissions": [user],
                "nextPageToken": "permission-next",
            }
        ),
    )
    second_permission_page = (
        200,
        {},
        _raw({"kind": "drive#permissionList", "permissions": [group]}),
    )
    permission_pages = [first_permission_page, second_permission_page]
    responses = [
        document_responses[0],
        *permission_pages,
        *document_responses[1:],
        *permission_pages,
    ]
    with (
        mock_source(responses) as (drive_url, _),
        mock_source(_docs_responses() if document_raw is None else [(200, {}, document_raw)]) as (
            docs_url,
            _,
        ),
    ):
        configuration = _config(drive_url).model_copy(update={"docs_base_url": docs_url})
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        fence = client.read_custodied_google_doc_with_permissions(
            root_receipt, objects, "doc-child"
        )
    document_receipt = custody_google_drive_document_read_v1(
        fence.document_read,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    return authority, objects, broker, root_receipt, (fence, document_receipt)


def test_permission_fence_is_custodied_idempotently_and_replayed_after_restart() -> None:
    authority, objects, broker, root_receipt, pair = _captured_fence()
    fence, document_receipt = pair

    receipt = custody_google_drive_permission_fence_v1(
        fence,
        document_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    duplicate = custody_google_drive_permission_fence_v1(
        fence,
        document_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )

    assert duplicate == receipt
    assert (
        replay_google_drive_permission_custody_v1(
            receipt,
            document_receipt,
            root_receipt,
            authority,
            objects=objects,
        )
        == fence
    )
    assert objects.write_count == 12
    assert broker.publish_count == 12
    assert not hasattr(receipt, "entitlement")


def test_permission_custody_rejects_substituted_bytes_and_document_lineage() -> None:
    authority, objects, broker, root_receipt, pair = _captured_fence()
    fence, document_receipt = pair
    receipt = custody_google_drive_permission_fence_v1(
        fence,
        document_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )

    target = receipt.opening_pages[0].custody_receipt.object_receipt.object_key

    class SubstitutedStore:
        def read(self, key: str) -> bytes:
            raw = objects.read(key)
            return raw + b" " if key == target else raw

    with pytest.raises(GoogleDriveAcquisitionError, match="integrity"):
        replay_google_drive_permission_custody_v1(
            receipt,
            document_receipt,
            root_receipt,
            authority,
            objects=SubstitutedStore(),
        )

    truncated = receipt.model_copy(update={"opening_pages": receipt.opening_pages[:1]})
    with pytest.raises(GoogleDriveAcquisitionError, match="incomplete"):
        replay_google_drive_permission_custody_v1(
            truncated,
            document_receipt,
            root_receipt,
            authority,
            objects=objects,
        )

    wrong_document = document_receipt.model_copy(
        update={"metadata_digest": hashlib.sha256(b"other").hexdigest()}
    )
    with pytest.raises(GoogleDriveAcquisitionError, match="lineage"):
        replay_google_drive_permission_custody_v1(
            receipt,
            wrong_document,
            root_receipt,
            authority,
            objects=objects,
        )


def test_permission_custody_rejects_changed_authority_before_writes() -> None:
    authority, objects, broker, root_receipt, pair = _captured_fence()
    fence, document_receipt = pair
    changed = authority.model_copy(update={"installation_generation": 2})

    with pytest.raises(GoogleDriveAcquisitionError):
        custody_google_drive_permission_fence_v1(
            fence,
            document_receipt,
            root_receipt,
            changed,
            objects=objects,
            broker=broker,
        )
    assert objects.write_count == 8
    assert broker.publish_count == 8
