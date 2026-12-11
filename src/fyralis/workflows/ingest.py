import hashlib
import json
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from datetime import timedelta
from functools import partial
from typing import Any, Literal, Protocol, overload

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from fyralis.evidence import EvidenceOutbox, EvidenceRouteEvent, SemanticRoute
from fyralis.foundation import (
    Clock,
    PrincipalContext,
    RunId,
    SourceInstanceId,
    SystemClock,
    TenantId,
)
from fyralis.memory import MemoryConflict
from fyralis.retrieval import (
    BootstrapMode,
    Bootstrapper,
    BootstrapRequest,
    RetrievalBudget,
    RetrievalBudgetExceeded,
    RetrievalError,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticModelPreflightError,
    SemanticRunBusy,
    SemanticRunLeaseLost,
    SemanticRunOutcome,
    SemanticRunRequest,
)
from fyralis.workflows.batch_store import PostgresAssimilationBatches
from fyralis.workflows.batching import AssimilationBatchPolicy, FixedCountBatchPolicy
from fyralis.workflows.errors import AssimilationEventConflict, AssimilationJobConflict
from fyralis.workflows.outcomes import status_for_outcome
from fyralis.workflows.types import (
    AssimilationAttempt,
    AssimilationBatch,
    AssimilationBatchWorkResult,
    AssimilationJob,
    AssimilationStatus,
    AssimilationTelemetry,
    AssimilationWorkResult,
)

ConnectionFactory = Callable[[], Connection[Any]]


class SemanticRunner(Protocol):
    def run(self, request: SemanticRunRequest) -> SemanticRunOutcome: ...


class WorkflowFaultInjector(Protocol):
    def hit(self, point: str) -> None: ...


class PostgresAssimilationJobs:
    """Durable job, retry-generation, and acknowledgement receipts for assimilation."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def begin_or_load(
        self,
        event: EvidenceRouteEvent,
        principal: PrincipalContext,
        config: SemanticExecutionConfig,
        max_attempts: int,
    ) -> AssimilationJob:
        if not 1 <= max_attempts <= 10:
            raise ValueError("assimilation max_attempts must be between 1 and 10")
        _validate_event(event, principal)
        now = self._clock.now()
        event_hash = _digest(_immutable_event(event))
        principal_hash = _digest(principal)
        config_hash = _digest(
            {
                "semantic_execution": config.model_dump(mode="json"),
                "workflow_max_attempts": max_attempts,
            }
        )
        workflow_id = _workflow_id(event)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _transaction_lock(cursor, event)
            cursor.execute(
                """
                SELECT * FROM workflow_assimilation.jobs
                WHERE tenant_id = %s AND event_id = %s
                FOR UPDATE
                """,
                (str(event.tenant_id), event.event_id),
            )
            row = cursor.fetchone()
            if row is None:
                attempt_number = 1
                semantic_run_id = _semantic_run_id(event, attempt_number)
                cursor.execute(
                    """
                    INSERT INTO workflow_assimilation.jobs (
                        tenant_id, event_id, workflow_id, evidence_id, event_digest,
                        principal_digest, config_digest, status, current_attempt,
                        semantic_run_id, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'running', 1, %s, %s, %s)
                    """,
                    (
                        str(event.tenant_id),
                        event.event_id,
                        workflow_id,
                        str(event.evidence_id),
                        event_hash,
                        principal_hash,
                        config_hash,
                        str(semantic_run_id),
                        now,
                        now,
                    ),
                )
                _insert_attempt(cursor, event, attempt_number, semantic_run_id, now)
            else:
                expected_event = (
                    str(event.evidence_id),
                    event_hash,
                    workflow_id,
                )
                actual_event = (
                    row["evidence_id"],
                    row["event_digest"],
                    row["workflow_id"],
                )
                if actual_event != expected_event:
                    raise AssimilationEventConflict(
                        "assimilation event replay changed its immutable routed input"
                    )
                if row["status"] in {
                    AssimilationStatus.COMPLETE.value,
                    AssimilationStatus.FAILED.value,
                }:
                    return _load_job(cursor, event.tenant_id, event.event_id)
                if (row["principal_digest"], row["config_digest"]) != (
                    principal_hash,
                    config_hash,
                ):
                    raise AssimilationEventConflict(
                        "active assimilation replay changed its Principal or configuration"
                    )
                if row["status"] == AssimilationStatus.RETRYABLE.value:
                    attempt_number = int(row["current_attempt"]) + 1
                    semantic_run_id = _semantic_run_id(event, attempt_number)
                    cursor.execute(
                        """
                        UPDATE workflow_assimilation.jobs
                        SET status = 'running', current_attempt = %s, semantic_run_id = %s,
                            last_error_code = NULL, updated_at = %s
                        WHERE tenant_id = %s AND event_id = %s
                        """,
                        (
                            attempt_number,
                            str(semantic_run_id),
                            now,
                            str(event.tenant_id),
                            event.event_id,
                        ),
                    )
                    _insert_attempt(cursor, event, attempt_number, semantic_run_id, now)
            return _load_job(cursor, event.tenant_id, event.event_id)

    def record_snapshot(
        self,
        tenant_id: TenantId,
        event_id: str,
        semantic_run_id: RunId,
        snapshot: RetrievalSnapshot,
    ) -> AssimilationJob:
        if snapshot.scope_id != semantic_run_id:
            raise AssimilationJobConflict("Retrieval snapshot and semantic run scopes differ")
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            job = _load_job(cursor, tenant_id, event_id, lock=True)
            _require_running_attempt(job, semantic_run_id)
            cursor.execute(
                """
                SELECT retrieval_snapshot
                FROM workflow_assimilation.attempts
                WHERE tenant_id = %s AND event_id = %s AND attempt_number = %s
                FOR UPDATE
                """,
                (str(tenant_id), event_id, job.current_attempt.attempt_number),
            )
            row = cursor.fetchone()
            if row is None:
                raise AssimilationJobConflict("current assimilation attempt is missing")
            existing = row["retrieval_snapshot"]
            if existing is not None:
                if RetrievalSnapshot.model_validate_json(json.dumps(existing)) != snapshot:
                    raise AssimilationJobConflict(
                        "assimilation attempt replay changed its frozen Retrieval snapshot"
                    )
                return job
            cursor.execute(
                """
                UPDATE workflow_assimilation.attempts
                SET retrieval_snapshot = %s
                WHERE tenant_id = %s AND event_id = %s AND attempt_number = %s
                """,
                (
                    Jsonb(snapshot.model_dump(mode="json")),
                    str(tenant_id),
                    event_id,
                    job.current_attempt.attempt_number,
                ),
            )
            cursor.execute(
                """
                UPDATE workflow_assimilation.jobs SET updated_at = %s
                WHERE tenant_id = %s AND event_id = %s
                """,
                (now, str(tenant_id), event_id),
            )
            return _load_job(cursor, tenant_id, event_id)

    def record_outcome(
        self,
        tenant_id: TenantId,
        event_id: str,
        outcome: SemanticRunOutcome,
    ) -> AssimilationJob:
        status = status_for_outcome(outcome)
        now = self._clock.now()
        terminal = status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}
        outcome_json = outcome.model_dump(mode="json")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            job = _load_job(cursor, tenant_id, event_id, lock=True)
            if job.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                if job.terminal_outcome != outcome:
                    raise AssimilationJobConflict("terminal assimilation outcome changed on replay")
                return job
            _require_running_attempt(job, outcome.semantic_run_id)
            cursor.execute(
                """
                UPDATE workflow_assimilation.attempts
                SET status = %s, outcome = %s, error_code = %s, finished_at = %s
                WHERE tenant_id = %s AND event_id = %s AND attempt_number = %s
                  AND status = 'running'
                """,
                (
                    status.value,
                    Jsonb(outcome_json),
                    outcome.error_code,
                    now,
                    str(tenant_id),
                    event_id,
                    job.current_attempt.attempt_number,
                ),
            )
            if cursor.rowcount != 1:
                raise AssimilationJobConflict("assimilation attempt is not running")
            cursor.execute(
                """
                UPDATE workflow_assimilation.jobs
                SET status = %s, terminal_outcome = %s, last_error_code = %s,
                    updated_at = %s, completed_at = %s
                WHERE tenant_id = %s AND event_id = %s
                """,
                (
                    status.value,
                    None if not terminal else Jsonb(outcome_json),
                    outcome.error_code,
                    now,
                    now if terminal else None,
                    str(tenant_id),
                    event_id,
                ),
            )
            return _load_job(cursor, tenant_id, event_id)

    def record_retryable_error(
        self,
        tenant_id: TenantId,
        event_id: str,
        semantic_run_id: RunId,
        error_code: str,
    ) -> AssimilationJob:
        if not error_code.strip():
            raise ValueError("retryable workflow error code cannot be blank")
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            job = _load_job(cursor, tenant_id, event_id, lock=True)
            _require_running_attempt(job, semantic_run_id)
            cursor.execute(
                """
                UPDATE workflow_assimilation.attempts
                SET status = 'retryable', error_code = %s, finished_at = %s
                WHERE tenant_id = %s AND event_id = %s AND attempt_number = %s
                  AND status = 'running'
                """,
                (
                    error_code,
                    now,
                    str(tenant_id),
                    event_id,
                    job.current_attempt.attempt_number,
                ),
            )
            if cursor.rowcount != 1:
                raise AssimilationJobConflict("assimilation attempt is not running")
            cursor.execute(
                """
                UPDATE workflow_assimilation.jobs
                SET status = 'retryable', last_error_code = %s, updated_at = %s
                WHERE tenant_id = %s AND event_id = %s
                """,
                (error_code, now, str(tenant_id), event_id),
            )
            return _load_job(cursor, tenant_id, event_id)

    def record_exhausted(
        self,
        tenant_id: TenantId,
        event_id: str,
        semantic_run_id: RunId,
        error_code: str,
        *,
        outcome: SemanticRunOutcome | None = None,
    ) -> AssimilationJob:
        if not error_code.strip():
            raise ValueError("exhausted workflow error code cannot be blank")
        if outcome is not None and outcome.semantic_run_id != semantic_run_id:
            raise AssimilationJobConflict("exhausted outcome and semantic run IDs differ")
        now = self._clock.now()
        outcome_json = None if outcome is None else outcome.model_dump(mode="json")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            job = _load_job(cursor, tenant_id, event_id, lock=True)
            _require_running_attempt(job, semantic_run_id)
            cursor.execute(
                """
                UPDATE workflow_assimilation.attempts
                SET status = 'failed', outcome = %s, error_code = %s, finished_at = %s
                WHERE tenant_id = %s AND event_id = %s AND attempt_number = %s
                  AND status = 'running'
                """,
                (
                    None if outcome_json is None else Jsonb(outcome_json),
                    error_code,
                    now,
                    str(tenant_id),
                    event_id,
                    job.current_attempt.attempt_number,
                ),
            )
            if cursor.rowcount != 1:
                raise AssimilationJobConflict("assimilation attempt is not running")
            cursor.execute(
                """
                UPDATE workflow_assimilation.jobs
                SET status = 'failed', terminal_outcome = %s, last_error_code = %s,
                    updated_at = %s, completed_at = %s
                WHERE tenant_id = %s AND event_id = %s
                """,
                (
                    None if outcome_json is None else Jsonb(outcome_json),
                    error_code,
                    now,
                    now,
                    str(tenant_id),
                    event_id,
                ),
            )
            return _load_job(cursor, tenant_id, event_id)

    def get_job(self, tenant_id: TenantId, event_id: str) -> AssimilationJob | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _load_job(cursor, tenant_id, event_id, missing_ok=True)

    def telemetry(self, tenant_id: TenantId) -> AssimilationTelemetry:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT
                    count(*) AS total_jobs,
                    count(*) FILTER (WHERE status = 'running') AS running_jobs,
                    count(*) FILTER (WHERE status = 'retryable') AS retryable_jobs,
                    count(*) FILTER (WHERE status = 'complete') AS completed_jobs,
                    count(*) FILTER (WHERE status = 'failed') AS failed_jobs
                FROM workflow_assimilation.jobs WHERE tenant_id = %s
                """,
                (str(tenant_id),),
            )
            jobs = cursor.fetchone()
            cursor.execute(
                "SELECT count(*) AS total_attempts FROM workflow_assimilation.attempts "
                "WHERE tenant_id = %s",
                (str(tenant_id),),
            )
            attempts = cursor.fetchone()
            if jobs is None or attempts is None:
                raise RuntimeError("failed to read assimilation telemetry")
            return AssimilationTelemetry(
                tenant_id=tenant_id,
                total_jobs=int(jobs["total_jobs"]),
                running_jobs=int(jobs["running_jobs"]),
                retryable_jobs=int(jobs["retryable_jobs"]),
                completed_jobs=int(jobs["completed_jobs"]),
                failed_jobs=int(jobs["failed_jobs"]),
                total_attempts=int(attempts["total_attempts"]),
            )


class AssimilationWorker:
    """Claims initial Evidence routes and settles each through the proven Semantic Loop."""

    def __init__(
        self,
        outbox: EvidenceOutbox,
        bootstrapper: Bootstrapper,
        semantic_runner: SemanticRunner,
        jobs: PostgresAssimilationJobs,
        *,
        batches: PostgresAssimilationBatches | None = None,
        batch_policy: AssimilationBatchPolicy | None = None,
        capabilities: frozenset[RunCapability] | None = None,
        config: SemanticExecutionConfig | None = None,
        clock: Clock | None = None,
        lease_duration: timedelta = timedelta(minutes=5),
        max_attempts: int = 2,
        fault_injector: WorkflowFaultInjector | None = None,
        ownership_scope: Callable[[str, str], AbstractContextManager[None]] | None = None,
    ) -> None:
        if lease_duration <= timedelta(0):
            raise ValueError("assimilation lease duration must be positive")
        if not 1 <= max_attempts <= 10:
            raise ValueError("assimilation max_attempts must be between 1 and 10")
        self._ownership_scope = ownership_scope or (lambda tenant, owner: nullcontext())
        self._outbox = outbox
        self._bootstrapper = bootstrapper
        self._semantic_runner = semantic_runner
        self._jobs = jobs
        self._batches = batches
        self._batch_policy = batch_policy or FixedCountBatchPolicy()
        if self._batch_policy.target_size > 1 and self._batches is None:
            raise ValueError("plural assimilation requires a durable batch store")
        self._capabilities = (
            capabilities
            if capabilities is not None
            else frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT})
        )
        self._config = config or SemanticExecutionConfig()
        self._clock = clock or SystemClock()
        self._lease_duration = lease_duration
        self._max_attempts = max_attempts
        self._fault_injector = fault_injector

    @property
    def batch_policy_id(self) -> str:
        return self._batch_policy.policy_id

    @property
    def batch_target_size(self) -> int:
        return self._batch_policy.target_size

    def run_once(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        worker_id: str,
        *,
        limit: int = 10,
        drain: bool = False,
        source_instance_id: SourceInstanceId | None = None,
    ) -> tuple[AssimilationWorkResult | AssimilationBatchWorkResult, ...]:
        if principal.tenant_id != tenant_id:
            raise ValueError("assimilation worker Principal and tenant must match")
        if not worker_id.strip():
            raise ValueError("worker_id cannot be blank")
        if not 1 <= limit <= 100:
            raise ValueError("assimilation work limit must be between 1 and 100")
        if self._batches is not None and self._batch_policy.policy_id != "fixed-count-v1:1":
            if source_instance_id is not None:
                raise ValueError("Scoped Assimilation requires single-evidence processing")
            return self._run_batched(
                tenant_id,
                principal,
                worker_id,
                limit=limit,
                drain=drain,
            )
        results: list[AssimilationWorkResult | AssimilationBatchWorkResult] = []
        claim = self._outbox.claim_outbox
        if source_instance_id is not None:
            claim = partial(
                claim,
                source_instance_id=source_instance_id,
                source_principal=principal,
            )
        for _ in range(limit):
            claim_owner = f"{worker_id}:{uuid.uuid4().hex}"
            events = claim(
                tenant_id,
                claim_owner,
                1,
                self._clock.now() + self._lease_duration,
                semantic_route=SemanticRoute.ASSIMILATE,
            )
            if not events:
                break
            result = self._process(events[0], principal, claim_owner)
            results.append(result)
            if not result.acknowledged:
                break
        return tuple(results)

    def _run_batched(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        worker_id: str,
        *,
        limit: int,
        drain: bool,
    ) -> tuple[AssimilationBatchWorkResult, ...]:
        if self._batches is None:
            raise RuntimeError("plural assimilation requires a durable batch store")
        results: list[AssimilationBatchWorkResult] = []
        for _ in range(limit):
            claim_owner = f"{worker_id}:{uuid.uuid4().hex}"
            lease_until = self._clock.now() + self._lease_duration
            if not self._batches.claim_tenant(tenant_id, claim_owner, lease_until):
                break
            try:
                recovery_event_ids = self._batches.recovery_event_ids(tenant_id)
                if recovery_event_ids:
                    events = self._outbox.claim_outbox_events(
                        tenant_id,
                        recovery_event_ids,
                        claim_owner,
                        lease_until,
                    )
                else:
                    claim = self._batch_policy.claim(
                        self._batch_policy.target_size,
                        drain=drain,
                    )
                    if claim is None:
                        break
                    events = self._outbox.claim_outbox(
                        tenant_id,
                        claim_owner,
                        claim.maximum_size,
                        lease_until,
                        semantic_route=SemanticRoute.ASSIMILATE,
                        minimum=claim.minimum_size,
                    )
                if not events:
                    break
                with self._ownership_scope(str(tenant_id), claim_owner):
                    result = self._process_batch(events, principal, claim_owner)
                results.append(result)
                if not result.acknowledged:
                    break
            finally:
                self._batches.release_tenant(tenant_id, claim_owner)
        return tuple(results)

    def run_frozen_batch(
        self,
        tenant_id: TenantId,
        principal: PrincipalContext,
        worker_id: str,
        event_ids: tuple[str, ...],
    ) -> AssimilationBatchWorkResult:
        """Claim exactly a preflighted batch before any provider call or State write."""
        if principal.tenant_id != tenant_id or not worker_id.strip():
            raise ValueError("frozen batch requires a matching Principal and worker")
        if self._batches is None or not 1 <= len(event_ids) <= self._batch_policy.target_size:
            raise ValueError("frozen batch exceeds the configured batch size")
        owner = f"{worker_id}:{uuid.uuid4().hex}"
        lease_until = self._clock.now() + self._lease_duration
        if not self._batches.claim_tenant(tenant_id, owner, lease_until):
            raise AssimilationEventConflict("tenant batch is leased by another worker")
        try:
            recovery = self._batches.recovery_event_ids(tenant_id)
            if recovery and frozenset(recovery) != frozenset(event_ids):
                raise AssimilationEventConflict("another frozen batch requires recovery first")
            events = self._outbox.claim_outbox_events(tenant_id, event_ids, owner, lease_until)
            if not events:
                raise AssimilationEventConflict("frozen batch is unavailable or leased")
            events = tuple(sorted(events, key=lambda item: (item.created_at, item.event_id)))
            with self._ownership_scope(str(tenant_id), owner):
                return self._process_batch(events, principal, owner)
        finally:
            self._batches.release_tenant(tenant_id, owner)

    def _process_batch(
        self,
        events: tuple[EvidenceRouteEvent, ...],
        principal: PrincipalContext,
        worker_id: str,
    ) -> AssimilationBatchWorkResult:
        if self._batches is None:
            raise RuntimeError("plural assimilation requires a durable batch store")
        if any(
            event.claimed_by != worker_id or event.semantic_route != SemanticRoute.ASSIMILATE
            for event in events
        ):
            raise AssimilationEventConflict(
                "assimilation worker may process only its claimed ASSIMILATE batch"
            )
        batch = self._batches.begin_or_load(
            events,
            principal,
            self._config,
            self._max_attempts,
            policy_id=self._batch_policy.policy_id,
            target_size=self._batch_policy.target_size,
        )
        replayed = any(event.attempts > 1 for event in events)
        if batch.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
            self._acknowledge_batch(events, worker_id)
            return AssimilationBatchWorkResult(
                batch=batch,
                acknowledged=True,
                replayed=True,
            )

        attempt = batch.current_attempt
        try:
            context = self._bootstrapper.bootstrap(
                batch.tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=attempt.semantic_run_id,
                    snapshot=attempt.retrieval_snapshot,
                    trigger_evidence_ids=tuple(item.evidence_id for item in batch.members),
                    budget=RetrievalBudget(
                        max_results=10,
                        max_characters=self._config.bootstrap_max_characters,
                    ),
                ),
            )
        except RetrievalBudgetExceeded:
            return self._settle_batch_terminal_error(
                events,
                worker_id,
                batch,
                "mandatory_trigger_set_too_large",
                replayed,
            )
        except RetrievalError:
            return self._settle_batch_retryable_error(
                events,
                worker_id,
                batch,
                "bootstrap_unavailable",
                replayed,
            )
        if attempt.retrieval_snapshot is None:
            batch = self._batches.record_snapshot(
                batch.tenant_id,
                batch.batch_id,
                attempt.semantic_run_id,
                context.snapshot,
            )

        request = SemanticRunRequest(
            tenant_id=batch.tenant_id,
            semantic_run_id=attempt.semantic_run_id,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=self._capabilities,
            context=context,
            config=self._config,
        )
        try:
            outcome = self._semantic_runner.run(request)
        except SemanticModelPreflightError as error:
            return self._settle_batch_terminal_error(
                events,
                worker_id,
                batch,
                error.error_code,
                replayed,
            )
        except (SemanticRunBusy, SemanticRunLeaseLost):
            return AssimilationBatchWorkResult(
                batch=batch,
                acknowledged=False,
                replayed=replayed,
            )
        except MemoryConflict:
            return self._settle_batch_retryable_error(
                events,
                worker_id,
                batch,
                "memory_conflict",
                replayed,
            )
        self._hit("after_semantic_outcome")
        if not _batch_accounting_complete(batch, outcome):
            batch = self._batches.record_exhausted(
                batch.tenant_id,
                batch.batch_id,
                attempt.semantic_run_id,
                "semantic_trigger_accounting_incomplete",
            )
        elif (
            outcome.disposition == SemanticDisposition.FAILED_RETRYABLE
            and attempt.attempt_number >= self._max_attempts
        ):
            batch = self._batches.record_exhausted(
                batch.tenant_id,
                batch.batch_id,
                attempt.semantic_run_id,
                "semantic_retry_limit_exhausted",
                outcome=outcome,
            )
        else:
            batch = self._batches.record_outcome(batch.tenant_id, batch.batch_id, outcome)
        if batch.status == AssimilationStatus.RETRYABLE:
            self._release_batch(events, worker_id)
            return AssimilationBatchWorkResult(
                batch=batch,
                acknowledged=False,
                replayed=replayed,
            )
        self._hit("after_job_terminal")
        self._acknowledge_batch(events, worker_id)
        return AssimilationBatchWorkResult(
            batch=batch,
            acknowledged=True,
            replayed=replayed or outcome.replayed,
        )

    def _settle_batch_retryable_error(
        self,
        events: tuple[EvidenceRouteEvent, ...],
        worker_id: str,
        batch: AssimilationBatch,
        error_code: str,
        replayed: bool,
    ) -> AssimilationBatchWorkResult:
        if self._batches is None:
            raise RuntimeError("plural assimilation requires a durable batch store")
        attempt = batch.current_attempt
        if attempt.attempt_number < self._max_attempts:
            batch = self._batches.record_retryable_error(
                batch.tenant_id,
                batch.batch_id,
                attempt.semantic_run_id,
                error_code,
            )
            self._release_batch(events, worker_id)
            return AssimilationBatchWorkResult(
                batch=batch,
                acknowledged=False,
                replayed=replayed,
            )
        batch = self._batches.record_exhausted(
            batch.tenant_id,
            batch.batch_id,
            attempt.semantic_run_id,
            f"{error_code}_retry_limit_exhausted",
        )
        self._hit("after_job_terminal")
        self._acknowledge_batch(events, worker_id)
        return AssimilationBatchWorkResult(
            batch=batch,
            acknowledged=True,
            replayed=replayed,
        )

    def _settle_batch_terminal_error(
        self,
        events: tuple[EvidenceRouteEvent, ...],
        worker_id: str,
        batch: AssimilationBatch,
        error_code: str,
        replayed: bool,
    ) -> AssimilationBatchWorkResult:
        if self._batches is None:
            raise RuntimeError("plural assimilation requires a durable batch store")
        attempt = batch.current_attempt
        batch = self._batches.record_exhausted(
            batch.tenant_id,
            batch.batch_id,
            attempt.semantic_run_id,
            error_code,
        )
        self._hit("after_job_terminal")
        self._acknowledge_batch(events, worker_id)
        return AssimilationBatchWorkResult(
            batch=batch,
            acknowledged=True,
            replayed=replayed,
        )

    def _acknowledge_batch(
        self,
        events: tuple[EvidenceRouteEvent, ...],
        worker_id: str,
    ) -> None:
        self._outbox.acknowledge_outbox_batch(
            events[0].tenant_id,
            tuple(item.event_id for item in events),
            worker_id,
        )

    def _release_batch(
        self,
        events: tuple[EvidenceRouteEvent, ...],
        worker_id: str,
    ) -> None:
        self._outbox.release_outbox_batch(
            events[0].tenant_id,
            tuple(item.event_id for item in events),
            worker_id,
        )

    def _process(
        self,
        event: EvidenceRouteEvent,
        principal: PrincipalContext,
        worker_id: str,
    ) -> AssimilationWorkResult:
        if event.claimed_by != worker_id or event.semantic_route != SemanticRoute.ASSIMILATE:
            raise AssimilationEventConflict(
                "assimilation worker may process only its claimed ASSIMILATE event"
            )
        job = self._jobs.begin_or_load(
            event,
            principal,
            self._config,
            self._max_attempts,
        )
        replayed = event.attempts > 1
        if job.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
            self._outbox.acknowledge_outbox(event.tenant_id, event.event_id, worker_id)
            return AssimilationWorkResult(job=job, acknowledged=True, replayed=True)

        attempt = job.current_attempt
        try:
            context = self._bootstrapper.bootstrap(
                event.tenant_id,
                principal,
                BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=attempt.semantic_run_id,
                    snapshot=attempt.retrieval_snapshot,
                    trigger_evidence_id=event.evidence_id,
                    budget=RetrievalBudget(
                        max_results=10,
                        max_characters=self._config.bootstrap_max_characters,
                    ),
                ),
            )
        except RetrievalBudgetExceeded:
            return self._settle_terminal_error(
                event,
                worker_id,
                attempt,
                "mandatory_trigger_set_too_large",
                replayed,
            )
        except RetrievalError:
            return self._settle_retryable_error(
                event,
                worker_id,
                attempt,
                "bootstrap_unavailable",
                replayed,
            )
        if attempt.retrieval_snapshot is None:
            job = self._jobs.record_snapshot(
                event.tenant_id,
                event.event_id,
                attempt.semantic_run_id,
                context.snapshot,
            )

        request = SemanticRunRequest(
            tenant_id=event.tenant_id,
            semantic_run_id=attempt.semantic_run_id,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=self._capabilities,
            context=context,
            config=self._config,
        )
        try:
            outcome = self._semantic_runner.run(request)
        except SemanticModelPreflightError as error:
            return self._settle_terminal_error(
                event,
                worker_id,
                attempt,
                error.error_code,
                replayed,
            )
        except (SemanticRunBusy, SemanticRunLeaseLost):
            return AssimilationWorkResult(
                job=job,
                acknowledged=False,
                replayed=replayed,
            )
        except MemoryConflict:
            return self._settle_retryable_error(
                event,
                worker_id,
                attempt,
                "memory_conflict",
                replayed,
            )
        self._hit("after_semantic_outcome")
        if (
            outcome.disposition == SemanticDisposition.FAILED_RETRYABLE
            and attempt.attempt_number >= self._max_attempts
        ):
            job = self._jobs.record_exhausted(
                event.tenant_id,
                event.event_id,
                attempt.semantic_run_id,
                "semantic_retry_limit_exhausted",
                outcome=outcome,
            )
        else:
            job = self._jobs.record_outcome(event.tenant_id, event.event_id, outcome)
        if job.status == AssimilationStatus.RETRYABLE:
            self._outbox.release_outbox_batch(
                event.tenant_id,
                (event.event_id,),
                worker_id,
            )
            return AssimilationWorkResult(job=job, acknowledged=False, replayed=replayed)
        self._hit("after_job_terminal")
        self._outbox.acknowledge_outbox(event.tenant_id, event.event_id, worker_id)
        return AssimilationWorkResult(
            job=job,
            acknowledged=True,
            replayed=replayed or outcome.replayed,
        )

    def _settle_retryable_error(
        self,
        event: EvidenceRouteEvent,
        worker_id: str,
        attempt: AssimilationAttempt,
        error_code: str,
        replayed: bool,
    ) -> AssimilationWorkResult:
        if attempt.attempt_number < self._max_attempts:
            job = self._jobs.record_retryable_error(
                event.tenant_id,
                event.event_id,
                attempt.semantic_run_id,
                error_code,
            )
            self._outbox.release_outbox_batch(
                event.tenant_id,
                (event.event_id,),
                worker_id,
            )
            return AssimilationWorkResult(
                job=job,
                acknowledged=False,
                replayed=replayed,
            )
        job = self._jobs.record_exhausted(
            event.tenant_id,
            event.event_id,
            attempt.semantic_run_id,
            f"{error_code}_retry_limit_exhausted",
        )
        self._hit("after_job_terminal")
        self._outbox.acknowledge_outbox(event.tenant_id, event.event_id, worker_id)
        return AssimilationWorkResult(job=job, acknowledged=True, replayed=replayed)

    def _settle_terminal_error(
        self,
        event: EvidenceRouteEvent,
        worker_id: str,
        attempt: AssimilationAttempt,
        error_code: str,
        replayed: bool,
    ) -> AssimilationWorkResult:
        job = self._jobs.record_exhausted(
            event.tenant_id,
            event.event_id,
            attempt.semantic_run_id,
            error_code,
        )
        self._hit("after_job_terminal")
        self._outbox.acknowledge_outbox(event.tenant_id, event.event_id, worker_id)
        return AssimilationWorkResult(job=job, acknowledged=True, replayed=replayed)

    def _hit(self, point: str) -> None:
        if self._fault_injector is not None:
            self._fault_injector.hit(point)


def _validate_event(event: EvidenceRouteEvent, principal: PrincipalContext) -> None:
    if event.semantic_route != SemanticRoute.ASSIMILATE:
        raise AssimilationEventConflict("only ASSIMILATE routes may create assimilation jobs")
    if event.tenant_id != principal.tenant_id:
        raise AssimilationEventConflict("assimilation event and Principal tenants differ")
    if event.old_head_evidence_id is not None or event.new_head_evidence_id != event.evidence_id:
        raise AssimilationEventConflict("initial assimilation must route one new Evidence head")


def _immutable_event(event: EvidenceRouteEvent) -> dict[str, object]:
    return {
        "tenant_id": str(event.tenant_id),
        "event_id": event.event_id,
        "evidence_id": str(event.evidence_id),
        "semantic_route": event.semantic_route.value,
        "old_head_evidence_id": (
            None if event.old_head_evidence_id is None else str(event.old_head_evidence_id)
        ),
        "new_head_evidence_id": str(event.new_head_evidence_id),
        "created_at": event.created_at.isoformat(),
    }


def _digest(value: BaseModel | dict[str, object]) -> str:
    payload: object = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _workflow_id(event: EvidenceRouteEvent) -> str:
    token = hashlib.sha256(f"{event.tenant_id}:{event.event_id}".encode()).hexdigest()[:32]
    return f"assimilation:{token}"


def _semantic_run_id(event: EvidenceRouteEvent, attempt_number: int) -> RunId:
    token = hashlib.sha256(
        f"{event.tenant_id}:{event.event_id}:{attempt_number}".encode()
    ).hexdigest()[:32]
    return RunId(f"assimilation:{token}:{attempt_number}")


def _transaction_lock(cursor: Any, event: EvidenceRouteEvent) -> None:
    key = f"assimilation-job:{event.tenant_id}:{event.event_id}"
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _insert_attempt(
    cursor: Any,
    event: EvidenceRouteEvent,
    attempt_number: int,
    semantic_run_id: RunId,
    now: Any,
) -> None:
    cursor.execute(
        """
        INSERT INTO workflow_assimilation.attempts (
            tenant_id, event_id, attempt_number, semantic_run_id, status, started_at
        ) VALUES (%s, %s, %s, %s, 'running', %s)
        """,
        (
            str(event.tenant_id),
            event.event_id,
            attempt_number,
            str(semantic_run_id),
            now,
        ),
    )


@overload
def _load_job(
    cursor: Any,
    tenant_id: TenantId,
    event_id: str,
    *,
    lock: bool = False,
    missing_ok: Literal[False] = False,
) -> AssimilationJob: ...


@overload
def _load_job(
    cursor: Any,
    tenant_id: TenantId,
    event_id: str,
    *,
    lock: bool = False,
    missing_ok: Literal[True],
) -> AssimilationJob | None: ...


def _load_job(
    cursor: Any,
    tenant_id: TenantId,
    event_id: str,
    *,
    lock: bool = False,
    missing_ok: bool = False,
) -> AssimilationJob | None:
    cursor.execute(
        f"""
        SELECT
            jobs.workflow_id,
            jobs.tenant_id,
            jobs.event_id,
            jobs.evidence_id,
            jobs.status AS job_status,
            jobs.terminal_outcome,
            jobs.last_error_code,
            jobs.created_at,
            jobs.updated_at,
            jobs.completed_at,
            attempts.attempt_number,
            attempts.semantic_run_id,
            attempts.status AS attempt_status,
            attempts.retrieval_snapshot,
            attempts.outcome,
            attempts.error_code AS attempt_error_code,
            attempts.started_at,
            attempts.finished_at
        FROM workflow_assimilation.jobs AS jobs
        JOIN workflow_assimilation.attempts AS attempts
          ON attempts.tenant_id = jobs.tenant_id
         AND attempts.event_id = jobs.event_id
         AND attempts.attempt_number = jobs.current_attempt
        WHERE jobs.tenant_id = %s AND jobs.event_id = %s
        {"FOR UPDATE OF jobs, attempts" if lock else ""}
        """,
        (str(tenant_id), event_id),
    )
    row = cursor.fetchone()
    if row is None:
        if missing_ok:
            return None
        raise AssimilationJobConflict("assimilation job or current attempt is missing")
    return AssimilationJob(
        workflow_id=row["workflow_id"],
        tenant_id=TenantId(row["tenant_id"]),
        event_id=row["event_id"],
        evidence_id=row["evidence_id"],
        status=AssimilationStatus(row["job_status"]),
        current_attempt=AssimilationAttempt(
            attempt_number=int(row["attempt_number"]),
            semantic_run_id=RunId(row["semantic_run_id"]),
            status=AssimilationStatus(row["attempt_status"]),
            retrieval_snapshot=(
                None
                if row["retrieval_snapshot"] is None
                else RetrievalSnapshot.model_validate_json(json.dumps(row["retrieval_snapshot"]))
            ),
            outcome=(
                None
                if row["outcome"] is None
                else SemanticRunOutcome.model_validate_json(json.dumps(row["outcome"]))
            ),
            error_code=row["attempt_error_code"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
        ),
        terminal_outcome=(
            None
            if row["terminal_outcome"] is None
            else SemanticRunOutcome.model_validate_json(json.dumps(row["terminal_outcome"]))
        ),
        last_error_code=row["last_error_code"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        completed_at=row["completed_at"],
    )


def _require_running_attempt(job: AssimilationJob, semantic_run_id: RunId) -> None:
    if (
        job.status != AssimilationStatus.RUNNING
        or job.current_attempt.status != AssimilationStatus.RUNNING
        or job.current_attempt.semantic_run_id != semantic_run_id
    ):
        raise AssimilationJobConflict(
            "assimilation current attempt is not the expected running run"
        )


def _batch_accounting_complete(
    batch: AssimilationBatch,
    outcome: SemanticRunOutcome,
) -> bool:
    if outcome.disposition not in {
        SemanticDisposition.COMPLETED_WITH_WRITES,
        SemanticDisposition.COMPLETED_WITH_INVESTIGATIONS,
        SemanticDisposition.COMPLETED_NO_CHANGE,
        SemanticDisposition.ABSTAINED_NO_WRITE,
    }:
        return True
    return {item.evidence_id for item in outcome.trigger_accounting} == {
        item.evidence_id for item in batch.members
    }
