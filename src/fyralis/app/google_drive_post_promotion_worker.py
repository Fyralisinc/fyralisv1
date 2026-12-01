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
    GoogleDriveRootCustodyReceiptV1,
    google_drive_authority_digest_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.foundation import Contract, TenantId

from .google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionV1,
    GoogleDrivePostPromotionFileResultV1,
)
from .google_drive_lifecycle_journal import (
    GoogleDriveCustodiedMembershipResultV1,
    GoogleDriveTrackedContinuationResultV1,
)
from .google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from .google_drive_post_promotion_work import PostgresGoogleDrivePostPromotionWork

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
WorkKind = Literal["refresh_tracked_file", "acquire_new_document"]


class GoogleDriveCurrentFilePostPromotionEffect(Protocol):
    def acquire(
        self,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        file_id: str,
        permission_policy: GoogleDrivePermissionPolicyV1,
        observed_at: datetime,
        expected_previous_digest: str | None,
        now: datetime,
    ) -> GoogleDriveCurrentFileAcquisitionV1: ...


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
        current_files: GoogleDriveCurrentFilePostPromotionEffect,
        successors: PostgresGoogleDriveLifecycleSuccessorState,
    ) -> None:
        self._work = work
        self._current_files = current_files
        self._successors = successors

    def run_once(
        self,
        *,
        tenant_id: TenantId,
        plan: GoogleDriveChangePlanV1,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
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

        stage = self._successors.load(tenant_id, plan_digest)
        if stage is None:
            raise ValueError("Google Drive post-promotion successor is not staged")
        root = GoogleDriveRootCustodyReceiptV1.model_validate(
            stage.successor_root_receipt.model_dump(mode="python"), strict=True
        )
        root_digest = _digest(root.model_dump(mode="json"))
        stable = replay_google_drive_root_custody_v1(root, trusted, objects=objects)
        expected_previous_digest: str | None
        if claim.work_kind == "refresh_tracked_file":
            continuation = GoogleDriveTrackedContinuationResultV1.model_validate(
                claim.input.model_dump(mode="python"), strict=True
            )
            membership = continuation.membership
            expected_previous_digest = continuation.prior_document_selection_digest
        else:
            membership = GoogleDriveCustodiedMembershipResultV1.model_validate(
                claim.input.model_dump(mode="python"), strict=True
            )
            expected_previous_digest = None
        resolution = membership.resolution
        action = next(
            (item for item in value.actions if item.change_sequence == claim.action_sequence), None
        )
        expected_action = (
            "refresh_tracked_file"
            if claim.work_kind == "refresh_tracked_file"
            else "inspect_file_membership"
        )
        expected_disposition = (
            "remains_visible_in_selected_root"
            if claim.work_kind == "refresh_tracked_file"
            else "became_visible_in_selected_root"
        )
        issued = next(
            (item for item in stable.inventory.files if item.file_id == claim.file_id), None
        )
        if (
            stage.plan_digest != plan_digest
            or stage.successor_root_receipt_digest != root_digest
            or claim.promotion.plan_digest != plan_digest
            or claim.promotion.successor_root_receipt_digest != root_digest
            or claim.promotion.prior_root_receipt_digest != membership.prior_root_receipt_digest
            or membership.successor_root_receipt_digest != root_digest
            or resolution.plan_digest != plan_digest
            or resolution.action_sequence != claim.action_sequence
            or resolution.file_id != claim.file_id
            or resolution.disposition != expected_disposition
            or resolution.discovered_file is None
            or resolution.discovered_file != issued
            or action is None
            or action.action != expected_action
            or action.file_id != claim.file_id
        ):
            raise ValueError("Google Drive post-promotion claim lineage is invalid")
        acquisition = self._current_files.acquire(
            authority=trusted,
            root_receipt=root,
            file_id=claim.file_id,
            permission_policy=claim.permission_policy,
            observed_at=claim.observed_at,
            expected_previous_digest=expected_previous_digest,
            now=now,
        )
        result = GoogleDrivePostPromotionFileResultV1(
            plan_digest=claim.plan_digest,
            action_sequence=claim.action_sequence,
            file_id=claim.file_id,
            input_digest=claim.input_digest,
            promotion_digest=claim.promotion_digest,
            acquisition=acquisition,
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
