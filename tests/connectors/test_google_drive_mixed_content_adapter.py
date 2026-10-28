from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveMixedNormalizationStatusV1,
    GoogleDrivePermissionBindingV1,
    adapt_google_drive_mixed_content_v1,
    custody_google_drive_file_permission_fence_v1,
    custody_google_drive_file_read_v1,
    normalize_google_drive_mixed_file_custody_v1,
)
from fyralis.evidence import EntitlementCapability
from tests.connectors.test_google_drive_file_permission_custody import _sheet_permission_fence
from tests.connectors.test_google_drive_permission_entitlement import _policy


def _inputs():  # type: ignore[no-untyped-def]
    authority, objects, broker, root_receipt, fence = _sheet_permission_fence()
    file_receipt = custody_google_drive_file_read_v1(
        fence.file_read,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    permission_receipt = custody_google_drive_file_permission_fence_v1(
        fence,
        file_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    normalized = normalize_google_drive_mixed_file_custody_v1(
        file_receipt, root_receipt, authority, objects=objects
    )
    policy = _policy(
        authority,
        permission_receipt.authority_digest,
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    return (
        normalized,
        permission_receipt,
        file_receipt,
        root_receipt,
        authority,
        policy,
        objects,
    )


def test_mixed_structure_and_permissions_become_one_document_occurrence() -> None:
    normalized, permission, file, root, authority, policy, objects = _inputs()

    adapted = adapt_google_drive_mixed_content_v1(
        normalized,
        permission,
        file,
        root,
        authority,
        policy,
        observed_at=datetime(2030, 1, 1, tzinfo=UTC),
        objects=objects,
    )

    assert adapted.occurrence.document_key == "google-drive:file:sheet-child"
    assert adapted.occurrence.mime_type == "application/vnd.google-apps.spreadsheet"
    assert adapted.occurrence.blocks == normalized.blocks
    assert adapted.occurrence.entitlement.capability is EntitlementCapability.FINE_GRAINED
    assert adapted.occurrence.entitlement.allowed_principal_ids == ("principal-alice",)
    assert adapted.primary_object_claim.reference_value == "sheet-child"
    assert dict(adapted.occurrence.attributes)["google_drive_content_family"] == "google_sheet"


def test_parked_mixed_content_cannot_become_an_occurrence() -> None:
    normalized, permission, file, root, authority, policy, objects = _inputs()
    parked = normalized.model_copy(
        update={
            "status": GoogleDriveMixedNormalizationStatusV1.OCR_REQUIRED,
            "blocks": (),
        }
    )

    with pytest.raises(ValueError, match="not normalized"):
        adapt_google_drive_mixed_content_v1(
            parked,
            permission,
            file,
            root,
            authority,
            policy,
            observed_at=datetime(2030, 1, 1, tzinfo=UTC),
            objects=objects,
        )


def test_mixed_adapter_rejects_unrelated_permission_lineage() -> None:
    normalized, permission, file, root, authority, policy, objects = _inputs()
    wrong = permission.model_copy(update={"file_id": "other-file"})

    with pytest.raises(GoogleDriveAcquisitionError, match="lineage"):
        adapt_google_drive_mixed_content_v1(
            normalized,
            wrong,
            file,
            root,
            authority,
            policy,
            observed_at=datetime(2030, 1, 1, tzinfo=UTC),
            objects=objects,
        )
