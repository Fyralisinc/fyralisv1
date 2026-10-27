from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveCurrentDocumentSelectionV1,
    GoogleDriveDocumentCustodyReceiptV1,
    GoogleDriveId,
    GoogleDrivePermissionCustodyReceiptV1,
)
from fyralis.foundation import Contract


class GoogleDriveRefreshRestrictionReceiptV1(Contract):
    schema_version: Literal["google-drive-refresh-restriction-receipt-v1"] = (
        "google-drive-refresh-restriction-receipt-v1"
    )
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    action_sequence: Annotated[int, Field(ge=0)]
    file_id: GoogleDriveId
    authority_version: Annotated[int, Field(ge=1)]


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


class GoogleDriveTrackedRefreshReceiptV2(Contract):
    schema_version: Literal["google-drive-tracked-refresh-receipt-v2"] = (
        "google-drive-tracked-refresh-receipt-v2"
    )
    plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    action_sequence: Annotated[int, Field(ge=0)]
    file_id: GoogleDriveId
    restriction: GoogleDriveRefreshRestrictionReceiptV1
    document_receipt: GoogleDriveDocumentCustodyReceiptV1
    permission_receipt: GoogleDrivePermissionCustodyReceiptV1
    selection: GoogleDriveCurrentDocumentSelectionV1

    @model_validator(mode="after")
    def selected_lineage_matches(self) -> GoogleDriveTrackedRefreshReceiptV2:
        if (
            self.file_id != self.document_receipt.file_id
            or self.file_id != self.permission_receipt.file_id
            or self.file_id != self.selection.file_id
            or self.selection.document_receipt != self.document_receipt
            or self.selection.permission_receipt != self.permission_receipt
            or self.restriction.plan_digest != self.plan_digest
            or self.restriction.action_sequence != self.action_sequence
            or self.restriction.file_id != self.file_id
        ):
            raise ValueError("Google Drive restricted refresh receipt lineage does not match")
        return self
