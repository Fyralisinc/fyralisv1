from __future__ import annotations

import json

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveConsistentPermissionFenceV1,
    GoogleDriveCrawlLimitsV1,
    GoogleDriveProviderFreeClientV1,
    custody_google_drive_root_capture_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_provider_free_inventory import _authority, _config, _raw
from tests.connectors.test_google_drive_raw_custody import _docs_responses
from tests.connectors.test_source_http import mock_source


def _permission(
    permission_id: str,
    grantee_type: str,
    role: str,
    *,
    inherited: bool,
) -> dict[str, object]:
    value: dict[str, object] = {
        "id": permission_id,
        "type": grantee_type,
        "role": role,
        "deleted": False,
        "permissionDetails": [
            {
                "permissionType": "member" if inherited else "file",
                "role": role,
                "inherited": inherited,
            }
        ],
    }
    if grantee_type in {"user", "group"}:
        value["emailAddress"] = f"{permission_id}@example.test"
    elif grantee_type == "domain":
        value["domain"] = "example.test"
    return value


def _fenced_read(
    opening: list[tuple[int, dict[str, str], bytes]],
    closing: list[tuple[int, dict[str, str], bytes]],
    *,
    limits: GoogleDriveCrawlLimitsV1 | None = None,
) -> tuple[GoogleDriveConsistentPermissionFenceV1, list[tuple[str, str | None]]]:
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
        capture = root_client.capture_selected_root_consistently("folder-root")
        root_receipt = custody_google_drive_root_capture_v1(
            capture, authority, objects=objects, broker=broker
        )

    drive_responses = [document_responses[0], *opening, *document_responses[1:], *closing]
    with (
        mock_source(drive_responses) as (drive_url, requests),
        mock_source(_docs_responses()) as (docs_url, _),
    ):
        configuration = _config(drive_url).model_copy(update={"docs_base_url": docs_url})
        if limits is not None:
            configuration = configuration.model_copy(update={"crawl_limits": limits})
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: root_receipt,
        )
        result = client.read_custodied_google_doc_with_permissions(
            root_receipt, objects, "doc-child"
        )
    return result, requests


def test_permission_pages_fence_exact_document_content_deterministically() -> None:
    user = _permission("user-1", "user", "reader", inherited=False)
    group = _permission("group-1", "group", "commenter", inherited=True)
    domain = _permission("domain-1", "domain", "reader", inherited=True)
    anyone = _permission("anyone-1", "anyone", "reader", inherited=False)
    user["deleted"] = True
    opening = [
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#permissionList",
                    "permissions": [user, domain],
                    "nextPageToken": "permission-next",
                }
            ),
        ),
        (
            200,
            {},
            _raw({"kind": "drive#permissionList", "permissions": [group, anyone]}),
        ),
    ]
    closing_raw = json.dumps(
        {"permissions": [anyone, group, domain, user], "kind": "drive#permissionList"},
        indent=2,
    ).encode()

    result, requests = _fenced_read(
        opening,
        [(200, {}, closing_raw)],
        limits=GoogleDriveCrawlLimitsV1(
            max_pages=4,
            max_files=8,
            max_depth=3,
            page_size=2,
            max_permission_pages=3,
            permission_page_size=2,
        ),
    )

    assert result.file_id == "doc-child"
    assert result.document_read.file_id == "doc-child"
    assert tuple(permission.permission_id for permission in result.permissions) == (
        "anyone-1",
        "domain-1",
        "group-1",
        "user-1",
    )
    assert result.permissions[-1].deleted is True
    assert len(result.opening_pages) == 2
    assert len(result.closing_pages) == 1
    assert result.opening_pages[0].request_cursor_digest is None
    assert result.opening_pages[1].request_cursor_digest is not None
    assert result.permissions_digest == result.recomputed_permissions_digest
    assert not hasattr(result, "entitlement")
    permission_requests = [request for request, _ in requests if "/permissions?" in request]
    assert len(permission_requests) == 3
    assert all("supportsAllDrives=true" in request for request in permission_requests)
    assert all("pageSize=2" in request for request in permission_requests)
    assert all("useDomainAdminAccess" not in request for request in permission_requests)
    assert "pageToken=permission-next" in permission_requests[1]


def test_permission_change_during_content_read_fails_closed() -> None:
    user = _permission("user-1", "user", "reader", inherited=False)
    group = _permission("group-1", "group", "reader", inherited=True)

    with pytest.raises(GoogleDriveAcquisitionError, match="permissions changed"):
        _fenced_read(
            [(200, {}, _raw({"kind": "drive#permissionList", "permissions": [user]}))],
            [
                (
                    200,
                    {},
                    _raw({"kind": "drive#permissionList", "permissions": [user, group]}),
                )
            ],
        )


def test_permission_pagination_is_bounded_and_rejects_repeated_cursors() -> None:
    user = _permission("user-1", "user", "reader", inherited=False)
    repeated = (
        200,
        {},
        _raw(
            {
                "kind": "drive#permissionList",
                "permissions": [user],
                "nextPageToken": "same",
            }
        ),
    )
    repeated_empty = (
        200,
        {},
        _raw(
            {
                "kind": "drive#permissionList",
                "permissions": [],
                "nextPageToken": "same",
            }
        ),
    )
    with pytest.raises(GoogleDriveAcquisitionError, match="repeated a permission cursor"):
        _fenced_read([repeated, repeated_empty], [])

    limits = GoogleDriveCrawlLimitsV1(
        max_pages=4,
        max_files=8,
        max_depth=3,
        page_size=2,
        max_permission_pages=1,
        permission_page_size=2,
    )
    with pytest.raises(GoogleDriveAcquisitionError, match="permission page bound"):
        _fenced_read([repeated], [], limits=limits)


def test_permission_pages_reject_duplicate_and_unsupported_grantees() -> None:
    user = _permission("user-1", "user", "reader", inherited=False)
    with pytest.raises(GoogleDriveAcquisitionError, match="repeated a permission identity"):
        _fenced_read(
            [
                (
                    200,
                    {},
                    _raw({"kind": "drive#permissionList", "permissions": [user, user]}),
                )
            ],
            [],
        )

    unsupported = _permission("user-1", "user", "reader", inherited=False)
    unsupported["view"] = "published"
    with pytest.raises(GoogleDriveAcquisitionError, match="malformed permission"):
        _fenced_read(
            [
                (
                    200,
                    {},
                    _raw({"kind": "drive#permissionList", "permissions": [unsupported]}),
                )
            ],
            [],
        )
