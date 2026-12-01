from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field

from fyralis.connectors import (
    GoogleDriveAcquisitionError,
    GoogleDriveChangePlanV1,
    GoogleDriveInstallationAuthorityV1,
    GoogleDriveLifecycleActionV1,
    GoogleDriveMembershipResolutionV1,
    GoogleDriveStableRootInventoryV1,
    google_drive_authority_digest_v1,
    google_drive_stable_inventory_digest_v1,
)
from fyralis.foundation import Clock, Contract, SourceInstanceId, SystemClock, TenantId

from .google_drive_change_lifecycle import (
    GoogleDriveLifecycleRestrictionReceiptV1,
    GoogleDriveVisibilityLossRestrictionReceiptV1,
)
from .google_drive_tracked_refresh import (
    GoogleDriveRefreshRestrictionReceiptV1,
)

ConnectionFactory = Callable[[], Connection[Any]]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveLifecycleAdmissionV1(Contract):
    schema_version: Literal["google-drive-lifecycle-admission-v1"] = (
        "google-drive-lifecycle-admission-v1"
    )
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: str
    installation_generation: Annotated[int, Field(ge=1)]
    root_file_id: str
    plan_digest: Digest
    action_count: Annotated[int, Field(ge=0)]
    admitted_at: datetime


class GoogleDriveLifecycleClaimV1(Contract):
    schema_version: Literal["google-drive-lifecycle-claim-v1"] = "google-drive-lifecycle-claim-v1"
    tenant_id: TenantId
    plan_digest: Digest
    action: GoogleDriveLifecycleActionV1
    attempt_number: Annotated[int, Field(ge=1)]
    worker_id: Annotated[str, Field(min_length=1)]
    lease_expires_at: datetime


class GoogleDriveLifecycleCompletionV1(Contract):
    schema_version: Literal["google-drive-lifecycle-completion-v1"] = (
        "google-drive-lifecycle-completion-v1"
    )
    tenant_id: TenantId
    plan_digest: Digest
    change_sequence: Annotated[int, Field(ge=0)]
    attempt_number: Annotated[int, Field(ge=1)]
    result_schema_version: Annotated[str, Field(min_length=1)]
    result_digest: Digest
    completed_at: datetime
    plan_complete: bool


class GoogleDriveCustodiedMembershipResultV1(Contract):
    schema_version: Literal["google-drive-custodied-membership-result-v1"] = (
        "google-drive-custodied-membership-result-v1"
    )
    resolution: GoogleDriveMembershipResolutionV1
    prior_root_receipt_digest: Digest
    successor_root_receipt_digest: Digest


class GoogleDriveSelectedRootRefreshResultV1(Contract):
    schema_version: Literal["google-drive-selected-root-refresh-result-v1"] = (
        "google-drive-selected-root-refresh-result-v1"
    )
    plan_digest: Digest
    action_sequence: Annotated[int, Field(ge=0)]
    root_file_id: str
    prior_root_receipt_digest: Digest
    successor_root_receipt_digest: Digest


class GoogleDriveVisibilityLossCompletionResultV1(Contract):
    schema_version: Literal["google-drive-visibility-loss-completion-result-v1"] = (
        "google-drive-visibility-loss-completion-result-v1"
    )
    membership: GoogleDriveCustodiedMembershipResultV1
    restriction: GoogleDriveVisibilityLossRestrictionReceiptV1


class GoogleDriveTrackedContinuationResultV1(Contract):
    schema_version: Literal["google-drive-tracked-continuation-result-v1"] = (
        "google-drive-tracked-continuation-result-v1"
    )
    membership: GoogleDriveCustodiedMembershipResultV1
    restriction: GoogleDriveRefreshRestrictionReceiptV1
    prior_document_selection_digest: Digest


class GoogleDriveLifecycleJournal:
    """Durably schedule trusted Drive actions without executing provider behavior."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def admit(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        stable: GoogleDriveStableRootInventoryV1,
        authority: GoogleDriveInstallationAuthorityV1,
    ) -> GoogleDriveLifecycleAdmissionV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        inventory = GoogleDriveStableRootInventoryV1.model_validate(
            stable.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        stable_digest = google_drive_stable_inventory_digest_v1(inventory)
        _validate_exact_inventory(value, inventory, trusted)
        payload = value.model_dump(mode="json")
        plan_digest = _digest(payload)
        now = self._clock.now()
        if now.tzinfo is None:
            raise ValueError("Google Drive lifecycle clock must be timezone-aware")
        key = (
            str(trusted.tenant_id),
            str(trusted.source_instance_id),
            trusted.connector_installation_id,
        )
        state = "COMPLETE" if not value.actions else "ACTIVE"
        completed_at = now if not value.actions else None
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT i.installation_generation, i.source_type, i.authority_digest, i.enabled,
                       h.stable_inventory_digest
                FROM connector_runtime.ingestion_installations AS i
                JOIN connector_runtime.current_google_drive_root_custody AS h
                  USING (tenant_id, source_instance_id, connector_installation_id)
                WHERE i.tenant_id=%s AND i.source_instance_id=%s
                  AND i.connector_installation_id=%s AND h.root_file_id=%s
                FOR UPDATE OF i, h
                """,
                (*key, value.root_file_id),
            )
            current = cursor.fetchone()
            if current is None or (
                current["installation_generation"] != trusted.installation_generation
                or current["source_type"] != "google_drive"
                or current["authority_digest"] != google_drive_authority_digest_v1(trusted)
                or current["enabled"] is not True
                or current["stable_inventory_digest"] != stable_digest
            ):
                raise ValueError(
                    "Google Drive lifecycle authority does not match exact current inventory"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.google_drive_lifecycle_plans (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, root_file_id, stable_inventory_digest,
                    inventory_digest, change_page_digest, plan_digest, plan_payload,
                    action_count, plan_state, admitted_at, completed_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    *key,
                    trusted.installation_generation,
                    value.root_file_id,
                    stable_digest,
                    value.inventory_digest,
                    value.change_page_digest,
                    plan_digest,
                    Jsonb(payload),
                    len(value.actions),
                    state,
                    now,
                    completed_at,
                ),
            )
            for action in value.actions:
                cursor.execute(
                    """
                    INSERT INTO connector_runtime.google_drive_lifecycle_actions (
                        tenant_id, plan_digest, change_sequence, action_priority,
                        action_payload, action_state
                    ) VALUES (%s, %s, %s, %s, %s, 'PENDING')
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        str(trusted.tenant_id),
                        plan_digest,
                        action.change_sequence,
                        0 if action.action.startswith("restrict_") else 1,
                        Jsonb(action.model_dump(mode="json")),
                    ),
                )
            cursor.execute(
                """
                SELECT source_instance_id, connector_installation_id,
                       installation_generation, root_file_id, plan_payload,
                       action_count, admitted_at
                FROM connector_runtime.google_drive_lifecycle_plans
                WHERE tenant_id=%s AND plan_digest=%s
                """,
                (str(trusted.tenant_id), plan_digest),
            )
            stored = cursor.fetchone()
            if stored is None or stored["plan_payload"] != payload:
                raise GoogleDriveAcquisitionError("Google Drive lifecycle plan identity collided")
            cursor.execute(
                """
                SELECT change_sequence, action_priority, action_payload
                FROM connector_runtime.google_drive_lifecycle_actions
                WHERE tenant_id=%s AND plan_digest=%s
                ORDER BY change_sequence
                """,
                (str(trusted.tenant_id), plan_digest),
            )
            stored_actions = cursor.fetchall()
            expected_actions = [
                (
                    action.change_sequence,
                    0 if action.action.startswith("restrict_") else 1,
                    action.model_dump(mode="json"),
                )
                for action in value.actions
            ]
            if [
                (row["change_sequence"], row["action_priority"], row["action_payload"])
                for row in stored_actions
            ] != expected_actions:
                raise GoogleDriveAcquisitionError("Google Drive lifecycle action identity collided")
        return GoogleDriveLifecycleAdmissionV1(
            tenant_id=trusted.tenant_id,
            source_instance_id=stored["source_instance_id"],
            connector_installation_id=stored["connector_installation_id"],
            installation_generation=stored["installation_generation"],
            root_file_id=stored["root_file_id"],
            plan_digest=plan_digest,
            action_count=stored["action_count"],
            admitted_at=stored["admitted_at"],
        )

    def claim(
        self,
        *,
        tenant_id: TenantId,
        plan_digest: str,
        worker_id: str,
        lease_until: datetime,
        require_successor_stage: bool = False,
    ) -> GoogleDriveLifecycleClaimV1 | None:
        if not worker_id or worker_id != worker_id.strip():
            raise ValueError("Google Drive lifecycle worker identity is malformed")
        now = self._clock.now()
        if now.tzinfo is None or lease_until.tzinfo is None or lease_until <= now:
            raise ValueError("Google Drive lifecycle lease must end after the current time")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT plan_state, installation_generation, stable_inventory_digest,
                       source_instance_id, connector_installation_id, root_file_id
                FROM connector_runtime.google_drive_lifecycle_plans
                WHERE tenant_id=%s AND plan_digest=%s
                FOR UPDATE
                """,
                (str(tenant_id), plan_digest),
            )
            plan = cursor.fetchone()
            if plan is None:
                raise ValueError("Google Drive lifecycle plan is unknown")
            if plan["plan_state"] == "COMPLETE":
                return None
            cursor.execute(
                """
                SELECT change_sequence, action_payload, action_state, attempt_number,
                       lease_owner, lease_expires_at
                FROM connector_runtime.google_drive_lifecycle_actions
                WHERE tenant_id=%s AND plan_digest=%s AND action_state <> 'COMPLETE'
                ORDER BY action_priority, change_sequence
                LIMIT 1
                FOR UPDATE
                """,
                (str(tenant_id), plan_digest),
            )
            action = cursor.fetchone()
            if action is None:
                raise RuntimeError("Google Drive lifecycle plan state is inconsistent")
            if action["action_state"] == "LEASED" and action["lease_expires_at"] > now:
                return None
            _assert_plan_current(cursor, str(tenant_id), plan)
            parsed_action = GoogleDriveLifecycleActionV1.model_validate(action["action_payload"])
            if require_successor_stage and not parsed_action.action.startswith("restrict_"):
                cursor.execute(
                    """
                    SELECT 1
                    FROM connector_runtime.google_drive_lifecycle_successors
                    WHERE tenant_id=%s AND plan_digest=%s
                    """,
                    (str(tenant_id), plan_digest),
                )
                if cursor.fetchone() is None:
                    raise ValueError("Google Drive lifecycle successor is not staged")
            if action["action_state"] == "LEASED":
                cursor.execute(
                    """
                    UPDATE connector_runtime.google_drive_lifecycle_action_attempts
                    SET attempt_state='LEASE_EXPIRED', finished_at=%s
                    WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                      AND attempt_number=%s AND attempt_state='LEASED'
                    """,
                    (
                        now,
                        str(tenant_id),
                        plan_digest,
                        action["change_sequence"],
                        action["attempt_number"],
                    ),
                )
            attempt = action["attempt_number"] + 1
            cursor.execute(
                """
                UPDATE connector_runtime.google_drive_lifecycle_actions
                SET action_state='LEASED', attempt_number=%s, lease_owner=%s,
                    lease_expires_at=%s
                WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                """,
                (
                    attempt,
                    worker_id,
                    lease_until,
                    str(tenant_id),
                    plan_digest,
                    action["change_sequence"],
                ),
            )
            cursor.execute(
                """
                INSERT INTO connector_runtime.google_drive_lifecycle_action_attempts (
                    tenant_id, plan_digest, change_sequence, attempt_number, worker_id,
                    lease_expires_at, attempt_state, started_at
                ) VALUES (%s, %s, %s, %s, %s, %s, 'LEASED', %s)
                """,
                (
                    str(tenant_id),
                    plan_digest,
                    action["change_sequence"],
                    attempt,
                    worker_id,
                    lease_until,
                    now,
                ),
            )
        return GoogleDriveLifecycleClaimV1(
            tenant_id=tenant_id,
            plan_digest=plan_digest,
            action=parsed_action,
            attempt_number=attempt,
            worker_id=worker_id,
            lease_expires_at=lease_until,
        )

    def is_complete(self, *, tenant_id: TenantId, plan_digest: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT plan_state
                FROM connector_runtime.google_drive_lifecycle_plans
                WHERE tenant_id=%s AND plan_digest=%s
                """,
                (str(tenant_id), plan_digest),
            ).fetchone()
        if row is None:
            raise ValueError("Google Drive lifecycle plan is unknown")
        state = row[0]
        if type(state) is not str:
            raise RuntimeError("Google Drive lifecycle plan state is malformed")
        return state == "COMPLETE"

    def complete_restriction(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        receipt: GoogleDriveLifecycleRestrictionReceiptV1,
    ) -> GoogleDriveLifecycleCompletionV1:
        leased = GoogleDriveLifecycleClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        value = GoogleDriveLifecycleRestrictionReceiptV1.model_validate(
            receipt.model_dump(mode="python"), strict=True
        )
        if (
            not leased.action.action.startswith("restrict_")
            or value.plan_digest != leased.plan_digest
            or leased.action.change_sequence in value.deferred_action_sequences
            or (
                leased.action.action == "restrict_tracked_file"
                and leased.action.file_id not in value.restricted_file_ids
            )
            or (leased.action.action == "restrict_selected_root" and not value.restricted_file_ids)
        ):
            raise ValueError("Google Drive restriction receipt does not match leased action")
        return self._complete(leased, value.model_dump(mode="json"))

    def complete_membership(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        receipt: GoogleDriveCustodiedMembershipResultV1,
    ) -> GoogleDriveLifecycleCompletionV1:
        leased = GoogleDriveLifecycleClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        value = GoogleDriveCustodiedMembershipResultV1.model_validate(
            receipt.model_dump(mode="python"), strict=True
        )
        resolution = value.resolution
        if (
            leased.action.action != "inspect_file_membership"
            or resolution.plan_digest != leased.plan_digest
            or resolution.action_sequence != leased.action.change_sequence
            or resolution.file_id != leased.action.file_id
            or resolution.prior_tracked
            or value.prior_root_receipt_digest == value.successor_root_receipt_digest
        ):
            raise ValueError("Google Drive membership receipt does not match leased action")
        return self._complete(leased, value.model_dump(mode="json"))

    def complete_selected_root_refresh(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        receipt: GoogleDriveSelectedRootRefreshResultV1,
    ) -> GoogleDriveLifecycleCompletionV1:
        leased = GoogleDriveLifecycleClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        value = GoogleDriveSelectedRootRefreshResultV1.model_validate(
            receipt.model_dump(mode="python"), strict=True
        )
        if (
            leased.action.action != "refresh_selected_root"
            or value.plan_digest != leased.plan_digest
            or value.action_sequence != leased.action.change_sequence
            or value.root_file_id != leased.action.selected_root_file_id
            or value.prior_root_receipt_digest == value.successor_root_receipt_digest
        ):
            raise ValueError("Google Drive selected-root refresh does not match leased action")
        return self._complete(leased, value.model_dump(mode="json"))

    def complete_visibility_loss(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        receipt: GoogleDriveVisibilityLossCompletionResultV1,
    ) -> GoogleDriveLifecycleCompletionV1:
        leased = GoogleDriveLifecycleClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        value = GoogleDriveVisibilityLossCompletionResultV1.model_validate(
            receipt.model_dump(mode="python"), strict=True
        )
        resolution = value.membership.resolution
        restriction = value.restriction
        if (
            leased.action.action != "refresh_tracked_file"
            or resolution.plan_digest != leased.plan_digest
            or resolution.action_sequence != leased.action.change_sequence
            or resolution.file_id != leased.action.file_id
            or not resolution.prior_tracked
            or not resolution.requires_restriction
            or restriction.plan_digest != leased.plan_digest
            or restriction.action_sequence != leased.action.change_sequence
            or restriction.restricted_file_id != leased.action.file_id
            or restriction.membership_resolution_digest
            != _digest(resolution.model_dump(mode="json"))
            or value.membership.prior_root_receipt_digest
            == value.membership.successor_root_receipt_digest
        ):
            raise ValueError("Google Drive visibility-loss receipt does not match leased action")
        return self._complete(leased, value.model_dump(mode="json"))

    def complete_tracked_continuation(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        receipt: GoogleDriveTrackedContinuationResultV1,
    ) -> GoogleDriveLifecycleCompletionV1:
        leased = GoogleDriveLifecycleClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        value = GoogleDriveTrackedContinuationResultV1.model_validate(
            receipt.model_dump(mode="python"), strict=True
        )
        resolution = value.membership.resolution
        restriction = value.restriction
        if (
            leased.action.action != "refresh_tracked_file"
            or resolution.plan_digest != leased.plan_digest
            or resolution.action_sequence != leased.action.change_sequence
            or resolution.file_id != leased.action.file_id
            or not resolution.prior_tracked
            or resolution.disposition != "remains_visible_in_selected_root"
            or resolution.requires_restriction
            or restriction.plan_digest != leased.plan_digest
            or restriction.action_sequence != leased.action.change_sequence
            or restriction.file_id != leased.action.file_id
            or value.membership.prior_root_receipt_digest
            == value.membership.successor_root_receipt_digest
        ):
            raise ValueError("Google Drive tracked continuation does not match leased action")
        return self._complete(
            leased,
            value.model_dump(mode="json"),
            refresh_restriction=restriction,
            expected_document_selection=value.prior_document_selection_digest,
        )

    def completed_result_payloads(
        self,
        *,
        tenant_id: TenantId,
        plan_digest: str,
    ) -> tuple[dict[str, object], ...]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT plan_state, action_count
                FROM connector_runtime.google_drive_lifecycle_plans
                WHERE tenant_id=%s AND plan_digest=%s
                """,
                (str(tenant_id), plan_digest),
            )
            plan = cursor.fetchone()
            if plan is None:
                raise ValueError("Google Drive lifecycle plan is unknown")
            cursor.execute(
                """
                SELECT action_state, result_payload
                FROM connector_runtime.google_drive_lifecycle_actions
                WHERE tenant_id=%s AND plan_digest=%s
                ORDER BY change_sequence
                """,
                (str(tenant_id), plan_digest),
            )
            actions = cursor.fetchall()
        if (
            plan["plan_state"] != "COMPLETE"
            or len(actions) != plan["action_count"]
            or any(
                action["action_state"] != "COMPLETE" or type(action["result_payload"]) is not dict
                for action in actions
            )
        ):
            raise ValueError("Google Drive lifecycle plan is not complete")
        return tuple(action["result_payload"] for action in actions)

    def _complete(
        self,
        claim: GoogleDriveLifecycleClaimV1,
        payload: dict[str, object],
        *,
        refresh_restriction: GoogleDriveRefreshRestrictionReceiptV1 | None = None,
        expected_document_selection: Digest | None = None,
    ) -> GoogleDriveLifecycleCompletionV1:
        value = GoogleDriveLifecycleClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        result_digest = _digest(payload)
        result_schema_version = payload.get("schema_version")
        if type(result_schema_version) is not str or not result_schema_version:
            raise ValueError("Google Drive lifecycle result schema is malformed")
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT plan_state, installation_generation, stable_inventory_digest,
                       source_instance_id, connector_installation_id, root_file_id
                FROM connector_runtime.google_drive_lifecycle_plans
                WHERE tenant_id=%s AND plan_digest=%s
                FOR UPDATE
                """,
                (str(value.tenant_id), value.plan_digest),
            )
            plan = cursor.fetchone()
            if plan is None:
                raise ValueError("Google Drive lifecycle plan is unknown")
            cursor.execute(
                """
                SELECT action_state, attempt_number, lease_owner, lease_expires_at,
                       result_digest, result_payload, completed_at
                FROM connector_runtime.google_drive_lifecycle_actions
                WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                FOR UPDATE
                """,
                (str(value.tenant_id), value.plan_digest, value.action.change_sequence),
            )
            action = cursor.fetchone()
            if action is None or action["attempt_number"] != value.attempt_number:
                raise ValueError("Google Drive lifecycle lease is no longer current")
            if action["action_state"] == "COMPLETE":
                if action["result_digest"] != result_digest or action["result_payload"] != payload:
                    raise ValueError("Google Drive lifecycle completion result collided")
                completed_at = action["completed_at"]
            else:
                _assert_plan_current(cursor, str(value.tenant_id), plan)
                if refresh_restriction is not None:
                    _assert_refresh_restricted(
                        cursor,
                        tenant_id=str(value.tenant_id),
                        source_instance_id=plan["source_instance_id"],
                        file_id=refresh_restriction.file_id,
                        authority_version=refresh_restriction.authority_version,
                    )
                if expected_document_selection is not None:
                    _assert_document_selection(
                        cursor,
                        tenant_id=str(value.tenant_id),
                        plan=plan,
                        file_id=value.action.file_id,
                        selection_digest=expected_document_selection,
                    )
                if (
                    action["action_state"] != "LEASED"
                    or action["lease_owner"] != value.worker_id
                    or action["lease_expires_at"] != value.lease_expires_at
                    or action["lease_expires_at"] <= now
                ):
                    raise ValueError("Google Drive lifecycle lease is no longer current")
                completed_at = now
                cursor.execute(
                    """
                    UPDATE connector_runtime.google_drive_lifecycle_actions
                    SET action_state='COMPLETE', lease_owner=NULL, lease_expires_at=NULL,
                        result_digest=%s, result_payload=%s, completed_at=%s
                    WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                    """,
                    (
                        result_digest,
                        Jsonb(payload),
                        now,
                        str(value.tenant_id),
                        value.plan_digest,
                        value.action.change_sequence,
                    ),
                )
                cursor.execute(
                    """
                    UPDATE connector_runtime.google_drive_lifecycle_action_attempts
                    SET attempt_state='COMPLETE', finished_at=%s, result_digest=%s,
                        result_payload=%s
                    WHERE tenant_id=%s AND plan_digest=%s AND change_sequence=%s
                      AND attempt_number=%s AND attempt_state='LEASED'
                    """,
                    (
                        now,
                        result_digest,
                        Jsonb(payload),
                        str(value.tenant_id),
                        value.plan_digest,
                        value.action.change_sequence,
                        value.attempt_number,
                    ),
                )
            cursor.execute(
                """
                SELECT NOT EXISTS (
                    SELECT 1 FROM connector_runtime.google_drive_lifecycle_actions
                    WHERE tenant_id=%s AND plan_digest=%s AND action_state <> 'COMPLETE'
                ) AS complete
                """,
                (str(value.tenant_id), value.plan_digest),
            )
            plan_status = cursor.fetchone()
            assert plan_status is not None
            plan_complete = plan_status["complete"]
            if plan_complete:
                cursor.execute(
                    """
                    UPDATE connector_runtime.google_drive_lifecycle_plans
                    SET plan_state='COMPLETE', completed_at=COALESCE(completed_at, %s)
                    WHERE tenant_id=%s AND plan_digest=%s
                    """,
                    (completed_at, str(value.tenant_id), value.plan_digest),
                )
        return GoogleDriveLifecycleCompletionV1(
            tenant_id=value.tenant_id,
            plan_digest=value.plan_digest,
            change_sequence=value.action.change_sequence,
            attempt_number=value.attempt_number,
            result_schema_version=result_schema_version,
            result_digest=result_digest,
            completed_at=completed_at,
            plan_complete=plan_complete,
        )


def _validate_exact_inventory(
    plan: GoogleDriveChangePlanV1,
    stable: GoogleDriveStableRootInventoryV1,
    authority: GoogleDriveInstallationAuthorityV1,
) -> None:
    authority_digest = google_drive_authority_digest_v1(authority)
    inventory_digest = _digest(stable.inventory.model_dump(mode="json"))
    if (
        not authority.enabled
        or plan.authority_digest != authority_digest
        or plan.installation_generation != authority.installation_generation
        or stable.authority_digest != authority_digest
        or stable.inventory.authority_digest != authority_digest
        or plan.root_file_id != stable.inventory.root_file_id
        or plan.inventory_digest != inventory_digest
    ):
        raise ValueError("Google Drive lifecycle authority does not match exact current inventory")
    selected = next(
        (item for item in authority.selected_roots if item.root_file_id == plan.root_file_id), None
    )
    if selected is None or any(
        item.shared_drive_id != selected.shared_drive_id for item in stable.inventory.files
    ):
        raise ValueError("Google Drive lifecycle authority does not match exact current inventory")
    tracked = {item.file_id for item in stable.inventory.files}
    for action in plan.actions:
        if action.action in {"refresh_tracked_file", "restrict_tracked_file"}:
            if action.file_id not in tracked:
                raise ValueError(
                    "Google Drive lifecycle action does not match exact current inventory"
                )
        elif action.action == "inspect_file_membership":
            if action.file_id in tracked:
                raise ValueError(
                    "Google Drive lifecycle action does not match exact current inventory"
                )
        elif (
            action.selected_root_file_id != plan.root_file_id
            or action.shared_drive_id != selected.shared_drive_id
        ):
            raise ValueError("Google Drive lifecycle action does not match exact current inventory")


def _assert_plan_current(cursor: Any, tenant_id: str, plan: dict[str, Any]) -> None:
    cursor.execute(
        """
        SELECT installation_generation, enabled
        FROM connector_runtime.ingestion_installations
        WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
        FOR UPDATE
        """,
        (
            tenant_id,
            plan["source_instance_id"],
            plan["connector_installation_id"],
        ),
    )
    installation = cursor.fetchone()
    cursor.execute(
        """
        SELECT installation_generation, stable_inventory_digest
        FROM connector_runtime.current_google_drive_root_custody
        WHERE tenant_id=%s AND source_instance_id=%s
          AND connector_installation_id=%s AND root_file_id=%s
        FOR UPDATE
        """,
        (
            tenant_id,
            plan["source_instance_id"],
            plan["connector_installation_id"],
            plan["root_file_id"],
        ),
    )
    root = cursor.fetchone()
    if (
        installation is None
        or installation["enabled"] is not True
        or installation["installation_generation"] != plan["installation_generation"]
        or root is None
        or root["installation_generation"] != plan["installation_generation"]
        or root["stable_inventory_digest"] != plan["stable_inventory_digest"]
    ):
        raise ValueError("Google Drive lifecycle plan is no longer current")


def _assert_refresh_restricted(
    cursor: Any,
    *,
    tenant_id: str,
    source_instance_id: str,
    file_id: str,
    authority_version: int,
) -> None:
    cursor.execute(
        """
        SELECT authority_version, access_state
        FROM ingestion.scope_authorization_heads
        WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='primary'
          AND reference_namespace='google_drive.file.id' AND reference_value=%s
        FOR UPDATE
        """,
        (tenant_id, source_instance_id, file_id),
    )
    head = cursor.fetchone()
    if (
        head is None
        or head["authority_version"] != authority_version
        or head["access_state"] != "revoked"
    ):
        raise ValueError("Google Drive tracked refresh is not currently restricted")


def _assert_document_selection(
    cursor: Any,
    *,
    tenant_id: str,
    plan: dict[str, Any],
    file_id: str | None,
    selection_digest: str,
) -> None:
    cursor.execute(
        """
        SELECT installation_generation, selection_digest
        FROM connector_runtime.current_google_drive_document_state
        WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
          AND file_id=%s
        FOR UPDATE
        """,
        (
            tenant_id,
            plan["source_instance_id"],
            plan["connector_installation_id"],
            file_id,
        ),
    )
    head = cursor.fetchone()
    if (
        file_id is None
        or head is None
        or head["installation_generation"] != plan["installation_generation"]
        or head["selection_digest"] != selection_digest
    ):
        raise ValueError("Google Drive tracked continuation document selection is not current")


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
