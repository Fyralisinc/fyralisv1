"""One independent consumer of committed Assimilation batches; no ingestion callbacks."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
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
        lock_key = f"background-learning:{principal.tenant_id}:{scope}"
        # Session lock isolates workers only. No transaction or ingestion lock spans model work.
        with self._connect() as lock:
            lock.autocommit = True
            acquired = lock.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (lock_key,)
            ).fetchone()
            if acquired is None or not acquired[0]:
                return {"status": "busy"}
            try:
                job = self._claim(principal, scope, digest, fallback_owner_object_id)
                if job is None:
                    return {"status": "not_due"}
                return self._execute(principal, job)
            finally:
                lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (lock_key,))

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
                   ORDER BY batch_id""",
                (str(principal.tenant_id), digest, str(principal.tenant_id), digest),
            )
            batch_ids = [row["batch_id"] for row in cursor.fetchall()]
            prior_count = 0 if previous is None else int(previous["through_batch_count"])
            if len(batch_ids) - prior_count < BATCHES_PER_LEARNING:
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
                    len(batch_ids),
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
            frontier = self._loop.run_frontier_once(
                ScientificLearningFrontierRequest(
                    tenant_id=principal.tenant_id,
                    learning_run_id=RunId(job["job_id"]),
                    learning_scope=LEARNING_SCOPE,
                    principal=principal,
                    observed_through_sequence=job["observed_through_sequence"],
                )
            )
            result["frontier"] = frontier.model_dump(mode="json")
            result["seed_outcomes"] = []
            # Semantic journals preserve completed seeds if a later seed fails.
            for seed_id in frontier.seed_ids:
                outcome = self._loop.run_next_seed(
                    ScientificLearningSeedRequest(
                        tenant_id=principal.tenant_id,
                        learning_scope=LEARNING_SCOPE,
                        principal=principal,
                        snapshot=snapshot,
                        seed_id=seed_id,
                        observed_through_sequence=job["observed_through_sequence"],
                        fallback_owner_object_id=(
                            ObjectId(job["fallback_owner_object_id"])
                            if job["fallback_owner_object_id"]
                            else None
                        ),
                    )
                )
                if outcome is None:
                    raise RuntimeError("Claimed Learning seed disappeared")
                result["seed_outcomes"].append(outcome.model_dump(mode="json"))
            result["status"] = "completed"
        except Exception as error:
            result.update(status="failed", error_type=type(error).__name__, error=str(error))
        with self._connect() as connection:
            connection.execute(
                """UPDATE semantic_runs.background_learning_jobs
                   SET status=%s,result=%s,completed_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND status='running'""",
                (
                    result["status"],
                    Jsonb(result),
                    self._clock.now(),
                    str(principal.tenant_id),
                    job["job_id"],
                ),
            )
        return result
