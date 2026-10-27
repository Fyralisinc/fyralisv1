from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
    PostgresGoogleDriveDocumentState,
)
from fyralis.foundation import Clock, Contract, EvidenceId, PrincipalContext

from .authorization import AuthorizationCoordinator
from .google_drive_grounding import (
    GoogleDriveDocumentAuthorizationProjectionReceiptV1,
    GoogleDriveDocumentAuthorizationProjector,
)
from .google_drive_refresh_reconciliation import GoogleDriveRefreshReconciliationReceiptV1
from .google_drive_tracked_refresh import GoogleDriveTrackedRefreshReceiptV2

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
    """Restore one exact grounded current refresh through the sole authorization evaluator."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        current_documents: PostgresGoogleDriveDocumentState,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._documents = current_documents
        self._projector = GoogleDriveDocumentAuthorizationProjector(connect, clock=clock)
        self._authorization = AuthorizationCoordinator(connect, clock=clock)

    def restore(
        self,
        refresh: GoogleDriveTrackedRefreshReceiptV2,
        reconciliation: GoogleDriveRefreshReconciliationReceiptV1,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
        authority_version: int,
    ) -> GoogleDriveRefreshAuthorizationReceiptV1:
        refreshed = GoogleDriveTrackedRefreshReceiptV2.model_validate(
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
        with self._documents.locked_current_adaptation(
            authority, refreshed.file_id, objects=objects
        ) as current:
            if current is None or current[0] != refreshed.selection:
                raise ValueError("Google Drive refresh is not the current document selection")
            _, adaptation = current
            if principal.tenant_id != adaptation.occurrence.tenant_id:
                raise ValueError("Google Drive authorization principal cannot cross tenants")
            _validate_reconciliation(adaptation, reconciled)
            self._require_complete_grounding(adaptation, reconciled)
            projected = self._projector.project(
                adaptation,
                reconciled.bridge,
                authority=authority,
                authority_version=authority_version,
            )
            decisions = tuple(
                self._authorization.evaluate(
                    tenant_id=adaptation.occurrence.tenant_id,
                    grounding_work_id=work_id,
                    principal=principal,
                )
                for work_id in reconciled.bridge.grounding_work_ids
            )
        if not decisions or any(item.decision != "READY_FOR_THINK" for item in decisions):
            raise ValueError("Google Drive current authorization did not release every route")
        ordered = tuple(sorted(decisions, key=lambda item: item.route_event_id))
        return GoogleDriveRefreshAuthorizationReceiptV1(
            refresh_plan_digest=refreshed.plan_digest,
            refresh_action_sequence=refreshed.action_sequence,
            selection_digest=refreshed.selection.selection_digest,
            authorization=projected,
            ready_route_event_ids=tuple(item.route_event_id for item in ordered),
            ready_evidence_ids=tuple(item.evidence_id for item in ordered),
        )

    def _require_complete_grounding(
        self,
        adaptation: GoogleDriveDocumentAdaptationV1,
        reconciliation: GoogleDriveRefreshReconciliationReceiptV1,
    ) -> None:
        work_ids = reconciliation.bridge.grounding_work_ids
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT grounding_work_id, current_state "
                "FROM ingestion.grounding_readiness_work "
                "WHERE tenant_id=%s AND grounding_work_id=ANY(%s::text[])",
                (str(adaptation.occurrence.tenant_id), list(work_ids)),
            ).fetchall()
        states = {str(row[0]): str(row[1]) for row in rows}
        if set(states) != set(work_ids) or any(
            state not in {"GROUNDING_COMPLETE_PENDING_AUTHORIZATION", "READY_FOR_THINK"}
            for state in states.values()
        ):
            raise ValueError("Google Drive refresh grounding is not complete")


def _validate_reconciliation(
    adaptation: GoogleDriveDocumentAdaptationV1,
    reconciliation: GoogleDriveRefreshReconciliationReceiptV1,
) -> None:
    occurrence = adaptation.occurrence
    projection = reconciliation.projection
    bridge = reconciliation.bridge
    if (
        projection.primary_object_claim != adaptation.primary_object_claim
        or projection.normalization_digest != adaptation.normalization_digest
        or projection.permission_custody_digest != adaptation.permission_custody_digest
        or projection.document.tenant_id != occurrence.tenant_id
        or projection.document.source_instance_id != occurrence.source_instance_id
        or projection.document.document_key != occurrence.document_key
        or projection.document.revision_key != occurrence.revision_key
        or projection.document.route_event_id != bridge.document_route_event_id
        or not bridge.grounding_work_ids
        or len(bridge.grounding_work_ids) != len(bridge.route_event_ids)
    ):
        raise ValueError("Google Drive reconciliation differs from current document")
