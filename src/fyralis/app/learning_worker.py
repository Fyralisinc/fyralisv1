"""One independent consumer of committed Assimilation batches; no ingestion callbacks."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from fyralis.app.learning_receipts import compact_learning_result, read_learning_result
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import (
    Clock,
    EvidenceId,
    ObjectId,
    PostgresSessionLocks,
    PrincipalContext,
    RunId,
    SystemClock,
)
from fyralis.retrieval import PostgresRetrieval, RetrievalNotFound, RetrievalSnapshot
from fyralis.semantic_loop import (
    IdentityReviewTask,
    LearningBudgetPaused,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    state_access_scope_digest,
)
from fyralis.workflows import workflow_digest

BATCHES_PER_LEARNING = 5
LEARNING_SCOPE = "background-learning-v1"
# Failure history is loaded only for explicit inspection, never for worker control.
_JOB_FIELDS = (
    "tenant_id,access_scope_digest,principal_digest,job_id,batch_ids,through_batch_count,"
    "observed_through_sequence,snapshot,status,result,created_at,completed_at,"
    "fallback_owner_object_id,execution_profile"
)


class BackgroundLearningWorker:
    """Call run_once from a separate process. A failed pass never interrupts ingestion."""

    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        loop: PostgresScientificLearningLoop,
        retrieval: PostgresRetrieval,
        *,
        clock: Clock | None = None,
        identity_review: IdentityReviewTask | None = None,
        goal_review: Callable[[PrincipalContext], dict[str, Any]] | None = None,
        batches_per_learning: int = BATCHES_PER_LEARNING,
        on_pass_completed: Callable[..., None] | None = None,
        min_transitions: int | None = None,
        max_transitions: int | None = None,
        execution_profile: dict[str, Any] | None = None,
        session_locks: PostgresSessionLocks | None = None,
    ) -> None:
        self._connect, self._loop, self._retrieval = connect, loop, retrieval
        self._session_locks = session_locks or PostgresSessionLocks(connect)
        self._on_pass_completed = on_pass_completed
        self._clock = clock or SystemClock()
        self._identity_review = identity_review
        self._goal_review = goal_review
        if type(batches_per_learning) is not int or batches_per_learning < 1:
            raise ValueError("Learning cadence must be a positive completed-batch count")
        lower = 1 if min_transitions is None else min_transitions
        upper = 64 if max_transitions is None else max_transitions
        if not 1 <= lower <= upper <= 64 or upper < 3:
            raise ValueError("Use ordered Learning transition bounds within 1..64 (maximum >=3)")
        self.batches_per_learning = batches_per_learning
        self.min_transitions, self.max_transitions = min_transitions, max_transitions
        self.execution_profile = execution_profile

    def _profile_matches(self, job: dict[str, Any]) -> bool:
        return job.get("execution_profile") == self.execution_profile

    def review_goals(self, principal: PrincipalContext) -> dict[str, Any]:
        """Independent maintenance; its own durable scope enforces cadence and single flight."""
        if self._goal_review is None:
            return {"status": "not_configured"}
        return self._goal_review(principal)

    def review_identities(
        self,
        principal: PrincipalContext,
        *,
        changed_after_version: int = 0,
        after_object_id: str = "",
    ) -> dict[str, object]:
        """Explicit read-only maintenance, independent of research/batch eligibility."""
        if self._identity_review is None:
            raise ValueError("Identity review model is not configured")
        with self._worker_lock(principal) as acquired:
            if not acquired:
                return {"status": "busy", "canonical_writes": False}
            return self._identity_review.run_once(
                principal,
                changed_after_version=changed_after_version,
                after_object_id=after_object_id,
            )

    def run_once(
        self,
        principal: PrincipalContext,
        *,
        fallback_owner_object_id: ObjectId | None = None,
        max_passes: int | None = None,
        goal_reasoning: Any = None,
        hold_on_failure: bool = False,
        recover_truncated_stream: Callable[[tuple[str, ...]], dict[str, object] | None]
        | None = None,
    ) -> dict[str, Any]:
        if max_passes is not None and not 1 <= max_passes <= 16:
            raise ValueError("Learning passes per cycle must be between 1 and 16")
        if recover_truncated_stream is not None and (goal_reasoning is not None or max_passes != 1):
            raise ValueError("Truncated stream recovery requires one standalone Learning pass")
        scope = state_access_scope_digest(principal)
        digest = workflow_digest(principal)
        with self._worker_lock(principal) as acquired:
            if not acquired:
                return {"status": "busy"}
            review = None
            if self._goal_review is not None:
                try:
                    review = self.review_goals(principal)
                except Exception as error:
                    review = {"status": "failed", "error": type(error).__name__}
            job = self._claim(
                principal,
                scope,
                digest,
                fallback_owner_object_id,
                hold_on_failure=hold_on_failure or recover_truncated_stream is not None,
            )
            if job is not None and not self._profile_matches(job):
                return {
                    "status": "settings_mismatch",
                    "job_id": job["job_id"],
                    "message": "Restart with this job's original execution settings to recover it",
                }
            if job is not None and job["status"] == "budget_paused":
                native = self._last_pass_state(job)
                if (
                    native
                    and native[0] == "budget_paused"
                    and (native[1] or {}).get("reason") in {"time_budget", "question_yield"}
                ):
                    inspection = self._inspect_job(principal, job)
                    if inspection["resumable"]:
                        resumed = self._resume_locked(
                            principal,
                            job,
                            inspection,
                            max_passes=max_passes,
                            goal_reasoning=goal_reasoning,
                            record_failure=False,
                        )
                        if resumed["status"] == "failed" and recover_truncated_stream is not None:
                            failed = self._scoped_job(
                                principal, job["job_id"], include_history=False
                            )
                            recovered = self._resume_truncated_stream(
                                principal, failed, recover_truncated_stream
                            )
                            if recovered is not None:
                                resumed = recovered
                        if review is not None:
                            resumed["goal_review"] = review
                        return resumed
            if job is not None and job["status"] not in {"running", "completed"}:
                if recover_truncated_stream is not None:
                    recovered = self._resume_truncated_stream(
                        principal, job, recover_truncated_stream
                    )
                    if recovered is not None:
                        return recovered
                return {
                    "status": job["status"],
                    "job_id": job["job_id"],
                    "message": "Explicit native recovery is required before automatic Learning",
                }
            result: dict[str, Any] = (
                {"status": "not_due"}
                if job is None
                else self._execute(
                    principal, job, max_passes=max_passes, goal_reasoning=goal_reasoning
                )
            )
            if (
                result["status"] == "failed"
                and job is not None
                and recover_truncated_stream is not None
            ):
                failed = self._scoped_job(principal, job["job_id"], include_history=False)
                recovered = self._resume_truncated_stream(
                    principal, failed, recover_truncated_stream
                )
                if recovered is not None:
                    result = recovered
            if review is not None:
                result["goal_review"] = review
            return result

    @contextmanager
    def _worker_lock(self, principal: PrincipalContext) -> Iterator[bool]:
        lock_key = (
            f"background-learning:{principal.tenant_id}:{state_access_scope_digest(principal)}"
        )
        with self._session_locks.try_lock(lock_key) as acquired:
            yield acquired

    def _scoped_job(
        self,
        principal: PrincipalContext,
        job_id: str,
        *,
        include_history: bool = True,
    ) -> dict[str, Any]:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                f"SELECT {_JOB_FIELDS}{',recovery_history' if include_history else ''} "
                "FROM semantic_runs.background_learning_jobs WHERE tenant_id=%s "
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

    def inspect_job(
        self,
        principal: PrincipalContext,
        job_id: str,
        *,
        include_history: bool = True,
    ) -> dict[str, Any]:
        """Inspect native recovery; routine controllers may omit the failure archive."""
        job = self._scoped_job(principal, job_id, include_history=include_history)
        result = self._inspect_job(principal, job)
        if include_history:
            result["previous_failures"] = [
                read_learning_result(receipt) for receipt in job["recovery_history"]
            ]
        return result

    def _inspect_job(self, principal: PrincipalContext, job: dict[str, Any]) -> dict[str, Any]:
        job_id = job["job_id"]
        run_ids = tuple(
            dict.fromkeys(
                RunId(item["learning_run_id"]) for item in (job["result"] or {}).get("passes", [])
            )
        ) or (RunId(job_id),)
        blockers = (
            ("job is not awaiting recovery",)
            if job["status"] not in ("failed", "budget_paused", "publication_pending")
            else (self._loop.recovery_blockers(principal, LEARNING_SCOPE, run_ids))
        )
        if not self._profile_matches(job):
            blockers = (*blockers, "restore this job's original execution settings")
        return {
            "job_id": job_id,
            "status": job["status"],
            "resumable": not blockers,
            "blockers": blockers,
            "result": read_learning_result(job["result"]),
        }

    def resume_failed(
        self, principal: PrincipalContext, job_id: str, *, max_passes: int | None = None
    ) -> dict[str, Any]:
        if max_passes is not None and not 1 <= max_passes <= 16:
            raise ValueError("Learning passes per cycle must be between 1 and 16")
        with self._worker_lock(principal) as acquired:
            if not acquired:
                return {"status": "busy"}
            return self._resume_failed_locked(principal, job_id, max_passes=max_passes)

    def _last_pass_state(self, job: dict[str, Any]) -> Any:
        passes = (job.get("result") or {}).get("passes", [])
        if not passes:
            return None
        with self._connect() as connection:
            return connection.execute(
                "SELECT status,budget_checkpoint FROM semantic_runs.learning_passes "
                "WHERE tenant_id=%s AND learning_run_id=%s",
                (job["tenant_id"], passes[-1]["learning_run_id"]),
            ).fetchone()

    def _resume_truncated_stream(
        self,
        principal: PrincipalContext,
        job: dict[str, Any],
        prepare_retry: Callable[[tuple[str, ...]], dict[str, object] | None],
    ) -> dict[str, Any] | None:
        """Checkpoint unsubmitted research under the worker lease before opening another contact."""
        if job["status"] != "failed":
            return None
        result = read_learning_result(job["result"])
        if result is None or result.get("error_type") not in (
            "CodexCliExecutionError",
            "CodexCliTimeout",
        ):
            return None
        passes = result.get("passes", ())
        if not passes:
            return None
        pass_id = RunId(passes[-1]["learning_run_id"])
        native = self._last_pass_state(job)
        if not native or (
            native[0] != "inflight"
            and not (
                native[0] == "budget_paused"
                and (native[1] or {}).get("reason") == "truncated_provider_stream"
            )
        ):
            return None
        with self._connect() as connection:
            frontier = connection.execute(
                "SELECT terminal_outcome FROM semantic_runs.learning_batches "
                "WHERE tenant_id=%s AND learning_run_id=%s AND status='completed'",
                (str(principal.tenant_id), str(pass_id)),
            ).fetchone()
            rows = connection.execute(
                "SELECT s.seed_id,s.status,c.issued_context,c.issued_digest,"
                "a.status,a.response_digest,a.response_json "
                "FROM semantic_runs.learning_seeds s "
                "LEFT JOIN semantic_runs.learning_conversations c USING (tenant_id,seed_id) "
                "LEFT JOIN semantic_runs.attempts a ON a.tenant_id=c.tenant_id "
                "AND a.semantic_run_id=c.seed_id AND a.attempt_number=c.attempt_number "
                "WHERE s.tenant_id=%s AND s.learning_run_id=%s ORDER BY s.seed_ordinal",
                (str(principal.tenant_id), str(pass_id)),
            ).fetchall()
        selected = tuple(row[0] for row in rows)
        pending = [row for row in rows if row[1] != "completed"]
        if (
            not frontier
            or not frontier[0]
            or tuple(frontier[0]["seed_ids"]) != selected
            or not pending
            or any(
                status != "testing"
                or not context
                or not digest
                or attempt != "inflight"
                or response_digest is not None
                or response is not None
                for _, status, context, digest, attempt, response_digest, response in pending
            )
        ):
            return None
        questions = tuple(row[2]["hypothesis"] for row in pending)
        receipt = prepare_retry(questions)
        if receipt is None:
            return None
        control = {"tool": "verified_truncated_stream", "arguments": receipt}
        if native[0] == "inflight":
            scope = {
                "tenant_id": principal.tenant_id,
                "principal": principal,
                "learning_scope": LEARNING_SCOPE,
                "observed_through_sequence": job["observed_through_sequence"],
            }
            bounds: dict[str, Any] = {}
            if self.min_transitions is not None:
                bounds["min_meaningful_transitions"] = self.min_transitions
            if self.max_transitions is not None:
                bounds["max_meaningful_transitions"] = self.max_transitions
            frontier_request = ScientificLearningFrontierRequest(
                **scope,
                learning_run_id=pass_id,
                **bounds,
            )
            seed_request = ScientificLearningSeedRequest(
                **scope,
                snapshot=RetrievalSnapshot.model_validate_json(json.dumps(job["snapshot"])),
                fallback_owner_object_id=(
                    ObjectId(job["fallback_owner_object_id"])
                    if job["fallback_owner_object_id"]
                    else None
                ),
            )
            self._loop._checkpoint_native_budget(frontier_request, selected, control)
            self._loop._finish_native_pass(frontier_request, seed_request, replayed=True)
        elif native[1]["pending_tool"] != control:
            raise ValueError("Truncated Learning receipt differs from the saved checkpoint")
        return self._resume_locked(
            principal,
            job,
            self._inspect_job(principal, job),
            max_passes=1,
            goal_reasoning=None,
            record_failure=True,
        )

    def _resume_failed_locked(
        self,
        principal: PrincipalContext,
        job_id: str,
        *,
        max_passes: int | None,
        goal_reasoning: Any = None,
    ) -> dict[str, Any]:
        job = self._scoped_job(principal, job_id, include_history=False)
        return self._resume_locked(
            principal,
            job,
            self._inspect_job(principal, job),
            max_passes=max_passes,
            goal_reasoning=goal_reasoning,
            record_failure=True,
        )

    def _resume_locked(
        self,
        principal: PrincipalContext,
        job: dict[str, Any],
        inspection: dict[str, Any],
        *,
        max_passes: int | None,
        goal_reasoning: Any,
        record_failure: bool,
    ) -> dict[str, Any]:
        if not inspection["resumable"]:
            raise ValueError("Learning recovery refused: " + "; ".join(inspection["blockers"]))
        job_id = job["job_id"]
        native = self._last_pass_state(job)
        # Recover the worker's acknowledgement before using a separately retained pause.
        # A verified truncated-stream reservation already owns its explicit retry.
        acknowledge_pause = (
            job["status"] == "failed"
            and native is not None
            and native[0] == "budget_paused"
            and (native[1] or {}).get("reason") != "truncated_provider_stream"
        )
        if not acknowledge_pause and (
            native is None or native[0] not in {"completed", "publication_pending"}
        ):
            # Admission is checked BEFORE changing the saved job/history. This never
            # refills a held allowance; the provider owns the unchanged budget.
            self._loop.preflight_pass()
        passes = (inspection["result"] or {}).get("passes", [])
        # Pending registration can belong to an earlier, fully researched
        # interval. Explicit recovery revisits that saved prefix, then cold-
        # replays retained later passes instead of rediscovering their work.
        resume_index = len(passes) - 1
        if inspection["status"] == "publication_pending":
            resume_index = next(
                (
                    index
                    for index, item in enumerate(passes)
                    if item.get("learning_pass", {}).get("pending_publication_seed_ids")
                ),
                resume_index,
            )
        progress = (
            {
                "status": "running",
                # Retain a nonempty acknowledged receipt list in the durable
                # running row. The existing bounded-yield contract requires it.
                "passes": passes,
                "recovery_prefix_length": resume_index,
                "acknowledge_pause": acknowledge_pause,
                "next_learning_run_id": passes[resume_index]["learning_run_id"],
                "recovery_pass_ids": list(
                    dict.fromkeys(
                        [
                            *(item["learning_run_id"] for item in passes[resume_index + 1 :]),
                            *(inspection["result"] or {}).get("recovery_pass_ids", []),
                        ]
                    )
                ),
            }
            if passes
            else None
        )
        with self._connect() as connection:
            history_update = (
                "recovery_history=recovery_history || jsonb_build_array(result), "
                if record_failure
                else ""
            )
            changed = connection.execute(
                "UPDATE semantic_runs.background_learning_jobs SET "
                + history_update
                + "status='running',result=%s,completed_at=NULL "
                "WHERE tenant_id=%s AND job_id=%s "
                "AND status IN ('failed','budget_paused','publication_pending')",
                (
                    Jsonb(progress) if progress is not None else None,
                    str(principal.tenant_id),
                    job_id,
                ),
            ).rowcount
            if changed != 1:
                raise RuntimeError("Learning job changed before recovery")
        return self._execute(
            principal,
            self._scoped_job(principal, job_id, include_history=False),
            max_passes=max_passes,
            goal_reasoning=goal_reasoning,
        )

    def _claim(
        self,
        principal: PrincipalContext,
        scope: str,
        digest: str,
        fallback_owner_object_id: ObjectId | None = None,
        *,
        hold_on_failure: bool = False,
    ) -> dict[str, Any] | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                f"""SELECT {_JOB_FIELDS} FROM semantic_runs.background_learning_jobs
                   WHERE tenant_id=%s AND access_scope_digest=%s AND principal_digest=%s
                   ORDER BY (status='running') DESC, through_batch_count DESC LIMIT 1""",
                (str(principal.tenant_id), scope, digest),
            )
            previous = cursor.fetchone()
            if previous is not None and (
                previous["status"] == "budget_paused"
                or (hold_on_failure and previous["status"] == "failed")
            ):
                return dict(previous)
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
                    principal,
                    processed,
                    previous["observed_through_sequence"],
                    connection=connection,
                ):
                    # Do not erase the historical completion while recovering its backlog.
                    return dict(previous)
            cursor.execute(
                """SELECT receipt_id AS batch_id
                   FROM workflow_assimilation.learning_pending_receipts
                   WHERE tenant_id=%s AND principal_digest=%s
                   ORDER BY receipt_id""",
                (str(principal.tenant_id), digest),
            )
            batch_ids = [row["batch_id"] for row in cursor.fetchall()]
            prior_count = 0 if previous is None else int(previous["through_batch_count"])
            if len(batch_ids) < self.batches_per_learning:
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
                """SELECT evidence_id,evidence_sequence FROM evidence.items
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
        snapshot = self._retrieval.freeze_snapshot(principal.tenant_id, principal, RunId(job_id))
        trigger = EvidenceId(evidence["evidence_id"])
        if evidence[
            "evidence_sequence"
        ] > snapshot.evidence_cutoff_sequence or trigger not in EvidenceLedger(
            self._connect
        ).visible_ids(principal.tenant_id, (trigger,), principal):
            raise RetrievalNotFound(
                "bootstrap Evidence is absent, inaccessible, or outside the snapshot"
            )
        # Independent corpus clocks can lag committed ingestion. The time bound must
        # include every State version admitted by the frozen observed watermark.
        if latest_formation_at is not None and latest_formation_at > snapshot.frozen_at:
            snapshot = snapshot.model_copy(update={"frozen_at": latest_formation_at})
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            # Intake can complete or group events while the snapshot is freezing.
            # Consume exactly its members, atomically with the durable claim.
            consumed = cursor.execute(
                """DELETE FROM workflow_assimilation.learning_pending_receipts
                   WHERE tenant_id=%s AND principal_digest=%s AND receipt_id=ANY(%s)""",
                (str(principal.tenant_id), digest, batch_ids),
            ).rowcount
            if consumed != len(batch_ids):
                connection.rollback()
                return None
            cursor.execute(
                """INSERT INTO semantic_runs.background_learning_jobs
                   (tenant_id,access_scope_digest,principal_digest,job_id,batch_ids,
                    through_batch_count,observed_through_sequence,snapshot,status,created_at,
                    fallback_owner_object_id,execution_profile)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'running',%s,%s,%s) RETURNING """
                + _JOB_FIELDS,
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
                    Jsonb(self.execution_profile) if self.execution_profile is not None else None,
                ),
            )
            claimed = cursor.fetchone()
            assert claimed is not None
            return dict(claimed)

    def _execute(
        self,
        principal: PrincipalContext,
        job: dict[str, Any],
        *,
        max_passes: int | None = None,
        goal_reasoning: Any = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "job_id": job["job_id"],
            "learning_run_id": job["job_id"],
            "learning_scope": LEARNING_SCOPE,
            "snapshot": job["snapshot"],
            "through_batch_count": job["through_batch_count"],
            "observed_through_sequence": job["observed_through_sequence"],
            "fallback_owner_object_id": job["fallback_owner_object_id"],
        }
        if self.execution_profile is not None:
            result["execution_profile"] = self.execution_profile
        try:
            snapshot = RetrievalSnapshot.model_validate_json(json.dumps(job["snapshot"]))
            previous = job.get("result") or {}
            # A bounded cycle yields only after a completed native pass. Preserve its
            # acknowledged prefix and next exact identity across process restarts.
            continuing = job["status"] == "running" and previous.get("next_learning_run_id")
            pass_id = previous["next_learning_run_id"] if continuing else job["job_id"]
            result["passes"] = list(previous.get("passes", [])) if continuing else []
            recovering = continuing and "recovery_prefix_length" in previous
            if recovering:
                result["passes"] = result["passes"][: previous["recovery_prefix_length"]]
            recovery_pass_ids = list(previous.get("recovery_pass_ids", [])) if continuing else []
            # Preserve the exact retained suffix even if an earlier publication
            # acknowledgement is lost before this recovery cycle can reach it.
            result["recovery_pass_ids"] = recovery_pass_ids
            if result["passes"] and "through_learning_sequence" in result["passes"][-1]:
                result["processed_through_sequence"] = result["passes"][-1][
                    "through_learning_sequence"
                ]
            cycle_passes = 0
            if job["status"] == "completed":
                result["previous_completion"] = read_learning_result(job["result"])
            while True:
                cycle_passes += 1
                pending_before = self._pending_work_count(
                    principal, job["observed_through_sequence"]
                )
                pass_result: dict[str, Any] = {"learning_run_id": pass_id}
                result["passes"].append(pass_result)
                frontier_bounds: dict[str, Any] = {}
                if self.min_transitions is not None:
                    frontier_bounds["min_meaningful_transitions"] = self.min_transitions
                if self.max_transitions is not None:
                    frontier_bounds["max_meaningful_transitions"] = self.max_transitions
                try:
                    with self._connect() as connection:
                        pass_state = connection.execute(
                            "SELECT status FROM semantic_runs.learning_passes "
                            "WHERE tenant_id=%s AND learning_run_id=%s",
                            (str(principal.tenant_id), pass_id),
                        ).fetchone()
                    status = pass_state[0] if pass_state else None
                    # Preserve the acknowledgement choice across a worker restart.
                    resume = recovering and cycle_passes == 1
                    acknowledging = resume and previous.get("acknowledge_pause", False)
                    if not acknowledging and status not in {"completed", "publication_pending"}:
                        self._loop.preflight_pass()
                    self._run_learning_pass(
                        ScientificLearningFrontierRequest(
                            tenant_id=principal.tenant_id,
                            learning_run_id=RunId(pass_id),
                            learning_scope=LEARNING_SCOPE,
                            principal=principal,
                            observed_through_sequence=job["observed_through_sequence"],
                            **frontier_bounds,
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
                        **(
                            {"goal_reasoning": goal_reasoning}
                            if goal_reasoning is not None and not goal_reasoning.completed
                            else {}
                        ),
                        **(
                            {"resume_budget_paused": True}
                            if resume and not acknowledging and status == "budget_paused"
                            else {}
                        ),
                        **(
                            {"resume_publication_review": True}
                            if resume and status == "publication_pending"
                            else {}
                        ),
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
                pause_status = pass_result.get("learning_pass", {}).get("status")
                if pause_status == "budget_paused":
                    result["status"] = pause_status
                    native = self._last_pass_state({**job, "result": result})
                    result["checkpoint_reason"] = (
                        (native[1] or {}).get("reason") if native else None
                    )
                    break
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
                has_pending_state = self._has_pending_state(
                    principal, through, job["observed_through_sequence"]
                )
                if not has_pending_state and not recovery_pass_ids:
                    break
                pending_after = self._pending_work_count(
                    principal, job["observed_through_sequence"]
                )
                if not recovery_pass_ids and through <= start and pending_after >= pending_before:
                    raise RuntimeError("Learning pass made no progress through its frozen backlog")
                pass_id = (
                    recovery_pass_ids.pop(0)
                    if recovery_pass_ids
                    else f"{job['job_id']}:after-{through}"
                    if through > start
                    else f"{job['job_id']}:pending-{through}-{pending_after}"
                )
                if max_passes is not None and cycle_passes >= max_passes:
                    result.update(
                        status="running",
                        next_learning_run_id=pass_id,
                        recovery_pass_ids=recovery_pass_ids,
                    )
                    break
            result["pending_publication_seed_ids"] = [
                seed_id
                for item in result["passes"]
                for seed_id in item.get("learning_pass", {}).get("pending_publication_seed_ids", [])
            ]
            if result["pending_publication_seed_ids"] and "status" not in result:
                result["status"] = "publication_pending"
            result.setdefault("status", "completed")
        except Exception as error:
            result.update(status="failed", error_type=type(error).__name__, error=str(error))
        with self._connect() as connection:
            connection.execute(
                """UPDATE semantic_runs.background_learning_jobs
                   SET status=%s,result=%s,completed_at=%s
                   WHERE tenant_id=%s AND job_id=%s AND status IN ('running','completed')""",
                (
                    result["status"],
                    Jsonb(compact_learning_result(result)),
                    None if result["status"] == "running" else self._clock.now(),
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
        *,
        resume_budget_paused: bool = False,
        resume_publication_review: bool = False,
        goal_reasoning: Any = None,
    ) -> None:
        """Run one continuous pass; preserve durable siblings even after interruption."""
        failure: BaseException | None = None
        try:
            outcome = self._loop.run_pass_with_tools(
                frontier_request,
                seed_request,
                resume_budget_paused=resume_budget_paused,
                **({"resume_publication_review": True} if resume_publication_review else {}),
                **({"goal_reasoning": goal_reasoning} if goal_reasoning is not None else {}),
            )
            if self._on_pass_completed is not None:
                self._on_pass_completed(frontier_request, seed_request, outcome)
            result["learning_pass"] = outcome.model_dump(mode="json")
        except BaseException as error:
            failure = error
        finally:
            # Durable receipts also expose accepted siblings when another question fails.
            # Never fall back to standalone calls or restart unacknowledged reasoning.
            try:
                with self._connect() as connection:
                    saved = connection.execute(
                        "SELECT terminal_outcome FROM semantic_runs.learning_passes "
                        "WHERE tenant_id=%s AND learning_run_id=%s",
                        (str(frontier_request.tenant_id), str(frontier_request.learning_run_id)),
                    ).fetchone()
                    if saved and saved[0] and "learning_pass" not in result:
                        result["learning_pass"] = saved[0]
                    batch = connection.execute(
                        "SELECT terminal_outcome FROM semantic_runs.learning_batches "
                        "WHERE tenant_id=%s AND learning_run_id=%s",
                        (str(frontier_request.tenant_id), str(frontier_request.learning_run_id)),
                    ).fetchone()
                    if batch and batch[0]:
                        result["frontier"] = batch[0]
                    result["seed_outcomes"] = [
                        row[0]
                        for row in connection.execute(
                            "SELECT terminal_outcome FROM semantic_runs.learning_seeds "
                            "WHERE tenant_id=%s AND learning_run_id=%s AND status='completed' "
                            "ORDER BY seed_ordinal",
                            (
                                str(frontier_request.tenant_id),
                                str(frontier_request.learning_run_id),
                            ),
                        )
                    ]
            except Exception as recovery_error:
                if failure is None:
                    raise
                failure.add_note(
                    "Learning worker receipt read also failed: " + type(recovery_error).__name__
                )
        if failure is not None:
            recoverable = isinstance(failure, LearningBudgetPaused) or (
                getattr(failure, "failure_category", None) == "transport_timeout"
            )
            goal = goal_reasoning
            if (
                recoverable
                and result.get("learning_pass", {}).get("status", "completed") == "completed"
                and "learning_pass" in result
                and (goal is None or goal.completed)
            ):
                # Preserve physical failure/accounting; the native pass already owns
                # its committed results. Its normal completed replay reauthorizes the
                # entire saved input before acknowledging progress, without inference.
                result["contact_failure"] = {
                    "error_type": type(failure).__name__,
                    "error": str(failure),
                    "failure_category": getattr(failure, "failure_category", None),
                }
                replay = self._loop.run_pass_with_tools(
                    frontier_request,
                    seed_request,
                    **({"goal_reasoning": goal_reasoning} if goal_reasoning is not None else {}),
                )
                if replay.status == "completed":
                    result["learning_pass"] = replay.model_dump(mode="json")
                    return
            raise failure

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
        self,
        principal: PrincipalContext,
        processed: int,
        frozen_through: int,
        *,
        connection: Connection[Any] | None = None,
    ) -> bool:
        tenant, scope = str(principal.tenant_id), state_access_scope_digest(principal)
        with self._connect() if connection is None else nullcontext(connection) as conn:
            row = conn.execute(
                """SELECT EXISTS (
                       SELECT 1 FROM semantic_runs.object_local_state_entry_versions
                       WHERE tenant_id=%s AND access_scope_digest=%s AND formation_mode='observed'
                         AND dimension IS NOT NULL
                         AND learning_sequence>%s AND learning_sequence<=%s
                   ) OR EXISTS (
                       SELECT 1 FROM semantic_runs.learning_pending_work
                       WHERE tenant_id=%s AND access_scope_digest=%s AND learning_scope=%s
                         AND first_sequence<=%s AND claimed_by_run IS NULL
                         AND cardinality(source_entry_version_ids)>0
                   )""",
                (
                    tenant,
                    scope,
                    processed,
                    frozen_through,
                    tenant,
                    scope,
                    LEARNING_SCOPE,
                    frozen_through,
                ),
            ).fetchone()
        assert row is not None
        return bool(row[0])
