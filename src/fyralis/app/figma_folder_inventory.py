"""Project original normalized Figma folder controls to a metadata-only current witness."""

import hashlib
import json
from collections.abc import Callable
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.app.figma_authority import (
    CurrentApprovedFigmaAuthorityV1,
    _assert_current_figma_installation,
)
from fyralis.connectors.figma import authority_digest
from fyralis.connectors.figma.native import FigmaControlV1
from fyralis.connectors.runtime import RawCustodyReceiptV3

ConnectionFactory = Callable[[], Connection[Any]]


class FigmaFolderInventoryProjector:
    """Evidence owner writes only validated controls; identity workers only read metadata."""

    def __init__(
        self,
        connect: ConnectionFactory,
        load_authority: CurrentApprovedFigmaAuthorityV1,
        *,
        authority_connect: ConnectionFactory,
        retire_control: Callable[[bytes], bool] | None = None,
    ):
        self._connect = connect
        self._load = load_authority
        self._authority_connect = authority_connect
        self._retire_control = retire_control

    def observe_control(self, payload: bytes) -> None:
        value = json.loads(payload)
        # File/no-text and webhook wakeup controls carry no folder membership.
        if value.get("schema_version") != "figma-native-control-v1":
            return
        control = FigmaControlV1.model_validate_json(payload, strict=True)
        if control.kind != "project":
            return
        if self._retire_control is not None and self._retire_control(payload):
            return
        installation = self._load()
        if installation is None:
            raise PermissionError(
                "Figma control needs current approved authority; reconnect source"
            )
        _assert_current_figma_installation(self._authority_connect, installation)
        if (
            control.resource_id not in installation.project_ids
            or control.authority_digest != authority_digest(installation)
            or control.required_compartments != installation.required_compartments
        ):
            raise PermissionError("Figma folder control differs from current reviewed authority")
        key = (
            installation.tenant_id,
            installation.source_instance_id,
            installation.connector_installation_id,
            installation.installation_generation,
        )
        digest = hashlib.sha256(payload).hexdigest()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"figma-folder-inventory:{key}:{control.resource_id}",),
            )
            # A control may arrive before producer completion. No ACK until exact custody
            # and the complete cycle are durable; redelivery then corrects this retry.
            attempt = cursor.execute(
                """SELECT capture_id,page_digest,cursor_version_before,cursor_after,
                          command_payload,receipt_payload
                   FROM connector_runtime.raw_capture_attempts
                   WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                     AND installation_generation=%s AND resource_id=%s AND lane='live'
                     AND status='complete' AND cycle_complete AND receipt_payload IS NOT NULL
                   ORDER BY cursor_version_before DESC LIMIT 1""",
                (*key, control.resource_id),
            ).fetchone()
            if attempt is None or attempt["capture_id"] != control.capture_id:
                raise PermissionError(
                    "Figma folder control is not latest complete custody; retry current control"
                )
            receipt = RawCustodyReceiptV3.model_validate_json(
                json.dumps(attempt["receipt_payload"]), strict=True
            )
            context = json.loads(attempt["cursor_after"])
            if (
                attempt["page_digest"] != control.raw_digest
                or receipt.page_digest != control.raw_digest
                or receipt.capture_id != control.capture_id
                or receipt.resource_kind != "figma_project"
                or receipt.resource_id != control.resource_id
                or (
                    receipt.tenant_id,
                    receipt.source_instance_id,
                    receipt.connector_installation_id,
                    receipt.installation_generation,
                )
                != key
                or context.get("read", {}).get("kind") != "project"
                or context.get("read", {}).get("resource_id") != control.resource_id
                or context.get("project_inventory_capture_id") is not None
                or len(control.file_keys) != len(set(control.file_keys))
            ):
                raise PermissionError("Figma folder control differs from exact custody")
            existing = cursor.execute(
                """SELECT * FROM connector_runtime.figma_folder_inventory_heads
                   WHERE tenant_id=%s AND source_instance_id=%s AND connector_installation_id=%s
                     AND installation_generation=%s AND folder_id=%s FOR UPDATE""",
                (*key, control.resource_id),
            ).fetchone()
            version = attempt["cursor_version_before"]
            if existing is not None and existing["cursor_version"] >= version:
                if existing["cursor_version"] == version and existing["control_digest"] == digest:
                    return  # Same wire after lost ACK/restart is idempotent.
                raise PermissionError(
                    "Figma folder control conflicts with current inventory witness"
                )
            cursor.execute(
                """INSERT INTO connector_runtime.figma_folder_inventory_heads
                   (tenant_id,source_instance_id,connector_installation_id,installation_generation,
                    folder_id,capture_id,authority_digest,raw_digest,control_digest,cursor_version,file_keys)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (tenant_id,source_instance_id,connector_installation_id,
                                installation_generation,folder_id)
                   DO UPDATE SET capture_id=EXCLUDED.capture_id,
                       authority_digest=EXCLUDED.authority_digest,
                       raw_digest=EXCLUDED.raw_digest,control_digest=EXCLUDED.control_digest,
                       cursor_version=EXCLUDED.cursor_version,file_keys=EXCLUDED.file_keys""",
                (
                    *key,
                    control.resource_id,
                    control.capture_id,
                    control.authority_digest,
                    control.raw_digest,
                    digest,
                    version,
                    list(control.file_keys),
                ),
            )
            _assert_current_figma_installation(self._authority_connect, installation)
