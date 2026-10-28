from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evidence import DocumentEntitlement, DocumentOccurrence, EntitlementCapability
from fyralis.foundation import Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

from .access import derive_google_drive_file_entitlement_v1
from .mixed_content import (
    GoogleDriveMixedContentNormalizationV1,
    GoogleDriveMixedNormalizationStatusV1,
)
from .types import (
    GoogleDriveFileCustodyReceiptV1,
    GoogleDriveFilePermissionCustodyReceiptV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRootCustodyReceiptV1,
)

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveMixedContentAdaptationV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    normalization_digest: Sha256Hex
    permission_custody_digest: Sha256Hex

    @model_validator(mode="after")
    def occurrence_and_claim_match(self) -> GoogleDriveMixedContentAdaptationV1:
        expected = f"google-drive:file:{self.primary_object_claim.reference_value}"
        attributes = dict(self.occurrence.attributes)
        if (
            self.occurrence.document_key != expected
            or self.primary_object_claim.relationship != "document_is_google_drive_file"
            or self.primary_object_claim.object_kind != "document"
            or self.primary_object_claim.reference_namespace != "google_drive.file.id"
            or attributes.get("google_drive_normalization_digest") != self.normalization_digest
            or attributes.get("google_drive_permission_custody_digest")
            != self.permission_custody_digest
            or attributes.get("source_primary_reference_value")
            != self.primary_object_claim.reference_value
        ):
            raise ValueError("Google Drive mixed occurrence and primary claim do not match")
        return self


def adapt_google_drive_mixed_content_v1(
    normalized: GoogleDriveMixedContentNormalizationV1,
    permission_receipt: GoogleDriveFilePermissionCustodyReceiptV1,
    file_receipt: GoogleDriveFileCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    policy: GoogleDrivePermissionPolicyV1,
    *,
    observed_at: datetime,
    objects: object,
    predecessor_revision_key: str | None = None,
) -> GoogleDriveMixedContentAdaptationV1:
    """Combine normalized mixed content and exact access without publishing Evidence."""
    if type(normalized) is not GoogleDriveMixedContentNormalizationV1:
        raise TypeError("Google Drive mixed adapter requires exact normalization")
    if normalized.status is not GoogleDriveMixedNormalizationStatusV1.NORMALIZED:
        raise ValueError("Google Drive mixed content is not normalized")
    if type(permission_receipt) is not GoogleDriveFilePermissionCustodyReceiptV1:
        raise TypeError("Google Drive mixed adapter requires exact permission custody")
    trusted = GoogleDriveMixedContentNormalizationV1.model_validate(
        normalized.model_dump(mode="python"), strict=True
    )
    permission = GoogleDriveFilePermissionCustodyReceiptV1.model_validate(
        permission_receipt.model_dump(mode="python"), strict=True
    )
    entitlement = derive_google_drive_file_entitlement_v1(
        permission,
        file_receipt,
        root_receipt,
        authority,
        policy,
        observed_at=observed_at,
        objects=objects,
    )
    if (
        trusted.authority_digest != permission.authority_digest
        or trusted.tenant_id != permission.tenant_id
        or trusted.source_instance_id != permission.source_instance_id
        or trusted.connector_installation_id != permission.connector_installation_id
        or trusted.installation_generation != permission.installation_generation
        or trusted.selected_root_file_id != permission.selected_root_file_id
        or trusted.file_id != permission.file_id
        or trusted.file_custody_digest != permission.file_receipt_digest
    ):
        raise ValueError("Google Drive mixed content and permission lineage do not match")
    _validate_entitlement(entitlement, permission, trusted)

    updated_at = trusted.source_updated_at.astimezone(UTC)
    permission_digest = _contract_digest(permission)
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_google_drive_file",
        object_kind="document",
        reference_namespace="google_drive.file.id",
        reference_value=trusted.file_id,
    )
    attributes = tuple(
        sorted(
            (
                ("google_drive_authority_digest", trusted.authority_digest),
                ("google_drive_connector_installation_id", trusted.connector_installation_id),
                ("google_drive_content_family", trusted.content_family),
                ("google_drive_file_custody_digest", trusted.file_custody_digest),
                ("google_drive_file_id", trusted.file_id),
                ("google_drive_installation_generation", str(trusted.installation_generation)),
                ("google_drive_interpreter", trusted.interpreter),
                ("google_drive_interpreter_version", trusted.interpreter_version),
                ("google_drive_normalization_digest", trusted.normalization_digest),
                ("google_drive_permission_custody_digest", permission_digest),
                ("google_drive_permissions_digest", permission.permissions_digest),
                ("google_drive_selected_root_file_id", trusted.selected_root_file_id),
                ("source_primary_claim_kind", claim.claim_kind),
                ("source_primary_object_kind", claim.object_kind),
                ("source_primary_reference_namespace", claim.reference_namespace),
                ("source_primary_reference_value", claim.reference_value),
                ("source_primary_relationship", claim.relationship),
            )
        )
    )
    occurrence = DocumentOccurrence(
        tenant_id=trusted.tenant_id,
        source_instance_id=trusted.source_instance_id,
        document_key=f"google-drive:file:{trusted.file_id}",
        revision_key=updated_at.isoformat(timespec="microseconds"),
        predecessor_revision_key=predecessor_revision_key,
        revision_order=_microseconds(updated_at),
        title=trusted.title,
        source_locator=trusted.source_locator,
        mime_type=file_receipt.mime_type,
        source_created_at=trusted.source_created_at,
        source_updated_at=trusted.source_updated_at,
        author_locator=None,
        access=trusted.root_access_ceiling,
        entitlement=entitlement,
        raw_content_digest=trusted.structural_content_digest,
        blocks=trusted.blocks,
        attributes=attributes,
    )
    return GoogleDriveMixedContentAdaptationV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        normalization_digest=trusted.normalization_digest,
        permission_custody_digest=permission_digest,
    )


def _validate_entitlement(
    entitlement: DocumentEntitlement,
    permission: GoogleDriveFilePermissionCustodyReceiptV1,
    normalized: GoogleDriveMixedContentNormalizationV1,
) -> None:
    parts = (entitlement.source_acl_version or "").split(":")
    if (
        len(parts) != 3
        or parts[0:2] != ["google-drive-v1", permission.permissions_digest]
        or len(parts[2]) != 64
        or any(character not in "0123456789abcdef" for character in parts[2])
    ):
        raise ValueError("Google Drive mixed entitlement ACL version does not match")
    if entitlement.observed_at < normalized.source_updated_at:
        raise ValueError("Google Drive mixed entitlement predates its content")
    if entitlement.capability is EntitlementCapability.COARSE_ORGANIZATION:
        raise ValueError("Google Drive mixed content cannot use coarse organization access")
    if entitlement.capability is EntitlementCapability.FINE_GRAINED and not (
        entitlement.allowed_principal_ids or entitlement.allowed_group_ids
    ):
        raise ValueError("Google Drive fine-grained entitlement has no resolved subjects")


def _microseconds(value: datetime) -> int:
    instant = value.astimezone(UTC)
    epoch = datetime(1970, 1, 1, tzinfo=UTC)
    delta = instant - epoch
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def _contract_digest(value: Contract) -> str:
    return hashlib.sha256(
        json.dumps(
            value.model_dump(mode="json"),
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
