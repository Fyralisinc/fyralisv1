"""Read-only acquisition checkpoint summary for the authenticated onboarding UI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fyralis.app.source_connection_lifecycle import SourceConnectionSnapshotV1
from fyralis.connectors.runtime.acquisition import ConnectionFactory


@dataclass(frozen=True)
class SourceSyncProgress:
    backfill_resources: int
    backfill_completed: int
    live_resources: int
    checkpoint_advances: int
    last_checkpoint_at: datetime | None


class PostgresSourceSyncProgress:
    def __init__(self, connect: ConnectionFactory, *, tenant_id: str) -> None:
        self._connect = connect
        self._tenant_id = tenant_id

    def __call__(self, snapshot: SourceConnectionSnapshotV1) -> SourceSyncProgress | None:
        # Join the current installation so an old generation cannot report successor progress.
        # No resource IDs, cursors, content, authority digests or credentials enter the UI.
        with self._connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT count(*) FILTER (WHERE r.lane = 'backfill'),
                       count(*) FILTER (WHERE r.lane = 'backfill' AND r.cycle_complete),
                       count(*) FILTER (WHERE r.lane = 'live'),
                       coalesce(sum(r.cursor_version), 0),
                       max(r.updated_at) FILTER (WHERE r.cursor_version > 0)
                FROM connector_runtime.ingestion_installations i
                JOIN connector_runtime.ingestion_resources r
                  ON r.tenant_id = i.tenant_id
                 AND r.source_instance_id = i.source_instance_id
                 AND r.connector_installation_id = i.connector_installation_id
                 AND r.installation_generation = i.installation_generation
                WHERE i.tenant_id = %s AND i.connector_installation_id = %s
                  AND i.installation_generation = %s
                """,
                (
                    self._tenant_id,
                    snapshot.connector_installation_id,
                    snapshot.installation_generation,
                ),
            )
            row = cursor.fetchone()
        if row is None or not (row[0] or row[2]):
            return None
        return SourceSyncProgress(int(row[0]), int(row[1]), int(row[2]), int(row[3]), row[4])
