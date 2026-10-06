from __future__ import annotations

import json

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveCrawlLimitsV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveProviderFreeConfigV1,
    GoogleDriveTrustedRootV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import AccessLabel
from tests.connectors.test_source_http import mock_source


def _raw(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def _file(file_id: str, name: str, mime_type: str, *, parent: str | None) -> dict[str, object]:
    value: dict[str, object] = {
        "kind": "drive#file",
        "id": file_id,
        "name": name,
        "mimeType": mime_type,
        "createdTime": "2026-09-01T01:02:03.456Z",
        "modifiedTime": "2026-10-06T04:05:06.123Z",
        "trashed": False,
    }
    if parent is not None:
        value["parents"] = [parent]
    return value


def _authority() -> GoogleDriveInstallationAuthorityV1:
    return GoogleDriveInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="google-drive:synthetic",
        connector_installation_id="google-drive-installation-synthetic",
        installation_generation=3,
        provider_principal_id="provider-user-1042",
        selected_roots=(
            GoogleDriveTrustedRootV1(
                root_file_id="folder-root",
                display_name="Selected folder",
                access_ceiling=AccessLabel(
                    tenant_id="tenant-synthetic",
                    required_compartments=frozenset({"drive-folder-root"}),
                ),
            ),
        ),
    )


def _config(base_url: str) -> GoogleDriveProviderFreeConfigV1:
    return GoogleDriveProviderFreeConfigV1(
        authority=_authority(),
        drive_base_url=base_url,
        docs_base_url=base_url,
        http_limits=SourceHttpLimitsV1(max_attempts=1),
        crawl_limits=GoogleDriveCrawlLimitsV1(max_pages=4, max_files=8, max_depth=3, page_size=2),
    )


def test_crawl_selected_root_is_paginated_bounded_and_deterministic() -> None:
    folder = "application/vnd.google-apps.folder"
    document = "application/vnd.google-apps.document"
    responses = [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw(_file("folder-root", "Root", folder, parent=None))),
        (
            200,
            {},
            _raw(
                {
                    "files": [
                        _file("doc-z", "Z", document, parent="folder-root"),
                        _file("folder-child", "Child", folder, parent="folder-root"),
                    ],
                    "nextPageToken": "cursor-2",
                }
            ),
        ),
        (
            200,
            {},
            _raw({"files": [_file("doc-a", "A", document, parent="folder-root")]}),
        ),
        (200, {}, _raw({"files": []})),
    ]
    with mock_source(responses) as (base_url, requests):
        authority = _authority()
        inventory = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        ).crawl_selected_root("folder-root")

    assert tuple(item.file_id for item in inventory.files) == (
        "doc-a",
        "doc-z",
        "folder-child",
        "folder-root",
    )
    assert inventory.file_count == 4
    assert inventory.page_count == 3
    assert inventory.folder_count == 2
    assert next(item for item in inventory.files if item.file_id == "doc-a").depth == 1
    assert next(
        item for item in inventory.files if item.file_id == "folder-child"
    ).parent_file_id == ("folder-root")
    assert requests[0][0] == "/drive/v3/about?fields=user%28permissionId%29"
    assert requests[1][0].startswith("/drive/v3/files/folder-root?")
    assert "pageToken=cursor-2" in requests[3][0]
    assert "%27folder-child%27+in+parents" in requests[4][0]


def test_crawl_rejects_parent_escape_duplicate_and_repeated_cursor() -> None:
    folder = "application/vnd.google-apps.folder"
    escaped = _file("doc-a", "A", "application/vnd.google-apps.document", parent="other")
    base = [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw(_file("folder-root", "Root", folder, parent=None))),
    ]
    with mock_source([*base, (200, {}, _raw({"files": [escaped]}))]) as (base_url, _):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="escaped its requested parent"):
            client.crawl_selected_root("folder-root")

    duplicate = _file("doc-a", "A", "application/vnd.google-apps.document", parent="folder-root")
    repeated = [
        *base,
        (200, {}, _raw({"files": [duplicate], "nextPageToken": "same"})),
        (200, {}, _raw({"files": [duplicate], "nextPageToken": "same"})),
    ]
    with mock_source(repeated) as (base_url, _):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="repeated a file identity"):
            client.crawl_selected_root("folder-root")


def test_crawl_rejects_unselected_root_without_http() -> None:
    with mock_source([]) as (base_url, requests):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="outside selected roots"):
            client.crawl_selected_root("other-root")
    assert requests == []


def test_crawl_scopes_shared_drive_and_enforces_page_bound() -> None:
    root = GoogleDriveTrustedRootV1(
        root_file_id="shared-root",
        shared_drive_id="shared-root",
        display_name="Shared root",
        access_ceiling=AccessLabel(
            tenant_id="tenant-synthetic", required_compartments=frozenset({"shared"})
        ),
    )
    authority = _authority().model_copy(update={"selected_roots": (root,)})
    root_payload = _file("shared-root", "Shared", "application/vnd.google-apps.folder", parent=None)
    root_payload["driveId"] = "shared-root"
    responses = [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw(root_payload)),
        (200, {}, _raw({"files": [], "nextPageToken": "more"})),
    ]
    with mock_source(responses) as (base_url, requests):
        configuration = GoogleDriveProviderFreeConfigV1(
            authority=authority,
            drive_base_url=base_url,
            docs_base_url=base_url,
            http_limits=SourceHttpLimitsV1(max_attempts=1),
            crawl_limits=GoogleDriveCrawlLimitsV1(
                max_pages=1, max_files=8, max_depth=3, page_size=2
            ),
        )
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="page bound exceeded"):
            client.crawl_selected_root("shared-root")

    assert "corpora=drive" in requests[2][0]
    assert "driveId=shared-root" in requests[2][0]
