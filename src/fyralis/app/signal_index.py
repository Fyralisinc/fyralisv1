from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.foundation import Clock, SystemClock, TenantId
from fyralis.retrieval import (
    EmbeddingGenerationInterrupted,
    EmbeddingGenerationSuperseded,
    PostgresEmbeddingIndex,
)

ConnectionFactory = Callable[[], Connection[Any]]


@dataclass(frozen=True)
class SignalIndexJob:
    tenant_id: str
    job_id: str
    generation_id: str
    replaces_generation_id: str | None
    state: str
    attempt_number: int
    target_semantic_version: int
    target_evidence_sequence: int
    lease_owner: str | None
    lease_expires_at: datetime | None


@dataclass(frozen=True)
class SignalIndexHealth:
    tenant_id: str
    active_generation_id: str | None
    semantic_lag: int
    evidence_lag: int
    queued_jobs: int
    running_jobs: int
    failed_jobs: int


class SignalIndexWorker:
    """Durable lifecycle owner for optional Evidence/Proposition embedding generations."""

    def __init__(
        self,
        connect: ConnectionFactory,
        index: PostgresEmbeddingIndex,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._index = index
        self._clock = clock or SystemClock()

    def enqueue(
        self,
        tenant_id: TenantId,
        generation_id: str,
        *,
        rebuild_active: bool = False,
    ) -> SignalIndexJob:
        target = self._index.prepare_generation(tenant_id, generation_id)
        if target.status != "building":
            raise ValueError("signal-index jobs require a building embedding generation")
        replaces_generation_id: str | None = None
        if rebuild_active:
            with self._connect() as connection, connection.transaction():
                row = connection.execute(
                    "SELECT generation_id FROM retrieval.embedding_generations "
                    "WHERE tenant_id = %s AND status = 'active'",
                    (str(tenant_id),),
                ).fetchone()
            if row is None:
                raise ValueError("signal-index rebuild requires an active generation")
            replaces_generation_id = row[0]
        job_id = self._job_id(
            tenant_id,
            generation_id,
            target.target_semantic_version,
            target.target_evidence_sequence,
            replaces_generation_id,
        )
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO retrieval.signal_index_jobs (
                    tenant_id, job_id, generation_id, replaces_generation_id,
                    model_id, model_digest, dimensions,
                    target_semantic_version, target_evidence_sequence, state,
                    requested_at, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'QUEUED', %s, %s)
                ON CONFLICT (tenant_id, job_id) DO NOTHING
                """,
                (
                    str(tenant_id),
                    job_id,
                    generation_id,
                    replaces_generation_id,
                    self._index.model_id,
                    self._index.model_digest,
                    self._index.dimensions,
                    target.target_semantic_version,
                    target.target_evidence_sequence,
                    now,
                    now,
                ),
            )
            cursor.execute(
                "SELECT * FROM retrieval.signal_index_jobs WHERE tenant_id = %s AND job_id = %s",
                (str(tenant_id), job_id),
            )
            row = cursor.fetchone()
        if row is None:
            raise RuntimeError("failed to persist signal-index job")
        expected = (
            generation_id,
            replaces_generation_id,
            self._index.model_id,
            self._index.model_digest,
            self._index.dimensions,
            target.target_semantic_version,
            target.target_evidence_sequence,
        )
        actual = (
            row["generation_id"],
            row["replaces_generation_id"],
            row["model_id"],
            row["model_digest"],
            int(row["dimensions"]),
            int(row["target_semantic_version"]),
            int(row["target_evidence_sequence"]),
        )
        if actual != expected:
            raise ValueError("signal-index job identity collision")
        return self._job(row)

    def claim_one(
        self,
        tenant_id: TenantId,
        *,
        worker_id: str,
        lease_until: datetime,
    ) -> SignalIndexJob | None:
        if not worker_id.strip():
            raise ValueError("signal-index worker_id cannot be blank")
        now = self._clock.now()
        if lease_until <= now:
            raise ValueError("signal-index lease must end in the future")
        if lease_until - now > timedelta(hours=1):
            raise ValueError("signal-index lease cannot exceed one hour")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT *
                FROM retrieval.signal_index_jobs
                WHERE tenant_id = %s
                  AND (
                      state = 'QUEUED'
                      OR (state = 'RUNNING' AND lease_expires_at <= %s)
                  )
                ORDER BY requested_at, job_id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """,
                (str(tenant_id), now),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            if row["state"] == "RUNNING":
                cursor.execute(
                    """
                    UPDATE retrieval.signal_index_attempts
                    SET state = 'FAILED', failure_code = 'lease_expired', completed_at = %s
                    WHERE tenant_id = %s AND job_id = %s AND attempt_number = %s
                      AND state = 'RUNNING'
                    """,
                    (now, str(tenant_id), row["job_id"], row["attempt_number"]),
                )
            attempt = int(row["attempt_number"]) + 1
            cursor.execute(
                """
                UPDATE retrieval.signal_index_jobs
                SET state = 'RUNNING', attempt_number = %s, lease_owner = %s,
                    lease_expires_at = %s, last_failure_code = NULL, updated_at = %s
                WHERE tenant_id = %s AND job_id = %s
                RETURNING *
                """,
                (attempt, worker_id, lease_until, now, str(tenant_id), row["job_id"]),
            )
            claimed = cursor.fetchone()
            if claimed is None:
                raise RuntimeError("failed to claim signal-index job")
            cursor.execute(
                """
                INSERT INTO retrieval.signal_index_attempts (
                    tenant_id, job_id, attempt_number, worker_id, state, started_at
                ) VALUES (%s, %s, %s, %s, 'RUNNING', %s)
                """,
                (str(tenant_id), row["job_id"], attempt, worker_id, now),
            )
        return self._job(claimed)

    def run_one(
        self,
        tenant_id: TenantId,
        *,
        worker_id: str,
        lease_until: datetime,
        batch_size: int = 100,
    ) -> SignalIndexJob | None:
        job = self.claim_one(tenant_id, worker_id=worker_id, lease_until=lease_until)
        if job is None:
            return None
        lease_duration = lease_until - self._clock.now()

        def continue_requested() -> bool:
            heartbeat_now = self._clock.now()
            with self._connect() as connection, connection.transaction():
                row = connection.execute(
                    """
                    UPDATE retrieval.signal_index_jobs
                    SET lease_expires_at = %s, updated_at = %s
                    WHERE tenant_id = %s AND job_id = %s
                      AND state = 'RUNNING' AND lease_owner = %s AND attempt_number = %s
                      AND lease_expires_at > %s
                    RETURNING state
                    """,
                    (
                        heartbeat_now + lease_duration,
                        heartbeat_now,
                        job.tenant_id,
                        job.job_id,
                        worker_id,
                        job.attempt_number,
                        heartbeat_now,
                    ),
                ).fetchone()
            return row is not None

        try:
            projection = self._index.refresh_generation(
                TenantId(job.tenant_id),
                job.generation_id,
                batch_size=batch_size,
                continue_requested=continue_requested,
            )
        except EmbeddingGenerationInterrupted:
            return self._finish_interrupted(job, worker_id)
        except Exception as error:
            return self._finish_failed(job, worker_id, type(error).__name__)
        return self._activate_and_complete(
            job,
            worker_id,
            projection.embedded_propositions,
            projection.embedded_evidence,
        )

    def request_cancel(
        self, tenant_id: TenantId, job_id: str, *, requested_by: str
    ) -> SignalIndexJob:
        if not requested_by.strip():
            raise ValueError("signal-index cancellation requester cannot be blank")
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock_job(connection, tenant_id, job_id)
            cursor.execute(
                "SELECT * FROM retrieval.signal_index_jobs "
                "WHERE tenant_id = %s AND job_id = %s FOR UPDATE",
                (str(tenant_id), job_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise ValueError("signal-index job does not exist")
            state = str(row["state"])
            if state == "QUEUED":
                state = "CANCELLED"
                cursor.execute(
                    """
                    UPDATE retrieval.signal_index_jobs
                    SET state = 'CANCELLED', completed_at = %s, updated_at = %s
                    WHERE tenant_id = %s AND job_id = %s
                    RETURNING *
                    """,
                    (now, now, str(tenant_id), job_id),
                )
                row = cursor.fetchone()
            elif state == "RUNNING":
                cursor.execute(
                    """
                    UPDATE retrieval.signal_index_jobs
                    SET state = 'CANCEL_REQUESTED', updated_at = %s
                    WHERE tenant_id = %s AND job_id = %s
                    RETURNING *
                    """,
                    (now, str(tenant_id), job_id),
                )
                row = cursor.fetchone()
            self._record_control(cursor, tenant_id, job_id, "CANCEL", requested_by, now)
        if row is None:
            raise RuntimeError("failed to apply signal-index cancellation")
        return self._job(row)

    def retry(self, tenant_id: TenantId, job_id: str, *, requested_by: str) -> SignalIndexJob:
        if not requested_by.strip():
            raise ValueError("signal-index retry requester cannot be blank")
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock_job(connection, tenant_id, job_id)
            cursor.execute(
                """
                UPDATE retrieval.signal_index_jobs
                SET state = 'QUEUED', lease_owner = NULL, lease_expires_at = NULL,
                    last_failure_code = NULL, completed_at = NULL, updated_at = %s
                WHERE tenant_id = %s AND job_id = %s AND state IN ('FAILED', 'CANCELLED')
                RETURNING *
                """,
                (now, str(tenant_id), job_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise ValueError("only failed or cancelled signal-index jobs can be retried")
            self._record_control(cursor, tenant_id, job_id, "RETRY", requested_by, now)
        return self._job(row)

    def health(self, tenant_id: TenantId) -> SignalIndexHealth:
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                """
                SELECT active.generation_id,
                       GREATEST(COALESCE(version.last_semantic_version, 0)
                           - COALESCE(active.indexed_semantic_version, 0), 0),
                       GREATEST(COALESCE(sequence.last_evidence_sequence, 0)
                           - COALESCE(active.indexed_evidence_sequence, 0), 0),
                       count(*) FILTER (WHERE job.state = 'QUEUED'),
                       count(*) FILTER (WHERE job.state IN ('RUNNING', 'CANCEL_REQUESTED')),
                       count(*) FILTER (WHERE job.state = 'FAILED')
                FROM (SELECT %s::text AS tenant_id) AS tenant
                LEFT JOIN memory.tenant_versions AS version
                  ON version.tenant_id = tenant.tenant_id
                LEFT JOIN evidence.tenant_sequences AS sequence
                  ON sequence.tenant_id = tenant.tenant_id
                LEFT JOIN retrieval.embedding_generations AS active
                  ON active.tenant_id = tenant.tenant_id AND active.status = 'active'
                LEFT JOIN retrieval.signal_index_jobs AS job
                  ON job.tenant_id = tenant.tenant_id
                GROUP BY active.generation_id, active.indexed_semantic_version,
                         active.indexed_evidence_sequence, version.last_semantic_version,
                         sequence.last_evidence_sequence
                """,
                (str(tenant_id),),
            ).fetchone()
        if row is None:
            raise RuntimeError("failed to inspect signal-index health")
        return SignalIndexHealth(
            tenant_id=str(tenant_id),
            active_generation_id=row[0],
            semantic_lag=int(row[1]),
            evidence_lag=int(row[2]),
            queued_jobs=int(row[3]),
            running_jobs=int(row[4]),
            failed_jobs=int(row[5]),
        )

    def retention_candidates(
        self, tenant_id: TenantId, *, activated_before: datetime
    ) -> tuple[str, ...]:
        """Inspect safe policy candidates without deleting replayable derived generations."""

        with self._connect() as connection, connection.transaction():
            rows = connection.execute(
                """
                SELECT generation_id
                FROM retrieval.embedding_generations
                WHERE tenant_id = %s AND status = 'retiring' AND activated_at < %s
                ORDER BY activated_at, generation_id
                """,
                (str(tenant_id), activated_before),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def _activate_and_complete(
        self,
        job: SignalIndexJob,
        worker_id: str,
        embedded_propositions: int,
        embedded_evidence: int,
    ) -> SignalIndexJob:
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock_job(connection, TenantId(job.tenant_id), job.job_id)
            cursor.execute(
                """
                SELECT * FROM retrieval.signal_index_jobs
                WHERE tenant_id = %s AND job_id = %s FOR UPDATE
                """,
                (job.tenant_id, job.job_id),
            )
            row = cursor.fetchone()
            if not self._owns(row, job, worker_id, state="RUNNING"):
                if row is not None and row["state"] == "CANCEL_REQUESTED":
                    return self._cancel_locked(cursor, row, now)
                raise RuntimeError("signal-index lease was lost before activation")
            try:
                self._index.activate_generation(
                    TenantId(job.tenant_id),
                    job.generation_id,
                    replaces_generation_id=job.replaces_generation_id,
                )
            except EmbeddingGenerationSuperseded:
                cursor.execute(
                    """
                    UPDATE retrieval.signal_index_jobs
                    SET state = 'SUPERSEDED', lease_owner = NULL, lease_expires_at = NULL,
                        completed_at = %s, updated_at = %s
                    WHERE tenant_id = %s AND job_id = %s
                    RETURNING *
                    """,
                    (now, now, job.tenant_id, job.job_id),
                )
                superseded = cursor.fetchone()
                cursor.execute(
                    """
                    UPDATE retrieval.signal_index_attempts
                    SET state = 'SUPERSEDED', embedded_propositions = %s,
                        embedded_evidence = %s, completed_at = %s
                    WHERE tenant_id = %s AND job_id = %s AND attempt_number = %s
                    """,
                    (
                        embedded_propositions,
                        embedded_evidence,
                        now,
                        job.tenant_id,
                        job.job_id,
                        job.attempt_number,
                    ),
                )
                if superseded is None:
                    raise RuntimeError("failed to supersede signal-index job") from None
                return self._job(superseded)
            cursor.execute(
                """
                UPDATE retrieval.signal_index_jobs
                SET state = 'COMPLETE', lease_owner = NULL, lease_expires_at = NULL,
                    completed_at = %s, updated_at = %s
                WHERE tenant_id = %s AND job_id = %s
                RETURNING *
                """,
                (now, now, job.tenant_id, job.job_id),
            )
            completed = cursor.fetchone()
            cursor.execute(
                """
                UPDATE retrieval.signal_index_attempts
                SET state = 'COMPLETE', embedded_propositions = %s, embedded_evidence = %s,
                    completed_at = %s
                WHERE tenant_id = %s AND job_id = %s AND attempt_number = %s
                """,
                (
                    embedded_propositions,
                    embedded_evidence,
                    now,
                    job.tenant_id,
                    job.job_id,
                    job.attempt_number,
                ),
            )
        if completed is None:
            raise RuntimeError("failed to complete signal-index job")
        return self._job(completed)

    def _finish_interrupted(self, job: SignalIndexJob, worker_id: str) -> SignalIndexJob:
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            self._lock_job(connection, TenantId(job.tenant_id), job.job_id)
            cursor.execute(
                "SELECT * FROM retrieval.signal_index_jobs "
                "WHERE tenant_id = %s AND job_id = %s FOR UPDATE",
                (job.tenant_id, job.job_id),
            )
            row = cursor.fetchone()
            if row is not None and row["state"] == "CANCEL_REQUESTED":
                return self._cancel_locked(cursor, row, now)
        return self._finish_failed(job, worker_id, "lease_lost")

    def _finish_failed(
        self, job: SignalIndexJob, worker_id: str, failure_code: str
    ) -> SignalIndexJob:
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                UPDATE retrieval.signal_index_jobs
                SET state = 'FAILED', lease_owner = NULL, lease_expires_at = NULL,
                    last_failure_code = %s, updated_at = %s
                WHERE tenant_id = %s AND job_id = %s AND state = 'RUNNING'
                  AND lease_owner = %s AND attempt_number = %s
                RETURNING *
                """,
                (
                    failure_code,
                    now,
                    job.tenant_id,
                    job.job_id,
                    worker_id,
                    job.attempt_number,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                cursor.execute(
                    "SELECT * FROM retrieval.signal_index_jobs "
                    "WHERE tenant_id = %s AND job_id = %s",
                    (job.tenant_id, job.job_id),
                )
                row = cursor.fetchone()
            cursor.execute(
                """
                UPDATE retrieval.signal_index_attempts
                SET state = 'FAILED', failure_code = %s, completed_at = %s
                WHERE tenant_id = %s AND job_id = %s AND attempt_number = %s
                  AND state = 'RUNNING'
                """,
                (failure_code, now, job.tenant_id, job.job_id, job.attempt_number),
            )
        if row is None:
            raise RuntimeError("signal-index job disappeared during failure handling")
        return self._job(row)

    def _cancel_locked(self, cursor: Any, row: dict[str, Any], now: datetime) -> SignalIndexJob:
        cursor.execute(
            """
            UPDATE retrieval.signal_index_jobs
            SET state = 'CANCELLED', lease_owner = NULL, lease_expires_at = NULL,
                completed_at = %s, updated_at = %s
            WHERE tenant_id = %s AND job_id = %s
            RETURNING *
            """,
            (now, now, row["tenant_id"], row["job_id"]),
        )
        cancelled = cursor.fetchone()
        cursor.execute(
            """
            UPDATE retrieval.signal_index_attempts
            SET state = 'CANCELLED', completed_at = %s
            WHERE tenant_id = %s AND job_id = %s AND attempt_number = %s
              AND state = 'RUNNING'
            """,
            (now, row["tenant_id"], row["job_id"], row["attempt_number"]),
        )
        if cancelled is None:
            raise RuntimeError("failed to cancel signal-index job")
        return self._job(cancelled)

    @staticmethod
    def _owns(
        row: dict[str, Any] | None,
        job: SignalIndexJob,
        worker_id: str,
        *,
        state: str,
    ) -> bool:
        return bool(
            row is not None
            and row["state"] == state
            and row["lease_owner"] == worker_id
            and int(row["attempt_number"]) == job.attempt_number
        )

    def _job_id(
        self,
        tenant_id: TenantId,
        generation_id: str,
        target_semantic_version: int,
        target_evidence_sequence: int,
        replaces_generation_id: str | None,
    ) -> str:
        payload = json.dumps(
            {
                "dimensions": self._index.dimensions,
                "generation_id": generation_id,
                "model_digest": self._index.model_digest,
                "model_id": self._index.model_id,
                "replaces_generation_id": replaces_generation_id,
                "target_evidence_sequence": target_evidence_sequence,
                "target_semantic_version": target_semantic_version,
                "tenant_id": str(tenant_id),
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        return f"six_v1_{hashlib.sha256(payload).hexdigest()}"

    @staticmethod
    def _lock_job(connection: Connection[Any], tenant_id: TenantId, job_id: str) -> None:
        connection.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"signal-index:{tenant_id}:{job_id}",),
        )

    @staticmethod
    def _record_control(
        cursor: Any,
        tenant_id: TenantId,
        job_id: str,
        action: str,
        requested_by: str,
        now: datetime,
    ) -> None:
        cursor.execute(
            """
            INSERT INTO retrieval.signal_index_controls (
                tenant_id, job_id, control_sequence, action, requested_by, requested_at
            )
            SELECT %s, %s, COALESCE(max(control_sequence), 0) + 1, %s, %s, %s
            FROM retrieval.signal_index_controls
            WHERE tenant_id = %s AND job_id = %s
            """,
            (
                str(tenant_id),
                job_id,
                action,
                requested_by,
                now,
                str(tenant_id),
                job_id,
            ),
        )

    @staticmethod
    def _job(row: dict[str, Any]) -> SignalIndexJob:
        return SignalIndexJob(
            tenant_id=row["tenant_id"],
            job_id=row["job_id"],
            generation_id=row["generation_id"],
            replaces_generation_id=row["replaces_generation_id"],
            state=row["state"],
            attempt_number=int(row["attempt_number"]),
            target_semantic_version=int(row["target_semantic_version"]),
            target_evidence_sequence=int(row["target_evidence_sequence"]),
            lease_owner=row["lease_owner"],
            lease_expires_at=row["lease_expires_at"],
        )
