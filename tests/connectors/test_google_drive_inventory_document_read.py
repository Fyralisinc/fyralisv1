from __future__ import annotations

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveProviderFreeClientV1,
    SourceRuntimeCredentialV1,
)
from tests.connectors.test_google_drive_provider_free_inventory import (
    _authority,
    _config,
    _file,
    _raw,
)
from tests.connectors.test_source_http import mock_source


def _drive_responses() -> list[tuple[int, dict[str, str], bytes]]:
    folder = "application/vnd.google-apps.folder"
    document = "application/vnd.google-apps.document"
    return [
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-10"})),
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw(_file("folder-root", "Root", folder, parent=None))),
        (
            200,
            {},
            _raw({"files": [_file("doc-child", "Child", document, parent="folder-root")]}),
        ),
        (
            200,
            {},
            _raw(
                {
                    "kind": "drive#changeList",
                    "changes": [],
                    "newStartPageToken": "token-11",
                }
            ),
        ),
        (200, {}, _raw({"user": {"permissionId": "provider-user-1042"}})),
        (200, {}, _raw(_file("doc-child", "Child", document, parent="folder-root"))),
        (200, {}, _raw(_file("doc-child", "Child", document, parent="folder-root"))),
    ]


def test_inventory_issued_document_enters_the_existing_read_fence() -> None:
    document = {
        "documentId": "doc-child",
        "title": "Child",
        "tabs": [{"tabProperties": {"tabId": "t.0"}, "documentTab": {"body": {}}}],
    }
    with (
        mock_source(_drive_responses()) as (drive_url, drive_requests),
        mock_source([(200, {}, _raw(document))]) as (docs_url, docs_requests),
    ):
        authority = _authority()
        configuration = _config(drive_url).model_copy(update={"docs_base_url": docs_url})
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        stable = client.crawl_selected_root_consistently("folder-root")
        result = client.read_inventory_google_doc(stable, "doc-child")

    assert result.selected_root_file_id == "folder-root"
    assert result.file_id == "doc-child"
    assert result.inventory_digest is not None and len(result.inventory_digest) == 64
    assert result.document == document
    assert stable.start_page_token == "token-10"
    assert stable.new_start_page_token == "token-11"
    assert stable.change_page_count == 1
    assert len(drive_requests) == 9
    assert drive_requests[1][0].startswith("/drive/v3/changes/startPageToken?")
    assert "pageToken=token-10" in drive_requests[5][0]
    assert "restrictToMyDrive=true" in drive_requests[5][0]
    assert docs_requests[0][0].startswith("/v1/documents/doc-child?")


def test_inventory_read_rejects_unissued_wrong_type_and_wrong_authority_before_http() -> None:
    with (
        mock_source(_drive_responses()[:6]) as (drive_url, drive_requests),
        mock_source([]) as (docs_url, docs_requests),
    ):
        authority = _authority()
        configuration = _config(drive_url).model_copy(update={"docs_base_url": docs_url})
        client = GoogleDriveProviderFreeClientV1(
            configuration,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        )
        stable = client.crawl_selected_root_consistently("folder-root")
        inventory = stable.inventory
        request_count = len(drive_requests)

        with pytest.raises(GoogleDriveAcquisitionError, match="not issued by the inventory"):
            client.read_inventory_google_doc(stable, "doc-other")
        with pytest.raises(GoogleDriveAcquisitionError, match="is not a Google Doc"):
            client.read_inventory_google_doc(stable, "folder-root")
        with pytest.raises(GoogleDriveAcquisitionError, match="inventory authority"):
            client.read_inventory_google_doc(
                stable.model_copy(
                    update={
                        "inventory": inventory.model_copy(update={"authority_digest": "b" * 64})
                    }
                ),
                "doc-child",
            )
        with pytest.raises(GoogleDriveAcquisitionError, match="not issued by this client"):
            client.read_inventory_google_doc(
                stable.model_copy(
                    update={
                        "inventory": inventory.model_copy(
                            update={"page_count": inventory.page_count + 1}
                        )
                    }
                ),
                "doc-child",
            )

    assert len(drive_requests) == request_count
    assert docs_requests == []
