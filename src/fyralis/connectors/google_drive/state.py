from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from .client import GoogleDriveAcquisitionError, _authority_digest
from .custody import replay_google_drive_root_custody_v1
from .types import GoogleDriveInstallationAuthorityV1, GoogleDriveRootCustodyReceiptV1

ConnectionFactory = Callable[[], Connection[Any]]


class PostgresGoogleDriveRootCustody:
    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def select_current(
        self,
        authority: GoogleDriveInstallationAuthorityV1,
        receipt: GoogleDriveRootCustodyReceiptV1,
        *,
        expected_previous_digest: str | None,
        objects: object,
        now: datetime,
    ) -> GoogleDriveRootCustodyReceiptV1:
        if now.tzinfo is None:
            raise ValueError("Google Drive custody clock must be timezone-aware")
        _validate_receipt_authority(authority, receipt)
        replay_google_drive_root_custody_v1(receipt, authority, objects=objects)
        payload = receipt.model_dump(mode="json")
        receipt_digest = _payload_digest(payload)
        key = (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT installation_generation, source_type, authority_digest, enabled
                FROM connector_runtime.ingestion_installations
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s
                FOR UPDATE
                """,
                key,
            )
            installation = cursor.fetchone()
            if installation is None or (
                installation["installation_generation"] != authority.installation_generation
                or installation["source_type"] != "google_drive"
                or installation["authority_digest"] != _authority_digest(authority)
                or installation["enabled"] is not True
            ):
                raise GoogleDriveAcquisitionError(
                    "Google Drive custody installation authority is not current"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.google_drive_root_custody (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, root_file_id, stable_inventory_digest,
                    receipt_payload, receipt_digest, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    *key,
                    authority.installation_generation,
                    receipt.root_file_id,
                    receipt.stable_inventory_digest,
                    Jsonb(payload),
                    receipt_digest,
                    now,
                ),
            )
            cursor.execute(
                """
                SELECT receipt_digest
                FROM connector_runtime.google_drive_root_custody
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND root_file_id = %s AND stable_inventory_digest = %s
                """,
                (
                    *key,
                    authority.installation_generation,
                    receipt.root_file_id,
                    receipt.stable_inventory_digest,
                ),
            )
            stored = cursor.fetchone()
            if stored is None or stored["receipt_digest"] != receipt_digest:
                raise GoogleDriveAcquisitionError("Google Drive custody identity collided")
            cursor.execute(
                """
                SELECT installation_generation, stable_inventory_digest
                FROM connector_runtime.current_google_drive_root_custody
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND root_file_id = %s
                FOR UPDATE
                """,
                (*key, receipt.root_file_id),
            )
            current = cursor.fetchone()
            actual_previous = (
                None
                if current is None
                or current["installation_generation"] != authority.installation_generation
                else current["stable_inventory_digest"]
            )
            if actual_previous != expected_previous_digest:
                raise GoogleDriveAcquisitionError(
                    "Google Drive custody expected predecessor does not match"
                )
            cursor.execute(
                """
                INSERT INTO connector_runtime.current_google_drive_root_custody (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, root_file_id, stable_inventory_digest,
                    receipt_digest, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, source_instance_id, connector_installation_id, root_file_id)
                DO UPDATE SET installation_generation = EXCLUDED.installation_generation,
                    stable_inventory_digest = EXCLUDED.stable_inventory_digest,
                    receipt_digest = EXCLUDED.receipt_digest, updated_at = EXCLUDED.updated_at
                """,
                (
                    *key,
                    authority.installation_generation,
                    receipt.root_file_id,
                    receipt.stable_inventory_digest,
                    receipt_digest,
                    now,
                ),
            )
        return receipt

    def current(
        self, authority: GoogleDriveInstallationAuthorityV1, root_file_id: str
    ) -> GoogleDriveRootCustodyReceiptV1 | None:
        key = (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
        )
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT c.receipt_payload, c.receipt_digest, i.installation_generation,
                       i.source_type, i.authority_digest, i.enabled
                FROM connector_runtime.current_google_drive_root_custody AS h
                JOIN connector_runtime.google_drive_root_custody AS c
                  USING (tenant_id, source_instance_id, connector_installation_id,
                         installation_generation, root_file_id, stable_inventory_digest)
                JOIN connector_runtime.ingestion_installations AS i
                  USING (tenant_id, source_instance_id, connector_installation_id)
                WHERE h.tenant_id = %s AND h.source_instance_id = %s
                  AND h.connector_installation_id = %s AND h.root_file_id = %s
                  AND h.receipt_digest = c.receipt_digest
                """,
                (*key, root_file_id),
            )
            row = cursor.fetchone()
        if row is None or (
            row["installation_generation"] != authority.installation_generation
            or row["source_type"] != "google_drive"
            or row["authority_digest"] != _authority_digest(authority)
            or row["enabled"] is not True
        ):
            return None
        payload = row["receipt_payload"]
        if type(payload) is not dict or _payload_digest(payload) != row["receipt_digest"]:
            raise GoogleDriveAcquisitionError("Google Drive current custody receipt is corrupted")
        try:
            receipt = GoogleDriveRootCustodyReceiptV1.model_validate_json(
                json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")),
                strict=True,
            )
        except ValidationError as error:
            raise GoogleDriveAcquisitionError(
                "Google Drive current custody receipt is corrupted"
            ) from error
        _validate_receipt_authority(authority, receipt)
        return receipt


def _validate_receipt_authority(
    authority: GoogleDriveInstallationAuthorityV1,
    receipt: GoogleDriveRootCustodyReceiptV1,
) -> None:
    if (
        not authority.enabled
        or receipt.authority_digest != _authority_digest(authority)
        or receipt.tenant_id != authority.tenant_id
        or receipt.source_instance_id != authority.source_instance_id
        or receipt.connector_installation_id != authority.connector_installation_id
        or receipt.installation_generation != authority.installation_generation
        or not any(root.root_file_id == receipt.root_file_id for root in authority.selected_roots)
    ):
        raise GoogleDriveAcquisitionError("Google Drive custody authority does not match")


def _payload_digest(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
