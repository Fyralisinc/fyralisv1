from __future__ import annotations

from datetime import datetime

from fyralis.evidence import DocumentEntitlement, EntitlementCapability

from .client import _authority_digest
from .custody import (
    replay_google_drive_file_permission_custody_v1,
    replay_google_drive_permission_custody_v1,
)
from .types import (
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveFileCustodyReceiptV1,
    GoogleDriveFilePermissionCustodyReceiptV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionCustodyReceiptV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRootCustodyReceiptV1,
)


class GoogleDriveDocumentAuthorizationError(ValueError):
    """Fail-closed provider-free Drive permission-policy conversion error."""


def derive_google_drive_document_entitlement_v1(
    receipt: GoogleDrivePermissionCustodyReceiptV1,
    document_receipt: GoogleDriveDocumentCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    policy: GoogleDrivePermissionPolicyV1,
    *,
    observed_at: datetime,
    objects: object,
) -> DocumentEntitlement:
    """Derive only explicitly mapped user/group access from exact permission custody."""
    if type(policy) is not GoogleDrivePermissionPolicyV1:
        raise TypeError("Google Drive entitlement requires an exact permission policy")
    trusted_policy = GoogleDrivePermissionPolicyV1.model_validate(
        policy.model_dump(mode="python"), strict=True
    )
    expected_policy_authority = (
        _authority_digest(authority),
        authority.tenant_id,
        authority.source_instance_id,
        authority.connector_installation_id,
        authority.installation_generation,
    )
    actual_policy_authority = (
        trusted_policy.authority_digest,
        trusted_policy.tenant_id,
        trusted_policy.source_instance_id,
        trusted_policy.connector_installation_id,
        trusted_policy.installation_generation,
    )
    if not authority.enabled or actual_policy_authority != expected_policy_authority:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive permission policy authority does not match"
        )
    if observed_at.tzinfo is None:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive entitlement observation time must be timezone-aware"
        )

    fence = replay_google_drive_permission_custody_v1(
        receipt,
        document_receipt,
        root_receipt,
        authority,
        objects=objects,
    )
    modified_at = _modified_at(fence.document_read.metadata.get("modifiedTime"))
    if observed_at < modified_at:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive entitlement observation predates document content"
        )

    bindings = {binding.permission_id: binding for binding in trusted_policy.bindings}
    principal_ids: set[str] = set()
    group_ids: set[str] = set()
    for permission in fence.permissions:
        if permission.deleted:
            continue
        binding = bindings.get(permission.permission_id)
        if binding is None:
            continue
        if binding.grantee_type != permission.grantee_type:
            raise GoogleDriveDocumentAuthorizationError(
                "Google Drive permission binding grantee type does not match"
            )
        if binding.grantee_type == "user":
            principal_ids.add(binding.fyralis_subject_id)
        else:
            group_ids.add(binding.fyralis_subject_id)

    capability = (
        EntitlementCapability.FINE_GRAINED
        if principal_ids or group_ids
        else EntitlementCapability.UNAVAILABLE
    )
    return DocumentEntitlement(
        capability=capability,
        tenant_visible=False,
        allowed_principal_ids=tuple(sorted(principal_ids)),
        allowed_group_ids=tuple(sorted(group_ids)),
        source_acl_version=(
            f"google-drive-v1:{fence.permissions_digest}:{trusted_policy.policy_digest}"
        ),
        observed_at=observed_at,
    )


def derive_google_drive_file_entitlement_v1(
    receipt: GoogleDriveFilePermissionCustodyReceiptV1,
    file_receipt: GoogleDriveFileCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    policy: GoogleDrivePermissionPolicyV1,
    *,
    observed_at: datetime,
    objects: object,
) -> DocumentEntitlement:
    """Derive mapped access from exact Sheet/blob permission and content custody."""
    if type(policy) is not GoogleDrivePermissionPolicyV1:
        raise TypeError("Google Drive entitlement requires an exact permission policy")
    trusted_policy = GoogleDrivePermissionPolicyV1.model_validate(
        policy.model_dump(mode="python"), strict=True
    )
    expected_policy_authority = (
        _authority_digest(authority),
        authority.tenant_id,
        authority.source_instance_id,
        authority.connector_installation_id,
        authority.installation_generation,
    )
    actual_policy_authority = (
        trusted_policy.authority_digest,
        trusted_policy.tenant_id,
        trusted_policy.source_instance_id,
        trusted_policy.connector_installation_id,
        trusted_policy.installation_generation,
    )
    if not authority.enabled or actual_policy_authority != expected_policy_authority:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive permission policy authority does not match"
        )
    if observed_at.tzinfo is None:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive entitlement observation time must be timezone-aware"
        )
    fence = replay_google_drive_file_permission_custody_v1(
        receipt,
        file_receipt,
        root_receipt,
        authority,
        objects=objects,
    )
    modified_at = _modified_at(fence.file_read.metadata.get("modifiedTime"))
    if observed_at < modified_at:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive entitlement observation predates document content"
        )
    bindings = {binding.permission_id: binding for binding in trusted_policy.bindings}
    principal_ids: set[str] = set()
    group_ids: set[str] = set()
    for permission in fence.permissions:
        if permission.deleted:
            continue
        binding = bindings.get(permission.permission_id)
        if binding is None:
            continue
        if binding.grantee_type != permission.grantee_type:
            raise GoogleDriveDocumentAuthorizationError(
                "Google Drive permission binding grantee type does not match"
            )
        if binding.grantee_type == "user":
            principal_ids.add(binding.fyralis_subject_id)
        else:
            group_ids.add(binding.fyralis_subject_id)
    return DocumentEntitlement(
        capability=(
            EntitlementCapability.FINE_GRAINED
            if principal_ids or group_ids
            else EntitlementCapability.UNAVAILABLE
        ),
        tenant_visible=False,
        allowed_principal_ids=tuple(sorted(principal_ids)),
        allowed_group_ids=tuple(sorted(group_ids)),
        source_acl_version=(
            f"google-drive-v1:{fence.permissions_digest}:{trusted_policy.policy_digest}"
        ),
        observed_at=observed_at,
    )


def _modified_at(value: object) -> datetime:
    if type(value) is not str:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive document modified time is malformed"
        )
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive document modified time is malformed"
        ) from error
    if instant.tzinfo is None:
        raise GoogleDriveDocumentAuthorizationError(
            "Google Drive document modified time is malformed"
        )
    return instant
