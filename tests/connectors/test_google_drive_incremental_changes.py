from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveGovernedAcquisitionWorker,
    GoogleDriveProviderFreeClientV1,
    PostgresGoogleDriveRootCustody,
    google_drive_incremental_change_resource_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_google_drive_governed_worker_postgres import (
    NOW,
    _registered_state,
)
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_provider_free_inventory import _config, _raw
from tests.connectors.test_source_http import mock_source


def _change_page(*, next_token: str | None = None, new_token: str | None = None) -> bytes:
    payload: dict[str, object] = {
        "kind": "drive#changeList",
        "changes": [
            {
                "changeType": "file",
                "fileId": "doc-a",
                "removed": False,
            },
            {
                "changeType": "file",
                "fileId": "doc-removed",
                "removed": True,
            },
        ],
    }
    if next_token is not None:
        payload["nextPageToken"] = next_token
    if new_token is not None:
        payload["newStartPageToken"] = new_token
    return _raw(payload)


def test_incremental_change_page_preserves_source_facts_and_scope() -> None:
    from tests.connectors.test_google_drive_provider_free_inventory import _authority

    current = _authority()
    with mock_source([(200, {}, _change_page(new_token="token-12"))]) as (base_url, requests):
        page = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: current,
        ).fetch_change_page("folder-root", "token-11")

    assert page.request_cursor == "token-11"
    assert page.next_cursor == "token-12"
    assert page.complete is True
    assert [(item.file_id, item.removed) for item in page.changes] == [
        ("doc-a", False),
        ("doc-removed", True),
    ]
    assert "includeRemoved=true" in requests[0][0]
    assert "restrictToMyDrive=true" in requests[0][0]


@pytest.mark.parametrize(
    "payload, message",
    [
        ({"kind": "drive#changeList", "changes": []}, "incomplete terminal"),
        (
            {
                "kind": "drive#changeList",
                "changes": [],
                "nextPageToken": "same",
                "newStartPageToken": "new",
            },
            "malformed change pagination",
        ),
        (
            {
                "kind": "drive#changeList",
                "changes": [{"changeType": "file", "fileId": "doc-a", "removed": "no"}],
                "newStartPageToken": "new",
            },
            "malformed change record",
        ),
        (
            {
                "kind": "drive#changeList",
                "changes": [{"changeType": "drive", "removed": True}],
                "newStartPageToken": "new",
            },
            "malformed change record",
        ),
    ],
)
def test_incremental_change_page_rejects_ambiguous_provider_facts(
    payload: dict[str, object], message: str
) -> None:
    from tests.connectors.test_google_drive_provider_free_inventory import _authority

    current = _authority()
    with mock_source([(200, {}, _raw(payload))]) as (base_url, _):
        client = GoogleDriveProviderFreeClientV1(
            _config(base_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: current,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match=message):
            client.fetch_change_page("folder-root", "token-11")


def test_governed_worker_bootstraps_then_advances_change_cursor_after_custody(
    connection_factory,
) -> None:
    authority, installation, acquisition, _ = _registered_state(connection_factory)
    custody = PostgresGoogleDriveRootCustody(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    responses = [*_drive_responses()[:5], (200, {}, _change_page(new_token="token-12"))]
    with mock_source(responses) as (drive_url, requests):
        worker = GoogleDriveGovernedAcquisitionWorker(
            state=acquisition,
            custody_state=custody,
            installation=installation,
            authority=authority,
            client=GoogleDriveProviderFreeClientV1(
                _config(drive_url),
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                current_authority=lambda: authority,
                current_custody=lambda root: custody.current(authority, root),
            ),
            objects=objects,
            broker=broker,
            owner_id="drive-worker-incremental",
        )
        root_receipt = worker.process_one(now=NOW)
        assert root_receipt is not None
        change_result = worker.process_one(now=NOW + timedelta(microseconds=1))

    assert change_result is not None
    change_resource = google_drive_incremental_change_resource_v1(
        installation, root_file_id="folder-root"
    )
    cursor = acquisition.cursor(installation, change_resource)
    assert cursor.cursor_value == "token-12"
    assert cursor.cycle_complete is True
    assert objects.write_count == 6
    assert broker.publish_count == 6
    assert "pageToken=token-11" in requests[-1][0]


def test_governed_worker_resumes_custodied_change_without_refetch_or_republish(
    connection_factory,
) -> None:
    authority, installation, acquisition, _ = _registered_state(connection_factory)
    custody = PostgresGoogleDriveRootCustody(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    interrupted = False

    def fail_after_receipt(stage: str) -> None:
        nonlocal interrupted
        if stage == "receipt_persisted" and not interrupted:
            interrupted = True
            raise RuntimeError("synthetic post-custody interruption")

    responses = [*_drive_responses()[:5], (200, {}, _change_page(new_token="token-12"))]
    with mock_source(responses) as (drive_url, requests):
        worker = GoogleDriveGovernedAcquisitionWorker(
            state=acquisition,
            custody_state=custody,
            installation=installation,
            authority=authority,
            client=GoogleDriveProviderFreeClientV1(
                _config(drive_url),
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                current_authority=lambda: authority,
                current_custody=lambda root: custody.current(authority, root),
            ),
            objects=objects,
            broker=broker,
            owner_id="drive-worker-resume",
            after_stage=fail_after_receipt,
        )
        worker.process_one(now=NOW)
        with pytest.raises(RuntimeError, match="post-custody interruption"):
            worker.process_one(now=NOW + timedelta(microseconds=1))
        result = worker.process_one(now=NOW + timedelta(microseconds=2))

    assert result is not None
    assert len(requests) == 6
    assert objects.write_count == 6
    assert broker.publish_count == 6
    cursor = acquisition.cursor(
        installation,
        google_drive_incremental_change_resource_v1(installation, root_file_id="folder-root"),
    )
    assert cursor.cursor_value == "token-12"
