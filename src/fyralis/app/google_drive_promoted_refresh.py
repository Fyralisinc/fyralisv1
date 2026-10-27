from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveConsistentPermissionFenceV1,
    GoogleDriveCurrentDocumentSelectionV1,
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveId,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionCustodyReceiptV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRawCustody,
    GoogleDriveRootCustodyReceiptV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    RawBroker,
    custody_google_drive_document_read_v1,
    custody_google_drive_permission_fence_v1,
    google_drive_authority_digest_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.foundation import Contract

from .google_drive_lifecycle_journal import GoogleDriveTrackedContinuationResultV1
from .google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from .google_drive_successor_promotion import GoogleDriveLifecycleSuccessorPromotionV1

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDrivePromotedRefreshClient(Protocol):
    def read_custodied_google_doc_with_permissions(
        self,
        receipt: GoogleDriveRootCustodyReceiptV1,
        objects: object,
        file_id: str,
    ) -> GoogleDriveConsistentPermissionFenceV1: ...


class GoogleDriveTrackedRefreshReceiptV3(Contract):
    schema_version: Literal["google-drive-tracked-refresh-receipt-v3"] = (
        "google-drive-tracked-refresh-receipt-v3"
    )
    plan_digest: Digest
    action_sequence: Annotated[int, Field(ge=0)]
    file_id: GoogleDriveId
    continuation_result_digest: Digest
    promotion_digest: Digest
    predecessor_selection_digest: Digest
    document_receipt: GoogleDriveDocumentCustodyReceiptV1
    permission_receipt: GoogleDrivePermissionCustodyReceiptV1
    selection: GoogleDriveCurrentDocumentSelectionV1

    @model_validator(mode="after")
    def exact_lineage_matches(self) -> GoogleDriveTrackedRefreshReceiptV3:
        if (
            self.file_id != self.document_receipt.file_id
            or self.file_id != self.permission_receipt.file_id
            or self.file_id != self.selection.file_id
            or self.selection.document_receipt != self.document_receipt
            or self.selection.permission_receipt != self.permission_receipt
        ):
            raise ValueError("Google Drive promoted refresh lineage does not match")
        return self


class GoogleDrivePromotedRefreshService:
    """Select refreshed content only against an exact promoted successor root."""

    def __init__(
        self,
        *,
        client: GoogleDrivePromotedRefreshClient,
        roots: PostgresGoogleDriveRootCustody,
        documents: PostgresGoogleDriveDocumentState,
        successors: PostgresGoogleDriveLifecycleSuccessorState,
        objects: GoogleDriveRawCustody,
        broker: RawBroker,
    ) -> None:
        self._client = client
        self._roots = roots
        self._documents = documents
        self._successors = successors
        self._objects = objects
        self._broker = broker

    def refresh(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        continuation: GoogleDriveTrackedContinuationResultV1,
        promotion: GoogleDriveLifecycleSuccessorPromotionV1,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        now: datetime,
    ) -> GoogleDriveTrackedRefreshReceiptV3:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        continued = GoogleDriveTrackedContinuationResultV1.model_validate(
            continuation.model_dump(mode="python"), strict=True
        )
        promoted = GoogleDriveLifecycleSuccessorPromotionV1.model_validate(
            promotion.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        policy = GoogleDrivePermissionPolicyV1.model_validate(
            permission_policy.model_dump(mode="python"), strict=True
        )
        plan_digest = _digest(value.model_dump(mode="json"))
        stage = self._successors.load(trusted.tenant_id, plan_digest)
        if stage is None:
            raise ValueError("Google Drive lifecycle successor is not staged")
        root = GoogleDriveRootCustodyReceiptV1.model_validate(
            stage.successor_root_receipt.model_dump(mode="python"), strict=True
        )
        root_digest = _digest(root.model_dump(mode="json"))
        resolution = continued.membership.resolution
        action = next(
            (item for item in value.actions if item.change_sequence == resolution.action_sequence),
            None,
        )
        if (
            promoted.plan_digest != plan_digest
            or resolution.plan_digest != plan_digest
            or action is None
            or action.action != "refresh_tracked_file"
            or action.file_id != resolution.file_id
            or resolution.disposition != "remains_visible_in_selected_root"
            or not resolution.prior_tracked
            or stage.plan_digest != plan_digest
            or continued.membership.successor_root_receipt_digest != root_digest
            or promoted.successor_root_receipt_digest != root_digest
            or stage.successor_root_receipt_digest != root_digest
            or promoted.prior_root_receipt_digest != continued.membership.prior_root_receipt_digest
            or stage.prior_root_receipt_digest != promoted.prior_root_receipt_digest
        ):
            raise ValueError("Google Drive promoted refresh lineage is invalid")
        authority_digest = google_drive_authority_digest_v1(trusted)
        if (
            policy.authority_digest != authority_digest
            or policy.tenant_id != trusted.tenant_id
            or policy.source_instance_id != trusted.source_instance_id
            or policy.connector_installation_id != trusted.connector_installation_id
            or policy.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Google Drive promoted refresh policy authority does not match")
        if self._roots.current(trusted, value.root_file_id) != root:
            raise ValueError("Google Drive lifecycle successor is not current")
        stable = replay_google_drive_root_custody_v1(root, trusted, objects=self._objects)
        issued = next(
            (item for item in stable.inventory.files if item.file_id == resolution.file_id), None
        )
        if issued is None or issued != resolution.discovered_file:
            raise ValueError("Google Drive promoted successor does not issue tracked file")

        fence = GoogleDriveConsistentPermissionFenceV1.model_validate(
            self._client.read_custodied_google_doc_with_permissions(
                root, self._objects, resolution.file_id
            ).model_dump(mode="python"),
            strict=True,
        )
        document = custody_google_drive_document_read_v1(
            fence.document_read,
            root,
            trusted,
            objects=self._objects,
            broker=self._broker,
        )
        permissions = custody_google_drive_permission_fence_v1(
            fence,
            document,
            root,
            trusted,
            objects=self._objects,
            broker=self._broker,
        )
        expected_previous = continued.prior_document_selection_digest
        current = self._documents.current(trusted, resolution.file_id, objects=self._objects)
        if (
            current is not None
            and current.root_receipt == root
            and current.document_receipt == document
            and current.permission_receipt == permissions
            and current.permission_policy == policy
            and current.observed_at == observed_at
        ):
            expected_previous = current.selection_digest
        selection = self._documents.select_current(
            trusted,
            document,
            permissions,
            root,
            policy,
            observed_at=observed_at,
            expected_previous_digest=expected_previous,
            objects=self._objects,
            now=now,
        )
        return GoogleDriveTrackedRefreshReceiptV3(
            plan_digest=plan_digest,
            action_sequence=resolution.action_sequence,
            file_id=resolution.file_id,
            continuation_result_digest=_digest(continued.model_dump(mode="json")),
            promotion_digest=_digest(promoted.model_dump(mode="json")),
            predecessor_selection_digest=continued.prior_document_selection_digest,
            document_receipt=document,
            permission_receipt=permissions,
            selection=selection,
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
