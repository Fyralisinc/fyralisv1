from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveRootCustody,
    custody_google_drive_root_capture_v1,
    google_drive_acquisition_installation_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_provider_free_inventory import _authority, _config
from tests.connectors.test_source_http import mock_source

NOW = datetime(2026, 10, 6, 12, 0, tzinfo=UTC)


def test_complete_root_receipt_is_atomically_selected_and_generation_fenced(
    connection_factory,
) -> None:
    authority = _authority()
    with mock_source(_drive_responses()[:5]) as (drive_url, _):
        capture = GoogleDriveProviderFreeClientV1(
            _config(drive_url),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
        ).capture_selected_root_consistently("folder-root")
    objects = InMemoryRawObjectStore()
    receipt = custody_google_drive_root_capture_v1(
        capture,
        authority,
        objects=objects,
        broker=InMemoryRawBroker(),
    )
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest=receipt.authority_digest,
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://fyralis/google-drive/test"
        ),
    )
    PostgresAcquisitionState(connection_factory).register_installation(installation, now=NOW)
    state = PostgresGoogleDriveRootCustody(connection_factory)

    class SubstitutedStore:
        def read(self, key: str) -> bytes:
            return objects.read(key) + b" "

    with pytest.raises(GoogleDriveAcquisitionError, match="integrity"):
        state.select_current(
            authority,
            receipt,
            expected_previous_digest=None,
            objects=SubstitutedStore(),
            now=NOW,
        )
    assert state.current(authority, "folder-root") is None

    truncated = receipt.model_copy(update={"pages": receipt.pages[:-1]})
    with pytest.raises(GoogleDriveAcquisitionError, match="change chain is incomplete"):
        state.select_current(
            authority,
            truncated,
            expected_previous_digest=None,
            objects=objects,
            now=NOW,
        )
    assert state.current(authority, "folder-root") is None

    selected = state.select_current(
        authority, receipt, expected_previous_digest=None, objects=objects, now=NOW
    )
    assert selected == receipt
    assert state.current(authority, "folder-root") == receipt
    assert (
        state.select_current(
            authority,
            receipt,
            expected_previous_digest=receipt.stable_inventory_digest,
            objects=objects,
            now=NOW,
        )
        == receipt
    )

    with pytest.raises(GoogleDriveAcquisitionError, match="expected predecessor"):
        state.select_current(
            authority, receipt, expected_previous_digest=None, objects=objects, now=NOW
        )

    changed = authority.model_copy(update={"installation_generation": 4})
    assert state.current(changed, "folder-root") is None
    with mock_source(_drive_responses()[:5]) as (drive_url, _):
        changed_capture = GoogleDriveProviderFreeClientV1(
            _config(drive_url).model_copy(update={"authority": changed}),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: changed,
        ).capture_selected_root_consistently("folder-root")
    changed_objects = InMemoryRawObjectStore()
    changed_receipt = custody_google_drive_root_capture_v1(
        changed_capture,
        changed,
        objects=changed_objects,
        broker=InMemoryRawBroker(),
    )
    changed_installation = google_drive_acquisition_installation_v1(
        changed,
        authority_digest=changed_receipt.authority_digest,
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://fyralis/google-drive/test"
        ),
    )
    PostgresAcquisitionState(connection_factory).register_installation(
        changed_installation, now=NOW
    )

    state.select_current(
        changed,
        changed_receipt,
        expected_previous_digest=None,
        objects=changed_objects,
        now=NOW,
    )
    assert state.current(changed, "folder-root") == changed_receipt
    assert state.current(authority, "folder-root") is None
