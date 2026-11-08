from __future__ import annotations

from datetime import UTC, datetime

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
)
from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    google_drive_acquisition_installation_v1,
)
from fyralis.connectors.google_drive.transport import replay_google_drive_adaptation_v1
from fyralis.connectors.runtime import (
    PostgresAcquisitionState,
    deserialize_raw_capture_message_v2,
)
from tests.app.test_google_drive_tracked_refresh import _setup
from tests.connectors.test_google_drive_file_permission_custody import _sheet_permission_fence
from tests.connectors.test_google_drive_permission_entitlement import _policy

NOW = datetime(2030, 1, 1, tzinfo=UTC)


class _Client:
    def __init__(self, fence: object) -> None:
        self.fence = fence
        self.calls = 0

    def read_custodied_file_with_permissions(
        self, receipt: object, objects: object, file_id: str
    ) -> object:
        self.calls += 1
        return self.fence


class _DocClient:
    def __init__(self, fence: object) -> None:
        self.fence = fence
        self.calls = 0

    def read_custodied_google_doc_with_permissions(
        self, receipt: object, objects: object, file_id: str
    ) -> object:
        self.calls += 1
        return self.fence


def test_sheet_acquisition_dispatches_to_exact_mixed_selection(connection_factory) -> None:
    authority, objects, broker, root, fence = _sheet_permission_fence()
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest=root.authority_digest,
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://fyralis/google-drive/test"
        ),
    )
    PostgresAcquisitionState(connection_factory).register_installation(installation, now=NOW)
    PostgresGoogleDriveRootCustody(connection_factory).select_current(
        authority,
        root,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )
    policy = _policy(
        authority,
        root.authority_digest,
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    client = _Client(fence)
    state = PostgresGoogleDriveDocumentState(connection_factory)

    service = GoogleDriveCurrentFileAcquisitionService(
        client=client,
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        documents=state,
        objects=objects,
        broker=broker,
    )
    result = service.acquire(
        authority=authority,
        root_receipt=root,
        file_id="sheet-child",
        permission_policy=policy,
        observed_at=NOW,
        expected_previous_digest=None,
        now=NOW,
    )
    replay = service.acquire(
        authority=authority,
        root_receipt=root,
        file_id="sheet-child",
        permission_policy=policy,
        observed_at=NOW,
        expected_previous_digest=None,
        now=NOW,
    )

    assert result.outcome == "selected"
    assert result.selection is not None
    assert result.selection.schema_version == "google-drive-current-file-selection-v1"
    assert result.normalization is not None
    assert result.normalization.content_family == "google_sheet"
    assert result.file_receipt == result.selection.file_receipt
    assert result.permission_receipt == result.selection.permission_receipt
    assert state.current_selection(authority, "sheet-child", objects=objects) == result.selection
    assert replay == result
    assert client.calls == 2
    adaptation_message = deserialize_raw_capture_message_v2(broker.messages[-1])
    adaptation, contract = replay_google_drive_adaptation_v1(
        adaptation_message,
        objects.read(adaptation_message.object_key),
        authority=authority,
    )
    assert contract == "google_drive.mixed_content.v1"
    assert adaptation.primary_object_claim.reference_value == "sheet-child"


def test_doc_acquisition_preserves_the_existing_selection_path(connection_factory) -> None:
    (
        authority,
        objects,
        broker,
        root,
        fence,
        _,
        _,
        policy,
        state,
        initial,
        _,
        _,
    ) = _setup(connection_factory)
    client = _DocClient(fence)

    service = GoogleDriveCurrentFileAcquisitionService(
        client=client,
        roots=PostgresGoogleDriveRootCustody(connection_factory),
        documents=state,
        objects=objects,
        broker=broker,
    )
    result = service.acquire(
        authority=authority,
        root_receipt=root,
        file_id="doc-child",
        permission_policy=policy,
        observed_at=NOW,
        expected_previous_digest=initial.selection_digest,
        now=NOW,
    )
    replay = service.acquire(
        authority=authority,
        root_receipt=root,
        file_id="doc-child",
        permission_policy=policy,
        observed_at=NOW,
        expected_previous_digest=None,
        now=NOW,
    )

    assert result.outcome == "selected"
    assert result.selection == initial
    assert result.normalization is None
    assert result.file_receipt is None
    assert result.permission_receipt is None
    assert replay == result
    assert client.calls == 2
    adaptation_message = deserialize_raw_capture_message_v2(broker.messages[-1])
    adaptation, contract = replay_google_drive_adaptation_v1(
        adaptation_message,
        objects.read(adaptation_message.object_key),
        authority=authority,
    )
    assert contract == "google_drive.document.v1"
    assert adaptation.primary_object_claim.reference_value == "doc-child"
