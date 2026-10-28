from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    google_drive_acquisition_installation_v1,
)
from fyralis.connectors.runtime import PostgresAcquisitionState
from tests.connectors.test_google_drive_mixed_content_adapter import _inputs

NOW = datetime(2030, 1, 1, tzinfo=UTC)


def _registered_inputs(connection_factory):  # type: ignore[no-untyped-def]
    normalized, permission, file, root, authority, policy, objects = _inputs()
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
    return normalized, permission, file, root, authority, policy, objects


def test_exact_mixed_content_permission_and_policy_lineage_is_atomically_selected(
    connection_factory,
) -> None:
    _, permission, file, root, authority, policy, objects = _registered_inputs(
        connection_factory
    )
    state = PostgresGoogleDriveDocumentState(connection_factory)

    selected = state.select_current_file(
        authority,
        file,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )

    assert selected.file_id == "sheet-child"
    assert selected.file_receipt == file
    assert selected.permission_receipt == permission
    assert state.current_file(authority, "sheet-child", objects=objects) == selected
    assert state.current_selection(authority, "sheet-child", objects=objects) == selected
    adaptation = state.current_file_adaptation(authority, "sheet-child", objects=objects)
    assert adaptation is not None
    assert adaptation.occurrence.document_key == "google-drive:file:sheet-child"
    with state.locked_current_file_adaptation(
        authority, "sheet-child", objects=objects
    ) as locked:
        assert locked == (selected, adaptation)
    with state.locked_current_selection_adaptation(
        authority, "sheet-child", objects=objects
    ) as locked_any:
        assert locked_any == (selected, adaptation)
    # A Docs-only reader must not reinterpret a mixed-file state payload.
    assert state.current(authority, "sheet-child", objects=objects) is None
    assert state.current_adaptation(authority, "sheet-child", objects=objects) is None

    replay = state.select_current_file(
        authority,
        file,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=selected.selection_digest,
        objects=objects,
        now=NOW,
    )
    assert replay == selected


def test_mixed_file_selection_requires_current_root_and_compare_and_swap(
    connection_factory,
) -> None:
    _, permission, file, root, authority, policy, objects = _inputs()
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
        state.select_current_file(
            authority,
            file,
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
    selected = state.select_current_file(
        authority,
        file,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )
    with pytest.raises(GoogleDriveAcquisitionError, match="expected predecessor"):
        state.select_current_file(
            authority,
            file,
            permission,
            root,
            policy,
            observed_at=NOW,
            expected_previous_digest=None,
            objects=objects,
            now=NOW,
        )
    assert state.current_file(authority, "sheet-child", objects=objects) == selected


def test_mixed_file_selection_fails_closed_on_generation_or_payload_change(
    connection_factory,
) -> None:
    _, permission, file, root, authority, policy, objects = _registered_inputs(
        connection_factory
    )
    state = PostgresGoogleDriveDocumentState(connection_factory)
    state.select_current_file(
        authority,
        file,
        permission,
        root,
        policy,
        observed_at=NOW,
        expected_previous_digest=None,
        objects=objects,
        now=NOW,
    )

    changed = authority.model_copy(update={"installation_generation": 2})
    assert state.current_file(changed, "sheet-child", objects=objects) is None

    with connection_factory() as connection:
        connection.execute(
            """
            UPDATE connector_runtime.google_drive_document_state
            SET selection_payload = jsonb_set(
                selection_payload, '{permission_policy,policy_version}', '"tampered"'::jsonb
            )
            WHERE file_id = 'sheet-child'
            """
        )
    with pytest.raises(GoogleDriveAcquisitionError, match="corrupted"):
        state.current_file(authority, "sheet-child", objects=objects)
