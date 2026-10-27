from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveRootCustodyReceiptV1,
    GoogleDriveStableRootInventoryV1,
)
from fyralis.foundation import Contract, TenantId

from .google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionService
from .google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from .google_drive_lifecycle_journal import GoogleDriveLifecycleJournal
from .google_drive_tracked_continuation import GoogleDriveTrackedContinuationService
from .google_drive_visibility_loss import GoogleDriveTrackedVisibilityLossService

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Action = Literal[
    "refresh_tracked_file",
    "refresh_selected_root",
    "inspect_file_membership",
    "restrict_tracked_file",
    "restrict_selected_root",
]


class GoogleDriveLifecycleActionRunV1(Contract):
    schema_version: Literal["google-drive-lifecycle-action-run-v1"] = (
        "google-drive-lifecycle-action-run-v1"
    )
    plan_digest: Digest
    outcome: Literal["completed", "idle"]
    action_sequence: Annotated[int, Field(ge=0)] | None = None
    action: Action | None = None

    @model_validator(mode="after")
    def outcome_matches_action(self) -> GoogleDriveLifecycleActionRunV1:
        has_action = self.action_sequence is not None and self.action is not None
        if (self.outcome == "completed") != has_action:
            raise ValueError("Google Drive lifecycle worker outcome is not aligned")
        return self


class GoogleDriveLifecycleActionWorker:
    """Claim and complete one durable Drive lifecycle action without post-plan effects."""

    def __init__(
        self,
        *,
        journal: GoogleDriveLifecycleJournal,
        restrictions: GoogleDriveLifecycleRestrictionService,
        membership: GoogleDriveCustodiedMembershipService,
        tracked: GoogleDriveTrackedContinuationService,
        visibility_loss: GoogleDriveTrackedVisibilityLossService,
    ) -> None:
        self._journal = journal
        self._restrictions = restrictions
        self._membership = membership
        self._tracked = tracked
        self._visibility_loss = visibility_loss

    def run_once(
        self,
        *,
        tenant_id: TenantId,
        plan: GoogleDriveChangePlanV1,
        stable: GoogleDriveStableRootInventoryV1,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        successor_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
        authority_version: int,
        objects: object,
        worker_id: str,
        lease_until: datetime,
    ) -> GoogleDriveLifecycleActionRunV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        if tenant_id != trusted.tenant_id:
            raise ValueError("Google Drive lifecycle worker tenant does not match authority")
        if any(action.action == "refresh_selected_root" for action in value.actions):
            raise ValueError("Google Drive selected-root refresh execution is not implemented")
        plan_digest = _digest(value.model_dump(mode="json"))
        claim = self._journal.claim(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
            worker_id=worker_id,
            lease_until=lease_until,
        )
        if claim is None:
            return GoogleDriveLifecycleActionRunV1(
                plan_digest=plan_digest,
                outcome="idle",
            )

        action = claim.action
        if action.action.startswith("restrict_"):
            receipt = self._restrictions.execute(
                value,
                stable=stable,
                authority=trusted,
                authority_version=authority_version,
            )
            self._journal.complete_restriction(claim, receipt)
        elif action.action == "inspect_file_membership":
            self._membership.resolve_and_complete(
                claim,
                plan=value,
                prior_root_receipt=prior_root_receipt,
                successor_root_receipt=successor_root_receipt,
                authority=trusted,
            )
        elif action.action == "refresh_selected_root":
            raise AssertionError("selected-root refresh was rejected before claim")
        else:
            membership = self._membership.resolve(
                claim,
                plan=value,
                prior_root_receipt=prior_root_receipt,
                successor_root_receipt=successor_root_receipt,
                authority=trusted,
            )
            if membership.resolution.disposition == "remains_visible_in_selected_root":
                self._tracked.restrict_and_complete(
                    claim,
                    plan=value,
                    prior_root_receipt=prior_root_receipt,
                    successor_root_receipt=successor_root_receipt,
                    authority=trusted,
                    authority_version=authority_version,
                    objects=objects,
                )
            else:
                self._visibility_loss.restrict_and_complete(
                    claim,
                    plan=value,
                    prior_root_receipt=prior_root_receipt,
                    successor_root_receipt=successor_root_receipt,
                    authority=trusted,
                    authority_version=authority_version,
                )
        return GoogleDriveLifecycleActionRunV1(
            plan_digest=plan_digest,
            outcome="completed",
            action_sequence=action.change_sequence,
            action=action.action,
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
