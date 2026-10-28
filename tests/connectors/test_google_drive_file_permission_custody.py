from __future__ import annotations

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveProviderFreeClientV1,
    custody_google_drive_file_permission_fence_v1,
    custody_google_drive_file_read_v1,
    custody_google_drive_root_capture_v1,
    replay_google_drive_file_permission_custody_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_google_drive_file_content_custody import (
    _capture_responses,
    _sheet_payload,
)
from tests.connectors.test_google_drive_permission_fence import _permission
from tests.connectors.test_google_drive_provider_free_inventory import (
    _authority,
    _config,
    _file,
    _raw,
)
from tests.connectors.test_source_http import mock_source


def _permission_page(*permissions: dict[str, object]) -> tuple[int, dict[str, str], bytes]:
    return (
        200,
        {},
        _raw({"kind": "drive#permissionList", "permissions": list(permissions)}),
    )


def _sheet_permission_fence(
    *,
    closing_extra: dict[str, object] | None = None,
) -> tuple[object, object, object, object, object]:
    mime_type = "application/vnd.google-apps.spreadsheet"
    metadata = _file("sheet-child", "Child", mime_type, parent="folder-root")
    authority = _authority()
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with mock_source(_capture_responses("sheet-child", mime_type)) as (root_url, _):
        root_client = GoogleDriveProviderFreeClientV1(
            _config(root_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        root_receipt = custody_google_drive_root_capture_v1(
            root_client.capture_selected_root_consistently("folder-root"),
            authority,
            objects=objects,
            broker=broker,
        )

    user = _permission("user-1", "user", "reader", inherited=False)
    closing = [user] if closing_extra is None else [user, closing_extra]
    with (
        mock_source(
            [
                (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
                _permission_page(user),
                (200, {}, _raw(metadata)),
                (200, {}, _raw(metadata)),
                _permission_page(*closing),
            ]
        ) as (drive_url, _),
        mock_source([(200, {}, _raw(_sheet_payload()))]) as (sheets_url, _),
    ):
        configuration = _config(drive_url).model_copy(update={"sheets_base_url": sheets_url})
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        fence = client.read_custodied_file_with_permissions(root_receipt, objects, "sheet-child")
    return authority, objects, broker, root_receipt, fence


def test_file_permission_fence_is_custodied_and_replayed_exactly() -> None:
    authority, objects, broker, root_receipt, fence = _sheet_permission_fence()
    file_receipt = custody_google_drive_file_read_v1(
        fence.file_read,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    permission_receipt = custody_google_drive_file_permission_fence_v1(
        fence,
        file_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )

    assert (
        replay_google_drive_file_permission_custody_v1(
            permission_receipt,
            file_receipt,
            root_receipt,
            authority,
            objects=objects,
        )
        == fence
    )
    assert objects.write_count == 10
    assert broker.publish_count == 10


def test_file_permission_change_during_content_read_fails_closed() -> None:
    group = _permission("group-1", "group", "reader", inherited=True)
    with pytest.raises(GoogleDriveAcquisitionError, match="permissions changed"):
        _sheet_permission_fence(closing_extra=group)


def test_file_permission_replay_rejects_unrelated_content_receipt() -> None:
    authority, objects, broker, root_receipt, fence = _sheet_permission_fence()
    file_receipt = custody_google_drive_file_read_v1(
        fence.file_read,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    permission_receipt = custody_google_drive_file_permission_fence_v1(
        fence,
        file_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    wrong = file_receipt.model_copy(update={"content_type": "text/plain"})

    with pytest.raises(GoogleDriveAcquisitionError, match="lineage"):
        replay_google_drive_file_permission_custody_v1(
            permission_receipt,
            wrong,
            root_receipt,
            authority,
            objects=objects,
        )
