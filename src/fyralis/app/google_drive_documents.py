from __future__ import annotations

import hashlib
from typing import Annotated

from pydantic import Field

from fyralis.app.google_drive_native_current_authority import (
    CurrentGoogleDriveApprovalV1,
    assert_drive_current_selection_v1,
    drive_managed_acl_version_v1,
)
from fyralis.connectors import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveMixedContentAdaptationV1,
    PostgresGoogleDriveDocumentState,
    normalize_document,
)
from fyralis.evidence import (
    DocumentEntitlement,
    DocumentIngestReceipt,
    DocumentRevisionConflict,
    EntitlementCapability,
    EvidenceLedger,
)
from fyralis.evidence.postgres import ConnectionFactory
from fyralis.foundation import AccessLabel, Contract, PrincipalContext
from fyralis.ingestion import SourceGroundedPrimaryObjectClaimV1

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveDocumentProjectionReceiptV1(Contract):
    document: DocumentIngestReceipt
    primary_object_claim: SourceGroundedPrimaryObjectClaimV1
    normalization_digest: Sha256Hex
    permission_custody_digest: Sha256Hex


class GoogleDriveDocumentProjectionService:
    """Persist one authorized Drive revision without releasing or grounding its route."""

    def __init__(
        self,
        evidence: EvidenceLedger,
        *,
        current_documents: PostgresGoogleDriveDocumentState | None = None,
    ) -> None:
        self._evidence = evidence
        self._current_documents = current_documents

    def project_current(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        *,
        objects: object,
        principal: PrincipalContext,
        command_id: str,
    ) -> GoogleDriveDocumentProjectionReceiptV1:
        """Project only the control plane's selected current Drive lineage."""
        if self._current_documents is None:
            raise ValueError("Google Drive current document state is not configured")
        with self._current_documents.locked_current_selection_adaptation(
            authority, file_id, objects=objects
        ) as current:
            if current is None:
                raise ValueError("Google Drive document has no trusted current state")
            _, adaptation = current
            return self.project(adaptation, principal=principal, command_id=command_id)

    def project_managed_current(
        self,
        adaptation: GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1,
        *,
        principal: PrincipalContext,
        command_id: str,
        approval: CurrentGoogleDriveApprovalV1,
        connect: ConnectionFactory,
    ) -> GoogleDriveDocumentProjectionReceiptV1:
        """Reattest exact current content without rewriting its immutable custody/history."""
        if type(adaptation) not in (
            GoogleDriveDocumentAdaptationV1,
            GoogleDriveMixedContentAdaptationV1,
        ):
            raise TypeError("Managed Drive projection requires an exact adaptation")
        value = type(adaptation).model_validate(adaptation.model_dump(mode="python"), strict=True)
        if not command_id.strip():
            raise ValueError("Google Drive projection command ID cannot be blank")
        occurrence = value.occurrence
        if principal.tenant_id != occurrence.tenant_id or not _principal_can_project(
            occurrence.entitlement, occurrence.access, principal
        ):
            raise ValueError("Managed Drive principal lacks selected document authorization")
        selection_digest = assert_drive_current_selection_v1(connect, approval, value)
        entitlement = occurrence.entitlement.model_copy(
            update={"source_acl_version": drive_managed_acl_version_v1(approval, selection_digest)}
        )
        lineage = self._evidence.current_document_lineage(
            occurrence.tenant_id, occurrence.source_instance_id, occurrence.document_key
        )
        predecessor = None
        if lineage is not None:
            predecessor = (
                lineage.predecessor_revision_key
                if lineage.current_revision_key == occurrence.revision_key
                else lineage.current_revision_key
            )
        if occurrence.predecessor_revision_key is not None and (
            occurrence.predecessor_revision_key != predecessor
        ):
            raise DocumentRevisionConflict("Managed Drive predecessor contradicts current lineage")
        managed_occurrence = occurrence.model_copy(
            update={"entitlement": entitlement, "predecessor_revision_key": predecessor}
        )
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            predecessor,
        )
        normalized = normalize_document(managed_occurrence, prior_sections=prior)
        document = self._evidence.verify_current_document_revision(normalized)
        if document is None:
            document = self._evidence.append_document_revision(normalized, command_id)
        elif any(item.candidate.access != occurrence.access for item in document.inserted_evidence):
            raise DocumentRevisionConflict(
                "Drive policy reattestation changed immutable access labels"
            )
        self._evidence.append_document_entitlement(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            entitlement,
            "drive-managed-current-entitlement:"
            + hashlib.sha256((command_id + ":" + selection_digest).encode()).hexdigest(),
        )
        assert_drive_current_selection_v1(connect, approval, value)
        return GoogleDriveDocumentProjectionReceiptV1(
            document=document,
            primary_object_claim=value.primary_object_claim,
            normalization_digest=value.normalization_digest,
            permission_custody_digest=value.permission_custody_digest,
        )

    def project(
        self,
        adaptation: GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1,
        *,
        principal: PrincipalContext,
        command_id: str,
    ) -> GoogleDriveDocumentProjectionReceiptV1:
        if type(adaptation) is GoogleDriveDocumentAdaptationV1:
            value: GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1 = (
                GoogleDriveDocumentAdaptationV1.model_validate(
                    adaptation.model_dump(mode="python"), strict=True
                )
            )
        elif type(adaptation) is GoogleDriveMixedContentAdaptationV1:
            value = GoogleDriveMixedContentAdaptationV1.model_validate(
                adaptation.model_dump(mode="python"), strict=True
            )
        else:
            raise TypeError("Google Drive projection requires an exact adaptation contract")
        if not command_id.strip():
            raise ValueError("Google Drive projection command ID cannot be blank")
        occurrence = value.occurrence
        if principal.tenant_id != occurrence.tenant_id:
            raise ValueError("Google Drive projection principal tenant does not match the document")
        if not _principal_can_project(occurrence.entitlement, occurrence.access, principal):
            raise ValueError(
                "Google Drive projection principal lacks current document authorization"
            )
        prior = self._evidence.prior_document_sections(
            occurrence.tenant_id,
            occurrence.source_instance_id,
            occurrence.document_key,
            occurrence.predecessor_revision_key,
        )
        normalized = normalize_document(occurrence, prior_sections=prior)
        document = self._evidence.append_document_revision(normalized, command_id)
        return GoogleDriveDocumentProjectionReceiptV1(
            document=document,
            primary_object_claim=value.primary_object_claim,
            normalization_digest=value.normalization_digest,
            permission_custody_digest=value.permission_custody_digest,
        )


def _principal_can_project(
    entitlement: DocumentEntitlement,
    access: AccessLabel,
    principal: PrincipalContext,
) -> bool:
    if not access.required_compartments.issubset(principal.compartments):
        return False
    if entitlement.capability is EntitlementCapability.UNAVAILABLE:
        return False
    if entitlement.capability is EntitlementCapability.COARSE_ORGANIZATION:
        return entitlement.tenant_visible
    return str(
        principal.principal_id
    ) in entitlement.allowed_principal_ids or not principal.compartments.isdisjoint(
        entitlement.allowed_group_ids
    )
