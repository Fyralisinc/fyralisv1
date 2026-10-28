from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, Literal

from psycopg import Connection
from pydantic import model_validator

from fyralis.connectors import (
    GoogleDriveCurrentDocumentSelectionV1,
    GoogleDriveCurrentFileSelectionV1,
    GoogleDriveDocumentAdaptationV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveMixedContentAdaptationV1,
    PostgresGoogleDriveDocumentState,
)
from fyralis.foundation import Clock, Contract, EvidenceId, PrincipalContext, TenantId

from .authorization import AuthorizationCoordinator
from .google_drive_documents import GoogleDriveDocumentProjectionReceiptV1
from .google_drive_grounding import (
    GoogleDriveDocumentAuthorizationProjectionReceiptV1,
    GoogleDriveDocumentAuthorizationProjector,
    GoogleDriveDocumentGroundingBridgeReceiptV1,
)

ConnectionFactory = Callable[[], Connection[Any]]
Selection = GoogleDriveCurrentDocumentSelectionV1 | GoogleDriveCurrentFileSelectionV1
Adaptation = GoogleDriveDocumentAdaptationV1 | GoogleDriveMixedContentAdaptationV1


class GoogleDriveCurrentDocumentAuthorizationResultV1(Contract):
    schema_version: Literal["google-drive-current-document-authorization-result-v1"] = (
        "google-drive-current-document-authorization-result-v1"
    )
    authorization: GoogleDriveDocumentAuthorizationProjectionReceiptV1
    ready_route_event_ids: tuple[str, ...]
    ready_evidence_ids: tuple[EvidenceId, ...]

    @model_validator(mode="after")
    def ready_results_are_aligned(self) -> GoogleDriveCurrentDocumentAuthorizationResultV1:
        if (
            not self.ready_route_event_ids
            or len(self.ready_route_event_ids) != len(self.ready_evidence_ids)
            or tuple(sorted(self.ready_route_event_ids)) != self.ready_route_event_ids
        ):
            raise ValueError("Google Drive current authorization results are not aligned")
        return self


class GoogleDriveCurrentDocumentAuthorizationService:
    """Authorize one exact current selection only after its complete guarded grounding."""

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

    def authorize(
        self,
        selection: Selection,
        projection: GoogleDriveDocumentProjectionReceiptV1,
        bridge: GoogleDriveDocumentGroundingBridgeReceiptV1,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
        authority_version: int,
    ) -> GoogleDriveCurrentDocumentAuthorizationResultV1:
        selected = _trusted_selection(selection)
        projected = GoogleDriveDocumentProjectionReceiptV1.model_validate(
            projection.model_dump(mode="python"), strict=True
        )
        bridged = GoogleDriveDocumentGroundingBridgeReceiptV1.model_validate(
            bridge.model_dump(mode="python"), strict=True
        )
        with self._locked_current(selected, authority=authority, objects=objects) as current:
            if current is None or current[0] != selected:
                raise ValueError("Google Drive input is not the current document selection")
            _, adaptation = current
            if principal.tenant_id != adaptation.occurrence.tenant_id:
                raise ValueError("Google Drive authorization principal cannot cross tenants")
            _validate_projection(adaptation, projected, bridged)
            self._require_complete_grounding(adaptation, bridged)
            authorization = self._projector.project(
                adaptation,
                bridged,
                authority=authority,
                authority_version=authority_version,
            )
            decisions = tuple(
                self._authorization.evaluate(
                    tenant_id=adaptation.occurrence.tenant_id,
                    grounding_work_id=work_id,
                    principal=principal,
                )
                for work_id in bridged.grounding_work_ids
            )
        if not decisions or any(item.decision != "READY_FOR_THINK" for item in decisions):
            raise ValueError("Google Drive current authorization did not release every route")
        ordered = tuple(sorted(decisions, key=lambda item: item.route_event_id))
        return GoogleDriveCurrentDocumentAuthorizationResultV1(
            authorization=authorization,
            ready_route_event_ids=tuple(item.route_event_id for item in ordered),
            ready_evidence_ids=tuple(item.evidence_id for item in ordered),
        )

    def _require_complete_grounding(
        self,
        adaptation: Adaptation,
        bridge: GoogleDriveDocumentGroundingBridgeReceiptV1,
    ) -> None:
        if not self.grounding_complete(
            bridge,
            tenant_id=adaptation.occurrence.tenant_id,
        ):
            raise ValueError("Google Drive current document grounding is not complete")

    def grounding_complete(
        self,
        bridge: GoogleDriveDocumentGroundingBridgeReceiptV1,
        *,
        tenant_id: TenantId,
    ) -> bool:
        bridged = GoogleDriveDocumentGroundingBridgeReceiptV1.model_validate(
            bridge.model_dump(mode="python"), strict=True
        )
        work_ids = bridged.grounding_work_ids
        if not work_ids:
            return False
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT grounding_work_id, current_state "
                "FROM ingestion.grounding_readiness_work "
                "WHERE tenant_id=%s AND grounding_work_id=ANY(%s::text[])",
                (str(tenant_id), list(work_ids)),
            ).fetchall()
        states = {str(row[0]): str(row[1]) for row in rows}
        return set(states) == set(work_ids) and all(
            state in {"GROUNDING_COMPLETE_PENDING_AUTHORIZATION", "READY_FOR_THINK"}
            for state in states.values()
        )

    @contextmanager
    def _locked_current(
        self,
        selection: Selection,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
    ) -> Iterator[tuple[Selection, Adaptation] | None]:
        if type(selection) is GoogleDriveCurrentDocumentSelectionV1:
            with self._documents.locked_current_adaptation(
                authority, selection.file_id, objects=objects
            ) as current:
                yield current
            return
        with self._documents.locked_current_file_adaptation(
            authority, selection.file_id, objects=objects
        ) as current_file:
            yield current_file


def _validate_projection(
    adaptation: Adaptation,
    projection: GoogleDriveDocumentProjectionReceiptV1,
    bridge: GoogleDriveDocumentGroundingBridgeReceiptV1,
) -> None:
    occurrence = adaptation.occurrence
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
        raise ValueError("Google Drive projection differs from current document")


def _trusted_selection(selection: Selection) -> Selection:
    if type(selection) is GoogleDriveCurrentDocumentSelectionV1:
        return GoogleDriveCurrentDocumentSelectionV1.model_validate(
            selection.model_dump(mode="python"), strict=True
        )
    if type(selection) is GoogleDriveCurrentFileSelectionV1:
        return GoogleDriveCurrentFileSelectionV1.model_validate(
            selection.model_dump(mode="python"), strict=True
        )
    raise TypeError("Google Drive authorization requires an exact current selection")
