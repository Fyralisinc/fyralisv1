from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.connectors import GoogleDriveInstallationAuthorityV1, PostgresGoogleDriveDocumentState
from fyralis.foundation import Clock, Contract, EvidenceId, PrincipalContext

from .google_drive_current_authorization import GoogleDriveCurrentDocumentAuthorizationService
from .google_drive_grounding import GoogleDriveDocumentAuthorizationProjectionReceiptV1
from .google_drive_new_document_reconciliation import GoogleDriveNewDocumentReconciliationReceiptV1
from .google_drive_newly_visible_document import GoogleDriveNewlyVisibleDocumentReceiptV1

ConnectionFactory = Callable[[], Connection[Any]]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveNewDocumentAuthorizationReceiptV1(Contract):
    schema_version: Literal["google-drive-new-document-authorization-receipt-v1"] = (
        "google-drive-new-document-authorization-receipt-v1"
    )
    membership_plan_digest: Digest
    membership_action_sequence: Annotated[int, Field(ge=0)]
    selection_digest: Digest
    authorization: GoogleDriveDocumentAuthorizationProjectionReceiptV1
    ready_route_event_ids: tuple[str, ...]
    ready_evidence_ids: tuple[EvidenceId, ...]

    @model_validator(mode="after")
    def ready_results_are_aligned(self) -> GoogleDriveNewDocumentAuthorizationReceiptV1:
        if (
            not self.ready_route_event_ids
            or len(self.ready_route_event_ids) != len(self.ready_evidence_ids)
            or tuple(sorted(self.ready_route_event_ids)) != self.ready_route_event_ids
        ):
            raise ValueError("Google Drive new-document authorization results are not aligned")
        return self


class GoogleDriveNewDocumentAuthorizationService:
    """Authorize one exact grounded current newly visible document."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        current_documents: PostgresGoogleDriveDocumentState,
        clock: Clock | None = None,
    ) -> None:
        self._current = GoogleDriveCurrentDocumentAuthorizationService(
            connect,
            current_documents=current_documents,
            clock=clock,
        )

    def authorize(
        self,
        selected: GoogleDriveNewlyVisibleDocumentReceiptV1,
        reconciliation: GoogleDriveNewDocumentReconciliationReceiptV1,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
        authority_version: int,
    ) -> GoogleDriveNewDocumentAuthorizationReceiptV1:
        document = GoogleDriveNewlyVisibleDocumentReceiptV1.model_validate(
            selected.model_dump(mode="python"), strict=True
        )
        reconciled = GoogleDriveNewDocumentReconciliationReceiptV1.model_validate(
            reconciliation.model_dump(mode="python"), strict=True
        )
        if (
            reconciled.membership_plan_digest != document.plan_digest
            or reconciled.membership_action_sequence != document.action_sequence
        ):
            raise ValueError("Google Drive reconciliation does not match new document")
        result = self._current.authorize(
            document.selection,
            reconciled.projection,
            reconciled.bridge,
            authority=authority,
            objects=objects,
            principal=principal,
            authority_version=authority_version,
        )
        return GoogleDriveNewDocumentAuthorizationReceiptV1(
            membership_plan_digest=document.plan_digest,
            membership_action_sequence=document.action_sequence,
            selection_digest=document.selection.selection_digest,
            authorization=result.authorization,
            ready_route_event_ids=result.ready_route_event_ids,
            ready_evidence_ids=result.ready_evidence_ids,
        )

    def grounding_complete(
        self,
        reconciliation: GoogleDriveNewDocumentReconciliationReceiptV1,
    ) -> bool:
        reconciled = GoogleDriveNewDocumentReconciliationReceiptV1.model_validate(
            reconciliation.model_dump(mode="python"), strict=True
        )
        return self._current.grounding_complete(
            reconciled.bridge,
            tenant_id=reconciled.projection.document.tenant_id,
        )
