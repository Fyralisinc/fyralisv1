from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.evidence import (
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
)
from fyralis.foundation import Contract
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

from .access import derive_google_drive_document_entitlement_v1
from .normalization import GoogleDocsStructuralNormalizationV1
from .types import (
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionCustodyReceiptV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRootCustodyReceiptV1,
)

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveDocumentAdaptationV1(Contract):
    occurrence: DocumentOccurrence
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    normalization_digest: Sha256Hex
    permission_custody_digest: Sha256Hex

    @model_validator(mode="after")
    def occurrence_and_claim_match(self) -> GoogleDriveDocumentAdaptationV1:
        expected = f"google-drive:file:{self.primary_object_claim.reference_value}"
        attributes = dict(self.occurrence.attributes)
        expected_attributes = {
            "google_drive_normalization_digest": self.normalization_digest,
            "google_drive_permission_custody_digest": self.permission_custody_digest,
            "source_primary_claim_kind": self.primary_object_claim.claim_kind,
            "source_primary_object_kind": self.primary_object_claim.object_kind,
            "source_primary_reference_namespace": self.primary_object_claim.reference_namespace,
            "source_primary_reference_value": self.primary_object_claim.reference_value,
            "source_primary_relationship": self.primary_object_claim.relationship,
        }
        if (
            self.occurrence.document_key != expected
            or self.primary_object_claim.relationship != "document_is_google_drive_file"
            or self.primary_object_claim.object_kind != "document"
            or self.primary_object_claim.reference_namespace != "google_drive.file.id"
            or any(attributes.get(key) != value for key, value in expected_attributes.items())
        ):
            raise ValueError("Google Drive document occurrence and primary claim do not match")
        return self


def adapt_google_drive_document_v1(
    normalized: GoogleDocsStructuralNormalizationV1,
    permission_receipt: GoogleDrivePermissionCustodyReceiptV1,
    document_receipt: GoogleDriveDocumentCustodyReceiptV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    policy: GoogleDrivePermissionPolicyV1,
    *,
    observed_at: datetime,
    objects: object,
    predecessor_revision_key: str | None = None,
) -> GoogleDriveDocumentAdaptationV1:
    """Combine exact Drive structure and fail-closed access without publishing Evidence."""
    if type(normalized) is not GoogleDocsStructuralNormalizationV1:
        raise TypeError("Google Drive adapter requires exact structural normalization")
    if type(permission_receipt) is not GoogleDrivePermissionCustodyReceiptV1:
        raise TypeError("Google Drive adapter requires exact permission custody")
    trusted_normalized = GoogleDocsStructuralNormalizationV1.model_validate(
        normalized.model_dump(mode="python"), strict=True
    )
    trusted_permission = GoogleDrivePermissionCustodyReceiptV1.model_validate(
        permission_receipt.model_dump(mode="python"), strict=True
    )
    trusted_entitlement = derive_google_drive_document_entitlement_v1(
        trusted_permission,
        document_receipt,
        root_receipt,
        authority,
        policy,
        observed_at=observed_at,
        objects=objects,
    )
    if (
        trusted_normalized.authority_digest != trusted_permission.authority_digest
        or trusted_normalized.tenant_id != trusted_permission.tenant_id
        or trusted_normalized.source_instance_id != trusted_permission.source_instance_id
        or trusted_normalized.connector_installation_id
        != trusted_permission.connector_installation_id
        or trusted_normalized.installation_generation != trusted_permission.installation_generation
        or trusted_normalized.selected_root_file_id != trusted_permission.selected_root_file_id
        or trusted_normalized.file_id != trusted_permission.file_id
        or trusted_normalized.document_custody_digest != trusted_permission.document_receipt_digest
    ):
        raise ValueError("Google Drive document and permission lineage do not match")
    _validate_entitlement(trusted_entitlement, trusted_permission, trusted_normalized)

    updated_at = trusted_normalized.source_updated_at.astimezone(UTC)
    revision_key = updated_at.isoformat(timespec="microseconds")
    permission_custody_digest = _contract_digest(trusted_permission)
    claim = SourceGroundedPrimaryObjectClaimV1(
        claim_kind="source_grounded_primary_object",
        relationship="document_is_google_drive_file",
        object_kind="document",
        reference_namespace="google_drive.file.id",
        reference_value=trusted_normalized.file_id,
    )
    attributes = tuple(
        sorted(
            (
                ("google_drive_authority_digest", trusted_normalized.authority_digest),
                (
                    "google_drive_connector_installation_id",
                    trusted_normalized.connector_installation_id,
                ),
                (
                    "google_drive_document_custody_digest",
                    trusted_normalized.document_custody_digest,
                ),
                ("google_drive_file_id", trusted_normalized.file_id),
                (
                    "google_drive_installation_generation",
                    str(trusted_normalized.installation_generation),
                ),
                ("google_drive_normalization_digest", trusted_normalized.normalization_digest),
                ("google_drive_permission_custody_digest", permission_custody_digest),
                ("google_drive_permissions_digest", trusted_permission.permissions_digest),
                ("google_drive_selected_root_file_id", trusted_normalized.selected_root_file_id),
                ("source_primary_claim_kind", claim.claim_kind),
                ("source_primary_object_kind", claim.object_kind),
                ("source_primary_reference_namespace", claim.reference_namespace),
                ("source_primary_reference_value", claim.reference_value),
                ("source_primary_relationship", claim.relationship),
            )
        )
    )
    occurrence = DocumentOccurrence(
        tenant_id=trusted_normalized.tenant_id,
        source_instance_id=trusted_normalized.source_instance_id,
        document_key=f"google-drive:file:{trusted_normalized.file_id}",
        revision_key=revision_key,
        predecessor_revision_key=predecessor_revision_key,
        revision_order=_microseconds(updated_at),
        title=trusted_normalized.title,
        source_locator=trusted_normalized.source_locator,
        mime_type="application/vnd.google-apps.document",
        source_created_at=trusted_normalized.source_created_at,
        source_updated_at=trusted_normalized.source_updated_at,
        author_locator=None,
        access=trusted_normalized.root_access_ceiling,
        entitlement=trusted_entitlement,
        raw_content_digest=trusted_normalized.structural_content_digest,
        blocks=trusted_normalized.blocks,
        attributes=attributes,
    )
    return GoogleDriveDocumentAdaptationV1(
        occurrence=occurrence,
        primary_object_claim=claim,
        normalization_digest=trusted_normalized.normalization_digest,
        permission_custody_digest=permission_custody_digest,
    )


def _validate_entitlement(
    entitlement: DocumentEntitlement,
    permission: GoogleDrivePermissionCustodyReceiptV1,
    normalized: GoogleDocsStructuralNormalizationV1,
) -> None:
    parts = (entitlement.source_acl_version or "").split(":")
    if (
        len(parts) != 3
        or parts[0:2] != ["google-drive-v1", permission.permissions_digest]
        or len(parts[2]) != 64
        or any(character not in "0123456789abcdef" for character in parts[2])
    ):
        raise ValueError("Google Drive document entitlement ACL version does not match")
    if entitlement.observed_at < normalized.source_updated_at:
        raise ValueError("Google Drive document entitlement predates its content")
    if entitlement.capability is EntitlementCapability.COARSE_ORGANIZATION:
        raise ValueError("Google Drive document cannot use coarse organization access")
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
