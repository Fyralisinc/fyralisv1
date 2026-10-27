from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Literal

from psycopg import Connection
from pydantic import Field

from fyralis.app.google_drive_documents import (
    GoogleDriveDocumentProjectionReceiptV1,
    GoogleDriveDocumentProjectionService,
)
from fyralis.app.google_drive_grounding import (
    GoogleDriveDocumentGroundingBridge,
    GoogleDriveDocumentGroundingBridgeReceiptV1,
)
from fyralis.app.google_drive_promoted_refresh import GoogleDriveTrackedRefreshReceiptV3
from fyralis.connectors import (
    GoogleDriveInstallationAuthorityV1,
    PostgresGoogleDriveDocumentState,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Clock, Contract, PrincipalContext

ConnectionFactory = Callable[[], Connection[Any]]


class GoogleDriveRefreshReconciliationReceiptV1(Contract):
    schema_version: Literal["google-drive-refresh-reconciliation-receipt-v1"] = (
        "google-drive-refresh-reconciliation-receipt-v1"
    )
    refresh_plan_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    refresh_action_sequence: Annotated[int, Field(ge=0)]
    projection: GoogleDriveDocumentProjectionReceiptV1
    bridge: GoogleDriveDocumentGroundingBridgeReceiptV1


class GoogleDriveRefreshReconciliationService:
    """Project one exact current refresh into guarded, still-unready grounding work."""

    def __init__(
        self,
        connect: ConnectionFactory,
        evidence: EvidenceLedger,
        *,
        current_documents: PostgresGoogleDriveDocumentState,
        clock: Clock | None = None,
    ) -> None:
        self._documents = current_documents
        self._projection = GoogleDriveDocumentProjectionService(evidence)
        self._bridge = GoogleDriveDocumentGroundingBridge(connect, evidence, clock=clock)

    def reconcile(
        self,
        refresh: GoogleDriveTrackedRefreshReceiptV3,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
        command_id: str,
        source_authority_version: int,
    ) -> GoogleDriveRefreshReconciliationReceiptV1:
        value = GoogleDriveTrackedRefreshReceiptV3.model_validate(
            refresh.model_dump(mode="python"), strict=True
        )
        with self._documents.locked_current_adaptation(
            authority, value.file_id, objects=objects
        ) as current:
            if current is None or current[0] != value.selection:
                raise ValueError("Google Drive refresh is not the current document selection")
            _, adaptation = current
            projection = self._projection.project(
                adaptation,
                principal=principal,
                command_id=command_id,
            )
            bridge = self._bridge.bridge(
                adaptation,
                projection,
                authority=authority,
                source_authority_version=source_authority_version,
            )
        return GoogleDriveRefreshReconciliationReceiptV1(
            refresh_plan_digest=value.plan_digest,
            refresh_action_sequence=value.action_sequence,
            projection=projection,
            bridge=bridge,
        )
