from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import GoogleDriveInstallationAuthorityV1
from fyralis.foundation import Contract, PrincipalContext, TenantId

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
Reconciliation = (
    GoogleDriveRefreshReconciliationReceiptV1 | GoogleDriveNewDocumentReconciliationReceiptV1
)


class GoogleDrivePostPromotionReconciliationItemV1(Contract):
    action_sequence: Annotated[int, Field(ge=0)]
    work_kind: WorkKind
    result_digest: Digest
    source_authority_version: Annotated[int, Field(ge=1)]
    reconciliation: Reconciliation

    @model_validator(mode="after")
    def reconciliation_matches_work(self) -> GoogleDrivePostPromotionReconciliationItemV1:
        tracked = (
            self.reconciliation.schema_version == "google-drive-refresh-reconciliation-receipt-v1"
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
    ) -> None:
        self._work = work
        self._tracked = tracked
        self._new_documents = new_documents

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
            if completion.work_kind == "refresh_tracked_file":
                tracked_result = GoogleDriveTrackedRefreshReceiptV3.model_validate(
                    completion.result.model_dump(mode="python"), strict=True
                )
                reconciliation: Reconciliation = self._tracked.reconcile(
                    tracked_result,
                    authority=trusted,
                    objects=objects,
                    principal=actor,
                    command_id=command_id,
                    source_authority_version=completion.source_authority_version,
                )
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
            items.append(
                GoogleDrivePostPromotionReconciliationItemV1(
                    action_sequence=completion.action_sequence,
                    work_kind=completion.work_kind,
                    result_digest=completion.result_digest,
                    source_authority_version=completion.source_authority_version,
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
