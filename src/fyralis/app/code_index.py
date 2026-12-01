from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Protocol

from psycopg import Connection
from psycopg.errors import UniqueViolation
from psycopg.rows import dict_row
from pydantic import Field

from fyralis.code_index import (
    CodeIndexAuthorityV1,
    CodeIndexBuildInterrupted,
    CodeIndexGenerationIdentityV1,
    CodeIndexGenerationSuperseded,
    CodeIndexServiceV1,
    derive_code_index_generation_id_v1,
)
from fyralis.code_index.service import CodeEmbeddingModelV1, CodeIndexBuildYielded
from fyralis.foundation import Clock, Contract, SystemClock, TenantId

ConnectionFactory = Callable[[], Connection[Any]]
AuthorityReader = Callable[[TenantId, str], CodeIndexAuthorityV1]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class CodeIndexSnapshotV1(Contract):
    """Opaque reference to an immutable, externally verified exact snapshot."""

    custody_key: Annotated[str, Field(min_length=1, max_length=1024)]
    custody_digest: Sha256Hex
    generation_id: Annotated[str, Field(pattern=r"^gix_v1_[a-f0-9]{64}$")] | None = None


class CodeIndexSnapshotResolverV1(Protocol):
    def resolve(self, snapshot: CodeIndexSnapshotV1) -> Path: ...


@dataclass(frozen=True)
class CodeIndexJob:
    tenant_id: str
    job_id: str
    generation_id: str
    state: str
    attempt_number: int
    lease_owner: str | None
    lease_expires_at: datetime | None
    last_failure_code: str | None


@dataclass(frozen=True)
class CodeIndexHealth:
    tenant_id: str
    queued_jobs: int
    running_jobs: int
    failed_jobs: int
    superseded_jobs: int


class CodeIndexWorker:
    """Durable owner for exact-snapshot, rebuildable code-index generations."""

    def __init__(
        self,
        connect: ConnectionFactory,
        service: CodeIndexServiceV1,
        *,
        snapshot_resolver: CodeIndexSnapshotResolverV1,
        authority_reader: AuthorityReader,
        embedding_model: CodeEmbeddingModelV1 | None = None,
        source_instance_id: str | None = None,
        shutdown_requested: Callable[[], bool] | None = None,
        prefer_lexical_jobs: bool = False,
        between_embedding_batches: (
            Callable[[CodeIndexGenerationIdentityV1, Callable[[], bool]], bool] | None
        ) = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._service = service
        self._snapshot_resolver = snapshot_resolver
        self._authority_reader = authority_reader
        self._embedding_model = embedding_model
        self._source_instance_id = source_instance_id
        self._shutdown_requested = shutdown_requested or (lambda: False)
        self._prefer_lexical_jobs = prefer_lexical_jobs
        self._between_embedding_batches = between_embedding_batches
        self._clock = clock or SystemClock()

    def enqueue(
        self,
        identity: CodeIndexGenerationIdentityV1,
        *,
        snapshot: CodeIndexSnapshotV1,
    ) -> CodeIndexJob:
        identity = CodeIndexGenerationIdentityV1.model_validate(
            identity.model_dump(mode="python"), strict=True
        )
        snapshot = CodeIndexSnapshotV1.model_validate(
            snapshot.model_dump(mode="python"), strict=True
        )
        if (
            self._source_instance_id is not None
            and identity.source_instance_id != self._source_instance_id
        ):
            raise PermissionError("code-index worker cannot enqueue another source")
        authority = self._authority_reader(identity.tenant_id, str(identity.source_instance_id))
        self._assert_authority(identity, authority)
        if identity.embedding_model_digest is not None and (
            self._embedding_model is None
            or self._embedding_model.model_digest != identity.embedding_model_digest
            or self._embedding_model.dimensions != identity.embedding_dimensions
        ):
            raise ValueError("code-index job requires its exact configured embedding model")
        generation_id = derive_code_index_generation_id_v1(identity)
        if snapshot.generation_id is not None and snapshot.generation_id != generation_id:
            raise ValueError("code-index snapshot generation does not match job generation")
        with self._connect() as connection, connection.transaction():
            head = connection.execute(
                """
                SELECT current_generation_id
                FROM retrieval.code_repository_heads
                WHERE tenant_id=%s AND source_instance_id=%s AND provider_repository_id=%s
                """,
                (
                    str(identity.tenant_id),
                    str(identity.source_instance_id),
                    identity.provider_repository_id,
                ),
            ).fetchone()
        expected_head = None if head is None else str(head[0])
        job_id = self._job_id(identity, snapshot)
        now = self._clock.now()
        values = (
            str(identity.tenant_id),
            job_id,
            generation_id,
            str(identity.source_instance_id),
            authority.connector_installation_id,
            identity.installation_generation,
            identity.provider_repository_id,
            identity.repository_commit_sha,
            identity.branch_role,
            json.dumps(identity.model_dump(mode="json")),
            snapshot.custody_key,
            snapshot.custody_digest,
            1_000_000,
            100_000,
            2_000_000_000,
            expected_head,
            now,
            now,
        )
        try:
            with (
                self._connect() as connection,
                connection.transaction(),
                connection.cursor(row_factory=dict_row) as cursor,
            ):
                cursor.execute(
                    """
                    INSERT INTO retrieval.code_index_jobs (
                        tenant_id, job_id, generation_id, source_instance_id,
                        connector_installation_id, installation_generation,
                        provider_repository_id, repository_commit_sha, branch_role,
                        generation_identity, custody_key, custody_digest,
                        maximum_file_bytes, maximum_inventory_files, maximum_inventory_bytes,
                        expected_current_generation_id, state, requested_at, updated_at
                    ) VALUES (
                        %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'QUEUED',%s,%s
                    ) ON CONFLICT (tenant_id, job_id) DO NOTHING
                    """,
                    values,
                )
                cursor.execute(
                    "SELECT * FROM retrieval.code_index_jobs WHERE tenant_id=%s AND job_id=%s",
                    (str(identity.tenant_id), job_id),
                )
                row = cursor.fetchone()
        except UniqueViolation as error:
            raise ValueError(
                "code-index generation already has a different job identity"
            ) from error
        if row is None:
            raise RuntimeError("failed to persist code-index job")
        expected = (
            generation_id,
            json.loads(values[9]),
            snapshot.custody_key,
            snapshot.custody_digest,
        )
        actual = (
            row["generation_id"],
            row["generation_identity"],
            row["custody_key"],
            row["custody_digest"],
        )
        if actual != expected:
            raise ValueError("code-index job identity collision")
        return self._job(row)

    def claim_one(
        self,
        tenant_id: TenantId,
        *,
        worker_id: str,
        lease_until: datetime,
    ) -> CodeIndexJob | None:
        if not worker_id.strip():
            raise ValueError("code-index worker_id cannot be blank")
        now = self._clock.now()
        if lease_until <= now or lease_until - now > timedelta(hours=1):
            raise ValueError("code-index lease must be future and at most one hour")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                SELECT * FROM retrieval.code_index_jobs
                WHERE tenant_id=%s
                AND (%s::text IS NULL OR source_instance_id=%s) AND (
                    state='QUEUED'
                    OR (state IN ('RUNNING','CANCEL_REQUESTED') AND lease_expires_at <= %s)
                )
                ORDER BY CASE WHEN %s AND
                    generation_identity->>'embedding_model_digest' IS NOT NULL THEN 1 ELSE 0 END,
                    requested_at, job_id FOR UPDATE SKIP LOCKED LIMIT 1
                """,
                (
                    str(tenant_id),
                    self._source_instance_id,
                    self._source_instance_id,
                    now,
                    self._prefer_lexical_jobs,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            if row["state"] == "CANCEL_REQUESTED":
                cursor.execute(
                    """UPDATE retrieval.code_index_jobs
                       SET state='CANCELLED', lease_owner=NULL, lease_expires_at=NULL,
                           completed_at=%s, updated_at=%s
                       WHERE tenant_id=%s AND job_id=%s""",
                    (now, now, str(tenant_id), row["job_id"]),
                )
                cursor.execute(
                    """UPDATE retrieval.code_index_attempts
                       SET state='CANCELLED', completed_at=%s
                       WHERE tenant_id=%s AND job_id=%s AND attempt_number=%s
                         AND state='RUNNING'""",
                    (now, str(tenant_id), row["job_id"], row["attempt_number"]),
                )
                return None
            if row["state"] == "RUNNING":
                cursor.execute(
                    """UPDATE retrieval.code_index_attempts
                       SET state='FAILED', failure_code='lease_expired', completed_at=%s
                       WHERE tenant_id=%s AND job_id=%s AND attempt_number=%s
                         AND state='RUNNING'""",
                    (now, str(tenant_id), row["job_id"], row["attempt_number"]),
                )
            attempt = int(row["attempt_number"]) + 1
            cursor.execute(
                """UPDATE retrieval.code_index_jobs
                   SET state='RUNNING', attempt_number=%s, lease_owner=%s,
                       lease_expires_at=%s, last_failure_code=NULL, updated_at=%s
                   WHERE tenant_id=%s AND job_id=%s RETURNING *""",
                (attempt, worker_id, lease_until, now, str(tenant_id), row["job_id"]),
            )
            claimed = cursor.fetchone()
            cursor.execute(
                """INSERT INTO retrieval.code_index_attempts
                   (tenant_id, job_id, attempt_number, worker_id, state, started_at)
                   VALUES (%s,%s,%s,%s,'RUNNING',%s)""",
                (str(tenant_id), row["job_id"], attempt, worker_id, now),
            )
        if claimed is None:
            raise RuntimeError("failed to claim code-index job")
        return self._job(claimed)

    def run_one(
        self,
        tenant_id: TenantId,
        *,
        worker_id: str,
        lease_until: datetime,
    ) -> CodeIndexJob | None:
        job = self.claim_one(tenant_id, worker_id=worker_id, lease_until=lease_until)
        if job is None:
            return None
        row = self._load(job.tenant_id, job.job_id)
        identity = CodeIndexGenerationIdentityV1.model_validate(
            row["generation_identity"], strict=True
        )
        snapshot = CodeIndexSnapshotV1(
            custody_key=row["custody_key"],
            custody_digest=row["custody_digest"],
            generation_id=row["generation_id"]
            if row["custody_key"].startswith("code/v1/")
            else None,
        )
        lease_duration = lease_until - self._clock.now()

        def continue_requested() -> bool:
            if self._shutdown_requested():
                raise CodeIndexBuildInterrupted("code-index worker is stopping")
            now = self._clock.now()
            with self._connect() as connection, connection.transaction():
                owned = connection.execute(
                    """UPDATE retrieval.code_index_jobs SET lease_expires_at=%s, updated_at=%s
                       WHERE tenant_id=%s AND job_id=%s AND state='RUNNING'
                         AND lease_owner=%s AND attempt_number=%s AND lease_expires_at > %s
                       RETURNING 1""",
                    (
                        now + lease_duration,
                        now,
                        job.tenant_id,
                        job.job_id,
                        worker_id,
                        job.attempt_number,
                        now,
                    ),
                ).fetchone()
            return owned is not None

        def authority_reader() -> CodeIndexAuthorityV1:
            authority = self._authority_reader(identity.tenant_id, str(identity.source_instance_id))
            if authority.connector_installation_id != row["connector_installation_id"]:
                raise PermissionError("code-index connector installation changed after enqueue")
            return authority

        def assert_expected_head() -> None:
            if identity.branch_role == "default":
                with self._connect() as connection:
                    head = connection.execute(
                        """SELECT current_generation_id FROM retrieval.code_repository_heads
                        WHERE tenant_id=%s AND source_instance_id=%s
                          AND provider_repository_id=%s""",
                        (
                            job.tenant_id,
                            str(identity.source_instance_id),
                            identity.provider_repository_id,
                        ),
                    ).fetchone()
                current = None if head is None else head[0]
                if current not in (row["expected_current_generation_id"], job.generation_id):
                    raise CodeIndexGenerationSuperseded("default head changed before indexing")

        def embedding_progress(total: int, reused: int, completed: int) -> None:
            del total, reused, completed
            if not continue_requested():
                raise CodeIndexBuildInterrupted("code-index lease changed between batches")
            if self._between_embedding_batches is not None and self._between_embedding_batches(
                identity, continue_requested
            ):
                raise CodeIndexBuildYielded("queued lexical work takes priority")
            assert_expected_head()
            if not continue_requested():
                raise CodeIndexBuildInterrupted("code-index lease changed during acquisition")

        try:
            current_authority = authority_reader()
            self._assert_authority(identity, current_authority)
            assert_expected_head()
            root = self._snapshot_resolver.resolve(snapshot)
            self._service.build(
                root,
                identity=identity,
                authority=current_authority,
                embedding_model=(
                    self._embedding_model if identity.embedding_model_digest is not None else None
                ),
                authority_reader=authority_reader,
                continue_requested=continue_requested,
                expected_current_generation_id=row["expected_current_generation_id"],
                embedding_progress=(
                    embedding_progress
                    if self._between_embedding_batches is not None
                    and identity.embedding_model_digest is not None
                    else None
                ),
            )
        except CodeIndexGenerationSuperseded:
            return self._finish(job, worker_id, "SUPERSEDED", None)
        except CodeIndexBuildYielded:
            return self._requeue(job, worker_id, reason="lexical_priority")
        except CodeIndexBuildInterrupted:
            if self._shutdown_requested():
                return self._requeue(job, worker_id, reason="worker_shutdown")
            return self._finish_interrupted(job, worker_id)
        except PermissionError:
            current = self._authority_reader(identity.tenant_id, str(identity.source_instance_id))
            self._service.reconcile_access(current)
            return self._finish(job, worker_id, "FAILED", "authority_denied")
        except Exception as error:
            return self._finish(job, worker_id, "FAILED", type(error).__name__)
        return self._finish(job, worker_id, "COMPLETE", None)

    def _requeue(self, job: CodeIndexJob, worker_id: str, *, reason: str) -> CodeIndexJob:
        now = self._clock.now()
        with self._connect() as c, c.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                """UPDATE retrieval.code_index_jobs SET state='QUEUED',lease_owner=NULL,
                   lease_expires_at=NULL,last_failure_code=%s,updated_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND state='RUNNING' AND lease_owner=%s
                     AND attempt_number=%s AND lease_expires_at>%s RETURNING *""",
                (reason, now, job.tenant_id, job.job_id, worker_id, job.attempt_number, now),
            ).fetchone()
            if row is not None:
                c.execute(
                    """UPDATE retrieval.code_index_attempts SET state='FAILED',
                    failure_code=%s,completed_at=%s
                    WHERE tenant_id=%s AND job_id=%s AND attempt_number=%s AND state='RUNNING'""",
                    (reason, now, job.tenant_id, job.job_id, job.attempt_number),
                )
                return self._job(row)
        # A cancellation or another owner still controls the existing terminal path.
        return self._finish_interrupted(job, worker_id)

    def request_cancel(
        self, tenant_id: TenantId, job_id: str, *, requested_by: str
    ) -> CodeIndexJob:
        if not requested_by.strip():
            raise ValueError("code-index cancellation requester cannot be blank")
        now = self._clock.now()
        loaded = self._load(str(tenant_id), job_id)
        identity = CodeIndexGenerationIdentityV1.model_validate(
            loaded["generation_identity"], strict=True
        )
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            connection.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (
                    f"fyralis-code-index-v1:{identity.tenant_id}:"
                    f"{identity.source_instance_id}:{identity.provider_repository_id}",
                ),
            )
            cursor.execute(
                "SELECT * FROM retrieval.code_index_jobs "
                "WHERE tenant_id=%s AND job_id=%s FOR UPDATE",
                (str(tenant_id), job_id),
            )
            row = cursor.fetchone()
            if row is None:
                raise ValueError("code-index job does not exist")
            if row["state"] == "QUEUED":
                cursor.execute(
                    """UPDATE retrieval.code_index_jobs
                       SET state='CANCELLED', completed_at=%s, updated_at=%s
                       WHERE tenant_id=%s AND job_id=%s RETURNING *""",
                    (now, now, str(tenant_id), job_id),
                )
                row = cursor.fetchone()
            elif row["state"] == "RUNNING":
                published = cursor.execute(
                    """SELECT 1 FROM retrieval.code_index_generations
                       WHERE tenant_id=%s AND generation_id=%s
                         AND status IN ('ready','current')""",
                    (str(tenant_id), row["generation_id"]),
                ).fetchone()
                if published is None:
                    cursor.execute(
                        """UPDATE retrieval.code_index_jobs
                           SET state='CANCEL_REQUESTED', updated_at=%s
                           WHERE tenant_id=%s AND job_id=%s RETURNING *""",
                        (now, str(tenant_id), job_id),
                    )
                    row = cursor.fetchone()
                else:
                    cursor.execute(
                        """UPDATE retrieval.code_index_jobs
                           SET state='COMPLETE', lease_owner=NULL, lease_expires_at=NULL,
                               completed_at=%s, updated_at=%s
                           WHERE tenant_id=%s AND job_id=%s RETURNING *""",
                        (now, now, str(tenant_id), job_id),
                    )
                    row = cursor.fetchone()
                    cursor.execute(
                        """UPDATE retrieval.code_index_attempts
                           SET state='COMPLETE', completed_at=%s
                           WHERE tenant_id=%s AND job_id=%s AND state='RUNNING'""",
                        (now, str(tenant_id), job_id),
                    )
            self._record_control(cursor, tenant_id, job_id, "CANCEL", requested_by, now)
        if row is None:
            raise RuntimeError("failed to cancel code-index job")
        return self._job(row)

    def retry(
        self,
        tenant_id: TenantId,
        job_id: str,
        *,
        requested_by: str,
        verified_lexical_head: str | None = None,
    ) -> CodeIndexJob:
        if not requested_by.strip():
            raise ValueError("code-index retry requester cannot be blank")
        now = self._clock.now()
        if verified_lexical_head is not None:
            saved = self._load(str(tenant_id), job_id)
            identity = CodeIndexGenerationIdentityV1.model_validate(
                saved["generation_identity"], strict=True
            )
            self._assert_authority(
                identity,
                self._authority_reader(identity.tenant_id, str(identity.source_instance_id)),
            )
            lexical = identity.model_copy(
                update={"embedding_model_digest": None, "embedding_dimensions": None}
            )
            if (
                identity.branch_role != "default"
                or identity.embedding_model_digest is None
                or derive_code_index_generation_id_v1(lexical) != verified_lexical_head
                or saved["expected_current_generation_id"] != verified_lexical_head
            ):
                raise PermissionError("background retry requires its exact verified lexical head")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            if verified_lexical_head is not None:
                head = cursor.execute(
                    """SELECT 1 FROM retrieval.code_repository_heads
                    WHERE tenant_id=%s AND source_instance_id=%s AND provider_repository_id=%s
                      AND current_generation_id=%s AND visible FOR UPDATE""",
                    (
                        str(tenant_id),
                        str(identity.source_instance_id),
                        identity.provider_repository_id,
                        verified_lexical_head,
                    ),
                ).fetchone()
                if head is None:
                    raise PermissionError("verified lexical head is no longer current")
            cursor.execute(
                """UPDATE retrieval.code_index_jobs
                   SET state='QUEUED', lease_owner=NULL, lease_expires_at=NULL,
                       last_failure_code=NULL, completed_at=NULL, updated_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND (
                     (%s::text IS NULL AND state IN ('FAILED','CANCELLED')) OR
                     (%s::text IS NOT NULL AND state='SUPERSEDED'))
                   RETURNING *""",
                (now, str(tenant_id), job_id, verified_lexical_head, verified_lexical_head),
            )
            row = cursor.fetchone()
            if row is None:
                raise ValueError("only failed or cancelled code-index jobs can be retried")
            self._record_control(cursor, tenant_id, job_id, "RETRY", requested_by, now)
        return self._job(row)

    def health(self, tenant_id: TenantId) -> CodeIndexHealth:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT count(*) FILTER (WHERE state='QUEUED'),
                          count(*) FILTER (WHERE state IN ('RUNNING','CANCEL_REQUESTED')),
                          count(*) FILTER (WHERE state='FAILED'),
                          count(*) FILTER (WHERE state='SUPERSEDED')
                   FROM retrieval.code_index_jobs WHERE tenant_id=%s""",
                (str(tenant_id),),
            ).fetchone()
        if row is None:
            raise RuntimeError("failed to inspect code-index health")
        return CodeIndexHealth(str(tenant_id), *(int(value) for value in row))

    def _finish_interrupted(self, job: CodeIndexJob, worker_id: str) -> CodeIndexJob:
        now = self._clock.now()
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            # A suspended process may return after its own lease expired. Requeue
            # only that unchanged attempt; never renew its lease or touch a successor.
            cursor.execute(
                """UPDATE retrieval.code_index_jobs
                   SET state='QUEUED', lease_owner=NULL, lease_expires_at=NULL,
                       last_failure_code='lease_expired', completed_at=NULL, updated_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND state='RUNNING'
                     AND lease_owner=%s AND attempt_number=%s AND lease_expires_at<=%s
                   RETURNING *""",
                (now, job.tenant_id, job.job_id, worker_id, job.attempt_number, now),
            )
            requeued = cursor.fetchone()
            if requeued is not None:
                cursor.execute(
                    """UPDATE retrieval.code_index_attempts
                       SET state='FAILED', failure_code='lease_expired', completed_at=%s
                       WHERE tenant_id=%s AND job_id=%s AND attempt_number=%s
                         AND state='RUNNING'""",
                    (now, job.tenant_id, job.job_id, job.attempt_number),
                )
                return self._job(requeued)
        row = self._load(job.tenant_id, job.job_id)
        if row["state"] == "CANCEL_REQUESTED":
            return self._finish(job, worker_id, "CANCELLED", None, allow_cancel=True)
        return self._finish(job, worker_id, "FAILED", "lease_lost")

    def _finish(
        self,
        job: CodeIndexJob,
        worker_id: str,
        state: str,
        failure_code: str | None,
        *,
        allow_cancel: bool = False,
    ) -> CodeIndexJob:
        now = self._clock.now()
        completed_at = now if state in {"COMPLETE", "CANCELLED", "SUPERSEDED"} else None
        allowed_state = "CANCEL_REQUESTED" if allow_cancel else "RUNNING"
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """UPDATE retrieval.code_index_jobs
                   SET state=%s, lease_owner=NULL, lease_expires_at=NULL,
                       last_failure_code=%s, completed_at=%s, updated_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND state=%s
                     AND lease_owner=%s AND attempt_number=%s RETURNING *""",
                (
                    state,
                    failure_code,
                    completed_at,
                    now,
                    job.tenant_id,
                    job.job_id,
                    allowed_state,
                    worker_id,
                    job.attempt_number,
                ),
            )
            row = cursor.fetchone()
            if row is None:
                cursor.execute(
                    "SELECT * FROM retrieval.code_index_jobs WHERE tenant_id=%s AND job_id=%s",
                    (job.tenant_id, job.job_id),
                )
                current = cursor.fetchone()
                if current is not None and current["state"] == "CANCEL_REQUESTED":
                    return self._cancel_locked(cursor, current, now)
                if current is not None and current["state"] == state:
                    return self._job(current)
            cursor.execute(
                """UPDATE retrieval.code_index_attempts
                   SET state=%s, failure_code=%s, completed_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND attempt_number=%s AND state='RUNNING'""",
                (state, failure_code, now, job.tenant_id, job.job_id, job.attempt_number),
            )
        if row is None:
            raise RuntimeError("code-index lease was lost before completion")
        return self._job(row)

    @staticmethod
    def _cancel_locked(cursor: Any, row: dict[str, Any], now: datetime) -> CodeIndexJob:
        cursor.execute(
            """UPDATE retrieval.code_index_jobs
               SET state='CANCELLED', lease_owner=NULL, lease_expires_at=NULL,
                   completed_at=%s, updated_at=%s
               WHERE tenant_id=%s AND job_id=%s RETURNING *""",
            (now, now, row["tenant_id"], row["job_id"]),
        )
        cancelled = cursor.fetchone()
        cursor.execute(
            """UPDATE retrieval.code_index_attempts SET state='CANCELLED', completed_at=%s
               WHERE tenant_id=%s AND job_id=%s AND attempt_number=%s AND state='RUNNING'""",
            (now, row["tenant_id"], row["job_id"], row["attempt_number"]),
        )
        if cancelled is None:
            raise RuntimeError("failed to cancel code-index job")
        return CodeIndexWorker._job(cancelled)

    def _load(self, tenant_id: str, job_id: str) -> dict[str, Any]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT * FROM retrieval.code_index_jobs WHERE tenant_id=%s AND job_id=%s",
                (tenant_id, job_id),
            )
            row = cursor.fetchone()
        if row is None:
            raise ValueError("code-index job does not exist")
        return row

    @staticmethod
    def _assert_authority(
        identity: CodeIndexGenerationIdentityV1, authority: CodeIndexAuthorityV1
    ) -> None:
        if (
            not authority.active
            or authority.tenant_id != identity.tenant_id
            or authority.source_instance_id != identity.source_instance_id
            or authority.installation_generation != identity.installation_generation
            or identity.provider_repository_id not in authority.allowed_repository_ids
        ):
            raise PermissionError("code-index job is outside current authority")

    @staticmethod
    def _job_id(
        identity: CodeIndexGenerationIdentityV1,
        snapshot: CodeIndexSnapshotV1,
    ) -> str:
        payload = json.dumps(
            {
                "identity": identity.model_dump(mode="json"),
                "snapshot": snapshot.model_dump(mode="json"),
            },
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        return f"cix_v1_{hashlib.sha256(payload).hexdigest()}"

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
            """INSERT INTO retrieval.code_index_controls
               (tenant_id, job_id, control_sequence, action, requested_by, requested_at)
               SELECT %s,%s,COALESCE(max(control_sequence),0)+1,%s,%s,%s
               FROM retrieval.code_index_controls WHERE tenant_id=%s AND job_id=%s""",
            (str(tenant_id), job_id, action, requested_by, now, str(tenant_id), job_id),
        )

    @staticmethod
    def _job(row: dict[str, Any]) -> CodeIndexJob:
        return CodeIndexJob(
            tenant_id=row["tenant_id"],
            job_id=row["job_id"],
            generation_id=row["generation_id"],
            state=row["state"],
            attempt_number=int(row["attempt_number"]),
            lease_owner=row["lease_owner"],
            lease_expires_at=row["lease_expires_at"],
            last_failure_code=row["last_failure_code"],
        )
