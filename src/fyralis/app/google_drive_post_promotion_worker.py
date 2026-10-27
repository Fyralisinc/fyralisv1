from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionPolicyV1,
    google_drive_authority_digest_v1,
)
from fyralis.foundation import Contract, TenantId

from .google_drive_lifecycle_journal import (
    GoogleDriveCustodiedMembershipResultV1,
    GoogleDriveTrackedContinuationResultV1,
)
from .google_drive_newly_visible_document import GoogleDriveNewlyVisibleDocumentReceiptV1
from .google_drive_post_promotion_work import PostgresGoogleDrivePostPromotionWork
from .google_drive_promoted_refresh import GoogleDriveTrackedRefreshReceiptV3
from .google_drive_successor_promotion import GoogleDriveLifecycleSuccessorPromotionV1

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
WorkKind = Literal["refresh_tracked_file", "acquire_new_document"]


class GoogleDriveTrackedPostPromotionEffect(Protocol):
    def refresh(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        continuation: GoogleDriveTrackedContinuationResultV1,
        promotion: GoogleDriveLifecycleSuccessorPromotionV1,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        now: datetime,
    ) -> GoogleDriveTrackedRefreshReceiptV3: ...


class GoogleDriveNewDocumentPostPromotionEffect(Protocol):
    def acquire(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        membership: GoogleDriveCustodiedMembershipResultV1,
        promotion: GoogleDriveLifecycleSuccessorPromotionV1,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        now: datetime,
    ) -> GoogleDriveNewlyVisibleDocumentReceiptV1: ...


class GoogleDrivePostPromotionRunV1(Contract):
    schema_version: Literal["google-drive-post-promotion-run-v1"] = (
        "google-drive-post-promotion-run-v1"
    )
    plan_digest: Digest
    outcome: Literal["completed", "idle"]
    action_sequence: Annotated[int, Field(ge=0)] | None = None
    work_kind: WorkKind | None = None
    result_digest: Digest | None = None

    @model_validator(mode="after")
    def outcome_matches_result(self) -> GoogleDrivePostPromotionRunV1:
        details = (self.action_sequence, self.work_kind, self.result_digest)
        if self.outcome == "completed" and any(value is None for value in details):
            raise ValueError("completed Google Drive post-promotion run requires result details")
        if self.outcome == "idle" and any(value is not None for value in details):
            raise ValueError("idle Google Drive post-promotion run cannot carry result details")
        return self


class GoogleDrivePostPromotionWorker:
    """Execute at most one durable, promotion-bound Google Drive document effect."""

    def __init__(
        self,
        *,
        work: PostgresGoogleDrivePostPromotionWork,
        tracked: GoogleDriveTrackedPostPromotionEffect,
        new_documents: GoogleDriveNewDocumentPostPromotionEffect,
    ) -> None:
        self._work = work
        self._tracked = tracked
        self._new_documents = new_documents

    def run_once(
        self,
        *,
        tenant_id: TenantId,
        plan: GoogleDriveChangePlanV1,
        authority: GoogleDriveInstallationAuthorityV1,
        worker_id: str,
        lease_until: datetime,
        now: datetime,
    ) -> GoogleDrivePostPromotionRunV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if now.tzinfo is None:
            raise ValueError("Google Drive post-promotion worker time must be timezone-aware")
        authority_digest = google_drive_authority_digest_v1(trusted)
        if (
            not trusted.enabled
            or trusted.tenant_id != tenant_id
            or value.installation_generation != trusted.installation_generation
            or value.authority_digest != authority_digest
        ):
            raise ValueError("Google Drive post-promotion worker authority is invalid")
        plan_digest = _digest(value.model_dump(mode="json"))
        claim = self._work.claim(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
            worker_id=worker_id,
            lease_until=lease_until,
        )
        if claim is None:
            return GoogleDrivePostPromotionRunV1(plan_digest=plan_digest, outcome="idle")

        result: GoogleDriveTrackedRefreshReceiptV3 | GoogleDriveNewlyVisibleDocumentReceiptV1
        if claim.work_kind == "refresh_tracked_file":
            continuation = GoogleDriveTrackedContinuationResultV1.model_validate(
                claim.input.model_dump(mode="python"), strict=True
            )
            result = self._tracked.refresh(
                value,
                continuation=continuation,
                promotion=claim.promotion,
                authority=trusted,
                permission_policy=claim.permission_policy,
                observed_at=claim.observed_at,
                now=now,
            )
        else:
            membership = GoogleDriveCustodiedMembershipResultV1.model_validate(
                claim.input.model_dump(mode="python"), strict=True
            )
            result = self._new_documents.acquire(
                value,
                membership=membership,
                promotion=claim.promotion,
                authority=trusted,
                permission_policy=claim.permission_policy,
                observed_at=claim.observed_at,
                now=now,
            )
        completion = self._work.complete(claim, result)
        return GoogleDrivePostPromotionRunV1(
            plan_digest=plan_digest,
            outcome="completed",
            action_sequence=completion.action_sequence,
            work_kind=completion.work_kind,
            result_digest=completion.result_digest,
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
