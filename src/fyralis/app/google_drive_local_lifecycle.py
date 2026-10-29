from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRootCustodyReceiptV1,
    GoogleDriveStableRootInventoryV1,
)
from fyralis.foundation import Contract, PrincipalContext, TenantId

from .google_drive_lifecycle_post_promotion import (
    GoogleDriveLifecyclePostPromotionCoordinator,
    GoogleDriveLifecyclePostPromotionRunV1,
)
from .google_drive_post_promotion_authorization import (
    GoogleDrivePostPromotionAuthorizationRunV1,
    GoogleDrivePostPromotionAuthorizationWorker,
)
from .google_drive_post_promotion_worker import (
    GoogleDrivePostPromotionRunV1,
    GoogleDrivePostPromotionWorker,
)
from .grounding import ExactGroundingWorker, GroundingBatchResult


class GoogleDriveLocalGroundingBatchV1(Contract):
    schema_version: Literal["google-drive-local-grounding-batch-v1"] = (
        "google-drive-local-grounding-batch-v1"
    )
    claimed: Annotated[int, Field(ge=0)]
    completed_pending_authorization: Annotated[int, Field(ge=0)]
    identity_parked: Annotated[int, Field(ge=0)]
    quarantined: Annotated[int, Field(ge=0)]
    retryable_failure: Annotated[int, Field(ge=0)]

    @classmethod
    def from_result(cls, result: GroundingBatchResult) -> GoogleDriveLocalGroundingBatchV1:
        return cls(
            claimed=result.claimed,
            completed_pending_authorization=result.completed_pending_authorization,
            identity_parked=result.identity_parked,
            quarantined=result.quarantined,
            retryable_failure=result.retryable_failure,
        )


class GoogleDriveLocalLifecycleRunV1(Contract):
    schema_version: Literal["google-drive-local-lifecycle-run-v1"] = (
        "google-drive-local-lifecycle-run-v1"
    )
    lifecycle: GoogleDriveLifecyclePostPromotionRunV1
    effect: GoogleDrivePostPromotionRunV1
    before_grounding: GoogleDrivePostPromotionAuthorizationRunV1
    grounding: GoogleDriveLocalGroundingBatchV1 | None = None
    authorization: GoogleDrivePostPromotionAuthorizationRunV1

    @model_validator(mode="after")
    def grounding_matches_pending_work(self) -> GoogleDriveLocalLifecycleRunV1:
        plan_digests = {
            self.lifecycle.lifecycle.plan_digest,
            self.effect.plan_digest,
            self.before_grounding.plan_digest,
            self.authorization.plan_digest,
        }
        if len(plan_digests) != 1:
            raise ValueError("Google Drive local lifecycle plan identities do not match")
        was_pending = any(
            item.outcome == "pending_grounding" for item in self.before_grounding.items
        )
        if was_pending != (self.grounding is not None):
            raise ValueError("Google Drive local grounding stage does not match pending work")
        if self.grounding is None and self.authorization != self.before_grounding:
            raise ValueError("Google Drive local authorization changed without grounding")
        return self


class GoogleDriveLocalLifecycleRunner:
    """Advance one bounded local Drive lifecycle slice through shared grounding."""

    def __init__(
        self,
        *,
        lifecycle: GoogleDriveLifecyclePostPromotionCoordinator,
        effects: GoogleDrivePostPromotionWorker,
        grounding: ExactGroundingWorker,
        authorization: GoogleDrivePostPromotionAuthorizationWorker,
    ) -> None:
        self._lifecycle = lifecycle
        self._effects = effects
        self._grounding = grounding
        self._authorization = authorization

    def run_once(
        self,
        *,
        tenant_id: TenantId,
        plan: GoogleDriveChangePlanV1,
        stable: GoogleDriveStableRootInventoryV1,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        lifecycle_authority_version: int,
        post_promotion_authority_version: int,
        objects: object,
        principal: PrincipalContext,
        worker_id: str,
        lease_until: datetime,
        now: datetime,
        grounding_limit: int,
    ) -> GoogleDriveLocalLifecycleRunV1:
        if not worker_id.strip():
            raise ValueError("Google Drive local lifecycle worker ID cannot be blank")
        if grounding_limit < 1:
            raise ValueError("Google Drive local grounding limit must be positive")
        lifecycle = self._lifecycle.run_once(
            tenant_id=tenant_id,
            plan=plan,
            stable=stable,
            prior_root_receipt=prior_root_receipt,
            authority=authority,
            permission_policy=permission_policy,
            lifecycle_authority_version=lifecycle_authority_version,
            post_promotion_authority_version=post_promotion_authority_version,
            objects=objects,
            worker_id=f"{worker_id}:lifecycle",
            lease_until=lease_until,
        )
        effect = self._effects.run_once(
            tenant_id=tenant_id,
            plan=plan,
            authority=authority,
            objects=objects,
            worker_id=f"{worker_id}:effect",
            lease_until=lease_until,
            now=now,
        )
        plan_digest = lifecycle.lifecycle.plan_digest
        before_grounding = self._authorization.authorize_completed(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
            authority=authority,
            objects=objects,
            principal=principal,
        )
        if any(item.outcome == "pending_grounding" for item in before_grounding.items):
            grounding = GoogleDriveLocalGroundingBatchV1.from_result(
                self._grounding.run_batch(
                    worker_id=f"{worker_id}:grounding",
                    limit=grounding_limit,
                    lease_until=lease_until,
                )
            )
            authorization = self._authorization.authorize_completed(
                tenant_id=tenant_id,
                plan_digest=plan_digest,
                authority=authority,
                objects=objects,
                principal=principal,
            )
        else:
            grounding = None
            authorization = before_grounding
        return GoogleDriveLocalLifecycleRunV1(
            lifecycle=lifecycle,
            effect=effect,
            before_grounding=before_grounding,
            grounding=grounding,
            authorization=authorization,
        )
