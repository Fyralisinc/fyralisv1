"""Restartable initial hydration for files issued by a selected Drive root."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from psycopg.rows import dict_row
from pydantic import Field

from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
    GoogleDriveCurrentFileAcquisitionV1,
)
from fyralis.connectors.google_drive import (
    GoogleDriveInstallationAuthorityV1,
    GoogleDrivePermissionPolicyV1,
    GoogleDriveRawCustody,
    GoogleDriveRootCustodyReceiptV1,
    PostgresGoogleDriveRootCustody,
    classify_google_drive_file_v1,
    google_drive_authority_digest_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.foundation import Contract

Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Connect = Callable[[], Any]
_SUPPORTED = frozenset({"google_doc", "google_sheet", "pdf", "text"})


class GoogleDriveInitialHydrationClaimV1(Contract):
    schema_version: Literal["google-drive-initial-hydration-claim-v1"] = (
        "google-drive-initial-hydration-claim-v1"
    )
    tenant_id: str
    source_instance_id: str
    connector_installation_id: str
    installation_generation: int = Field(ge=1)
    authority_digest: Digest
    root_file_id: str
    root_receipt_digest: Digest
    permission_policy_digest: Digest
    file_id: str
    attempt_number: int = Field(ge=1)
    worker_id: str
    lease_expires_at: datetime


class GoogleDriveInitialHydrationCompletionV1(Contract):
    schema_version: Literal["google-drive-initial-hydration-completion-v1"] = (
        "google-drive-initial-hydration-completion-v1"
    )
    claim: GoogleDriveInitialHydrationClaimV1
    outcome: Literal["selected", "parked"]
    result_digest: Digest
    completed_at: datetime


class PostgresGoogleDriveInitialHydrationWork:
    def __init__(self, connect: Connect) -> None:
        self._connect = connect

    def prepare(
        self,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        file_ids: Sequence[str],
    ) -> None:
        identity = _identity(authority, root_receipt, permission_policy)
        expected = tuple(sorted(set(file_ids)))
        if len(expected) != len(file_ids):
            raise ValueError("Google Drive hydration file identities must be unique and sorted")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            for file_id in expected:
                cursor.execute(
                    """
                    INSERT INTO connector_runtime.google_drive_initial_hydration_work (
                        tenant_id, source_instance_id, connector_installation_id,
                        installation_generation, authority_digest, root_file_id,
                        root_receipt_digest, permission_policy_digest, file_id, work_state
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'PENDING')
                    ON CONFLICT DO NOTHING
                    """,
                    (*identity, file_id),
                )
            cursor.execute(
                """
                SELECT file_id
                FROM connector_runtime.google_drive_initial_hydration_work
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND authority_digest=%s AND root_file_id=%s
                  AND root_receipt_digest=%s AND permission_policy_digest=%s
                ORDER BY file_id
                """,
                identity,
            )
            stored = tuple(row["file_id"] for row in cursor.fetchall())
        if stored != expected:
            raise ValueError("Google Drive hydration work identity collided")

    def claim(
        self,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        worker_id: str,
        now: datetime,
        lease_ttl: timedelta,
    ) -> GoogleDriveInitialHydrationClaimV1 | None:
        if not worker_id or worker_id != worker_id.strip():
            raise ValueError("Google Drive hydration worker identity is malformed")
        if now.tzinfo is None or lease_ttl <= timedelta(0):
            raise ValueError("Google Drive hydration lease is malformed")
        identity = _identity(authority, root_receipt, permission_policy)
        lease_expires_at = now + lease_ttl
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT *
                FROM connector_runtime.google_drive_initial_hydration_work
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND authority_digest=%s AND root_file_id=%s
                  AND root_receipt_digest=%s AND permission_policy_digest=%s
                  AND work_state <> 'COMPLETE'
                ORDER BY file_id
                LIMIT 1
                FOR UPDATE SKIP LOCKED
                """,
                identity,
            )
            row = cursor.fetchone()
            if row is None or (
                row["work_state"] == "LEASED" and row["lease_expires_at"] > now
            ):
                return None
            attempt = int(row["attempt_number"]) + 1
            cursor.execute(
                """
                UPDATE connector_runtime.google_drive_initial_hydration_work
                SET work_state='LEASED', attempt_number=%s, lease_owner=%s,
                    lease_expires_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND root_file_id=%s AND root_receipt_digest=%s
                  AND permission_policy_digest=%s AND file_id=%s
                """,
                (
                    attempt,
                    worker_id,
                    lease_expires_at,
                    row["tenant_id"],
                    row["source_instance_id"],
                    row["connector_installation_id"],
                    row["installation_generation"],
                    row["root_file_id"],
                    row["root_receipt_digest"],
                    row["permission_policy_digest"],
                    row["file_id"],
                ),
            )
        return GoogleDriveInitialHydrationClaimV1(
            tenant_id=row["tenant_id"],
            source_instance_id=row["source_instance_id"],
            connector_installation_id=row["connector_installation_id"],
            installation_generation=row["installation_generation"],
            authority_digest=row["authority_digest"],
            root_file_id=row["root_file_id"],
            root_receipt_digest=row["root_receipt_digest"],
            permission_policy_digest=row["permission_policy_digest"],
            file_id=row["file_id"],
            attempt_number=attempt,
            worker_id=worker_id,
            lease_expires_at=lease_expires_at,
        )

    def complete(
        self,
        claim: GoogleDriveInitialHydrationClaimV1,
        result: GoogleDriveCurrentFileAcquisitionV1,
        *,
        now: datetime,
    ) -> GoogleDriveInitialHydrationCompletionV1:
        leased = GoogleDriveInitialHydrationClaimV1.model_validate(
            claim.model_dump(mode="python"), strict=True
        )
        value = GoogleDriveCurrentFileAcquisitionV1.model_validate(
            result.model_dump(mode="python"), strict=True
        )
        if value.file_id != leased.file_id or now.tzinfo is None:
            raise ValueError("Google Drive hydration result does not match claim")
        result_digest = _digest(value.model_dump(mode="json"))
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT work_state, attempt_number, lease_owner, lease_expires_at,
                       outcome, result_digest, completed_at
                FROM connector_runtime.google_drive_initial_hydration_work
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND root_file_id=%s AND root_receipt_digest=%s
                  AND permission_policy_digest=%s AND file_id=%s
                FOR UPDATE
                """,
                _claim_key(leased),
            )
            row = cursor.fetchone()
            if (
                row is None
                or row["work_state"] != "LEASED"
                or row["attempt_number"] != leased.attempt_number
                or row["lease_owner"] != leased.worker_id
                or row["lease_expires_at"] != leased.lease_expires_at
                or row["lease_expires_at"] <= now
            ):
                raise ValueError("Google Drive hydration lease is no longer current")
            cursor.execute(
                """
                UPDATE connector_runtime.google_drive_initial_hydration_work
                SET work_state='COMPLETE', lease_owner=NULL, lease_expires_at=NULL,
                    outcome=%s, result_digest=%s, completed_at=%s
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND root_file_id=%s AND root_receipt_digest=%s
                  AND permission_policy_digest=%s AND file_id=%s
                """,
                (value.outcome, result_digest, now, *_claim_key(leased)),
            )
        return GoogleDriveInitialHydrationCompletionV1(
            claim=leased,
            outcome=value.outcome,
            result_digest=result_digest,
            completed_at=now,
        )

    def complete_for(
        self,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        root_receipt: GoogleDriveRootCustodyReceiptV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        file_ids: Sequence[str],
    ) -> bool:
        expected = tuple(sorted(set(file_ids)))
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT file_id
                FROM connector_runtime.google_drive_initial_hydration_work
                WHERE tenant_id=%s AND source_instance_id=%s
                  AND connector_installation_id=%s AND installation_generation=%s
                  AND authority_digest=%s AND root_file_id=%s
                  AND root_receipt_digest=%s AND permission_policy_digest=%s
                  AND work_state='COMPLETE'
                ORDER BY file_id
                """,
                _identity(authority, root_receipt, permission_policy),
            )
            completed = tuple(row["file_id"] for row in cursor.fetchall())
        return completed == expected


class GoogleDriveInitialHydrationWorker:
    def __init__(
        self,
        *,
        authority: GoogleDriveInstallationAuthorityV1,
        permission_policy: GoogleDrivePermissionPolicyV1,
        roots: PostgresGoogleDriveRootCustody,
        work: PostgresGoogleDriveInitialHydrationWork,
        acquisition: GoogleDriveCurrentFileAcquisitionService,
        objects: GoogleDriveRawCustody,
        owner_id: str,
        lease_ttl: timedelta = timedelta(minutes=5),
    ) -> None:
        self._authority = authority
        self._policy = permission_policy
        self._roots = roots
        self._work = work
        self._acquisition = acquisition
        self._objects = objects
        self._owner_id = owner_id
        self._lease_ttl = lease_ttl

    def process_one(self, *, now: datetime) -> GoogleDriveInitialHydrationCompletionV1 | None:
        for selected in self._authority.selected_roots:
            receipt = self._roots.current(self._authority, selected.root_file_id)
            if receipt is None:
                continue
            file_ids = _hydratable_file_ids(receipt, self._authority, self._objects)
            self._work.prepare(
                authority=self._authority,
                root_receipt=receipt,
                permission_policy=self._policy,
                file_ids=file_ids,
            )
            claim = self._work.claim(
                authority=self._authority,
                root_receipt=receipt,
                permission_policy=self._policy,
                worker_id=self._owner_id,
                now=now,
                lease_ttl=self._lease_ttl,
            )
            if claim is None:
                continue
            result = self._acquisition.acquire(
                authority=self._authority,
                root_receipt=receipt,
                file_id=claim.file_id,
                permission_policy=self._policy,
                observed_at=now,
                expected_previous_digest=None,
                now=now,
            )
            return self._work.complete(claim, result, now=now)
        return None

    def initial_sync_complete(self) -> bool:
        for selected in self._authority.selected_roots:
            receipt = self._roots.current(self._authority, selected.root_file_id)
            if receipt is None:
                return False
            file_ids = _hydratable_file_ids(receipt, self._authority, self._objects)
            if not self._work.complete_for(
                authority=self._authority,
                root_receipt=receipt,
                permission_policy=self._policy,
                file_ids=file_ids,
            ):
                return False
        return True


def _hydratable_file_ids(
    receipt: GoogleDriveRootCustodyReceiptV1,
    authority: GoogleDriveInstallationAuthorityV1,
    objects: GoogleDriveRawCustody,
) -> tuple[str, ...]:
    stable = replay_google_drive_root_custody_v1(receipt, authority, objects=objects)
    return tuple(
        item.file_id
        for item in stable.inventory.files
        if classify_google_drive_file_v1(stable.inventory.root_file_id, item).content_family
        in _SUPPORTED
    )


def _identity(
    authority: GoogleDriveInstallationAuthorityV1,
    root_receipt: GoogleDriveRootCustodyReceiptV1,
    permission_policy: GoogleDrivePermissionPolicyV1,
) -> tuple[object, ...]:
    authority_digest = google_drive_authority_digest_v1(authority)
    if (
        root_receipt.authority_digest != authority_digest
        or permission_policy.authority_digest != authority_digest
        or root_receipt.tenant_id != authority.tenant_id
        or root_receipt.source_instance_id != authority.source_instance_id
        or root_receipt.connector_installation_id != authority.connector_installation_id
        or root_receipt.installation_generation != authority.installation_generation
        or permission_policy.tenant_id != authority.tenant_id
        or permission_policy.source_instance_id != authority.source_instance_id
        or permission_policy.connector_installation_id != authority.connector_installation_id
        or permission_policy.installation_generation != authority.installation_generation
    ):
        raise ValueError("Google Drive hydration authority does not match")
    return (
        str(authority.tenant_id),
        str(authority.source_instance_id),
        authority.connector_installation_id,
        authority.installation_generation,
        authority_digest,
        root_receipt.root_file_id,
        _digest(root_receipt.model_dump(mode="json")),
        permission_policy.policy_digest,
    )


def _claim_key(claim: GoogleDriveInitialHydrationClaimV1) -> tuple[object, ...]:
    return (
        claim.tenant_id,
        claim.source_instance_id,
        claim.connector_installation_id,
        claim.installation_generation,
        claim.root_file_id,
        claim.root_receipt_digest,
        claim.permission_policy_digest,
        claim.file_id,
    )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


__all__ = [
    "GoogleDriveInitialHydrationClaimV1",
    "GoogleDriveInitialHydrationCompletionV1",
    "GoogleDriveInitialHydrationWorker",
    "PostgresGoogleDriveInitialHydrationWork",
]
