from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveConsistentFilePermissionFenceV1,
    GoogleDriveConsistentPermissionFenceV1,
    GoogleDriveCurrentDocumentSelectionV1,
    GoogleDriveCurrentFileSelectionV1,
    GoogleDriveFileCustodyReceiptV1,
    GoogleDriveFilePermissionCustodyReceiptV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveMixedContentNormalizationV1,
    GoogleDriveMixedNormalizationStatusV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRawCustody,
    GoogleDriveRootCustodyReceiptV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    RawBroker,
    classify_google_drive_file_v1,
    custody_google_drive_document_read_v1,
    custody_google_drive_file_permission_fence_v1,
    custody_google_drive_file_read_v1,
    custody_google_drive_permission_fence_v1,
    normalize_google_drive_mixed_file_custody_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.connectors.google_drive.transport import capture_google_drive_adaptation_v1
from fyralis.foundation import Contract

Selection = GoogleDriveCurrentDocumentSelectionV1 | GoogleDriveCurrentFileSelectionV1
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveCurrentFileClient(Protocol):
    def read_custodied_google_doc_with_permissions(
        self,
        receipt: GoogleDriveRootCustodyReceiptV1,
        objects: object,
        file_id: str,
    ) -> GoogleDriveConsistentPermissionFenceV1: ...

    def read_custodied_file_with_permissions(
        self,
        receipt: GoogleDriveRootCustodyReceiptV1,
        objects: object,
        file_id: str,
    ) -> GoogleDriveConsistentFilePermissionFenceV1: ...


class GoogleDriveCurrentFileAcquisitionV1(Contract):
    schema_version: Literal["google-drive-current-file-acquisition-v1"] = (
        "google-drive-current-file-acquisition-v1"
    )
    file_id: str
    outcome: Literal["selected", "parked"]
    selection: Selection | None = None
    normalization: GoogleDriveMixedContentNormalizationV1 | None = None
    file_receipt: GoogleDriveFileCustodyReceiptV1 | None = None
    permission_receipt: GoogleDriveFilePermissionCustodyReceiptV1 | None = None

    @model_validator(mode="after")
    def outcome_matches_payload(self) -> GoogleDriveCurrentFileAcquisitionV1:
        if self.outcome == "selected":
            if self.selection is None:
                raise ValueError("Google Drive selected acquisition has no selection")
            if self.selection.file_id != self.file_id:
                raise ValueError("Google Drive selected acquisition file does not match")
            if isinstance(self.selection, GoogleDriveCurrentFileSelectionV1) != (
                self.normalization is not None
            ):
                raise ValueError("Google Drive selected acquisition normalization does not match")
            if isinstance(self.selection, GoogleDriveCurrentFileSelectionV1):
                if (
                    self.file_receipt != self.selection.file_receipt
                    or self.permission_receipt != self.selection.permission_receipt
                    or self.normalization is None
                    or self.normalization.file_id != self.file_id
                    or self.normalization.status
                    is not GoogleDriveMixedNormalizationStatusV1.NORMALIZED
                    or self.permission_receipt is None
                    or self.permission_receipt.file_receipt_digest
                    != self.normalization.file_custody_digest
                ):
                    raise ValueError("Google Drive selected acquisition custody does not match")
            elif self.file_receipt is not None or self.permission_receipt is not None:
                raise ValueError("Google Drive Docs acquisition has mixed custody")
        elif (
            self.selection is not None
            or self.normalization is None
            or self.file_receipt is None
            or self.permission_receipt is None
            or self.normalization.file_id != self.file_id
            or self.file_receipt.file_id != self.file_id
            or self.permission_receipt.file_id != self.file_id
            or self.permission_receipt.file_receipt_digest != self.normalization.file_custody_digest
            or self.normalization.status is GoogleDriveMixedNormalizationStatusV1.NORMALIZED
        ):
            raise ValueError("Google Drive parked acquisition payload does not match")
        return self


class GoogleDrivePostPromotionFileResultV1(Contract):
    schema_version: Literal["google-drive-post-promotion-file-result-v1"] = (
        "google-drive-post-promotion-file-result-v1"
    )
    plan_digest: Digest
    action_sequence: Annotated[int, Field(ge=0)]
    file_id: str
    input_digest: Digest
    promotion_digest: Digest
    acquisition: GoogleDriveCurrentFileAcquisitionV1

    @model_validator(mode="after")
    def acquisition_matches_work(self) -> GoogleDrivePostPromotionFileResultV1:
        if self.acquisition.file_id != self.file_id:
            raise ValueError("Google Drive post-promotion acquisition file does not match")
        return self


class GoogleDriveCurrentFileAcquisitionService:
    """Acquire one inventory-issued file and atomically select only usable content."""

    def __init__(
        self,
        *,
        client: GoogleDriveCurrentFileClient,
        roots: PostgresGoogleDriveRootCustody,
        documents: PostgresGoogleDriveDocumentState,
        objects: GoogleDriveRawCustody,
        broker: RawBroker,
    ) -> None:
        self._client = client
        self._roots = roots
        self._documents = documents
        self._objects = objects
        self._broker = broker

    def acquire(
        self,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        file_id: str,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        expected_previous_digest: str | None,
        now: datetime,
    ) -> GoogleDriveCurrentFileAcquisitionV1:
        if self._roots.current(authority, root_receipt.root_file_id) != root_receipt:
            raise ValueError("Google Drive acquisition root is not current")
        stable = replay_google_drive_root_custody_v1(root_receipt, authority, objects=self._objects)
        discovered = next(
            (item for item in stable.inventory.files if item.file_id == file_id), None
        )
        if discovered is None:
            raise ValueError("Google Drive current root does not issue file")
        manifest = classify_google_drive_file_v1(root_receipt.root_file_id, discovered)
        if manifest.content_family == "google_doc":
            return self._acquire_doc(
                authority=authority,
                root_receipt=root_receipt,
                file_id=file_id,
                permission_policy=permission_policy,
                observed_at=observed_at,
                expected_previous_digest=expected_previous_digest,
                now=now,
            )
        if manifest.content_family not in {"google_sheet", "pdf", "text"}:
            raise ValueError("Google Drive file content family is not ingestible")
        fence = GoogleDriveConsistentFilePermissionFenceV1.model_validate(
            self._client.read_custodied_file_with_permissions(
                root_receipt, self._objects, file_id
            ).model_dump(mode="python"),
            strict=True,
        )
        file_receipt = custody_google_drive_file_read_v1(
            fence.file_read,
            root_receipt,
            authority,
            objects=self._objects,
            broker=self._broker,
        )
        permission_receipt = custody_google_drive_file_permission_fence_v1(
            fence,
            file_receipt,
            root_receipt,
            authority,
            objects=self._objects,
            broker=self._broker,
        )
        normalized = normalize_google_drive_mixed_file_custody_v1(
            file_receipt, root_receipt, authority, objects=self._objects
        )
        if normalized.status is not GoogleDriveMixedNormalizationStatusV1.NORMALIZED:
            return GoogleDriveCurrentFileAcquisitionV1(
                file_id=file_id,
                outcome="parked",
                normalization=normalized,
                file_receipt=file_receipt,
                permission_receipt=permission_receipt,
            )
        current = self._documents.current_selection(authority, file_id, objects=self._objects)
        if isinstance(current, GoogleDriveCurrentFileSelectionV1):
            candidate = GoogleDriveCurrentFileSelectionV1(
                authority_digest=current.authority_digest,
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                selected_root_file_id=root_receipt.root_file_id,
                file_id=file_receipt.file_id,
                root_receipt=root_receipt,
                file_receipt=file_receipt,
                permission_receipt=permission_receipt,
                permission_policy=permission_policy,
                observed_at=observed_at,
            )
            if current == candidate:
                expected_previous_digest = current.selection_digest
        selection = self._documents.select_current_file(
            authority,
            file_receipt,
            permission_receipt,
            root_receipt,
            permission_policy,
            observed_at=observed_at,
            expected_previous_digest=expected_previous_digest,
            objects=self._objects,
            now=now,
        )
        self._capture_current_adaptation(authority, file_id, selection)
        return GoogleDriveCurrentFileAcquisitionV1(
            file_id=file_id,
            outcome="selected",
            selection=selection,
            normalization=normalized,
            file_receipt=file_receipt,
            permission_receipt=permission_receipt,
        )

    def _acquire_doc(
        self,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        file_id: str,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        expected_previous_digest: str | None,
        now: datetime,
    ) -> GoogleDriveCurrentFileAcquisitionV1:
        fence = GoogleDriveConsistentPermissionFenceV1.model_validate(
            self._client.read_custodied_google_doc_with_permissions(
                root_receipt, self._objects, file_id
            ).model_dump(mode="python"),
            strict=True,
        )
        document = custody_google_drive_document_read_v1(
            fence.document_read,
            root_receipt,
            authority,
            objects=self._objects,
            broker=self._broker,
        )
        permissions = custody_google_drive_permission_fence_v1(
            fence,
            document,
            root_receipt,
            authority,
            objects=self._objects,
            broker=self._broker,
        )
        current = self._documents.current_selection(authority, file_id, objects=self._objects)
        if isinstance(current, GoogleDriveCurrentDocumentSelectionV1):
            candidate = GoogleDriveCurrentDocumentSelectionV1(
                authority_digest=current.authority_digest,
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                selected_root_file_id=root_receipt.root_file_id,
                file_id=document.file_id,
                root_receipt=root_receipt,
                document_receipt=document,
                permission_receipt=permissions,
                permission_policy=permission_policy,
                observed_at=observed_at,
            )
            if current == candidate:
                expected_previous_digest = current.selection_digest
        selection = self._documents.select_current(
            authority,
            document,
            permissions,
            root_receipt,
            permission_policy,
            observed_at=observed_at,
            expected_previous_digest=expected_previous_digest,
            objects=self._objects,
            now=now,
        )
        self._capture_current_adaptation(authority, file_id, selection)
        return GoogleDriveCurrentFileAcquisitionV1(
            file_id=file_id,
            outcome="selected",
            selection=selection,
        )

    def _capture_current_adaptation(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        file_id: str,
        selection: Selection,
    ) -> None:
        current = self._documents.current_selection_adaptation(
            authority, file_id, objects=self._objects
        )
        if current is None or current[0] != selection:
            raise RuntimeError("Google Drive selected adaptation is no longer current")
        capture_google_drive_adaptation_v1(
            current[1], authority, objects=self._objects, broker=self._broker
        )
