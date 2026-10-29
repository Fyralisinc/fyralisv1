from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Annotated, Any, Literal

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveInstallationAuthorityV1,
    PostgresGoogleDriveDocumentState,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import Clock, Contract, PrincipalContext, TenantId

from .google_drive_current_file_acquisition import GoogleDrivePostPromotionFileResultV1
from .google_drive_documents import (
    GoogleDriveDocumentProjectionReceiptV1,
    GoogleDriveDocumentProjectionService,
)
from .google_drive_grounding import (
    GoogleDriveDocumentGroundingBridge,
    GoogleDriveDocumentGroundingBridgeReceiptV1,
)
from .google_drive_new_document_reconciliation import (
    GoogleDriveNewDocumentReconciliationReceiptV1,
    GoogleDriveNewDocumentReconciliationService,
)
from .google_drive_newly_visible_document import GoogleDriveNewlyVisibleDocumentReceiptV1
from .google_drive_post_promotion_work import (
    PostgresGoogleDrivePostPromotionWork,
    WorkKind,
)
from .google_drive_promoted_refresh import GoogleDriveTrackedRefreshReceiptV3
from .google_drive_refresh_reconciliation import (
    GoogleDriveRefreshReconciliationReceiptV1,
    GoogleDriveRefreshReconciliationService,
)

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
ConnectionFactory = Callable[[], Connection[Any]]


class GoogleDriveCurrentFileReconciliationReceiptV1(Contract):
    schema_version: Literal["google-drive-current-file-reconciliation-receipt-v1"] = (
        "google-drive-current-file-reconciliation-receipt-v1"
    )
    plan_digest: Digest
    action_sequence: Annotated[int, Field(ge=0)]
    selection_digest: Digest
    projection: GoogleDriveDocumentProjectionReceiptV1
    bridge: GoogleDriveDocumentGroundingBridgeReceiptV1


class GoogleDriveCurrentFileReconciliationService:
    """Project one unified selected acquisition into guarded grounding work."""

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
        result: GoogleDrivePostPromotionFileResultV1,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
        command_id: str,
        source_authority_version: int,
    ) -> GoogleDriveCurrentFileReconciliationReceiptV1:
        value = GoogleDrivePostPromotionFileResultV1.model_validate(
            result.model_dump(mode="python"), strict=True
        )
        acquisition = value.acquisition
        if acquisition.outcome != "selected" or acquisition.selection is None:
            raise ValueError("Google Drive current file reconciliation requires a selection")
        with self._documents.locked_current_selection_adaptation(
            authority, value.file_id, objects=objects
        ) as current:
            if current is None or current[0] != acquisition.selection:
                raise ValueError("Google Drive acquisition is not the current file selection")
            selection, adaptation = current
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
        return GoogleDriveCurrentFileReconciliationReceiptV1(
            plan_digest=value.plan_digest,
            action_sequence=value.action_sequence,
            selection_digest=selection.selection_digest,
            projection=projection,
            bridge=bridge,
        )


Reconciliation = (
    GoogleDriveRefreshReconciliationReceiptV1
    | GoogleDriveNewDocumentReconciliationReceiptV1
    | GoogleDriveCurrentFileReconciliationReceiptV1
)


class GoogleDrivePostPromotionReconciliationItemV1(Contract):
    action_sequence: Annotated[int, Field(ge=0)]
    work_kind: WorkKind
    result_digest: Digest
    source_authority_version: Annotated[int, Field(ge=1)]
    outcome: Literal["parked", "pending_grounding"]
    reconciliation: Reconciliation | None = None

    @model_validator(mode="after")
    def reconciliation_matches_work(self) -> GoogleDrivePostPromotionReconciliationItemV1:
        if (self.outcome == "pending_grounding") != (self.reconciliation is not None):
            raise ValueError("Google Drive reconciliation does not match outcome")
        if self.reconciliation is not None and self.reconciliation.schema_version != (
            "google-drive-current-file-reconciliation-receipt-v1"
        ):
            tracked = self.reconciliation.schema_version == (
                "google-drive-refresh-reconciliation-receipt-v1"
            )
            if tracked != (self.work_kind == "refresh_tracked_file"):
                raise ValueError("Google Drive reconciliation does not match work kind")
        return self


class GoogleDrivePostPromotionReconciliationRunV1(Contract):
    schema_version: Literal["google-drive-post-promotion-reconciliation-run-v1"] = (
        "google-drive-post-promotion-reconciliation-run-v1"
    )
    plan_digest: Digest
    items: tuple[GoogleDrivePostPromotionReconciliationItemV1, ...]


class GoogleDrivePostPromotionReconciliationWorker:
    """Replay completed acquisition results into guarded pending-grounding work."""

    def __init__(
        self,
        *,
        work: PostgresGoogleDrivePostPromotionWork,
        tracked: GoogleDriveRefreshReconciliationService,
        new_documents: GoogleDriveNewDocumentReconciliationService,
        current_files: GoogleDriveCurrentFileReconciliationService | None = None,
    ) -> None:
        self._work = work
        self._tracked = tracked
        self._new_documents = new_documents
        self._current_files = current_files

    def reconcile_completed(
        self,
        *,
        tenant_id: TenantId,
        plan_digest: str,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
    ) -> GoogleDrivePostPromotionReconciliationRunV1:
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        actor = PrincipalContext.model_validate(principal.model_dump(mode="python"), strict=True)
        if not trusted.enabled or trusted.tenant_id != tenant_id or actor.tenant_id != tenant_id:
            raise ValueError("Google Drive reconciliation authority is invalid")
        completed = self._work.completed_results(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
        )
        items: list[GoogleDrivePostPromotionReconciliationItemV1] = []
        for completion in completed:
            command_id = _command_id(trusted, completion.action_sequence, completion.result_digest)
            outcome: Literal["parked", "pending_grounding"]
            reconciliation: Reconciliation | None
            if type(completion.result) is GoogleDrivePostPromotionFileResultV1:
                current_result = GoogleDrivePostPromotionFileResultV1.model_validate(
                    completion.result.model_dump(mode="python"), strict=True
                )
                if current_result.acquisition.outcome == "parked":
                    reconciliation = None
                    outcome = "parked"
                else:
                    if self._current_files is None:
                        raise ValueError(
                            "Google Drive current file reconciliation is not configured"
                        )
                    reconciliation = self._current_files.reconcile(
                        current_result,
                        authority=trusted,
                        objects=objects,
                        principal=actor,
                        command_id=command_id,
                        source_authority_version=completion.source_authority_version,
                    )
                    outcome = "pending_grounding"
            elif completion.work_kind == "refresh_tracked_file":
                tracked_result = GoogleDriveTrackedRefreshReceiptV3.model_validate(
                    completion.result.model_dump(mode="python"), strict=True
                )
                reconciliation = self._tracked.reconcile(
                    tracked_result,
                    authority=trusted,
                    objects=objects,
                    principal=actor,
                    command_id=command_id,
                    source_authority_version=completion.source_authority_version,
                )
                outcome = "pending_grounding"
            else:
                new_document_result = GoogleDriveNewlyVisibleDocumentReceiptV1.model_validate(
                    completion.result.model_dump(mode="python"), strict=True
                )
                reconciliation = self._new_documents.reconcile(
                    new_document_result,
                    authority=trusted,
                    objects=objects,
                    principal=actor,
                    command_id=command_id,
                    source_authority_version=completion.source_authority_version,
                )
                outcome = "pending_grounding"
            items.append(
                GoogleDrivePostPromotionReconciliationItemV1(
                    action_sequence=completion.action_sequence,
                    work_kind=completion.work_kind,
                    result_digest=completion.result_digest,
                    source_authority_version=completion.source_authority_version,
                    outcome=outcome,
                    reconciliation=reconciliation,
                )
            )
        return GoogleDrivePostPromotionReconciliationRunV1(
            plan_digest=plan_digest,
            items=tuple(items),
        )


def _command_id(
    authority: GoogleDriveInstallationAuthorityV1,
    action_sequence: int,
    result_digest: str,
) -> str:
    payload = (
        str(authority.tenant_id),
        str(authority.source_instance_id),
        authority.connector_installation_id,
        authority.installation_generation,
        action_sequence,
        result_digest,
    )
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode()
    ).hexdigest()
    return f"google-drive-post-promotion-reconciliation-v1:{digest}"
