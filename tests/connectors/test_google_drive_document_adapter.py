from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDrivePermissionBindingV1,
    adapt_google_drive_document_v1,
    normalize_google_drive_document_custody_v1,
)
from fyralis.evidence import EntitlementCapability
from tests.connectors.test_google_drive_document_normalization import FIXTURE
from tests.connectors.test_google_drive_permission_entitlement import (
    _custodied_permission_fence,
    _policy,
)


def _inputs() -> tuple[object, object, object, object, object, object, object]:
    authority, objects, root_receipt, document_receipt, _, permission_receipt = (
        _custodied_permission_fence(document_raw=FIXTURE.read_bytes())
    )
    normalized = normalize_google_drive_document_custody_v1(
        document_receipt,
        root_receipt,
        authority,
        objects=objects,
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
        document_receipt,
        root_receipt,
        authority,
        policy,
        objects,
    )


def _adapt(inputs: tuple[object, ...], *, observed_at: datetime | None = None) -> object:
    normalized, permission, document, root, authority, policy, objects = inputs
    return adapt_google_drive_document_v1(
        normalized,
        permission,
        document,
        root,
        authority,
        policy,
        observed_at=observed_at or datetime(2030, 1, 1, tzinfo=UTC),
        objects=objects,
    )


def test_verified_structure_and_access_become_one_deterministic_document_occurrence() -> None:
    inputs = _inputs()
    normalized, _, _, _, _, _, _ = inputs

    first = _adapt(inputs)
    second = _adapt(inputs)

    assert first == second
    assert first.occurrence.document_key == "google-drive:file:doc-child"
    assert first.occurrence.revision_key == normalized.source_updated_at.astimezone(UTC).isoformat(
        timespec="microseconds"
    )
    assert first.occurrence.title == normalized.title
    assert first.occurrence.blocks == normalized.blocks
    assert first.occurrence.access == normalized.root_access_ceiling
    assert first.occurrence.entitlement.allowed_principal_ids == ("principal-alice",)
    assert first.occurrence.raw_content_digest == normalized.structural_content_digest
    assert first.occurrence.is_complete is True
    assert first.occurrence.is_deleted is False
    assert first.primary_object_claim.reference_namespace == "google_drive.file.id"
    assert first.primary_object_claim.reference_value == "doc-child"
    assert first.permission_custody_digest


def test_unavailable_entitlement_is_preserved_without_widening_access() -> None:
    normalized, permission, document, root, authority, _, objects = _inputs()
    unavailable_policy = _policy(authority, permission.authority_digest)

    adapted = adapt_google_drive_document_v1(
        normalized,
        permission,
        document,
        root,
        authority,
        unavailable_policy,
        observed_at=datetime(2030, 1, 1, tzinfo=UTC),
        objects=objects,
    )

    assert adapted.occurrence.entitlement.capability is EntitlementCapability.UNAVAILABLE
    assert adapted.occurrence.access.required_compartments == frozenset({"drive-folder-root"})


def test_projection_rejects_unrelated_permission_or_stale_access_lineage() -> None:
    normalized, permission, document, root, authority, policy, objects = _inputs()
    wrong_permission = permission.model_copy(update={"file_id": "other-document"})
    with pytest.raises(GoogleDriveAcquisitionError, match="lineage"):
        adapt_google_drive_document_v1(
            normalized,
            wrong_permission,
            document,
            root,
            authority,
            policy,
            observed_at=datetime(2030, 1, 1, tzinfo=UTC),
            objects=objects,
        )

    with pytest.raises(ValueError, match="predates"):
        adapt_google_drive_document_v1(
            normalized,
            permission,
            document,
            root,
            authority,
            policy,
            observed_at=datetime(2000, 1, 1, tzinfo=UTC),
            objects=objects,
        )
