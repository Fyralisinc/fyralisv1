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
    GoogleDriveProviderFreeClientV1,
    GoogleDriveRawCustody,
    GoogleDriveRootCustodyReceiptV1,
    RawBroker,
    custody_google_drive_root_capture_v1,
    google_drive_authority_digest_v1,
    replay_google_drive_root_custody_v1,
)
from fyralis.foundation import Clock, Contract, SystemClock, TenantId

ConnectionFactory = Callable[[], Connection[Any]]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveLifecycleSuccessorStageV1(Contract):
    schema_version: Literal["google-drive-lifecycle-successor-stage-v1"] = (
        "google-drive-lifecycle-successor-stage-v1"
    )
    plan_digest: Digest
    prior_root_receipt_digest: Digest
    successor_root_receipt_digest: Digest
    successor_root_receipt: GoogleDriveRootCustodyReceiptV1
    staged_at: datetime

    @model_validator(mode="after")
    def receipts_are_distinct(self) -> GoogleDriveLifecycleSuccessorStageV1:
        if (
            self.prior_root_receipt_digest == self.successor_root_receipt_digest
            or self.successor_root_receipt_digest
            != _digest(self.successor_root_receipt.model_dump(mode="json"))
        ):
            raise ValueError("Google Drive lifecycle successor stage lineage is invalid")
        return self


class PostgresGoogleDriveLifecycleSuccessorState:
    """Stage one immutable custodied successor while the plan's prior root is current."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def stage(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        successor_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
        objects: object,
    ) -> GoogleDriveLifecycleSuccessorStageV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        prior = GoogleDriveRootCustodyReceiptV1.model_validate(
            prior_root_receipt.model_dump(mode="python"), strict=True
        )
        successor = GoogleDriveRootCustodyReceiptV1.model_validate(
            successor_root_receipt.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        old = replay_google_drive_root_custody_v1(prior, trusted, objects=objects)
        new = replay_google_drive_root_custody_v1(successor, trusted, objects=objects)
        plan_digest = _digest(value.model_dump(mode="json"))
        prior_digest = _digest(prior.model_dump(mode="json"))
        successor_digest = _digest(successor.model_dump(mode="json"))
        if (
            not trusted.enabled
            or value.authority_digest != google_drive_authority_digest_v1(trusted)
            or value.installation_generation != trusted.installation_generation
            or value.root_file_id != prior.root_file_id
            or value.root_file_id != successor.root_file_id
            or value.inventory_digest != _digest(old.inventory.model_dump(mode="json"))
            or old.authority_digest != new.authority_digest
            or prior.stable_inventory_digest == successor.stable_inventory_digest
            or prior_digest == successor_digest
        ):
            raise ValueError("Google Drive lifecycle successor lineage is invalid")
        staged_at = self._clock.now()
        if staged_at.tzinfo is None:
            raise ValueError("Google Drive lifecycle successor clock must be timezone-aware")
        candidate = GoogleDriveLifecycleSuccessorStageV1(
            plan_digest=plan_digest,
            prior_root_receipt_digest=prior_digest,
            successor_root_receipt_digest=successor_digest,
            successor_root_receipt=successor,
            staged_at=staged_at,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT p.source_instance_id, p.connector_installation_id,
                       p.installation_generation, p.root_file_id, p.stable_inventory_digest,
                       h.installation_generation AS current_installation_generation,
                       h.receipt_digest AS current_receipt_digest,
                       h.stable_inventory_digest AS current_stable_inventory_digest
                FROM connector_runtime.google_drive_lifecycle_plans AS p
                JOIN connector_runtime.current_google_drive_root_custody AS h
                  USING (tenant_id, source_instance_id, connector_installation_id, root_file_id)
                WHERE p.tenant_id=%s AND p.plan_digest=%s
                FOR UPDATE OF p, h
                """,
                (str(trusted.tenant_id), plan_digest),
            )
            current = cursor.fetchone()
            if current is None or (
                current["source_instance_id"] != str(trusted.source_instance_id)
                or current["connector_installation_id"] != trusted.connector_installation_id
                or current["installation_generation"] != trusted.installation_generation
                or current["current_installation_generation"] != trusted.installation_generation
                or current["root_file_id"] != prior.root_file_id
                or current["stable_inventory_digest"] != prior.stable_inventory_digest
                or current["current_receipt_digest"] != prior_digest
                or current["current_stable_inventory_digest"] != prior.stable_inventory_digest
            ):
                raise ValueError("Google Drive lifecycle successor lacks exact current prior root")
            cursor.execute(
                """
                INSERT INTO connector_runtime.google_drive_lifecycle_successors (
                    tenant_id, plan_digest, prior_root_receipt_digest,
                    successor_root_receipt_digest, stage_payload, staged_at
                ) VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    str(trusted.tenant_id),
                    plan_digest,
                    prior_digest,
                    successor_digest,
                    Jsonb(candidate.model_dump(mode="json")),
                    staged_at,
                ),
            )
            cursor.execute(
                """
                SELECT stage_payload
                FROM connector_runtime.google_drive_lifecycle_successors
                WHERE tenant_id=%s AND plan_digest=%s
                """,
                (str(trusted.tenant_id), plan_digest),
            )
            row = cursor.fetchone()
            assert row is not None
            stored = _stage_from_json(row["stage_payload"])
            if (
                stored.plan_digest != candidate.plan_digest
                or stored.prior_root_receipt_digest != candidate.prior_root_receipt_digest
                or stored.successor_root_receipt_digest != candidate.successor_root_receipt_digest
                or stored.successor_root_receipt != candidate.successor_root_receipt
            ):
                raise ValueError("Google Drive lifecycle successor identity collided")
        return stored

    def load(
        self,
        tenant_id: TenantId,
        plan_digest: str,
    ) -> GoogleDriveLifecycleSuccessorStageV1 | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT stage_payload
                FROM connector_runtime.google_drive_lifecycle_successors
                WHERE tenant_id=%s AND plan_digest=%s
                """,
                (str(tenant_id), plan_digest),
            ).fetchone()
        if row is None:
            return None
        return _stage_from_json(row[0])


class GoogleDriveLifecycleSuccessorCaptureService:
    """Capture, custody and stage the one successor inventory shared by a plan."""

    def __init__(
        self,
        *,
        client: GoogleDriveProviderFreeClientV1,
        successors: PostgresGoogleDriveLifecycleSuccessorState,
        objects: GoogleDriveRawCustody,
        broker: RawBroker,
    ) -> None:
        self._client = client
        self._successors = successors
        self._objects = objects
        self._broker = broker

    def capture_and_stage(
        self,
        plan: GoogleDriveChangePlanV1,
        *,
        prior_root_receipt: GoogleDriveRootCustodyReceiptV1,
        authority: GoogleDriveInstallationAuthorityV1,
    ) -> GoogleDriveLifecycleSuccessorStageV1:
        value = GoogleDriveChangePlanV1.model_validate(plan.model_dump(mode="python"), strict=True)
        prior = GoogleDriveRootCustodyReceiptV1.model_validate(
            prior_root_receipt.model_dump(mode="python"), strict=True
        )
        trusted = GoogleDriveInstallationAuthorityV1.model_validate(
            authority.model_dump(mode="python"), strict=True
        )
        authority_digest = google_drive_authority_digest_v1(trusted)
        if (
            not trusted.enabled
            or value.authority_digest != authority_digest
            or value.installation_generation != trusted.installation_generation
            or prior.authority_digest != authority_digest
            or prior.tenant_id != trusted.tenant_id
            or prior.source_instance_id != trusted.source_instance_id
            or prior.connector_installation_id != trusted.connector_installation_id
            or prior.installation_generation != trusted.installation_generation
            or prior.root_file_id != value.root_file_id
        ):
            raise ValueError("Google Drive successor capture authority does not match prior root")
        plan_digest = _digest(value.model_dump(mode="json"))
        prior_digest = _digest(prior.model_dump(mode="json"))
        existing = self._successors.load(trusted.tenant_id, plan_digest)
        if existing is not None:
            successor = existing.successor_root_receipt
            if (
                existing.prior_root_receipt_digest != prior_digest
                or successor.authority_digest != authority_digest
                or successor.tenant_id != trusted.tenant_id
                or successor.source_instance_id != trusted.source_instance_id
                or successor.connector_installation_id != trusted.connector_installation_id
                or successor.installation_generation != trusted.installation_generation
                or successor.root_file_id != value.root_file_id
            ):
                raise ValueError("Google Drive staged successor authority does not match")
            self._client.assert_current_authority()
            return existing
        capture = self._client.capture_selected_root_consistently(value.root_file_id)
        successor = custody_google_drive_root_capture_v1(
            capture,
            trusted,
            objects=self._objects,
            broker=self._broker,
        )
        return self._successors.stage(
            value,
            prior_root_receipt=prior,
            successor_root_receipt=successor,
            authority=trusted,
            objects=self._objects,
        )


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _stage_from_json(value: object) -> GoogleDriveLifecycleSuccessorStageV1:
    return GoogleDriveLifecycleSuccessorStageV1.model_validate_json(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
        strict=True,
    )
