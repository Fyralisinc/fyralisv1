import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from typing import Any, Literal, overload

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from fyralis.evidence import EvidenceRouteEvent, SemanticRoute
from fyralis.foundation import Clock, EvidenceId, PrincipalContext, RunId, SystemClock, TenantId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import (
    SemanticExecutionConfig,
    SemanticRunOutcome,
)
from fyralis.workflows.errors import AssimilationEventConflict, AssimilationJobConflict
from fyralis.workflows.outcomes import status_for_outcome
from fyralis.workflows.types import (
    AssimilationAttempt,
    AssimilationBatch,
    AssimilationBatchMember,
    AssimilationBatchTelemetry,
    AssimilationStatus,
)

ConnectionFactory = Callable[[], Connection[Any]]


class PostgresAssimilationBatches:
    """Durable ordered membership and retry receipts for plural assimilation."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def begin_or_load(
        self,
        events: tuple[EvidenceRouteEvent, ...],
        principal: PrincipalContext,
        config: SemanticExecutionConfig,
        max_attempts: int,
        *,
        policy_id: str,
        target_size: int,
    ) -> AssimilationBatch:
        _validate_members(events, principal, target_size)
        if not 1 <= max_attempts <= 10:
            raise ValueError("assimilation max_attempts must be between 1 and 10")
        if not policy_id.strip():
            raise ValueError("assimilation batch policy_id cannot be blank")
        now = self._clock.now()
        tenant_id = events[0].tenant_id
        batch_id = _batch_id(events)
        member_digest = _digest({"events": [_immutable_event(item) for item in events]})
        principal_digest = _digest(principal)
        config_digest = _config_digest(config, max_attempts, policy_id, target_size)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _transaction_lock(cursor, tenant_id, batch_id)
            cursor.execute(
                """
                SELECT * FROM workflow_assimilation.batches
                WHERE tenant_id = %s AND batch_id = %s
                FOR UPDATE
                """,
                (str(tenant_id), batch_id),
            )
            row = cursor.fetchone()
            if row is None:
                cursor.execute(
                    """
                    SELECT batch_id, event_id
                    FROM workflow_assimilation.batch_members
                    WHERE tenant_id = %s AND event_id = ANY(%s::text[])
                    FOR UPDATE
                    """,
                    (str(tenant_id), [item.event_id for item in events]),
                )
                if cursor.fetchall():
                    raise AssimilationEventConflict(
                        "an assimilation event already belongs to another durable batch"
                    )
                semantic_run_id = _semantic_run_id(tenant_id, batch_id, 1)
                cursor.execute(
                    """
                    INSERT INTO workflow_assimilation.batches (
                        tenant_id, batch_id, workflow_id, policy_id, target_size,
                        member_digest, principal_digest, config_digest, status,
                        current_attempt, semantic_run_id, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
                              'running', 1, %s, %s, %s)
                    """,
                    (
                        str(tenant_id),
                        batch_id,
                        f"assimilation-batch:{batch_id}",
                        policy_id,
                        target_size,
                        member_digest,
                        principal_digest,
                        config_digest,
                        str(semantic_run_id),
                        now,
                        now,
                    ),
                )
                for ordinal, event in enumerate(events, start=1):
                    cursor.execute(
                        """
                        INSERT INTO workflow_assimilation.batch_members (
                            tenant_id, batch_id, ordinal, event_id, evidence_id,
                            event_digest, routed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            str(tenant_id),
                            batch_id,
                            ordinal,
                            event.event_id,
                            str(event.evidence_id),
                            _digest(_immutable_event(event)),
                            event.created_at,
                        ),
                    )
                _insert_attempt(cursor, tenant_id, batch_id, 1, semantic_run_id, now)
            else:
                expected = (member_digest, principal_digest, config_digest, policy_id, target_size)
                actual = (
                    row["member_digest"],
                    row["principal_digest"],
                    row["config_digest"],
                    row["policy_id"],
                    int(row["target_size"]),
                )
                if actual != expected:
                    raise AssimilationEventConflict(
                        "assimilation batch replay changed membership, Principal, or configuration"
                    )
                if row["status"] in {
                    AssimilationStatus.COMPLETE.value,
                    AssimilationStatus.FAILED.value,
                }:
                    return _load_batch(cursor, tenant_id, batch_id)
                if row["status"] == AssimilationStatus.RETRYABLE.value:
                    attempt_number = int(row["current_attempt"]) + 1
                    semantic_run_id = _semantic_run_id(tenant_id, batch_id, attempt_number)
                    cursor.execute(
                        """
                        UPDATE workflow_assimilation.batches
                        SET status = 'running', current_attempt = %s, semantic_run_id = %s,
                            last_error_code = NULL, updated_at = %s
                        WHERE tenant_id = %s AND batch_id = %s
                        """,
                        (
                            attempt_number,
                            str(semantic_run_id),
                            now,
                            str(tenant_id),
                            batch_id,
                        ),
                    )
                    _insert_attempt(
                        cursor, tenant_id, batch_id, attempt_number, semantic_run_id, now
                    )
            return _load_batch(cursor, tenant_id, batch_id)

    def reassess_interrupted_source_decisions(
        self,
        batch_id: str,
        events: tuple[EvidenceRouteEvent, ...],
        principal: PrincipalContext,
        config: SemanticExecutionConfig,
        *,
        policy_id: str,
    ) -> AssimilationBatch:
        """Archive a superseded pre-publication attempt before issuing a fresh one."""
        tenant = principal.tenant_id
        target_size = len(events)
        _validate_members(events, principal, target_size)
        if _batch_id(events) != batch_id:
            raise AssimilationEventConflict("Reassessment requires the original batch membership")
        old_policy = "shared-identity-batch-v27-source-decisions"
        current_digest = _config_digest(config, 2, policy_id, target_size)
        parameters = (str(tenant), batch_id)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            _transaction_lock(cursor, tenant, batch_id)
            batch = _load_batch(cursor, tenant, batch_id, lock=True)
            row = cursor.execute(
                "SELECT * FROM workflow_assimilation.batches WHERE tenant_id=%s AND batch_id=%s",
                parameters,
            ).fetchone()
            assert row is not None
            if (
                row["principal_digest"] != _digest(principal)
                or row["member_digest"]
                != _digest({"events": [_immutable_event(e) for e in events]})
                or row["target_size"] != target_size
                or batch.current_attempt.attempt_number != 1
                or batch.current_attempt.outcome is not None
            ):
                raise AssimilationJobConflict("Reassessment differs from the interrupted batch")

            archived_error = "interrupted_contract_reassessed"
            if (
                batch.status is AssimilationStatus.RETRYABLE
                and batch.last_error_code == archived_error
                and row["config_digest"] == current_digest
                and row["policy_id"] == policy_id
            ):
                return batch

            session = cursor.execute(
                "SELECT * FROM workflow_assimilation.shared_identity_sessions "
                "WHERE tenant_id=%s AND batch_id=%s FOR UPDATE",
                parameters,
            ).fetchone()
            if (
                batch.status not in {AssimilationStatus.RUNNING, AssimilationStatus.RETRYABLE}
                or row["policy_id"] != old_policy
                or session is None
                or session["final_json"] is not None
            ):
                raise AssimilationJobConflict("No unfinished source-decisions session to reassess")
            request = session["request_json"]
            recovery = session["recovery_json"]
            if (
                request.get("contract") != old_policy
                or request.get("principal") != principal.model_dump(mode="json")
                or request.get("frozen_mixed_identity_routes")
                or dict(
                    zip(
                        request.get("frozen_route_event_ids", ()),
                        request.get("sources", ()),
                        strict=True,
                    )
                )
                != {e.event_id: str(e.evidence_id) for e in events}
                or any(
                    recovery.get(key)
                    for key in (
                        "state_draft",
                        "atomic_review",
                        "workspace",
                        "pending",
                        "withdrawals",
                    )
                )
            ):
                raise AssimilationJobConflict(
                    "Reassessment requires an exact pre-publication session"
                )
            run = str(batch.current_attempt.semantic_run_id)
            cursor.execute(
                "SELECT 1 FROM semantic_runs.runs WHERE tenant_id=%s AND semantic_run_id=%s "
                "UNION ALL SELECT 1 FROM memory.memory_commits "
                "WHERE tenant_id=%s AND semantic_run_id=%s "
                "UNION ALL SELECT 1 FROM objects.object_command_receipts "
                "WHERE tenant_id=%s AND starts_with(command_id,%s) LIMIT 1",
                (str(tenant), run, str(tenant), run, str(tenant), f"shared:{batch_id}:"),
            )
            if cursor.fetchone() is not None:
                raise AssimilationJobConflict("Authoritative effects require reviewed recovery")
            cursor.execute(
                "INSERT INTO workflow_assimilation.batch_interruptions "
                "(tenant_id,batch_id,attempt_number,attempt_record) "
                "SELECT a.tenant_id,a.batch_id,a.attempt_number,to_jsonb(a) || "
                "jsonb_build_object('previous_batch',to_jsonb(b),'shared_session',to_jsonb(s)) "
                "FROM workflow_assimilation.batch_attempts a "
                "JOIN workflow_assimilation.batches b USING(tenant_id,batch_id) "
                "JOIN workflow_assimilation.shared_identity_sessions s USING(tenant_id,batch_id) "
                "WHERE a.tenant_id=%s AND a.batch_id=%s AND a.attempt_number=b.current_attempt",
                parameters,
            )
            if batch.status is AssimilationStatus.RUNNING:
                cursor.execute(
                    "UPDATE workflow_assimilation.batch_attempts SET status='retryable',"
                    "error_code=%s,finished_at=%s WHERE tenant_id=%s AND batch_id=%s "
                    "AND attempt_number=1",
                    (archived_error, self._clock.now(), *parameters),
                )
            cursor.execute(
                "UPDATE workflow_assimilation.batches SET status='retryable',config_digest=%s,policy_id=%s,"
                "last_error_code=%s,updated_at=%s WHERE tenant_id=%s AND batch_id=%s",
                (current_digest, policy_id, archived_error, self._clock.now(), *parameters),
            )
            cursor.execute(
                "DELETE FROM workflow_assimilation.shared_identity_sessions "
                "WHERE tenant_id=%s AND batch_id=%s",
                parameters,
            )
            return _load_batch(cursor, tenant, batch_id)

    def continue_interrupted(self, tenant_id: TenantId, batch_id: str) -> None:
        """Resume only an unfinished semantic session; archive its interrupted attempt.

        A terminal semantic outcome is never reset, even if it is retryable. It
        requires a new reviewed attempt instead of reusing the old frozen session.
        """
        with self._connect() as connection, connection.transaction():
            row = connection.execute(
                "SELECT b.status,a.outcome FROM workflow_assimilation.batches b "
                "JOIN workflow_assimilation.batch_attempts a ON a.tenant_id=b.tenant_id "
                "AND a.batch_id=b.batch_id AND a.attempt_number=b.current_attempt "
                "WHERE b.tenant_id=%s AND b.batch_id=%s FOR UPDATE OF b,a",
                (str(tenant_id), batch_id),
            ).fetchone()
            if row is None or row[0] != "retryable":
                return
            if row[1] is not None:
                raise AssimilationJobConflict("terminal semantic attempt requires reassessment")
            connection.execute(
                "INSERT INTO workflow_assimilation.batch_interruptions "
                "(tenant_id,batch_id,attempt_number,attempt_record) "
                "SELECT a.tenant_id,a.batch_id,a.attempt_number,to_jsonb(a) "
                "FROM workflow_assimilation.batch_attempts a "
                "JOIN workflow_assimilation.batches b USING(tenant_id,batch_id) "
                "WHERE b.tenant_id=%s AND b.batch_id=%s AND a.attempt_number=b.current_attempt",
                (str(tenant_id), batch_id),
            )
            connection.execute(
                "UPDATE workflow_assimilation.batch_attempts a SET status='running', "
                "error_code=NULL,finished_at=NULL FROM workflow_assimilation.batches b "
                "WHERE a.tenant_id=b.tenant_id AND a.batch_id=b.batch_id "
                "AND a.attempt_number=b.current_attempt AND b.tenant_id=%s AND b.batch_id=%s",
                (str(tenant_id), batch_id),
            )
            connection.execute(
                "UPDATE workflow_assimilation.batches SET status='running',last_error_code=NULL "
                "WHERE tenant_id=%s AND batch_id=%s",
                (str(tenant_id), batch_id),
            )

    def claim_tenant(
        self,
        tenant_id: TenantId,
        lease_owner: str,
        lease_until: datetime,
    ) -> bool:
        now = self._clock.now()
        if not lease_owner.strip():
            raise ValueError("assimilation tenant lease owner cannot be blank")
        if lease_until.tzinfo is None or lease_until <= now:
            raise ValueError("assimilation tenant lease must end at a future aware instant")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor() as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO workflow_assimilation.tenant_leases (
                    tenant_id, lease_owner, lease_until, lease_generation
                ) VALUES (%s, %s, %s, 1)
                ON CONFLICT (tenant_id) DO UPDATE
                SET lease_owner = EXCLUDED.lease_owner,
                    lease_until = EXCLUDED.lease_until,
                    lease_generation = workflow_assimilation.tenant_leases.lease_generation + 1
                WHERE workflow_assimilation.tenant_leases.lease_owner IS NULL
                   OR workflow_assimilation.tenant_leases.lease_until <= %s
                   OR workflow_assimilation.tenant_leases.lease_owner = EXCLUDED.lease_owner
                RETURNING lease_generation
                """,
                (str(tenant_id), lease_owner, lease_until, now),
            )
            return cursor.fetchone() is not None

    def release_tenant(self, tenant_id: TenantId, lease_owner: str) -> None:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor() as cursor,
        ):
            cursor.execute(
                """
                UPDATE workflow_assimilation.tenant_leases
                SET lease_owner = NULL, lease_until = NULL
                WHERE tenant_id = %s AND lease_owner = %s
                """,
                (str(tenant_id), lease_owner),
            )

    def record_snapshot(
        self,
        tenant_id: TenantId,
        batch_id: str,
        semantic_run_id: RunId,
        snapshot: RetrievalSnapshot,
    ) -> AssimilationBatch:
        if snapshot.scope_id != semantic_run_id:
            raise AssimilationJobConflict("Retrieval snapshot and semantic run scopes differ")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            batch = _load_batch(cursor, tenant_id, batch_id, lock=True)
            _require_running(batch, semantic_run_id)
            existing = batch.current_attempt.retrieval_snapshot
            if existing is not None:
                if existing != snapshot:
                    raise AssimilationJobConflict(
                        "assimilation batch replay changed its frozen Retrieval snapshot"
                    )
                return batch
            cursor.execute(
                """
                UPDATE workflow_assimilation.batch_attempts
                SET retrieval_snapshot = %s
                WHERE tenant_id = %s AND batch_id = %s AND attempt_number = %s
                """,
                (
                    Jsonb(snapshot.model_dump(mode="json")),
                    str(tenant_id),
                    batch_id,
                    batch.current_attempt.attempt_number,
                ),
            )
            cursor.execute(
                """
                UPDATE workflow_assimilation.batches SET updated_at = %s
                WHERE tenant_id = %s AND batch_id = %s
                """,
                (self._clock.now(), str(tenant_id), batch_id),
            )
            return _load_batch(cursor, tenant_id, batch_id)

    def record_outcome(
        self, tenant_id: TenantId, batch_id: str, outcome: SemanticRunOutcome
    ) -> AssimilationBatch:
        status = status_for_outcome(outcome)
        return self._settle(
            tenant_id,
            batch_id,
            outcome.semantic_run_id,
            status,
            outcome=outcome,
            error_code=outcome.error_code,
        )

    def record_retryable_error(
        self, tenant_id: TenantId, batch_id: str, semantic_run_id: RunId, error_code: str
    ) -> AssimilationBatch:
        return self._settle(
            tenant_id,
            batch_id,
            semantic_run_id,
            AssimilationStatus.RETRYABLE,
            error_code=error_code,
        )

    def record_exhausted(
        self,
        tenant_id: TenantId,
        batch_id: str,
        semantic_run_id: RunId,
        error_code: str,
        *,
        outcome: SemanticRunOutcome | None = None,
    ) -> AssimilationBatch:
        return self._settle(
            tenant_id,
            batch_id,
            semantic_run_id,
            AssimilationStatus.FAILED,
            outcome=outcome,
            error_code=error_code,
        )

    def get_batch(self, tenant_id: TenantId, batch_id: str) -> AssimilationBatch | None:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            return _load_batch(cursor, tenant_id, batch_id, missing_ok=True)

    def recovery_event_ids(self, tenant_id: TenantId) -> tuple[str, ...]:
        """Return the oldest durable batch whose outbox acknowledgement is incomplete."""

        with self._connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT members.event_id
                FROM workflow_assimilation.batch_members AS members
                WHERE members.tenant_id = %s
                  AND members.batch_id = (
                      SELECT batches.batch_id
                      FROM workflow_assimilation.batches AS batches
                      WHERE batches.tenant_id = %s
                        AND EXISTS (
                            SELECT 1
                            FROM workflow_assimilation.batch_members AS candidate_members
                            JOIN evidence.route_outbox AS outbox
                              ON outbox.tenant_id = candidate_members.tenant_id
                             AND outbox.event_id = candidate_members.event_id
                            WHERE candidate_members.tenant_id = batches.tenant_id
                              AND candidate_members.batch_id = batches.batch_id
                              AND outbox.status <> 'published'
                        )
                      ORDER BY batches.created_at, batches.batch_id
                      LIMIT 1
                  )
                ORDER BY members.ordinal
                """,
                (str(tenant_id), str(tenant_id)),
            )
            return tuple(row[0] for row in cursor.fetchall())

    def telemetry(self, tenant_id: TenantId) -> AssimilationBatchTelemetry:
        with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
            cursor.execute(
                """
                SELECT count(*) AS total_batches,
                       count(*) FILTER (WHERE status = 'running') AS running_batches,
                       count(*) FILTER (WHERE status = 'retryable') AS retryable_batches,
                       count(*) FILTER (WHERE status = 'complete') AS completed_batches,
                       count(*) FILTER (WHERE status = 'failed') AS failed_batches
                FROM workflow_assimilation.batches WHERE tenant_id = %s
                """,
                (str(tenant_id),),
            )
            batches = cursor.fetchone()
            cursor.execute(
                """
                SELECT count(*) AS total_members
                FROM workflow_assimilation.batch_members WHERE tenant_id = %s
                """,
                (str(tenant_id),),
            )
            members = cursor.fetchone()
            cursor.execute(
                """
                SELECT count(*) AS total_attempts
                FROM workflow_assimilation.batch_attempts WHERE tenant_id = %s
                """,
                (str(tenant_id),),
            )
            attempts = cursor.fetchone()
            if batches is None or members is None or attempts is None:
                raise RuntimeError("failed to read assimilation batch telemetry")
            return AssimilationBatchTelemetry(
                tenant_id=tenant_id,
                total_batches=int(batches["total_batches"]),
                running_batches=int(batches["running_batches"]),
                retryable_batches=int(batches["retryable_batches"]),
                completed_batches=int(batches["completed_batches"]),
                failed_batches=int(batches["failed_batches"]),
                total_members=int(members["total_members"]),
                total_attempts=int(attempts["total_attempts"]),
            )

    def _settle(
        self,
        tenant_id: TenantId,
        batch_id: str,
        semantic_run_id: RunId,
        status: AssimilationStatus,
        *,
        outcome: SemanticRunOutcome | None = None,
        error_code: str | None = None,
    ) -> AssimilationBatch:
        if status != AssimilationStatus.COMPLETE and not error_code:
            raise ValueError("unsettled assimilation batch requires an error code")
        if outcome is not None and outcome.semantic_run_id != semantic_run_id:
            raise AssimilationJobConflict("batch outcome and semantic run IDs differ")
        now = self._clock.now()
        terminal = status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}
        outcome_json = None if outcome is None else outcome.model_dump(mode="json")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            batch = _load_batch(cursor, tenant_id, batch_id, lock=True)
            if batch.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                if batch.terminal_outcome != outcome or batch.last_error_code != error_code:
                    raise AssimilationJobConflict(
                        "terminal assimilation batch outcome changed on replay"
                    )
                return batch
            _require_running(batch, semantic_run_id)
            cursor.execute(
                """
                UPDATE workflow_assimilation.batch_attempts
                SET status = %s, outcome = %s, error_code = %s, finished_at = %s
                WHERE tenant_id = %s AND batch_id = %s AND attempt_number = %s
                  AND status = 'running'
                """,
                (
                    status.value,
                    None if outcome_json is None else Jsonb(outcome_json),
                    error_code,
                    now,
                    str(tenant_id),
                    batch_id,
                    batch.current_attempt.attempt_number,
                ),
            )
            if cursor.rowcount != 1:
                raise AssimilationJobConflict("assimilation batch attempt is not running")
            cursor.execute(
                """
                UPDATE workflow_assimilation.batches
                SET status = %s, terminal_outcome = %s, last_error_code = %s,
                    updated_at = %s, completed_at = %s
                WHERE tenant_id = %s AND batch_id = %s
                """,
                (
                    status.value,
                    None if not terminal or outcome_json is None else Jsonb(outcome_json),
                    error_code,
                    now,
                    now if terminal else None,
                    str(tenant_id),
                    batch_id,
                ),
            )
            return _load_batch(cursor, tenant_id, batch_id)


def _validate_members(
    events: tuple[EvidenceRouteEvent, ...],
    principal: PrincipalContext,
    target_size: int,
) -> None:
    if not events or len(events) > target_size or not 1 <= target_size <= 100:
        raise ValueError("assimilation batch membership must fit its target size")
    if len({item.event_id for item in events}) != len(events):
        raise AssimilationEventConflict("assimilation batch event IDs must be unique")
    if len({item.evidence_id for item in events}) != len(events):
        raise AssimilationEventConflict("assimilation batch Evidence IDs must be unique")
    if tuple(events) != tuple(sorted(events, key=lambda item: (item.created_at, item.event_id))):
        raise AssimilationEventConflict("assimilation batch membership must be in routed order")
    for event in events:
        if event.semantic_route != SemanticRoute.ASSIMILATE:
            raise AssimilationEventConflict("only ASSIMILATE routes may enter a batch")
        if event.tenant_id != principal.tenant_id:
            raise AssimilationEventConflict("assimilation event and Principal tenants differ")
        if (
            event.old_head_evidence_id is not None
            or event.new_head_evidence_id != event.evidence_id
        ):
            raise AssimilationEventConflict("initial assimilation requires one new Evidence head")


def _immutable_event(event: EvidenceRouteEvent) -> dict[str, object]:
    return {
        "tenant_id": str(event.tenant_id),
        "event_id": event.event_id,
        "evidence_id": str(event.evidence_id),
        "semantic_route": event.semantic_route.value,
        "old_head_evidence_id": None,
        "new_head_evidence_id": str(event.new_head_evidence_id),
        "created_at": event.created_at.isoformat(),
    }


def _config_digest(
    config: SemanticExecutionConfig,
    max_attempts: int,
    policy_id: str,
    target_size: int,
) -> str:
    return _digest(
        {
            "semantic_execution": config.model_dump(mode="json"),
            "workflow_max_attempts": max_attempts,
            "policy_id": policy_id,
            "target_size": target_size,
        }
    )


def _digest(value: BaseModel | dict[str, object]) -> str:
    payload: object = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _batch_id(events: tuple[EvidenceRouteEvent, ...]) -> str:
    joined = ":".join((str(events[0].tenant_id), *(item.event_id for item in events)))
    return hashlib.sha256(joined.encode()).hexdigest()[:32]


def _semantic_run_id(tenant_id: TenantId, batch_id: str, attempt: int) -> RunId:
    token = hashlib.sha256(f"{tenant_id}:{batch_id}:{attempt}".encode()).hexdigest()[:32]
    return RunId(f"assimilation-batch:{token}:{attempt}")


def _transaction_lock(cursor: Any, tenant_id: TenantId, batch_id: str) -> None:
    key = f"assimilation-batch:{tenant_id}:{batch_id}"
    cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (key,))


def _insert_attempt(
    cursor: Any,
    tenant_id: TenantId,
    batch_id: str,
    attempt_number: int,
    semantic_run_id: RunId,
    now: Any,
) -> None:
    cursor.execute(
        """
        INSERT INTO workflow_assimilation.batch_attempts (
            tenant_id, batch_id, attempt_number, semantic_run_id, status, started_at
        ) VALUES (%s, %s, %s, %s, 'running', %s)
        """,
        (str(tenant_id), batch_id, attempt_number, str(semantic_run_id), now),
    )


@overload
def _load_batch(
    cursor: Any,
    tenant_id: TenantId,
    batch_id: str,
    *,
    lock: bool = False,
    missing_ok: Literal[False] = False,
) -> AssimilationBatch: ...


@overload
def _load_batch(
    cursor: Any,
    tenant_id: TenantId,
    batch_id: str,
    *,
    lock: bool = False,
    missing_ok: Literal[True],
) -> AssimilationBatch | None: ...


def _load_batch(
    cursor: Any,
    tenant_id: TenantId,
    batch_id: str,
    *,
    lock: bool = False,
    missing_ok: bool = False,
) -> AssimilationBatch | None:
    cursor.execute(
        f"""
        SELECT batches.*, attempts.status AS attempt_status,
               attempts.retrieval_snapshot, attempts.outcome,
               attempts.error_code AS attempt_error_code,
               attempts.started_at, attempts.finished_at
        FROM workflow_assimilation.batches AS batches
        JOIN workflow_assimilation.batch_attempts AS attempts
          ON attempts.tenant_id = batches.tenant_id
         AND attempts.batch_id = batches.batch_id
         AND attempts.attempt_number = batches.current_attempt
        WHERE batches.tenant_id = %s AND batches.batch_id = %s
        {"FOR UPDATE OF batches, attempts" if lock else ""}
        """,
        (str(tenant_id), batch_id),
    )
    row = cursor.fetchone()
    if row is None:
        if missing_ok:
            return None
        raise AssimilationJobConflict("assimilation batch or current attempt is missing")
    cursor.execute(
        """
        SELECT ordinal, event_id, evidence_id, routed_at
        FROM workflow_assimilation.batch_members
        WHERE tenant_id = %s AND batch_id = %s
        ORDER BY ordinal
        """,
        (str(tenant_id), batch_id),
    )
    members = tuple(
        AssimilationBatchMember(
            ordinal=int(item["ordinal"]),
            event_id=item["event_id"],
            evidence_id=EvidenceId(item["evidence_id"]),
            routed_at=item["routed_at"],
        )
        for item in cursor.fetchall()
    )
    return AssimilationBatch(
        workflow_id=row["workflow_id"],
        batch_id=row["batch_id"],
        tenant_id=TenantId(row["tenant_id"]),
        policy_id=row["policy_id"],
        target_size=int(row["target_size"]),
        members=members,
        status=AssimilationStatus(row["status"]),
        current_attempt=AssimilationAttempt(
            attempt_number=int(row["current_attempt"]),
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


def _require_running(batch: AssimilationBatch, semantic_run_id: RunId) -> None:
    if (
        batch.status != AssimilationStatus.RUNNING
        or batch.current_attempt.status != AssimilationStatus.RUNNING
        or batch.current_attempt.semantic_run_id != semantic_run_id
    ):
        raise AssimilationJobConflict("assimilation batch attempt is not the expected running run")
