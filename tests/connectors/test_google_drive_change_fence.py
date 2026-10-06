from __future__ import annotations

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
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.foundation import AccessLabel
from tests.connectors.test_google_drive_provider_free_inventory import (
    _authority,
    _config,
    _file,
    _raw,
)
from tests.connectors.test_source_http import mock_source


def test_change_observed_after_crawl_rejects_the_inventory() -> None:
    responses = [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-10"})),
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (
            200,
            {},
            _raw(
                _file(
                    "folder-root",
                    "Root",
                    "application/vnd.google-apps.folder",
                    parent=None,
                )
            ),
        ),
        (200, {}, _raw({"files": []})),
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#changeList",
                    "changes": [
                        {
                            "changeType": "file",
                            "fileId": "doc-racing",
                            "removed": False,
                        }
                    ],
                    "newStartPageToken": "token-11",
                }
            ),
        ),
    ]
    with mock_source(responses) as (base_url, _):
        authority = _authority()
        client = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="changed during selected-root crawl"):
            client.crawl_selected_root_consistently("folder-root")


def test_change_pagination_is_bounded() -> None:
    responses = [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-10"})),
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (
            200,
            {},
            _raw(
                _file(
                    "folder-root",
                    "Root",
                    "application/vnd.google-apps.folder",
                    parent=None,
                )
            ),
        ),
        (200, {}, _raw({"files": []})),
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#changeList",
                    "changes": [],
                    "nextPageToken": "token-next",
                }
            ),
        ),
    ]
    with mock_source(responses) as (base_url, _):
        authority = _authority()
        configuration = _config(base_url).model_copy(
            update={
                "crawl_limits": GoogleDriveCrawlLimitsV1(
                    max_pages=4,
                    max_change_pages=1,
                    max_files=8,
                    max_depth=3,
                    page_size=2,
                )
            }
        )
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="change page bound exceeded"):
            client.crawl_selected_root_consistently("folder-root")


def test_shared_drive_change_fence_uses_the_selected_drive_scope() -> None:
    root = GoogleDriveTrustedRootV1(
        root_file_id="shared-root",
        shared_drive_id="shared-root",
        display_name="Shared root",
        access_ceiling=AccessLabel(
            tenant_id="tenant-synthetic", required_compartments=frozenset({"shared"})
        ),
    )
    authority = GoogleDriveInstallationAuthorityV1(
        enabled=True,
        tenant_id="tenant-synthetic",
        source_instance_id="google-drive:synthetic",
        connector_installation_id="google-drive-installation-synthetic",
        installation_generation=3,
        provider_principal_id="provider-user-1042",
        selected_roots=(root,),
    )
    root_payload = _file("shared-root", "Shared", "application/vnd.google-apps.folder", parent=None)
    root_payload["driveId"] = "shared-root"
    responses = [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-20"})),
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw(root_payload)),
        (200, {}, _raw({"files": []})),
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#changeList",
                    "changes": [],
                    "newStartPageToken": "token-21",
                }
            ),
        ),
    ]
    with mock_source(responses) as (base_url, requests):
        configuration = GoogleDriveProviderFreeConfigV1(
            authority=authority,
            drive_base_url=base_url,
            docs_base_url=base_url,
            http_limits=SourceHttpLimitsV1(max_attempts=1),
        )
        stable = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        ).crawl_selected_root_consistently("shared-root")

    assert stable.new_start_page_token == "token-21"
    assert "driveId=shared-root" in requests[1][0]
    assert "driveId=shared-root" in requests[5][0]
    assert "restrictToMyDrive" not in requests[5][0]
