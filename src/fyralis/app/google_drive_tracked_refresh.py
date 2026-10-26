from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.connectors.google_drive.client import GoogleDriveAcquisitionError, _authority_digest
from fyralis.connectors.google_drive.custody import (
    GoogleDriveRawCustody,
    custody_google_drive_document_read_v1,
    custody_google_drive_permission_fence_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.connectors.google_drive.lifecycle import GoogleDriveChangePlanV1
from fyralis.connectors.google_drive.state import PostgresGoogleDriveDocumentState
from fyralis.connectors.google_drive.types import (
    GoogleDriveConsistentPermissionFenceV1,
    GoogleDriveCurrentDocumentSelectionV1,
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveId,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionCustodyReceiptV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRootCustodyReceiptV1,
)
from fyralis.connectors.runtime import RawBroker
from fyralis.foundation import Contract


class GoogleDriveTrackedRefreshClient(Protocol):
    def read_custodied_google_doc_with_permissions(
        self,
        receipt: GoogleDriveRootCustodyReceiptV1,
        objects: object,
        file_id: str,
    ) -> GoogleDriveConsistentPermissionFenceV1: ...


class GoogleDriveTrackedRefreshReceiptV1(Contract):
    schema_version: Literal["google-drive-tracked-refresh-receipt-v1"] = (
        "google-drive-tracked-refresh-receipt-v1"
    )
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    action_sequence: Annotated[int, Field(ge=0)]
    file_id: GoogleDriveId
    document_receipt: GoogleDriveDocumentCustodyReceiptV1
    permission_receipt: GoogleDrivePermissionCustodyReceiptV1
    selection: GoogleDriveCurrentDocumentSelectionV1

    @model_validator(mode="after")
    def selected_lineage_matches(self) -> GoogleDriveTrackedRefreshReceiptV1:
        if (
            self.file_id != self.document_receipt.file_id
            or self.file_id != self.permission_receipt.file_id
            or self.file_id != self.selection.file_id
            or self.selection.document_receipt != self.document_receipt
            or self.selection.permission_receipt != self.permission_receipt
        ):
            raise ValueError("Google Drive refresh receipt lineage does not match")
        return self


class GoogleDriveTrackedRefreshService:
    """Refresh one already-tracked Drive file through existing custody and CAS state."""

    def __init__(
        self,
        *,
        client: GoogleDriveTrackedRefreshClient,
        documents: PostgresGoogleDriveDocumentState,
        objects: GoogleDriveRawCustody,
        broker: RawBroker,
    ) -> None:
        self._client = client
        self._documents = documents
        self._objects = objects
        self._broker = broker

    def refresh(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        action_sequence: int,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        now: datetime,
    ) -> GoogleDriveTrackedRefreshReceiptV1:
        value = GoogleDriveChangePlanV1.model_validate(
            plan.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        policy = GoogleDrivePermissionPolicyV1.model_validate(
            permission_policy.model_dump(mode="python"), strict=True
        )
        stable = replay_google_drive_root_custody_v1(
            root_receipt, trusted, objects=self._objects
        )
        authority_digest = _authority_digest(trusted)
        if (
            value.authority_digest != authority_digest
            or value.installation_generation != trusted.installation_generation
            or value.root_file_id != stable.inventory.root_file_id
            or value.inventory_digest != _digest(stable.inventory.model_dump(mode="json"))
        ):
            raise ValueError("Google Drive refresh plan authority does not match current root")
        if (
            policy.authority_digest != authority_digest
            or policy.tenant_id != trusted.tenant_id
            or policy.source_instance_id != trusted.source_instance_id
            or policy.connector_installation_id != trusted.connector_installation_id
            or policy.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Google Drive refresh policy authority does not match")
        action = next(
            (item for item in value.actions if item.change_sequence == action_sequence), None
        )
        if action is None or action.action != "refresh_tracked_file" or action.file_id is None:
            raise ValueError("Google Drive lifecycle action is not a tracked-file refresh")
        if not any(item.file_id == action.file_id for item in stable.inventory.files):
            raise ValueError("Google Drive refresh file is outside the current inventory")
        previous = self._documents.current(trusted, action.file_id, objects=self._objects)
        if previous is None:
            raise GoogleDriveAcquisitionError(
                "Google Drive tracked refresh has no current document selection"
            )

        fence = GoogleDriveConsistentPermissionFenceV1.model_validate(
            self._client.read_custodied_google_doc_with_permissions(
                root_receipt, self._objects, action.file_id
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
            expected_previous_digest=previous.selection_digest,
            objects=self._objects,
            now=now,
        )
        return GoogleDriveTrackedRefreshReceiptV1(
            plan_digest=_digest(value.model_dump(mode="json")),
            action_sequence=action_sequence,
            file_id=action.file_id,
            document_receipt=document_receipt,
            permission_receipt=permission_receipt,
            selection=selection,
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
