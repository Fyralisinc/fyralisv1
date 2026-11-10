from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.connectors import GoogleDriveInstallationAuthorityV1, PostgresGoogleDriveDocumentState
from fyralis.foundation import Clock, Contract, EvidenceId, PrincipalContext

from .google_drive_current_authorization import GoogleDriveCurrentDocumentAuthorizationService
from .google_drive_grounding import GoogleDriveDocumentAuthorizationProjectionReceiptV1
from .google_drive_promoted_refresh import GoogleDriveTrackedRefreshReceiptV3
from .google_drive_refresh_reconciliation import GoogleDriveRefreshReconciliationReceiptV1

ConnectionFactory = Callable[[], Connection[Any]]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveRefreshAuthorizationReceiptV1(Contract):
    schema_version: Literal["google-drive-refresh-authorization-receipt-v1"] = (
        "google-drive-refresh-authorization-receipt-v1"
    )
    refresh_plan_digest: Digest
    refresh_action_sequence: Annotated[int, Field(ge=0)]
    selection_digest: Digest
    authorization: GoogleDriveDocumentAuthorizationProjectionReceiptV1
    ready_route_event_ids: tuple[str, ...]
    ready_evidence_ids: tuple[EvidenceId, ...]

    @model_validator(mode="after")
    def ready_results_are_aligned(self) -> GoogleDriveRefreshAuthorizationReceiptV1:
        if (
            not self.ready_route_event_ids
            or len(self.ready_route_event_ids) != len(self.ready_evidence_ids)
            or tuple(sorted(self.ready_route_event_ids)) != self.ready_route_event_ids
        ):
            raise ValueError("Google Drive refresh authorization results are not aligned")
        return self


class GoogleDriveRefreshAuthorizationService:
    """Restore one exact grounded current refresh through shared current authorization."""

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

    def restore(
        self,
        refresh: GoogleDriveTrackedRefreshReceiptV3,
        reconciliation: GoogleDriveRefreshReconciliationReceiptV1,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
        authority_version: int,
    ) -> GoogleDriveRefreshAuthorizationReceiptV1:
        refreshed = GoogleDriveTrackedRefreshReceiptV3.model_validate(
            refresh.model_dump(mode="python"), strict=True
        )
        reconciled = GoogleDriveRefreshReconciliationReceiptV1.model_validate(
            reconciliation.model_dump(mode="python"), strict=True
        )
        if (
            reconciled.refresh_plan_digest != refreshed.plan_digest
            or reconciled.refresh_action_sequence != refreshed.action_sequence
        ):
            raise ValueError("Google Drive reconciliation does not match refresh")
        result = self._current.authorize(
            refreshed.selection,
            reconciled.projection,
            reconciled.bridge,
            authority=authority,
            objects=objects,
            principal=principal,
            authority_version=authority_version,
        )
        return GoogleDriveRefreshAuthorizationReceiptV1(
            refresh_plan_digest=refreshed.plan_digest,
            refresh_action_sequence=refreshed.action_sequence,
            selection_digest=refreshed.selection.selection_digest,
            authorization=result.authorization,
            ready_route_event_ids=result.ready_route_event_ids,
            ready_evidence_ids=result.ready_evidence_ids,
        )

    def grounding_complete(
        self,
        reconciliation: GoogleDriveRefreshReconciliationReceiptV1,
    ) -> bool:
        reconciled = GoogleDriveRefreshReconciliationReceiptV1.model_validate(
            reconciliation.model_dump(mode="python"), strict=True
        )
        return self._current.grounding_complete(
            reconciled.bridge,
            tenant_id=reconciled.projection.document.tenant_id,
        )
