"""Durable Miro run progress and raw-capture normalization context."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.connectors.miro import (
    MiroCheckpointV1,
    MiroInstallationV1,
    miro_checkpoint_resource_id_v1,
)
from fyralis.connectors.miro.native import authority_digest
from fyralis.connectors.runtime import RawCaptureMessageV3

ConnectionFactory = Callable[[], Connection[Any]]


class MiroCheckpointConflict(RuntimeError):
    pass


def _payload(checkpoint: MiroCheckpointV1) -> dict[str, object]:
    return checkpoint.model_dump(mode="json")


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class PostgresMiroCheckpointStore:
    def __init__(
        self,
        connect: ConnectionFactory,
        authority: MiroInstallationV1,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        poll_interval: timedelta = timedelta(minutes=5),
    ) -> None:
        if not authority.enabled:
            raise ValueError("Miro runtime checkpoint authority must be enabled")
        if poll_interval <= timedelta():
            raise ValueError("Miro runtime poll interval must be positive")
        self._connect = connect
        self._authority = authority
        self._digest = authority_digest(authority)
        self._now = now
        self._poll_interval = poll_interval

    def initialize(self, checkpoint: MiroCheckpointV1) -> MiroCheckpointV1:
        self._validate(checkpoint)
        observed_at = self._observed_at()
        key = self._key(checkpoint.run_id)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (key[0],))
            cursor.execute(
                """
                INSERT INTO connector_runtime.miro_runtime_checkpoints (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_digest, run_id,
                    checkpoint_payload, complete, next_eligible_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, false, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    *key[:4],
                    self._digest,
                    key[4],
                    Jsonb(_payload(checkpoint)),
                    checkpoint.captured_at,
                    observed_at,
                ),
            )
            cursor.execute(
                """
                SELECT authority_digest, checkpoint_payload
                FROM connector_runtime.miro_runtime_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND run_id = %s
                """,
                key,
            )
            row = cursor.fetchone()
        if (
            row is None
            or row["authority_digest"] != self._digest
            or _canonical(row["checkpoint_payload"]) != _canonical(_payload(checkpoint))
        ):
            raise MiroCheckpointConflict("Miro run already has different checkpoint authority")
        return checkpoint

    def current(self, run_id: str) -> MiroCheckpointV1:
        key = self._key(run_id)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (key[0],))
            cursor.execute(
                """
                SELECT authority_digest, checkpoint_payload
                FROM connector_runtime.miro_runtime_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND run_id = %s
                """,
                key,
            )
            row = cursor.fetchone()
        if row is None or row["authority_digest"] != self._digest:
            raise MiroCheckpointConflict("Miro runtime checkpoint is unavailable")
        return self._decode(row["checkpoint_payload"])

    def advance(self, previous: MiroCheckpointV1, successor: MiroCheckpointV1) -> None:
        self._validate(previous)
        self._validate(successor)
        if (
            previous.run_id != successor.run_id
            or previous.captured_at != successor.captured_at
            or successor.page_number != previous.page_number + 1
        ):
            raise MiroCheckpointConflict("Miro checkpoint transition is invalid")
        key = self._key(previous.run_id)
        resource_id = miro_checkpoint_resource_id_v1(previous)
        observed_at = self._observed_at()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (key[0],))
            cursor.execute(
                """
                SELECT authority_digest, checkpoint_payload
                FROM connector_runtime.miro_runtime_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND run_id = %s
                FOR UPDATE
                """,
                key,
            )
            row = cursor.fetchone()
            if (
                row is None
                or row["authority_digest"] != self._digest
                or _canonical(row["checkpoint_payload"]) != _canonical(_payload(previous))
            ):
                raise MiroCheckpointConflict("Miro checkpoint changed concurrently")
            cursor.execute(
                """
                INSERT INTO connector_runtime.miro_capture_checkpoints (
                    tenant_id, source_instance_id, connector_installation_id,
                    installation_generation, authority_digest, resource_id,
                    checkpoint_payload, recorded_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT DO NOTHING
                """,
                (
                    *key[:4],
                    self._digest,
                    resource_id,
                    Jsonb(_payload(previous)),
                    observed_at,
                ),
            )
            cursor.execute(
                """
                SELECT authority_digest, checkpoint_payload
                FROM connector_runtime.miro_capture_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s
                """,
                (*key[:4], resource_id),
            )
            capture = cursor.fetchone()
            if (
                capture is None
                or capture["authority_digest"] != self._digest
                or _canonical(capture["checkpoint_payload"])
                != _canonical(_payload(previous))
            ):
                raise MiroCheckpointConflict("Miro capture checkpoint already differs")
            cursor.execute(
                """
                UPDATE connector_runtime.miro_runtime_checkpoints
                SET checkpoint_payload = %s, complete = %s,
                    next_eligible_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND run_id = %s
                """,
                (
                    Jsonb(_payload(successor)),
                    successor.kind == "done",
                    (
                        observed_at + self._poll_interval
                        if successor.kind == "done"
                        else observed_at
                    ),
                    observed_at,
                    *key,
                ),
            )

    def restart_if_due(self, run_id: str, *, now: datetime) -> MiroCheckpointV1:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Miro restart clock must be timezone-aware")
        key = self._key(run_id)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (key[0],))
            cursor.execute(
                """
                SELECT authority_digest, checkpoint_payload, complete, next_eligible_at
                FROM connector_runtime.miro_runtime_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND run_id = %s
                FOR UPDATE
                """,
                key,
            )
            row = cursor.fetchone()
            if row is None or row["authority_digest"] != self._digest:
                raise MiroCheckpointConflict("Miro runtime checkpoint is unavailable")
            current = self._decode(row["checkpoint_payload"])
            if not bool(row["complete"]) or row["next_eligible_at"] > now:
                return current
            successor = MiroCheckpointV1(
                authority_digest=self._digest,
                run_id=run_id,
                captured_at=now,
            )
            cursor.execute(
                """
                UPDATE connector_runtime.miro_runtime_checkpoints
                SET checkpoint_payload = %s, complete = false,
                    next_eligible_at = %s, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND run_id = %s
                """,
                (Jsonb(_payload(successor)), now, now, *key),
            )
        return successor

    def checkpoint_for_message(self, message: RawCaptureMessageV3) -> MiroCheckpointV1:
        authority = self._authority
        if (
            message.tenant_id != authority.tenant_id
            or message.source_instance_id != authority.source_instance_id
            or message.connector_installation_id != authority.connector_installation_id
            or message.installation_generation != authority.installation_generation
            or message.ingress_kind != "native_poll"
            or message.stream_name != "fyralis.v1.raw.miro"
            or message.capture_id != message.resource_id[:32]
        ):
            raise MiroCheckpointConflict("Miro raw message authority is invalid")
        key = (*self._key_for_authority()[:4], message.resource_id)
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SELECT set_config('fyralis.tenant_id', %s, true)", (key[0],))
            cursor.execute(
                """
                SELECT authority_digest, checkpoint_payload
                FROM connector_runtime.miro_capture_checkpoints
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s
                """,
                key,
            )
            row = cursor.fetchone()
        if row is None or row["authority_digest"] != self._digest:
            raise MiroCheckpointConflict("Miro capture checkpoint is unavailable")
        checkpoint = self._decode(row["checkpoint_payload"])
        if miro_checkpoint_resource_id_v1(checkpoint) != message.resource_id:
            raise MiroCheckpointConflict("Miro capture checkpoint identity is invalid")
        return checkpoint

    def _validate(self, checkpoint: MiroCheckpointV1) -> None:
        if checkpoint.authority_digest != self._digest:
            raise MiroCheckpointConflict("Miro checkpoint authority digest differs")

    def _decode(self, value: object) -> MiroCheckpointV1:
        try:
            checkpoint = MiroCheckpointV1.model_validate_json(
                _canonical(value), strict=True
            )
        except ValueError as error:
            raise MiroCheckpointConflict("Miro checkpoint payload is malformed") from error
        self._validate(checkpoint)
        return checkpoint

    def _key(self, run_id: str) -> tuple[str, str, str, int, str]:
        if not run_id or len(run_id) > 80:
            raise ValueError("Miro run ID is invalid")
        return (*self._key_for_authority(), run_id)

    def _key_for_authority(self) -> tuple[str, str, str, int]:
        authority = self._authority
        return (
            authority.tenant_id,
            authority.source_instance_id,
            authority.connector_installation_id,
            authority.installation_generation,
        )

    def _observed_at(self) -> datetime:
        value = self._now()
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Miro checkpoint clock must be timezone-aware")
        return value


__all__ = ["MiroCheckpointConflict", "PostgresMiroCheckpointStore"]
