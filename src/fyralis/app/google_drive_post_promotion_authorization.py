from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import GoogleDriveInstallationAuthorityV1
from fyralis.foundation import Contract, PrincipalContext, TenantId

from .google_drive_current_authorization import (
    GoogleDriveCurrentDocumentAuthorizationResultV1,
    GoogleDriveCurrentDocumentAuthorizationService,
)
from .google_drive_current_file_acquisition import GoogleDrivePostPromotionFileResultV1
from .google_drive_new_document_authorization import (
    GoogleDriveNewDocumentAuthorizationReceiptV1,
    GoogleDriveNewDocumentAuthorizationService,
)
from .google_drive_new_document_reconciliation import (
    GoogleDriveNewDocumentReconciliationReceiptV1,
)
from .google_drive_newly_visible_document import GoogleDriveNewlyVisibleDocumentReceiptV1
from .google_drive_post_promotion_reconciliation import (
    GoogleDriveCurrentFileReconciliationReceiptV1,
    GoogleDrivePostPromotionReconciliationWorker,
)
from .google_drive_post_promotion_work import PostgresGoogleDrivePostPromotionWork, WorkKind
from .google_drive_promoted_refresh import GoogleDriveTrackedRefreshReceiptV3
from .google_drive_refresh_authorization import (
    GoogleDriveRefreshAuthorizationReceiptV1,
    GoogleDriveRefreshAuthorizationService,
)
from .google_drive_refresh_reconciliation import GoogleDriveRefreshReconciliationReceiptV1

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
AuthorizationOutcome = Literal["parked", "pending_grounding", "authorized"]
Authorization = (
    GoogleDriveRefreshAuthorizationReceiptV1
    | GoogleDriveNewDocumentAuthorizationReceiptV1
    | GoogleDriveCurrentDocumentAuthorizationResultV1
)


class GoogleDrivePostPromotionAuthorizationItemV1(Contract):
    action_sequence: Annotated[int, Field(ge=0)]
    work_kind: WorkKind
    result_digest: Digest
    source_authority_version: Annotated[int, Field(ge=1)]
    outcome: AuthorizationOutcome
    authorization: Authorization | None = None

    @model_validator(mode="after")
    def result_matches_outcome_and_work(self) -> GoogleDrivePostPromotionAuthorizationItemV1:
        if (self.outcome == "authorized") != (self.authorization is not None):
            raise ValueError("Google Drive authorization outcome and receipt do not match")
        if self.authorization is not None:
            if self.authorization.schema_version == (
                "google-drive-current-document-authorization-result-v1"
            ):
                return self
            tracked = (
                self.authorization.schema_version == "google-drive-refresh-authorization-receipt-v1"
            )
            if tracked != (self.work_kind == "refresh_tracked_file"):
                raise ValueError("Google Drive authorization receipt does not match work kind")
        return self


class GoogleDrivePostPromotionAuthorizationRunV1(Contract):
    schema_version: Literal["google-drive-post-promotion-authorization-run-v1"] = (
        "google-drive-post-promotion-authorization-run-v1"
    )
    plan_digest: Digest
    items: tuple[GoogleDrivePostPromotionAuthorizationItemV1, ...]


class GoogleDrivePostPromotionAuthorizationWorker:
    """Authorize completed post-promotion results only after exact grounding finishes."""

    def __init__(
        self,
        *,
        work: PostgresGoogleDrivePostPromotionWork,
        reconciliation: GoogleDrivePostPromotionReconciliationWorker,
        tracked: GoogleDriveRefreshAuthorizationService,
        new_documents: GoogleDriveNewDocumentAuthorizationService,
        current_files: GoogleDriveCurrentDocumentAuthorizationService | None = None,
    ) -> None:
        self._work = work
        self._reconciliation = reconciliation
        self._tracked = tracked
        self._new_documents = new_documents
        self._current_files = current_files

    def authorize_completed(
        self,
        *,
        tenant_id: TenantId,
        plan_digest: str,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
        principal: PrincipalContext,
    ) -> GoogleDrivePostPromotionAuthorizationRunV1:
        reconciled = self._reconciliation.reconcile_completed(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
            authority=authority,
            objects=objects,
            principal=principal,
        )
        completed = self._work.completed_results(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
        )
        completed_identity = tuple(
            (item.action_sequence, item.work_kind, item.result_digest) for item in completed
        )
        reconciled_identity = tuple(
            (item.action_sequence, item.work_kind, item.result_digest) for item in reconciled.items
        )
        if completed_identity != reconciled_identity:
            raise ValueError("Google Drive completed work changed during authorization")

        items: list[GoogleDrivePostPromotionAuthorizationItemV1] = []
        for completion, reconciliation in zip(completed, reconciled.items, strict=True):
            if reconciliation.outcome == "parked":
                items.append(
                    GoogleDrivePostPromotionAuthorizationItemV1(
                        action_sequence=completion.action_sequence,
                        work_kind=completion.work_kind,
                        result_digest=completion.result_digest,
                        source_authority_version=completion.source_authority_version,
                        outcome="parked",
                    )
                )
                continue
            reconciled_result = reconciliation.reconciliation
            if reconciled_result is None:
                raise ValueError("Google Drive completed work has no reconciliation")
            authorization: Authorization | None
            if reconciled_result.schema_version == (
                "google-drive-current-file-reconciliation-receipt-v1"
            ):
                if self._current_files is None:
                    raise ValueError("Google Drive current file authorization is not configured")
                current_reconciliation = (
                    GoogleDriveCurrentFileReconciliationReceiptV1.model_validate(
                        reconciled_result.model_dump(mode="python"), strict=True
                    )
                )
                current_result = GoogleDrivePostPromotionFileResultV1.model_validate(
                    completion.result.model_dump(mode="python"), strict=True
                )
                selection = current_result.acquisition.selection
                if selection is None:
                    raise ValueError("Google Drive current file authorization has no selection")
                if not self._current_files.grounding_complete(
                    current_reconciliation.bridge,
                    tenant_id=authority.tenant_id,
                ):
                    authorization = None
                else:
                    authorization = self._current_files.authorize(
                        selection,
                        current_reconciliation.projection,
                        current_reconciliation.bridge,
                        authority=authority,
                        objects=objects,
                        principal=principal,
                        authority_version=completion.source_authority_version,
                    )
            elif completion.work_kind == "refresh_tracked_file":
                refresh = GoogleDriveTrackedRefreshReceiptV3.model_validate(
                    completion.result.model_dump(mode="python"), strict=True
                )
                tracked_reconciliation = GoogleDriveRefreshReconciliationReceiptV1.model_validate(
                    reconciled_result.model_dump(mode="python"), strict=True
                )
                if not self._tracked.grounding_complete(tracked_reconciliation):
                    authorization = None
                else:
                    authorization = self._tracked.restore(
                        refresh,
                        tracked_reconciliation,
                        authority=authority,
                        objects=objects,
                        principal=principal,
                        authority_version=completion.source_authority_version,
                    )
            else:
                selected = GoogleDriveNewlyVisibleDocumentReceiptV1.model_validate(
                    completion.result.model_dump(mode="python"), strict=True
                )
                new_document_reconciliation = (
                    GoogleDriveNewDocumentReconciliationReceiptV1.model_validate(
                        reconciled_result.model_dump(mode="python"), strict=True
                    )
                )
                if not self._new_documents.grounding_complete(new_document_reconciliation):
                    authorization = None
                else:
                    authorization = self._new_documents.authorize(
                        selected,
                        new_document_reconciliation,
                        authority=authority,
                        objects=objects,
                        principal=principal,
                        authority_version=completion.source_authority_version,
                    )
            items.append(
                GoogleDrivePostPromotionAuthorizationItemV1(
                    action_sequence=completion.action_sequence,
                    work_kind=completion.work_kind,
                    result_digest=completion.result_digest,
                    source_authority_version=completion.source_authority_version,
                    outcome="authorized" if authorization is not None else "pending_grounding",
                    authorization=authorization,
                )
            )
        return GoogleDrivePostPromotionAuthorizationRunV1(
            plan_digest=plan_digest,
            items=tuple(items),
        )
