"""Read-only acquisition checkpoint summary for the authenticated onboarding UI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fyralis.app.source_connection_lifecycle import SourceConnectionSnapshotV1
from fyralis.connectors.runtime.acquisition import ConnectionFactory


@dataclass(frozen=True)
class CodeSyncProgress:
    repositories: int
    snapshot_files: int
    analyzed_files: int
    chunks: int
    symbols: int
    vector_repositories: int
    queued_jobs: int
    running_jobs: int
    failed_jobs: int
    last_job_update_at: datetime | None
    acquiring_captures: int = 0
    failed_captures: int = 0
    saved_capture_steps: int = 0
    discovered_capture_steps: int = 0


@dataclass(frozen=True)
class SourceSyncProgress:
    backfill_resources: int
    backfill_completed: int
    live_resources: int
    checkpoint_advances: int
    last_checkpoint_at: datetime | None
    code: CodeSyncProgress | None = None


class PostgresSourceSyncProgress:
    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        tenant_id: str,
        code_connector_installation_id: str | None = None,
    ) -> None:
        self._connect = connect
        self._tenant_id = tenant_id
        self._code_connector = code_connector_installation_id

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
            code = None
            if snapshot.connector_installation_id == self._code_connector:
                cursor.execute(
                    """
                    WITH installation AS (
                        SELECT tenant_id, source_instance_id, connector_installation_id,
                               installation_generation
                        FROM connector_runtime.ingestion_installations
                        WHERE tenant_id=%s AND connector_installation_id=%s
                          AND installation_generation=%s
                    ), heads AS (
                        SELECT g.receipt, g.identity
                        FROM retrieval.code_repository_heads h
                        JOIN installation i USING (tenant_id, source_instance_id,
                            connector_installation_id, installation_generation)
                        JOIN retrieval.code_index_generations g
                          ON g.tenant_id=h.tenant_id
                         AND g.generation_id=h.current_generation_id
                        WHERE h.visible
                    ), jobs AS (
                        SELECT j.state, j.updated_at
                        FROM retrieval.code_index_jobs j
                        JOIN installation i USING (tenant_id, source_instance_id,
                            connector_installation_id, installation_generation)
                    ), captures AS (
                        SELECT DISTINCT ON (a.repository_id,a.pull_number,a.pull_base)
                               a.tenant_id,a.acquisition_id,a.status
                        FROM retrieval.github_code_acquisitions a
                        JOIN installation i USING (tenant_id, source_instance_id,
                            connector_installation_id, installation_generation)
                        ORDER BY a.repository_id,a.pull_number,a.pull_base,a.created_at DESC,
                                 a.acquisition_id DESC
                    ), capture_steps AS (
                        SELECT r.completed_at
                        FROM retrieval.github_code_requests r
                        JOIN captures c USING (tenant_id,acquisition_id)
                    )
                    SELECT (SELECT count(*) FROM heads),
                           (SELECT coalesce(sum((receipt->>'total_files')::bigint),0)
                            FROM heads),
                           (SELECT coalesce(sum((receipt->>'selected_files')::bigint),0)
                            FROM heads),
                           (SELECT coalesce(sum((receipt->>'chunk_count')::bigint),0)
                            FROM heads),
                           (SELECT coalesce(sum((receipt->>'symbol_count')::bigint),0)
                            FROM heads),
                           (SELECT count(*) FROM heads WHERE
                              identity->>'embedding_model_digest' IS NOT NULL AND
                              (receipt->>'embedding_complete')::boolean),
                           (SELECT count(*) FROM jobs WHERE state='QUEUED'),
                           (SELECT count(*) FROM jobs WHERE state='RUNNING'),
                           (SELECT count(*) FROM jobs WHERE state='FAILED'),
                           (SELECT max(updated_at) FROM jobs),
                           (SELECT count(*) FROM captures
                            WHERE status IN ('acquiring','captured')),
                           (SELECT count(*) FROM captures WHERE status='failed'),
                           (SELECT count(*) FROM capture_steps WHERE completed_at IS NOT NULL),
                           (SELECT count(*) FROM capture_steps)
                    """,
                    (
                        self._tenant_id,
                        snapshot.connector_installation_id,
                        snapshot.installation_generation,
                    ),
                )
                summary = cursor.fetchone()
                if summary is not None and (any(summary[:9]) or any(summary[10:14])):
                    code = CodeSyncProgress(
                        repositories=int(summary[0]),
                        snapshot_files=int(summary[1]),
                        analyzed_files=int(summary[2]),
                        chunks=int(summary[3]),
                        symbols=int(summary[4]),
                        vector_repositories=int(summary[5]),
                        queued_jobs=int(summary[6]),
                        running_jobs=int(summary[7]),
                        failed_jobs=int(summary[8]),
                        last_job_update_at=summary[9],
                        acquiring_captures=int(summary[10]),
                        failed_captures=int(summary[11]),
                        saved_capture_steps=int(summary[12]),
                        discovered_capture_steps=int(summary[13]),
                    )
        if row is None or not (row[0] or row[2] or code is not None):
            return None
        return SourceSyncProgress(int(row[0]), int(row[1]), int(row[2]), int(row[3]), row[4], code)
