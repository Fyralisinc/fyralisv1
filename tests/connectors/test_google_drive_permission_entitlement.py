from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fyralis.connectors import (
    GoogleDrivePermissionBindingV1,
    GoogleDrivePermissionPolicyV1,
    custody_google_drive_permission_fence_v1,
    derive_google_drive_document_entitlement_v1,
)
from fyralis.evidence import EntitlementCapability
from tests.connectors.test_google_drive_permission_custody import _captured_fence


def _policy(
    authority: object,
    authority_digest: str,
    *bindings: GoogleDrivePermissionBindingV1,
) -> object:
    return GoogleDrivePermissionPolicyV1(
        authority_digest=authority_digest,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        policy_version="synthetic-directory-v1",
        bindings=bindings,
    )


def _custodied_permission_fence(
    *, deleted_user: bool = False, document_raw: bytes | None = None
) -> tuple[object, object, object, object, object, object]:
    authority, objects, broker, root_receipt, pair = _captured_fence(
        deleted_user=deleted_user, document_raw=document_raw
    )
    fence, document_receipt = pair
    receipt = custody_google_drive_permission_fence_v1(
        fence,
        document_receipt,
        root_receipt,
        authority,
        objects=objects,
        broker=broker,
    )
    return authority, objects, root_receipt, document_receipt, fence, receipt


def test_trusted_permission_bindings_produce_deterministic_fine_grained_entitlement() -> None:
    authority, objects, root_receipt, document_receipt, fence, receipt = (
        _custodied_permission_fence()
    )
    policy = _policy(
        authority,
        receipt.authority_digest,
        GoogleDrivePermissionBindingV1(
            permission_id="group-1",
            grantee_type="group",
            fyralis_subject_id="engineering",
        ),
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )
    observed_at = datetime(2030, 1, 1, tzinfo=UTC)

    entitlement = derive_google_drive_document_entitlement_v1(
        receipt,
        document_receipt,
        root_receipt,
        authority,
        policy,
        observed_at=observed_at,
        objects=objects,
    )

    assert entitlement.capability is EntitlementCapability.FINE_GRAINED
    assert entitlement.tenant_visible is False
    assert entitlement.allowed_principal_ids == ("principal-alice",)
    assert entitlement.allowed_group_ids == ("engineering",)
    assert entitlement.observed_at == observed_at
    assert entitlement.source_acl_version is not None
    assert fence.permissions_digest in entitlement.source_acl_version


def test_unmapped_and_deleted_provider_permissions_never_become_access() -> None:
    authority, objects, root_receipt, document_receipt, _, receipt = _custodied_permission_fence(
        deleted_user=True
    )
    policy = _policy(
        authority,
        receipt.authority_digest,
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="user",
            fyralis_subject_id="principal-alice",
        ),
    )

    entitlement = derive_google_drive_document_entitlement_v1(
        receipt,
        document_receipt,
        root_receipt,
        authority,
        policy,
        observed_at=datetime(2030, 1, 1, tzinfo=UTC),
        objects=objects,
    )

    assert entitlement.capability is EntitlementCapability.UNAVAILABLE
    assert entitlement.allowed_principal_ids == ()
    assert entitlement.allowed_group_ids == ()
    assert entitlement.tenant_visible is False


def test_policy_type_mismatch_authority_change_and_stale_observation_fail_closed() -> None:
    authority, objects, root_receipt, document_receipt, _, receipt = _custodied_permission_fence()
    mismatched = _policy(
        authority,
        receipt.authority_digest,
        GoogleDrivePermissionBindingV1(
            permission_id="user-1",
            grantee_type="group",
            fyralis_subject_id="engineering",
        ),
    )
    with pytest.raises(ValueError, match="grantee type"):
        derive_google_drive_document_entitlement_v1(
            receipt,
            document_receipt,
            root_receipt,
            authority,
            mismatched,
            observed_at=datetime(2030, 1, 1, tzinfo=UTC),
            objects=objects,
        )

    changed = authority.model_copy(update={"installation_generation": 2})
    with pytest.raises(ValueError, match="authority"):
        derive_google_drive_document_entitlement_v1(
            receipt,
            document_receipt,
            root_receipt,
            changed,
            _policy(authority, receipt.authority_digest),
            observed_at=datetime(2030, 1, 1, tzinfo=UTC),
            objects=objects,
        )

    with pytest.raises(ValueError, match="predates"):
        derive_google_drive_document_entitlement_v1(
            receipt,
            document_receipt,
            root_receipt,
            authority,
            _policy(authority, receipt.authority_digest),
            observed_at=datetime(2000, 1, 1, tzinfo=UTC),
            objects=objects,
        )

    with pytest.raises(ValueError):
        GoogleDrivePermissionBindingV1(
            permission_id="domain-1",
            grantee_type="domain",
            fyralis_subject_id="tenant-wide",
        )
