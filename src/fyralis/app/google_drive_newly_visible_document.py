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

from .google_drive_lifecycle_journal import GoogleDriveCustodiedMembershipResultV1
from .google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from .google_drive_successor_promotion import GoogleDriveLifecycleSuccessorPromotionV1

_GOOGLE_DOC_MIME_TYPE = "application/vnd.google-apps.document"


class GoogleDriveNewlyVisibleDocumentClient(Protocol):
    def read_custodied_google_doc_with_permissions(
        self,
        receipt: GoogleDriveRootCustodyReceiptV1,
        objects: object,
        file_id: str,
    ) -> GoogleDriveConsistentPermissionFenceV1: ...


class GoogleDriveNewlyVisibleDocumentReceiptV1(Contract):
    schema_version: Literal["google-drive-newly-visible-document-receipt-v1"] = (
        "google-drive-newly-visible-document-receipt-v1"
    )
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    action_sequence: Annotated[int, Field(ge=0)]
    file_id: GoogleDriveId
    membership_result_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    promotion_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    document_receipt: GoogleDriveDocumentCustodyReceiptV1
    permission_receipt: GoogleDrivePermissionCustodyReceiptV1
    selection: GoogleDriveCurrentDocumentSelectionV1

    @model_validator(mode="after")
    def selected_lineage_matches(self) -> GoogleDriveNewlyVisibleDocumentReceiptV1:
        if (
            self.file_id != self.document_receipt.file_id
            or self.file_id != self.permission_receipt.file_id
            or self.file_id != self.selection.file_id
            or self.selection.document_receipt != self.document_receipt
            or self.selection.permission_receipt != self.permission_receipt
        ):
            raise ValueError("Google Drive newly visible receipt lineage does not match")
        return self


class GoogleDriveNewlyVisibleDocumentService:
    """Select one newly visible Doc only after its plan-wide successor is current."""

    def __init__(
        self,
        *,
        client: GoogleDriveNewlyVisibleDocumentClient,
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

    def acquire(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        membership: GoogleDriveCustodiedMembershipResultV1,
        promotion: GoogleDriveLifecycleSuccessorPromotionV1,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        now: datetime,
    ) -> GoogleDriveNewlyVisibleDocumentReceiptV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        resolved = GoogleDriveCustodiedMembershipResultV1.model_validate(
            membership.model_dump(mode="python"), strict=True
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
        root_receipt = GoogleDriveRootCustodyReceiptV1.model_validate(
            stage.successor_root_receipt.model_dump(mode="python"), strict=True
        )
        root_digest = _digest(root_receipt.model_dump(mode="json"))
        result = resolved.resolution
        action = next(
            (item for item in value.actions if item.change_sequence == result.action_sequence),
            None,
        )
        discovered = result.discovered_file
        if (
            promoted.plan_digest != plan_digest
            or result.plan_digest != plan_digest
            or action is None
            or action.action != "inspect_file_membership"
            or action.file_id != result.file_id
            or result.disposition != "became_visible_in_selected_root"
            or result.prior_tracked
            or result.requires_restriction
            or discovered is None
            or discovered.mime_type != _GOOGLE_DOC_MIME_TYPE
            or stage.plan_digest != plan_digest
            or resolved.successor_root_receipt_digest != root_digest
            or promoted.successor_root_receipt_digest != root_digest
            or stage.successor_root_receipt_digest != root_digest
            or promoted.prior_root_receipt_digest != resolved.prior_root_receipt_digest
            or stage.prior_root_receipt_digest != promoted.prior_root_receipt_digest
            or promoted.successor_stable_inventory_digest
            != result.successor_stable_inventory_digest
        ):
            raise ValueError("Google Drive promotion does not match membership")
        authority_digest = google_drive_authority_digest_v1(trusted)
        if (
            policy.authority_digest != authority_digest
            or policy.tenant_id != trusted.tenant_id
            or policy.source_instance_id != trusted.source_instance_id
            or policy.connector_installation_id != trusted.connector_installation_id
            or policy.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Google Drive newly visible policy authority does not match")
        if self._roots.current(trusted, value.root_file_id) != root_receipt:
            raise ValueError("Google Drive promoted successor is not current")
        stable = replay_google_drive_root_custody_v1(root_receipt, trusted, objects=self._objects)
        issued = next(
            (item for item in stable.inventory.files if item.file_id == result.file_id), None
        )
        if (
            _digest(stable.inventory.model_dump(mode="json")) != result.successor_inventory_digest
            or issued != discovered
        ):
            raise ValueError("Google Drive promoted successor does not issue membership file")

        previous = self._documents.current(trusted, result.file_id, objects=self._objects)
        fence = GoogleDriveConsistentPermissionFenceV1.model_validate(
            self._client.read_custodied_google_doc_with_permissions(
                root_receipt, self._objects, result.file_id
            ).model_dump(mode="python"),
            strict=True,
        )
        document_receipt = custody_google_drive_document_read_v1(
            fence.document_read,
            root_receipt,
            trusted,
            objects=self._objects,
            broker=self._broker,
        )
        permission_receipt = custody_google_drive_permission_fence_v1(
            fence,
            document_receipt,
            root_receipt,
            trusted,
            objects=self._objects,
            broker=self._broker,
        )
        selection = self._documents.select_current(
            trusted,
            document_receipt,
            permission_receipt,
            root_receipt,
            policy,
            observed_at=observed_at,
            expected_previous_digest=(None if previous is None else previous.selection_digest),
            objects=self._objects,
            now=now,
        )
        return GoogleDriveNewlyVisibleDocumentReceiptV1(
            plan_digest=plan_digest,
            action_sequence=result.action_sequence,
            file_id=result.file_id,
            membership_result_digest=_digest(resolved.model_dump(mode="json")),
            promotion_digest=_digest(promoted.model_dump(mode="json")),
            document_receipt=document_receipt,
            permission_receipt=permission_receipt,
            selection=selection,
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
