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
    google_drive_authority_digest_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.foundation import Clock, Contract, SystemClock, TenantId

from .google_drive_change_lifecycle import GoogleDriveLifecycleRestrictionService
from .google_drive_custodied_membership import GoogleDriveCustodiedMembershipService
from .google_drive_lifecycle_journal import (
    GoogleDriveLifecycleClaimV1,
    GoogleDriveLifecycleCompletionV1,
    GoogleDriveLifecycleJournal,
    GoogleDriveSelectedRootRefreshResultV1,
)
from .google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from .google_drive_successor_promotion import GoogleDriveLifecycleSuccessorPromotionService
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
        successors: PostgresGoogleDriveLifecycleSuccessorState,
        promotion: GoogleDriveLifecycleSuccessorPromotionService,
        clock: Clock | None = None,
    ) -> None:
        self._journal = journal
        self._restrictions = restrictions
        self._membership = membership
        self._tracked = tracked
        self._visibility_loss = visibility_loss
        self._successors = successors
        self._promotion = promotion
        self._clock = clock or SystemClock()

    def run_once(
        self,
        *,
        tenant_id: TenantId,
        plan: GoogleDriveChangePlanV1,
        stable: GoogleDriveStableRootInventoryV1,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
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
        inventory = GoogleDriveStableRootInventoryV1.model_validate(
            stable.model_dump(mode="python"), strict=True
        )
        prior = GoogleDriveRootCustodyReceiptV1.model_validate(
            prior_root_receipt.model_dump(mode="python"), strict=True
        )
        authority_digest = google_drive_authority_digest_v1(trusted)
        if (
            tenant_id != trusted.tenant_id
            or not trusted.enabled
            or value.authority_digest != authority_digest
            or value.installation_generation != trusted.installation_generation
            or inventory.authority_digest != authority_digest
            or inventory.inventory.authority_digest != authority_digest
            or inventory.inventory.root_file_id != value.root_file_id
            or value.inventory_digest != _digest(inventory.inventory.model_dump(mode="json"))
            or prior.authority_digest != authority_digest
            or prior.tenant_id != trusted.tenant_id
            or prior.source_instance_id != trusted.source_instance_id
            or prior.connector_installation_id != trusted.connector_installation_id
            or prior.installation_generation != trusted.installation_generation
            or prior.root_file_id != value.root_file_id
            or prior.stable_inventory_digest != _digest(inventory.model_dump(mode="json"))
        ):
            raise ValueError("Google Drive lifecycle worker authority does not match exact prior")
        plan_digest = _digest(value.model_dump(mode="json"))
        prior_digest = _digest(prior.model_dump(mode="json"))
        requires_successor = any(
            not action.action.startswith("restrict_") for action in value.actions
        )
        if self._journal.is_complete(tenant_id=tenant_id, plan_digest=plan_digest):
            if requires_successor:
                self._promote_completed(value, prior=prior, authority=trusted)
            return GoogleDriveLifecycleActionRunV1(plan_digest=plan_digest, outcome="idle")
        claim = self._journal.claim(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
            worker_id=worker_id,
            lease_until=lease_until,
            require_successor_stage=True,
        )
        if claim is None:
            if requires_successor and self._journal.is_complete(
                tenant_id=tenant_id, plan_digest=plan_digest
            ):
                self._promote_completed(value, prior=prior, authority=trusted)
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
            completion = self._journal.complete_restriction(claim, receipt)
        else:
            successor_stage = self._successors.load(tenant_id, plan_digest)
            if successor_stage is None or successor_stage.prior_root_receipt_digest != prior_digest:
                raise RuntimeError("Google Drive staged successor disappeared after claim")
            successor_root_receipt = successor_stage.successor_root_receipt
            completion = self._complete_successor_action(
                claim=claim,
                plan=value,
                prior=prior,
                successor=successor_root_receipt,
                successor_digest=successor_stage.successor_root_receipt_digest,
                authority=trusted,
                authority_version=authority_version,
                objects=objects,
            )
        if completion.plan_complete and requires_successor:
            self._promotion.promote(
                value,
                prior_root_receipt=prior,
                authority=trusted,
                now=completion.completed_at,
            )
        return GoogleDriveLifecycleActionRunV1(
            plan_digest=plan_digest,
            outcome="completed",
            action_sequence=action.change_sequence,
            action=action.action,
        )

    def _promote_completed(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        prior: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
    ) -> None:
        promoted_at = self._clock.now()
        if promoted_at.tzinfo is None:
            raise ValueError("Google Drive lifecycle worker clock must be timezone-aware")
        self._promotion.promote(
            plan,
            prior_root_receipt=prior,
            authority=authority,
            now=promoted_at,
        )

    def _complete_successor_action(
        self,
        *,
        claim: GoogleDriveLifecycleClaimV1,
        plan: GoogleDriveChangePlanV1,
        prior: GoogleDriveRootCustodyReceiptV1,
        successor: GoogleDriveRootCustodyReceiptV1,
        successor_digest: str,
        authority: GoogleDriveInstallationAuthorityV1,
        authority_version: int,
        objects: object,
    ) -> GoogleDriveLifecycleCompletionV1:
        action = claim.action
        if action.action == "inspect_file_membership":
            return self._membership.resolve_and_complete(
                claim,
                plan=plan,
                prior_root_receipt=prior,
                successor_root_receipt=successor,
                authority=authority,
            ).completion
        elif action.action == "refresh_selected_root":
            replay_google_drive_root_custody_v1(
                successor,
                authority,
                objects=objects,
            )
            return self._journal.complete_selected_root_refresh(
                claim,
                GoogleDriveSelectedRootRefreshResultV1(
                    plan_digest=_digest(plan.model_dump(mode="json")),
                    action_sequence=action.change_sequence,
                    root_file_id=plan.root_file_id,
                    prior_root_receipt_digest=_digest(prior.model_dump(mode="json")),
                    successor_root_receipt_digest=successor_digest,
                ),
            )
        else:
            membership = self._membership.resolve(
                claim,
                plan=plan,
                prior_root_receipt=prior,
                successor_root_receipt=successor,
                authority=authority,
            )
            if membership.resolution.disposition == "remains_visible_in_selected_root":
                return self._tracked.restrict_and_complete(
                    claim,
                    plan=plan,
                    prior_root_receipt=prior,
                    successor_root_receipt=successor,
                    authority=authority,
                    authority_version=authority_version,
                    objects=objects,
                ).completion
            else:
                return self._visibility_loss.restrict_and_complete(
                    claim,
                    plan=plan,
                    prior_root_receipt=prior,
                    successor_root_receipt=successor,
                    authority=authority,
                    authority_version=authority_version,
                ).completion


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
