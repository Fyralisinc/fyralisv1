from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDrivePermissionBindingV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    google_drive_acquisition_installation_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_document_projection import _principal, _register_source
from tests.connectors.test_google_drive_document_adapter import _inputs

NOW = datetime(2030, 1, 1, tzinfo=UTC)


def _registered_inputs(connection_factory):
    normalized, permission, document, root, authority, policy, objects = _inputs()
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
    return normalized, permission, document, root, authority, policy, objects


def test_exact_document_permission_and_policy_lineage_is_atomically_selected(
    connection_factory,
) -> None:
    _, permission, document, root, authority, policy, objects = _registered_inputs(
        connection_factory
    )
    state = PostgresGoogleDriveDocumentState(connection_factory)

    selected = state.select_current(
        authority,
        document,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )

    assert selected.file_id == "doc-child"
    assert selected.document_receipt == document
    assert selected.permission_receipt == permission
    assert selected.permission_policy == policy
    assert state.current(authority, "doc-child", objects=objects) == selected
    assert state.current_selection(authority, "doc-child", objects=objects) == selected
    adaptation = state.current_adaptation(authority, "doc-child", objects=objects)
    assert adaptation is not None
    assert adaptation.occurrence.document_key == "google-drive:file:doc-child"
    assert adaptation.permission_custody_digest
    evidence = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    _register_source(evidence)
    projected = GoogleDriveDocumentProjectionService(
        evidence,
        current_documents=state,
    ).project_current(
        authority,
        "doc-child",
        objects=objects,
        principal=_principal(),
        command_id="trusted-current-drive-doc-child-v1",
    )
    assert projected.primary_object_claim.reference_value == "doc-child"

    replay = state.select_current(
        authority,
        document,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=selected.selection_digest,
        objects=objects,
        now=NOW,
    )
    assert replay == selected


def test_document_selection_requires_current_root_and_compare_and_swap(
    connection_factory,
) -> None:
    _, permission, document, root, authority, policy, objects = _inputs()
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest=root.authority_digest,
        credential_reference=GoogleDriveSecretReferenceV1(
            secret_id="secret://fyralis/google-drive/test"
        ),
    )
    PostgresAcquisitionState(connection_factory).register_installation(installation, now=NOW)
    state = PostgresGoogleDriveDocumentState(connection_factory)

    with pytest.raises(GoogleDriveAcquisitionError, match="root custody is not current"):
        state.select_current(
            authority,
            document,
            permission,
            root,
            policy,
            observed_at=NOW,
            expected_previous_digest=None,
            objects=objects,
            now=NOW,
        )

    PostgresGoogleDriveRootCustody(connection_factory).select_current(
        authority,
        root,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )
    selected = state.select_current(
        authority,
        document,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )
    changed_policy = GoogleDrivePermissionPolicyV1(
        **{
            **policy.model_dump(mode="python"),
            "policy_version": "synthetic-directory-v2",
            "bindings": (
                GoogleDrivePermissionBindingV1(
                    permission_id="user-1",
                    grantee_type="user",
                    fyralis_subject_id="principal-bob",
                ),
            ),
        }
    )
    with pytest.raises(GoogleDriveAcquisitionError, match="expected predecessor"):
        state.select_current(
            authority,
            document,
            permission,
            root,
            changed_policy,
            observed_at=NOW,
            expected_previous_digest=None,
            objects=objects,
            now=NOW,
        )
    assert state.current(authority, "doc-child", objects=objects) == selected


def test_current_document_selection_fails_closed_on_generation_or_payload_change(
    connection_factory,
) -> None:
    _, permission, document, root, authority, policy, objects = _registered_inputs(
        connection_factory
    )
    state = PostgresGoogleDriveDocumentState(connection_factory)
    state.select_current(
        authority,
        document,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )

    changed = authority.model_copy(update={"installation_generation": 2})
    assert state.current(changed, "doc-child", objects=objects) is None

    with connection_factory() as connection:
        connection.execute(
            """
            UPDATE connector_runtime.google_drive_document_state
            SET selection_payload = jsonb_set(
                selection_payload, '{permission_policy,policy_version}', '"tampered"'::jsonb
            )
            WHERE file_id = 'doc-child'
            """
        )
    with pytest.raises(GoogleDriveAcquisitionError, match="corrupted"):
        state.current(authority, "doc-child", objects=objects)
