from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from fyralis.connectors import (
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionPolicyV1,
    google_drive_authority_digest_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.foundation import Clock, Contract, SystemClock, TenantId

from .google_drive_current_file_acquisition import GoogleDrivePostPromotionFileResultV1
from .google_drive_lifecycle_journal import (
    GoogleDriveCustodiedMembershipResultV1,
    GoogleDriveLifecycleJournal,
    GoogleDriveTrackedContinuationResultV1,
)
from .google_drive_lifecycle_successor_state import (
    PostgresGoogleDriveLifecycleSuccessorState,
)
from .google_drive_newly_visible_document import GoogleDriveNewlyVisibleDocumentReceiptV1
from .google_drive_promoted_refresh import GoogleDriveTrackedRefreshReceiptV3
from .google_drive_successor_promotion import GoogleDriveLifecycleSuccessorPromotionV1

ConnectionFactory = Callable[[], Connection[Any]]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
WorkKind = Literal["refresh_tracked_file", "acquire_new_document"]
WorkInput = GoogleDriveTrackedContinuationResultV1 | GoogleDriveCustodiedMembershipResultV1
WorkResult = (
    GoogleDriveTrackedRefreshReceiptV3
    | GoogleDriveNewlyVisibleDocumentReceiptV1
    | GoogleDrivePostPromotionFileResultV1
)
Positive = Annotated[int, Field(ge=1)]
_GOOGLE_DOC_MIME_TYPE = "application/vnd.google-apps.document"


class GoogleDrivePostPromotionPreparationV1(Contract):
    schema_version: Literal["google-drive-post-promotion-preparation-v1"] = (
        "google-drive-post-promotion-preparation-v1"
    )
    plan_digest: Digest
    promotion_digest: Digest
    work_count: Annotated[int, Field(ge=0)]


class GoogleDrivePostPromotionClaimV1(Contract):
    schema_version: Literal["google-drive-post-promotion-claim-v1"] = (
        "google-drive-post-promotion-claim-v1"
    )
    tenant_id: TenantId
    plan_digest: Digest
    action_sequence: Annotated[int, Field(ge=0)]
    work_kind: WorkKind
    file_id: str
    input_digest: Digest
    input: WorkInput
    promotion_digest: Digest
    promotion: GoogleDriveLifecycleSuccessorPromotionV1
    observed_at: datetime
    permission_policy_digest: Digest
    permission_policy: GoogleDrivePermissionPolicyV1
    source_authority_version: Positive
    attempt_number: Annotated[int, Field(ge=1)]
    worker_id: Annotated[str, Field(min_length=1)]
    lease_expires_at: datetime

    @model_validator(mode="after")
    def input_matches_work(self) -> GoogleDrivePostPromotionClaimV1:
        schema = self.input.schema_version
        if (self.work_kind == "refresh_tracked_file") != (
            schema == "google-drive-tracked-continuation-result-v1"
        ):
            raise ValueError("Google Drive post-promotion work input does not match kind")
        return self


class GoogleDrivePostPromotionCompletionV1(Contract):
    schema_version: Literal["google-drive-post-promotion-completion-v1"] = (
        "google-drive-post-promotion-completion-v1"
    )
    tenant_id: TenantId
    plan_digest: Digest
    action_sequence: Annotated[int, Field(ge=0)]
    work_kind: WorkKind
    file_id: str
    attempt_number: Annotated[int, Field(ge=1)]
    result_digest: Digest
    result: WorkResult
    source_authority_version: Positive
    completed_at: datetime


class PostgresGoogleDrivePostPromotionWork:
    """Derive and lease only document work justified by a completed promoted plan."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        journal: GoogleDriveLifecycleJournal,
        successors: PostgresGoogleDriveLifecycleSuccessorState,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._journal = journal
        self._successors = successors
        self._clock = clock or SystemClock()

    def prepare(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        promotion: GoogleDriveLifecycleSuccessorPromotionV1,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        source_authority_version: int,
        objects: object,
    ) -> GoogleDrivePostPromotionPreparationV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        promoted = GoogleDriveLifecycleSuccessorPromotionV1.model_validate(
            promotion.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        policy = GoogleDrivePermissionPolicyV1.model_validate(
            permission_policy.model_dump(mode="python"), strict=True
        )
        plan_digest = _digest(value.model_dump(mode="json"))
        promotion_payload = promoted.model_dump(mode="json")
        promotion_digest = _digest(promotion_payload)
        policy_payload = policy.model_dump(mode="json")
        policy_digest = _digest(policy_payload)
        if type(source_authority_version) is not int or source_authority_version < 1:
            raise ValueError("Google Drive post-promotion source authority version is invalid")
        staged = self._successors.load(trusted.tenant_id, plan_digest)
        if staged is None or not trusted.enabled:
            raise ValueError("Google Drive post-promotion authority is invalid")
        authority_digest = google_drive_authority_digest_v1(trusted)
        if (
            policy.authority_digest != authority_digest
            or policy.tenant_id != trusted.tenant_id
            or policy.source_instance_id != trusted.source_instance_id
            or policy.connector_installation_id != trusted.connector_installation_id
            or policy.installation_generation != trusted.installation_generation
        ):
            raise ValueError("Google Drive post-promotion permission policy is invalid")
        root = staged.successor_root_receipt
        if (
            value.authority_digest != root.authority_digest
            or value.installation_generation != trusted.installation_generation
            or root.tenant_id != trusted.tenant_id
            or root.source_instance_id != trusted.source_instance_id
            or root.connector_installation_id != trusted.connector_installation_id
            or root.installation_generation != trusted.installation_generation
            or root.root_file_id != value.root_file_id
        ):
            raise ValueError("Google Drive post-promotion authority is invalid")
        replay_google_drive_root_custody_v1(
            root,
            trusted,
            objects=objects,
        )
        if (
            promoted.plan_digest != plan_digest
            or promoted.prior_root_receipt_digest != staged.prior_root_receipt_digest
            or promoted.successor_root_receipt_digest != staged.successor_root_receipt_digest
            or promoted.successor_stable_inventory_digest != root.stable_inventory_digest
        ):
            raise ValueError("Google Drive post-promotion promotion lineage is invalid")
        payloads = self._journal.completed_result_payloads(
            tenant_id=trusted.tenant_id,
            plan_digest=plan_digest,
        )
        expected = tuple(
            item
            for payload in payloads
            if (item := _work_from_payload(payload, promoted)) is not None
        )
        observed_at = self._clock.now()
        if observed_at.tzinfo is None:
            raise ValueError("Google Drive post-promotion clock must be timezone-aware")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT receipt_digest
                FROM connector_runtime.current_google_drive_root_custody
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND root_file_id=%s
                FOR SHARE
                """,
                (
                    str(trusted.tenant_id),
                    str(trusted.source_instance_id),
                    trusted.connector_installation_id,
                    value.root_file_id,
                ),
            )
            current = cursor.fetchone()
            if current is None or current["receipt_digest"] != staged.successor_root_receipt_digest:
                raise ValueError("Google Drive post-promotion successor is not current")
            for kind, action_sequence, file_id, input_value in expected:
                input_payload = input_value.model_dump(mode="json")
                cursor.execute(
                    """
                    INSERT INTO connector_runtime.google_drive_post_promotion_work (
                        tenant_id, plan_digest, change_sequence, work_kind, file_id,
                        input_digest, input_payload,
                        promotion_digest, promotion_payload, observed_at, work_state,
                        permission_policy_digest, permission_policy_payload,
                        source_authority_version
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PENDING', %s, %s, %s)
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        str(trusted.tenant_id),
                        plan_digest,
                        action_sequence,
                        kind,
                        file_id,
                        _digest(input_payload),
                        Jsonb(input_payload),
                        promotion_digest,
                        Jsonb(promotion_payload),
                        observed_at,
                        policy_digest,
                        Jsonb(policy_payload),
                        source_authority_version,
                    ),
                )
            cursor.execute(
                """
                SELECT change_sequence, work_kind, file_id, input_payload, promotion_payload,
                       permission_policy_digest, permission_policy_payload,
                       source_authority_version
                FROM connector_runtime.google_drive_post_promotion_work
                WHERE tenant_id=%s AND plan_digest=%s
                ORDER BY change_sequence
                """,
                (str(trusted.tenant_id), plan_digest),
            )
            stored = cursor.fetchall()
        expected_identity = [
            (
                action_sequence,
                kind,
                file_id,
                input_value.model_dump(mode="json"),
                promotion_payload,
                policy_digest,
                policy_payload,
                source_authority_version,
            )
            for kind, action_sequence, file_id, input_value in expected
        ]
        if [
            (
                row["change_sequence"],
                row["work_kind"],
                row["file_id"],
                row["input_payload"],
                row["promotion_payload"],
                row["permission_policy_digest"],
                row["permission_policy_payload"],
                row["source_authority_version"],
            )
            for row in stored
        ] != expected_identity:
            raise ValueError("Google Drive post-promotion work identity collided")
        return GoogleDrivePostPromotionPreparationV1(
            plan_digest=plan_digest,
            promotion_digest=promotion_digest,
            work_count=len(expected),
        )

    def claim(
        self,
        *,
        tenant_id: TenantId,
        plan_digest: str,
        worker_id: str,
        lease_until: datetime,
    ) -> GoogleDrivePostPromotionClaimV1 | None:
        if not worker_id or worker_id != worker_id.strip():
            raise ValueError("Google Drive post-promotion worker identity is malformed")
        now = self._clock.now()
        if now.tzinfo is None or lease_until.tzinfo is None or lease_until <= now:
            raise ValueError("Google Drive post-promotion lease must end after current time")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT *
                FROM connector_runtime.google_drive_post_promotion_work
                WHERE tenant_id=%s AND plan_digest=%s AND work_state <> 'COMPLETE'
                ORDER BY change_sequence
                LIMIT 1
                FOR UPDATE SKIP LOCKED
                """,
                (str(tenant_id), plan_digest),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            if row["work_state"] == "LEASED" and row["lease_expires_at"] > now:
                return None
            attempt = row["attempt_number"] + 1
            claimed = _claim_from_row(
                row,
                tenant_id=tenant_id,
                attempt_number=attempt,
                worker_id=worker_id,
                lease_until=lease_until,
            )
            cursor.execute(
                """
                UPDATE connector_runtime.google_drive_post_promotion_work
                SET work_state='LEASED', attempt_number=%s, lease_owner=%s, lease_expires_at=%s
                WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                """,
                (
                    attempt,
                    worker_id,
                    lease_until,
                    str(tenant_id),
                    plan_digest,
                    row["change_sequence"],
                ),
            )
        return claimed

    def complete(
        self,
        claim: GoogleDrivePostPromotionClaimV1,
        result: WorkResult,
    ) -> GoogleDrivePostPromotionCompletionV1:
        leased = GoogleDrivePostPromotionClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        value = _validate_result(result, leased)
        payload = value.model_dump(mode="json")
        result_digest = _digest(payload)
        now = self._clock.now()
        if now.tzinfo is None:
            raise ValueError("Google Drive post-promotion clock must be timezone-aware")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT work_state, attempt_number, lease_owner, lease_expires_at,
                       result_digest, result_payload, completed_at
                FROM connector_runtime.google_drive_post_promotion_work
                WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                FOR UPDATE
                """,
                (str(leased.tenant_id), leased.plan_digest, leased.action_sequence),
            )
            row = cursor.fetchone()
            if row is None or row["attempt_number"] != leased.attempt_number:
                raise ValueError("Google Drive post-promotion lease is no longer current")
            if row["work_state"] == "COMPLETE":
                if row["result_digest"] != result_digest or row["result_payload"] != payload:
                    raise ValueError("Google Drive post-promotion result collided")
                completed_at = row["completed_at"]
            else:
                if (
                    row["work_state"] != "LEASED"
                    or row["lease_owner"] != leased.worker_id
                    or row["lease_expires_at"] != leased.lease_expires_at
                    or row["lease_expires_at"] <= now
                ):
                    raise ValueError("Google Drive post-promotion lease is no longer current")
                completed_at = now
                cursor.execute(
                    """
                    UPDATE connector_runtime.google_drive_post_promotion_work
                    SET work_state='COMPLETE', lease_owner=NULL, lease_expires_at=NULL,
                        result_digest=%s, result_payload=%s, completed_at=%s
                    WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                    """,
                    (
                        result_digest,
                        Jsonb(payload),
                        completed_at,
                        str(leased.tenant_id),
                        leased.plan_digest,
                        leased.action_sequence,
                    ),
                )
        return GoogleDrivePostPromotionCompletionV1(
            tenant_id=leased.tenant_id,
            plan_digest=leased.plan_digest,
            action_sequence=leased.action_sequence,
            work_kind=leased.work_kind,
            file_id=leased.file_id,
            attempt_number=leased.attempt_number,
            result_digest=result_digest,
            result=value,
            source_authority_version=leased.source_authority_version,
            completed_at=completed_at,
        )

    def completed_results(
        self,
        *,
        tenant_id: TenantId,
        plan_digest: str,
    ) -> tuple[GoogleDrivePostPromotionCompletionV1, ...]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT *
                FROM connector_runtime.google_drive_post_promotion_work
                WHERE tenant_id=%s AND plan_digest=%s AND work_state='COMPLETE'
                ORDER BY change_sequence
                """,
                (str(tenant_id), plan_digest),
            )
            rows = cursor.fetchall()
        return tuple(_completion_from_row(row, tenant_id=tenant_id) for row in rows)


def _work_from_payload(
    payload: dict[str, object],
    promotion: GoogleDriveLifecycleSuccessorPromotionV1,
) -> tuple[WorkKind, int, str, WorkInput] | None:
    schema = payload.get("schema_version")
    if schema == "google-drive-tracked-continuation-result-v1":
        tracked = GoogleDriveTrackedContinuationResultV1.model_validate(payload, strict=True)
        resolution = tracked.membership.resolution
        if (
            resolution.plan_digest != promotion.plan_digest
            or tracked.membership.prior_root_receipt_digest != promotion.prior_root_receipt_digest
            or tracked.membership.successor_root_receipt_digest
            != promotion.successor_root_receipt_digest
        ):
            raise ValueError("Google Drive post-promotion action lineage is invalid")
        return "refresh_tracked_file", resolution.action_sequence, resolution.file_id, tracked
    if schema == "google-drive-custodied-membership-result-v1":
        membership = GoogleDriveCustodiedMembershipResultV1.model_validate(payload, strict=True)
        resolution = membership.resolution
        discovered = resolution.discovered_file
        if (
            resolution.disposition != "became_visible_in_selected_root"
            or discovered is None
            or discovered.mime_type != _GOOGLE_DOC_MIME_TYPE
        ):
            return None
        if (
            resolution.plan_digest != promotion.plan_digest
            or membership.prior_root_receipt_digest != promotion.prior_root_receipt_digest
            or membership.successor_root_receipt_digest != promotion.successor_root_receipt_digest
        ):
            raise ValueError("Google Drive post-promotion action lineage is invalid")
        return "acquire_new_document", resolution.action_sequence, resolution.file_id, membership
    return None


def _claim_from_row(
    row: dict[str, object],
    *,
    tenant_id: TenantId,
    attempt_number: int,
    worker_id: str,
    lease_until: datetime,
) -> GoogleDrivePostPromotionClaimV1:
    kind = row["work_kind"]
    input_payload = row["input_payload"]
    if kind == "refresh_tracked_file":
        input_value: WorkInput = GoogleDriveTrackedContinuationResultV1.model_validate(
            input_payload, strict=True
        )
    else:
        input_value = GoogleDriveCustodiedMembershipResultV1.model_validate(
            input_payload, strict=True
        )
    promotion = GoogleDriveLifecycleSuccessorPromotionV1.model_validate(
        row["promotion_payload"], strict=True
    )
    policy = GoogleDrivePermissionPolicyV1.model_validate_json(
        json.dumps(row["permission_policy_payload"]), strict=True
    )
    if (
        _digest(input_value.model_dump(mode="json")) != row["input_digest"]
        or _digest(promotion.model_dump(mode="json")) != row["promotion_digest"]
        or _digest(policy.model_dump(mode="json")) != row["permission_policy_digest"]
    ):
        raise ValueError("Google Drive post-promotion persisted lineage is invalid")
    return GoogleDrivePostPromotionClaimV1.model_validate(
        {
            "tenant_id": tenant_id,
            "plan_digest": row["plan_digest"],
            "action_sequence": row["change_sequence"],
            "work_kind": kind,
            "file_id": row["file_id"],
            "input_digest": row["input_digest"],
            "input": input_value,
            "promotion_digest": row["promotion_digest"],
            "promotion": promotion,
            "observed_at": row["observed_at"],
            "permission_policy_digest": row["permission_policy_digest"],
            "permission_policy": policy,
            "source_authority_version": row["source_authority_version"],
            "attempt_number": attempt_number,
            "worker_id": worker_id,
            "lease_expires_at": lease_until,
        },
        strict=True,
    )


def _validate_result(result: WorkResult, claim: GoogleDrivePostPromotionClaimV1) -> WorkResult:
    if type(result) is GoogleDrivePostPromotionFileResultV1:
        unified = GoogleDrivePostPromotionFileResultV1.model_validate(
            result.model_dump(mode="python"), strict=True
        )
        value: WorkResult = unified
        input_digest = unified.input_digest
    elif claim.work_kind == "refresh_tracked_file":
        tracked = GoogleDriveTrackedRefreshReceiptV3.model_validate(
            result.model_dump(mode="python"), strict=True
        )
        value = tracked
        input_digest = tracked.continuation_result_digest
    else:
        selected = GoogleDriveNewlyVisibleDocumentReceiptV1.model_validate(
            result.model_dump(mode="python"), strict=True
        )
        value = selected
        input_digest = selected.membership_result_digest
    if (
        value.plan_digest != claim.plan_digest
        or value.action_sequence != claim.action_sequence
        or value.file_id != claim.file_id
        or input_digest != claim.input_digest
        or value.promotion_digest != claim.promotion_digest
    ):
        raise ValueError("Google Drive post-promotion result does not match claim")
    return value


def _completion_from_row(
    row: dict[str, object], *, tenant_id: TenantId
) -> GoogleDrivePostPromotionCompletionV1:
    payload = row["result_payload"]
    if isinstance(payload, dict) and payload.get("schema_version") == (
        "google-drive-post-promotion-file-result-v1"
    ):
        result: WorkResult = GoogleDrivePostPromotionFileResultV1.model_validate_json(
            json.dumps(payload), strict=True
        )
    elif row["work_kind"] == "refresh_tracked_file":
        result = GoogleDriveTrackedRefreshReceiptV3.model_validate_json(
            json.dumps(payload), strict=True
        )
    else:
        result = GoogleDriveNewlyVisibleDocumentReceiptV1.model_validate_json(
            json.dumps(payload), strict=True
        )
    if _digest(result.model_dump(mode="json")) != row["result_digest"]:
        raise ValueError("Google Drive post-promotion persisted result is invalid")
    return GoogleDrivePostPromotionCompletionV1.model_validate(
        {
            "tenant_id": tenant_id,
            "plan_digest": row["plan_digest"],
            "action_sequence": row["change_sequence"],
            "work_kind": row["work_kind"],
            "file_id": row["file_id"],
            "attempt_number": row["attempt_number"],
            "result_digest": row["result_digest"],
            "result": result,
            "source_authority_version": row["source_authority_version"],
            "completed_at": row["completed_at"],
        },
        strict=True,
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
