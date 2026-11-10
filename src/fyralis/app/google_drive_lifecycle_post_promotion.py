from __future__ import annotations

from datetime import datetime
from typing import Literal

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRootCustodyReceiptV1,
    GoogleDriveStableRootInventoryV1,
)
from fyralis.foundation import Clock, Contract, SystemClock, TenantId

from .google_drive_lifecycle_action_worker import (
    GoogleDriveLifecycleActionRunV1,
    GoogleDriveLifecycleActionWorker,
)
from .google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from .google_drive_post_promotion_work import (
    GoogleDrivePostPromotionPreparationV1,
    PostgresGoogleDrivePostPromotionWork,
)
from .google_drive_successor_promotion import GoogleDriveLifecycleSuccessorPromotionService


class GoogleDriveLifecyclePostPromotionRunV1(Contract):
    schema_version: Literal["google-drive-lifecycle-post-promotion-run-v1"] = (
        "google-drive-lifecycle-post-promotion-run-v1"
    )
    lifecycle: GoogleDriveLifecycleActionRunV1
    preparation: GoogleDrivePostPromotionPreparationV1 | None = None


class GoogleDriveLifecyclePostPromotionCoordinator:
    """Recover post-promotion preparation after ordered lifecycle execution."""

    def __init__(
        self,
        *,
        actions: GoogleDriveLifecycleActionWorker,
        journal: GoogleDriveLifecycleJournal,
        promotion: GoogleDriveLifecycleSuccessorPromotionService,
        work: PostgresGoogleDrivePostPromotionWork,
        clock: Clock | None = None,
    ) -> None:
        self._actions = actions
        self._journal = journal
        self._promotion = promotion
        self._work = work
        self._clock = clock or SystemClock()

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
        worker_id: str,
        lease_until: datetime,
    ) -> GoogleDriveLifecyclePostPromotionRunV1:
        if (
            type(lifecycle_authority_version) is not int
            or type(post_promotion_authority_version) is not int
            or lifecycle_authority_version < 1
            or post_promotion_authority_version <= lifecycle_authority_version
        ):
            raise ValueError(
                "Google Drive post-promotion authority version must follow "
                "lifecycle authority version"
            )
        lifecycle = self._actions.run_once(
            tenant_id=tenant_id,
            plan=plan,
            stable=stable,
            prior_root_receipt=prior_root_receipt,
            authority=authority,
            authority_version=lifecycle_authority_version,
            objects=objects,
            worker_id=worker_id,
            lease_until=lease_until,
        )
        requires_successor = any(
            not action.action.startswith("restrict_") for action in plan.actions
        )
        if not requires_successor or not self._journal.is_complete(
            tenant_id=tenant_id, plan_digest=lifecycle.plan_digest
        ):
            return GoogleDriveLifecyclePostPromotionRunV1(lifecycle=lifecycle)

        now = self._clock.now()
        if now.tzinfo is None:
            raise ValueError("Google Drive lifecycle coordinator clock must be timezone-aware")
        promotion = self._promotion.promote(
            plan,
            prior_root_receipt=prior_root_receipt,
            authority=authority,
            now=now,
        )
        preparation = self._work.prepare(
            plan,
            promotion=promotion,
            authority=authority,
            permission_policy=permission_policy,
            source_authority_version=post_promotion_authority_version,
            objects=objects,
        )
        return GoogleDriveLifecyclePostPromotionRunV1(
            lifecycle=lifecycle,
            preparation=preparation,
        )
