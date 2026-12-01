from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveGovernedAcquisitionWorker,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveRootCustody,
    google_drive_acquisition_installation_v1,
    google_drive_selected_root_resources_v1,
)
from fyralis.connectors.google_drive.client import _authority_digest
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_provider_free_inventory import _authority, _config
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 6, 13, 0, tzinfo=UTC)


def _registered_state(connection_factory):
    authority = _authority()
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest=_authority_digest(authority),
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://fyralis/google-drive/test"
        ),
    )
    acquisition = PostgresAcquisitionState(connection_factory)
    acquisition.register_installation(installation, now=NOW)
    resources = google_drive_selected_root_resources_v1(installation, authority=authority)
    for resource in resources:
        acquisition.register_resource(resource, now=NOW)
    return authority, installation, acquisition, resources[0]


def test_worker_selects_complete_bundle_then_defers_root(connection_factory) -> None:
    authority, installation, acquisition, resource = _registered_state(connection_factory)
    custody = PostgresGoogleDriveRootCustody(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    with mock_source(_drive_responses()[:5]) as (drive_url, _):
        worker = GoogleDriveGovernedAcquisitionWorker(
            state=acquisition,
            custody_state=custody,
            installation=installation,
            authority=authority,
            client=GoogleDriveProviderFreeClientV1(
                _config(drive_url),
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                current_authority=lambda: authority,
            ),
            objects=objects,
            broker=broker,
            owner_id="drive-worker-a",
            live_poll_interval=timedelta(minutes=7),
        )
        receipt = worker.process_one(now=NOW)
        assert receipt is not None
        assert worker.process_one(now=NOW) is None

    assert custody.current(authority, "folder-root") == receipt
    assert acquisition.cursor(installation, resource).next_eligible_at == NOW + timedelta(minutes=7)
    assert objects.write_count == 5
    assert broker.publish_count == 5


def test_worker_rechecks_provider_authority_after_custody(connection_factory) -> None:
    authority, installation, acquisition, _ = _registered_state(connection_factory)
    custody = PostgresGoogleDriveRootCustody(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    current_authority = authority

    def change_authority(stage: str) -> None:
        nonlocal current_authority
        if stage == "bundle_custodied":
            current_authority = authority.model_copy(update={"installation_generation": 4})

    with mock_source(_drive_responses()[:5]) as (drive_url, _):
        worker = GoogleDriveGovernedAcquisitionWorker(
            state=acquisition,
            custody_state=custody,
            installation=installation,
            authority=authority,
            client=GoogleDriveProviderFreeClientV1(
                _config(drive_url),
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                current_authority=lambda: current_authority,
            ),
            objects=objects,
            broker=broker,
            owner_id="drive-worker-authority-change",
            after_stage=change_authority,
        )
        with pytest.raises(GoogleDriveAcquisitionError, match="authority changed"):
            worker.process_one(now=NOW)

    assert custody.current(authority, "folder-root") is None


@pytest.mark.parametrize("failure_stage", ["bundle_custodied", "bundle_selected"])
def test_worker_restart_never_selects_a_partial_bundle(
    connection_factory, failure_stage: str
) -> None:
    authority, installation, acquisition, resource = _registered_state(connection_factory)
    custody = PostgresGoogleDriveRootCustody(connection_factory)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    failed = False

    def fail_once(stage: str) -> None:
        nonlocal failed
        if stage == failure_stage and not failed:
            failed = True
            raise RuntimeError("synthetic worker interruption")

    with mock_source(_drive_responses()[:5] * 2) as (drive_url, _):
        worker = GoogleDriveGovernedAcquisitionWorker(
            state=acquisition,
            custody_state=custody,
            installation=installation,
            authority=authority,
            client=GoogleDriveProviderFreeClientV1(
                _config(drive_url),
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                current_authority=lambda: authority,
            ),
            objects=objects,
            broker=broker,
            owner_id="drive-worker-restart",
            after_stage=fail_once,
        )
        with pytest.raises(RuntimeError, match="synthetic worker interruption"):
            worker.process_one(now=NOW)
        if failure_stage == "bundle_custodied":
            assert custody.current(authority, "folder-root") is None
        else:
            assert custody.current(authority, "folder-root") is not None
        receipt = worker.process_one(now=NOW)

    assert receipt is not None
    assert custody.current(authority, "folder-root") == receipt
    assert acquisition.cursor(installation, resource).next_eligible_at == NOW + timedelta(minutes=5)
    assert objects.write_count == 5
    assert broker.publish_count == 5
