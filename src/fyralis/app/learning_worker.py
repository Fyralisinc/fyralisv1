"""One independent consumer of committed Assimilation batches; no ingestion callbacks."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.foundation import Clock, EvidenceId, ObjectId, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    state_access_scope_digest,
)
from fyralis.workflows import workflow_digest

BATCHES_PER_LEARNING = 5
LEARNING_SCOPE = "background-learning-v1"


class BackgroundLearningWorker:
    """Call run_once from a separate process. A failed pass never interrupts ingestion."""

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        loop: PostgresScientificLearningLoop,
        retrieval: PostgresRetrieval,
        *,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._loop, self._retrieval = connect, loop, retrieval
        self._clock = clock or SystemClock()

    def run_once(
        self, principal: PrincipalContext, *, fallback_owner_object_id: ObjectId | None = None
    ) -> dict[str, Any]:
        scope = state_access_scope_digest(principal)
        digest = workflow_digest(principal)
        with self._worker_lock(principal) as acquired:
            if not acquired:
                return {"status": "busy"}
            job = self._claim(principal, scope, digest, fallback_owner_object_id)
            return {"status": "not_due"} if job is None else self._execute(principal, job)

    @contextmanager
    def _worker_lock(self, principal: PrincipalContext) -> Iterator[bool]:
        lock_key = (
            f"background-learning:{principal.tenant_id}:{state_access_scope_digest(principal)}"
        )
        with self._connect() as lock:
            lock.autocommit = True
            row = lock.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (lock_key,)
            ).fetchone()
            acquired = row is not None and bool(row[0])
            try:
                yield acquired
            finally:
                if acquired:
                    lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (lock_key,))

    def _scoped_job(self, principal: PrincipalContext, job_id: str) -> dict[str, Any]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                "SELECT * FROM semantic_runs.background_learning_jobs WHERE tenant_id=%s "
                "AND job_id=%s AND access_scope_digest=%s AND principal_digest=%s",
                (
                    str(principal.tenant_id),
                    job_id,
                    state_access_scope_digest(principal),
                    workflow_digest(principal),
                ),
            )
            row = cursor.fetchone()
        if row is None:
            raise ValueError("Learning job is not available to this principal")
        return dict(row)

    def inspect_job(self, principal: PrincipalContext, job_id: str) -> dict[str, Any]:
        job = self._scoped_job(principal, job_id)
        run_ids = tuple(
            dict.fromkeys(
                RunId(item["learning_run_id"]) for item in (job["result"] or {}).get("passes", [])
            )
        ) or (RunId(job_id),)
        blockers = (
            ("job is not failed",)
            if job["status"] != "failed"
            else (self._loop.recovery_blockers(principal, LEARNING_SCOPE, run_ids))
        )
        return {
            "job_id": job_id,
            "status": job["status"],
            "resumable": not blockers,
            "blockers": blockers,
            "result": job["result"],
            "previous_failures": job["recovery_history"],
        }

    def resume_failed(self, principal: PrincipalContext, job_id: str) -> dict[str, Any]:
        with self._worker_lock(principal) as acquired:
            if not acquired:
                return {"status": "busy"}
            inspection = self.inspect_job(principal, job_id)
            if not inspection["resumable"]:
                raise ValueError("Learning recovery refused: " + "; ".join(inspection["blockers"]))
            with self._connect() as connection:
                changed = connection.execute(
                    "UPDATE semantic_runs.background_learning_jobs SET "
                    "recovery_history=recovery_history || jsonb_build_array(result), "
                    "status='running',result=NULL,completed_at=NULL "
                    "WHERE tenant_id=%s AND job_id=%s AND status='failed'",
                    (str(principal.tenant_id), job_id),
                ).rowcount
                if changed != 1:
                    raise RuntimeError("Learning job changed before recovery")
            return self._execute(principal, self._scoped_job(principal, job_id))

    def _claim(
        self,
        principal: PrincipalContext,
        scope: str,
        digest: str,
        fallback_owner_object_id: ObjectId | None = None,
    ) -> dict[str, Any] | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """SELECT * FROM semantic_runs.background_learning_jobs
                   WHERE tenant_id=%s AND access_scope_digest=%s AND principal_digest=%s
                   ORDER BY through_batch_count DESC LIMIT 1""",
                (str(principal.tenant_id), scope, digest),
            )
            previous = cursor.fetchone()
            if previous is not None and previous["status"] == "running":
                return dict(previous)
            if previous is not None and previous["status"] == "completed":
                processed = (previous["result"] or {}).get("processed_through_sequence")
                if processed is None:
                    cursor.execute(
                        "SELECT through_learning_sequence FROM semantic_runs.learning_batches "
                        "WHERE tenant_id=%s AND learning_run_id=%s",
                        (str(principal.tenant_id), previous["job_id"]),
                    )
                    receipt = cursor.fetchone()
                    processed = 0 if receipt is None else receipt["through_learning_sequence"]
                # The global cursor can advance before questions finish. Only the job's
                # acknowledged result establishes that this worker consumed the backlog.
                if self._has_pending_state(
                    principal, processed, previous["observed_through_sequence"]
                ):
                    # Do not erase the historical completion while recovering its backlog.
                    return dict(previous)
            cursor.execute(
                """SELECT 'batch:' || batch_id AS batch_id FROM workflow_assimilation.batches
                   WHERE tenant_id=%s AND principal_digest=%s AND status='complete'
                   UNION ALL
                   SELECT 'single:' || job.event_id AS batch_id
                   FROM workflow_assimilation.jobs job
                   WHERE job.tenant_id=%s AND job.principal_digest=%s AND job.status='complete'
                     AND NOT EXISTS (
                         SELECT 1 FROM workflow_assimilation.batch_members member
                         WHERE member.tenant_id=job.tenant_id AND member.event_id=job.event_id
                     )
                   EXCEPT
                   SELECT unnest(batch_ids) FROM semantic_runs.background_learning_jobs
                   WHERE tenant_id=%s AND access_scope_digest=%s AND principal_digest=%s
                   ORDER BY batch_id""",
                (
                    str(principal.tenant_id),
                    digest,
                    str(principal.tenant_id),
                    digest,
                    str(principal.tenant_id),
                    scope,
                    digest,
                ),
            )
            batch_ids = [row["batch_id"] for row in cursor.fetchall()]
            prior_count = 0 if previous is None else int(previous["through_batch_count"])
            if len(batch_ids) < BATCHES_PER_LEARNING:
                return None
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"observed-state-frontier:{principal.tenant_id}",),
            )
            cursor.execute(
                """SELECT COALESCE(MAX(entry.learning_sequence),0) AS watermark,
                          MAX(effect.created_at) AS latest_formation_at
                   FROM semantic_runs.object_local_state_entry_versions entry
                   JOIN semantic_runs.object_local_state_effects effect
                     ON effect.tenant_id=entry.tenant_id
                    AND effect.effect_id=entry.formation_effect_id
                   WHERE entry.tenant_id=%s AND entry.access_scope_digest=%s
                     AND entry.formation_mode='observed'""",
                (str(principal.tenant_id), scope),
            )
            row = cursor.fetchone()
            assert row is not None
            watermark = int(row["watermark"])
            latest_formation_at = row["latest_formation_at"]
            cursor.execute(
                """SELECT evidence_id FROM evidence.items
                   WHERE tenant_id=%s AND access_compartments <@ %s::text[]
                   ORDER BY evidence_sequence DESC LIMIT 1""",
                (str(principal.tenant_id), sorted(principal.compartments)),
            )
            evidence = cursor.fetchone()
            if evidence is None:
                raise RuntimeError("Completed batches have no visible Evidence")
        token = hashlib.sha256(
            json.dumps([str(principal.tenant_id), scope, digest, batch_ids, watermark]).encode()
        ).hexdigest()[:32]
        job_id = f"background-learning-{token}"
        snapshot = self._retrieval.bootstrap(
            principal.tenant_id,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=RunId(job_id),
                trigger_evidence_id=EvidenceId(evidence["evidence_id"]),
            ),
        ).snapshot
        # Independent corpus clocks can lag committed ingestion. The time bound must
        # include every State version admitted by the frozen observed watermark.
        if latest_formation_at is not None and latest_formation_at > snapshot.frozen_at:
            snapshot = snapshot.model_copy(update={"frozen_at": latest_formation_at})
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """INSERT INTO semantic_runs.background_learning_jobs
                   (tenant_id,access_scope_digest,principal_digest,job_id,batch_ids,
                    through_batch_count,observed_through_sequence,snapshot,status,created_at,
                    fallback_owner_object_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'running',%s,%s) RETURNING *""",
                (
                    str(principal.tenant_id),
                    scope,
                    digest,
                    job_id,
                    batch_ids,
                    prior_count + len(batch_ids),
                    watermark,
                    Jsonb(snapshot.model_dump(mode="json")),
                    self._clock.now(),
                    str(fallback_owner_object_id) if fallback_owner_object_id else None,
                ),
            )
            claimed = cursor.fetchone()
            assert claimed is not None
            return dict(claimed)

    def _execute(self, principal: PrincipalContext, job: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = {
            "job_id": job["job_id"],
            "learning_run_id": job["job_id"],
            "learning_scope": LEARNING_SCOPE,
            "snapshot": job["snapshot"],
            "through_batch_count": job["through_batch_count"],
            "observed_through_sequence": job["observed_through_sequence"],
            "fallback_owner_object_id": job["fallback_owner_object_id"],
        }
        try:
            snapshot = RetrievalSnapshot.model_validate_json(json.dumps(job["snapshot"]))
            pass_id = job["job_id"]
            result["passes"] = []
            if job["status"] == "completed":
                result["previous_completion"] = job["result"]
            while True:
                pending_before = self._pending_work_count(
                    principal, job["observed_through_sequence"]
                )
                pass_result: dict[str, Any] = {"learning_run_id": pass_id}
                result["passes"].append(pass_result)
                try:
                    self._run_learning_pass(
                        ScientificLearningFrontierRequest(
                            tenant_id=principal.tenant_id,
                            learning_run_id=RunId(pass_id),
                            learning_scope=LEARNING_SCOPE,
                            principal=principal,
                            observed_through_sequence=job["observed_through_sequence"],
                        ),
                        ScientificLearningSeedRequest(
                            tenant_id=principal.tenant_id,
                            learning_scope=LEARNING_SCOPE,
                            principal=principal,
                            snapshot=snapshot,
                            observed_through_sequence=job["observed_through_sequence"],
                            fallback_owner_object_id=(
                                ObjectId(job["fallback_owner_object_id"])
                                if job["fallback_owner_object_id"]
                                else None
                            ),
                        ),
                        pass_result,
                    )
                finally:
                    for key in ("frontier", "learning_pass"):
                        if key in pass_result:
                            result[key] = pass_result[key]
                    result["seed_outcomes"] = [
                        outcome
                        for item in result["passes"]
                        for outcome in item.get("seed_outcomes", [])
                    ]
                # Use this pass's receipt, not the global checkpoint: discovery may advance
                # that checkpoint before its selected questions have finished.
                with self._connect() as connection:
                    progress = connection.execute(
                        "SELECT from_learning_sequence,through_learning_sequence "
                        "FROM semantic_runs.learning_batches "
                        "WHERE tenant_id=%s AND learning_run_id=%s",
                        (str(principal.tenant_id), pass_id),
                    ).fetchone()
                if progress is None:
                    raise RuntimeError("Learning pass has no durable progress receipt")
                start, through = progress
                pass_result["from_learning_sequence"] = start
                pass_result["through_learning_sequence"] = through
                result["processed_through_sequence"] = through
                if not self._has_pending_state(
                    principal, through, job["observed_through_sequence"]
                ):
                    break
                pending_after = self._pending_work_count(
                    principal, job["observed_through_sequence"]
                )
                if through <= start and pending_after >= pending_before:
                    raise RuntimeError("Learning pass made no progress through its frozen backlog")
                pass_id = (
                    f"{job['job_id']}:after-{through}"
                    if through > start
                    else f"{job['job_id']}:pending-{through}-{pending_after}"
                )
            result["status"] = "completed"
        except Exception as error:
            result.update(status="failed", error_type=type(error).__name__, error=str(error))
        with self._connect() as connection:
            connection.execute(
                """UPDATE semantic_runs.background_learning_jobs
                   SET status=%s,result=%s,completed_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND status IN ('running','completed')""",
                (
                    result["status"],
                    Jsonb(result),
                    self._clock.now(),
                    str(principal.tenant_id),
                    job["job_id"],
                ),
            )
        return result

    def _run_learning_pass(
        self,
        frontier_request: ScientificLearningFrontierRequest,
        seed_request: ScientificLearningSeedRequest,
        result: dict[str, Any],
    ) -> None:
        """Execute under the shared worker lifecycle; standalone remains the default."""
        frontier = self._loop.run_frontier_once(frontier_request)
        result["frontier"] = frontier.model_dump(mode="json")
        result["seed_outcomes"] = []
        # Preserve accepted siblings in the worker result if a later seed fails.
        for seed_id in frontier.seed_ids:
            outcome = self._loop.run_next_seed(seed_request.model_copy(update={"seed_id": seed_id}))
            if outcome is None:
                raise RuntimeError("Claimed Learning seed disappeared")
            result["seed_outcomes"].append(outcome.model_dump(mode="json"))

    def _pending_work_count(self, principal: PrincipalContext, frozen_through: int) -> int:
        with self._connect() as connection:
            row = connection.execute(
                """SELECT coalesce(sum(cardinality(source_entry_version_ids)),0)
                   FROM semantic_runs.learning_pending_work
                   WHERE tenant_id=%s AND access_scope_digest=%s AND learning_scope=%s
                     AND first_sequence<=%s AND claimed_by_run IS NULL""",
                (
                    str(principal.tenant_id),
                    state_access_scope_digest(principal),
                    LEARNING_SCOPE,
                    frozen_through,
                ),
            ).fetchone()
        assert row is not None
        return int(row[0])

    def _has_pending_state(
        self, principal: PrincipalContext, processed: int, frozen_through: int
    ) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND access_scope_digest=%s AND formation_mode='observed' "
                "AND dimension IS NOT NULL AND learning_sequence>%s AND learning_sequence<=%s)",
                (
                    str(principal.tenant_id),
                    state_access_scope_digest(principal),
                    processed,
                    frozen_through,
                ),
            ).fetchone()
        assert row is not None
        return bool(row[0]) or self._pending_work_count(principal, frozen_through) > 0
