import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any, cast

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel

from fyralis.foundation import Clock, RunId, SystemClock, TenantId
from fyralis.retrieval import SearchReplayPayload, SearchRequest, SearchResultBundle
from fyralis.semantic_loop.errors import (
    SemanticJournalError,
    SemanticRunBusy,
    SemanticRunConflict,
    SemanticRunLeaseLost,
)
from fyralis.semantic_loop.frozen_run_storage import pack_run_snapshot, unpack_run_snapshot
from fyralis.semantic_loop.goal_lookup import GoalLookupReceipt
from fyralis.semantic_loop.goals import GoalDisposition, GoalSnapshot
from fyralis.semantic_loop.investigations import InvestigationActivation
from fyralis.semantic_loop.journal import (
    JournalAttempt,
    JournalAttemptStatus,
    JournalRunStatus,
    JournalSearch,
    JournalSnapshot,
    SemanticRunLease,
)
from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
from fyralis.semantic_loop.payload import (
    context_digest,
    digest,
    execution_config_digest,
    redacted_search_summary,
    search_result_digest,
    semantic_request_digest,
    turn_request_digest,
    turn_response_digest,
    visible_handles,
)
from fyralis.semantic_loop.types import (
    SemanticRunOutcome,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
)

ConnectionFactory = Callable[[], Connection[Any]]


class PostgresRunJournal:
    """Durable semantic call/search receipts with content-redacted run metadata."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        clock: Clock | None = None,
        lease_duration: timedelta = timedelta(minutes=15),
    ) -> None:
        if lease_duration <= timedelta(0):
            raise ValueError("semantic run lease duration must be positive")
        self._connect = connect
        self._clock = clock or SystemClock()
        self._lease_seconds = lease_duration.total_seconds()

    @contextmanager
    def claim(self, request: SemanticRunRequest) -> Iterator[SemanticRunLease]:
        """Acquire a durable fence in one short transaction; hold no DB session while running."""

        owner = uuid.uuid4().hex
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            row = self._locked_run(cursor, request)
            if (
                row["lease_owner"] is not None
                and row["lease_until"] is not None
                and row["lease_until"] > row["database_now"]
            ):
                raise SemanticRunBusy("semantic run already has an active coordinator lease")
            generation = int(row["lease_generation"]) + 1
            cursor.execute(
                """
                UPDATE semantic_runs.runs
                SET lease_owner = %s,
                    lease_generation = %s,
                    lease_until = clock_timestamp() + (%s * interval '1 second')
                WHERE tenant_id = %s AND semantic_run_id = %s
                """,
                (
                    owner,
                    generation,
                    self._lease_seconds,
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                ),
            )
        lease = SemanticRunLease(owner=owner, generation=generation)
        try:
            yield lease
        finally:
            with self._connect() as connection, connection.transaction():
                connection.execute(
                    """
                    UPDATE semantic_runs.runs
                    SET lease_owner = NULL, lease_until = NULL
                    WHERE tenant_id = %s AND semantic_run_id = %s
                      AND lease_owner = %s AND lease_generation = %s
                    """,
                    (
                        str(request.tenant_id),
                        str(request.semantic_run_id),
                        lease.owner,
                        lease.generation,
                    ),
                )

    def begin_or_load(self, request: SemanticRunRequest) -> JournalSnapshot:
        now = self._clock.now()
        request_hash = semantic_request_digest(request)
        context_hash = context_digest(request.context)
        config_hash = execution_config_digest(request.config)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            cursor.execute(
                """
                INSERT INTO semantic_runs.runs (
                    tenant_id, semantic_run_id, mode, request_digest, context_digest,
                    config_digest, provider_id, model_version, prompt_version,
                    protocol_version, retrieval_version, visible_handles, status,
                    created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb,
                    'active', %s, %s
                )
                ON CONFLICT (tenant_id, semantic_run_id) DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    request.mode.value,
                    request_hash,
                    context_hash,
                    config_hash,
                    request.config.provider_id,
                    request.config.model_version,
                    request.config.prompt_version,
                    request.config.protocol_version,
                    request.config.retrieval_version,
                    json.dumps(visible_handles(request.context)),
                    now,
                    now,
                ),
            )
            row = self._locked_run(cursor, request)
            expected = (request_hash, context_hash, config_hash, request.mode.value)
            actual = (
                row["request_digest"],
                row["context_digest"],
                row["config_digest"],
                row["mode"],
            )
            if actual != expected:
                raise SemanticRunConflict(
                    "semantic run ID was replayed with changed context or configuration"
                )
            return self._snapshot(cursor, request, row)

    def begin_attempt(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        turn: SemanticTurnRequest,
    ) -> JournalAttempt:
        now = self._clock.now()
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            run = self._locked_run(cursor, request)
            self._validate_lease_row(run, lease)
            if run["status"] != JournalRunStatus.ACTIVE.value:
                raise SemanticJournalError("semantic run is not ready for a provider attempt")
            attempt_number = int(run["semantic_calls"]) + 1
            attempt_id = _attempt_id(request, attempt_number)
            request_hash = turn_request_digest(turn)
            cursor.execute(
                """
                INSERT INTO semantic_runs.attempts (
                    tenant_id, semantic_run_id, attempt_number, attempt_id,
                    request_digest, status, started_at
                ) VALUES (%s, %s, %s, %s, %s, 'inflight', %s)
                """,
                (
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    attempt_number,
                    attempt_id,
                    request_hash,
                    now,
                ),
            )
            cursor.execute(
                """
                UPDATE semantic_runs.runs
                SET status = 'model_inflight', semantic_calls = %s, updated_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s
                """,
                (
                    attempt_number,
                    now,
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                ),
            )
            return JournalAttempt(
                attempt_number=attempt_number,
                attempt_id=attempt_id,
                request_digest=request_hash,
                status=JournalAttemptStatus.INFLIGHT,
            )

    def record_investigation_context(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        context: InvestigationActivation,
    ) -> None:
        payload = context.model_dump(mode="json")
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            row = self._locked_run(cursor, request)
            self._validate_lease_row(row, lease)
            existing = row["investigation_context"]
            if existing is not None:
                if _validate_json(InvestigationActivation, existing) != context:
                    raise SemanticRunConflict("frozen investigation context changed")
                return
            cursor.execute(
                """
                UPDATE semantic_runs.runs
                SET investigation_context = %s::jsonb, updated_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s
                  AND lease_owner = %s AND lease_generation = %s
                  AND investigation_context IS NULL
                """,
                (
                    json.dumps(payload),
                    self._clock.now(),
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    lease.owner,
                    lease.generation,
                ),
            )
            if cursor.rowcount != 1:
                raise SemanticRunLeaseLost("semantic run investigation context fence was lost")

    def record_object_state_context(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        context: ObjectLocalStateSnapshot,
    ) -> None:
        payload = context.model_dump(mode="json", exclude_unset=True)
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            row = self._locked_run(cursor, request)
            self._validate_lease_row(row, lease)
            existing = row["object_state_context"]
            if existing is not None:
                if (
                    _validate_json(
                        ObjectLocalStateSnapshot,
                        unpack_run_snapshot(cursor, str(request.tenant_id), existing),
                    )
                    != context
                ):
                    raise SemanticRunConflict("frozen Object-local state context changed")
                return
            cursor.execute(
                """
                UPDATE semantic_runs.runs
                SET object_state_context = %s::jsonb, updated_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s
                  AND lease_owner = %s AND lease_generation = %s
                  AND object_state_context IS NULL
                """,
                (
                    json.dumps(pack_run_snapshot(cursor, str(request.tenant_id), payload)),
                    self._clock.now(),
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    lease.owner,
                    lease.generation,
                ),
            )
            if cursor.rowcount != 1:
                raise SemanticRunLeaseLost("semantic run Object-state context fence was lost")

    def investigation_context(
        self, tenant_id: TenantId, semantic_run_id: RunId
    ) -> InvestigationActivation | None:
        """Read frozen inquiry context for authorization of receipt-only batch replay."""
        with self._connect() as connection:
            row = connection.execute(
                "SELECT investigation_context FROM semantic_runs.runs "
                "WHERE tenant_id=%s AND semantic_run_id=%s",
                (str(tenant_id), str(semantic_run_id)),
            ).fetchone()
        return (
            None
            if row is None or row[0] is None
            else _validate_json(InvestigationActivation, row[0])
        )

    def goal_lookup_receipts(
        self, tenant_id: TenantId, semantic_run_id: RunId
    ) -> tuple[GoalLookupReceipt, ...]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT goal_lookups FROM semantic_runs.runs "
                "WHERE tenant_id=%s AND semantic_run_id=%s",
                (str(tenant_id), str(semantic_run_id)),
            ).fetchone()
            return (
                ()
                if row is None
                else tuple(_validate_json(GoalLookupReceipt, item) for item in row[0])
            )

    def record_goal_lookup(
        self, request: SemanticRunRequest, lease: SemanticRunLease, receipt: GoalLookupReceipt
    ) -> None:
        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            row = self._locked_run(cursor, request)
            self._validate_lease_row(row, lease)
            existing = tuple(
                _validate_json(GoalLookupReceipt, item) for item in row["goal_lookups"]
            )
            if receipt.ordinal <= len(existing):
                if existing[receipt.ordinal - 1] != receipt:
                    raise SemanticRunConflict("frozen Goal lookup changed")
                return
            if receipt.ordinal != len(existing) + 1:
                raise SemanticRunConflict("Goal lookup ordinal changed")
            cursor.execute(
                "UPDATE semantic_runs.runs SET goal_lookups = %s::jsonb, updated_at = %s "
                "WHERE tenant_id = %s AND semantic_run_id = %s",
                (
                    json.dumps([item.model_dump(mode="json") for item in (*existing, receipt)]),
                    self._clock.now(),
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                ),
            )

    def record_goal_context(
        self, request: SemanticRunRequest, lease: SemanticRunLease, context: GoalSnapshot
    ) -> None:
        self._record_goal_value(request, lease, "goal_context", context)

    def record_goal_disposition(
        self, request: SemanticRunRequest, lease: SemanticRunLease, disposition: GoalDisposition
    ) -> None:
        self._record_goal_value(request, lease, "goal_disposition", disposition)

    def _record_goal_value(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        column: str,
        value: GoalSnapshot | GoalDisposition,
    ) -> None:
        # Column comes only from the two methods above, never caller/model data.
        from psycopg import sql

        with (
            self._connect() as connection,
            connection.transaction(),
            connection.cursor(row_factory=dict_row) as cursor,
        ):
            row = self._locked_run(cursor, request)
            self._validate_lease_row(row, lease)
            existing = row[column]
            if existing is not None:
                prior = _validate_json(type(value), existing)
                if prior == value:
                    return
                if not (
                    column == "goal_disposition"
                    and isinstance(prior, GoalDisposition)
                    and prior.operations
                    and isinstance(value, GoalDisposition)
                    and value.rejection is not None
                ):
                    raise SemanticRunConflict("frozen Goal journal value changed")
            cursor.execute(
                sql.SQL(
                    "UPDATE semantic_runs.runs SET {} = %s::jsonb, updated_at = %s "
                    "WHERE tenant_id = %s AND semantic_run_id = %s"
                ).format(sql.Identifier(column)),
                (
                    value.model_dump_json(),
                    self._clock.now(),
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                ),
            )

    def complete_attempt(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        response: SemanticTurnResponse,
    ) -> None:
        now = self._clock.now()
        response_json = response.model_dump_json()
        response_hash = turn_response_digest(response)
        with self._connect() as connection, connection.transaction():
            self._require_lease(connection, request, lease)
            row = connection.execute(
                """
                SELECT status, response_digest FROM semantic_runs.attempts
                WHERE tenant_id = %s AND semantic_run_id = %s AND attempt_number = %s
                FOR UPDATE
                """,
                (str(request.tenant_id), str(request.semantic_run_id), attempt_number),
            ).fetchone()
            if row is None:
                raise SemanticJournalError("provider attempt receipt is missing")
            if row[0] == JournalAttemptStatus.COMPLETED.value:
                if row[1] != response_hash:
                    raise SemanticRunConflict("completed provider attempt response changed")
                return
            if row[0] != JournalAttemptStatus.INFLIGHT.value:
                raise SemanticJournalError("provider attempt is not inflight")
            connection.execute(
                """
                UPDATE semantic_runs.attempts
                SET status = 'completed', response_json = %s::jsonb,
                    response_digest = %s, completed_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s AND attempt_number = %s
                """,
                (
                    response_json,
                    response_hash,
                    now,
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    attempt_number,
                ),
            )
            connection.execute(
                """
                UPDATE semantic_runs.runs SET status = 'active', updated_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s
                """,
                (now, str(request.tenant_id), str(request.semantic_run_id)),
            )

    def mark_attempt_error(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        error_code: str,
    ) -> None:
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            self._require_lease(connection, request, lease)
            row = connection.execute(
                """
                SELECT status, error_code FROM semantic_runs.attempts
                WHERE tenant_id = %s AND semantic_run_id = %s AND attempt_number = %s
                FOR UPDATE
                """,
                (str(request.tenant_id), str(request.semantic_run_id), attempt_number),
            ).fetchone()
            if row is None or row[0] != JournalAttemptStatus.COMPLETED.value:
                raise SemanticJournalError("only a completed provider response can be rejected")
            if row[1] is not None:
                if row[1] != error_code:
                    raise SemanticRunConflict("provider attempt error classification changed")
                return
            connection.execute(
                """
                UPDATE semantic_runs.attempts SET error_code = %s
                WHERE tenant_id = %s AND semantic_run_id = %s AND attempt_number = %s
                """,
                (
                    error_code,
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    attempt_number,
                ),
            )
            connection.execute(
                """
                UPDATE semantic_runs.runs
                SET repair_count = repair_count + 1, updated_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s
                """,
                (now, str(request.tenant_id), str(request.semantic_run_id)),
            )

    def fail_attempt(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        error_code: str,
    ) -> None:
        """Record one recoverable provider-protocol failure without terminalizing the run."""

        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            self._require_lease(connection, request, lease)
            row = connection.execute(
                """
                SELECT status, error_code FROM semantic_runs.attempts
                WHERE tenant_id = %s AND semantic_run_id = %s AND attempt_number = %s
                FOR UPDATE
                """,
                (str(request.tenant_id), str(request.semantic_run_id), attempt_number),
            ).fetchone()
            if row is None:
                raise SemanticJournalError("provider attempt receipt is missing")
            if row[0] == JournalAttemptStatus.FAILED.value:
                if row[1] != error_code:
                    raise SemanticRunConflict("failed provider attempt classification changed")
                return
            if row[0] != JournalAttemptStatus.INFLIGHT.value:
                raise SemanticJournalError("only an inflight provider attempt can fail")
            connection.execute(
                """
                UPDATE semantic_runs.attempts
                SET status = 'failed', error_code = %s, completed_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s AND attempt_number = %s
                """,
                (
                    error_code,
                    now,
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    attempt_number,
                ),
            )
            connection.execute(
                """
                UPDATE semantic_runs.runs
                SET status = 'active', repair_count = repair_count + 1, updated_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s
                """,
                (now, str(request.tenant_id), str(request.semantic_run_id)),
            )

    def record_search(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        search_ordinal: int,
        search_request: SearchRequest,
        result: SearchResultBundle,
        *,
        replay_payload: SearchReplayPayload | None = None,
        tool_result_digest: str | None = None,
        elapsed_milliseconds: int | None = None,
    ) -> None:
        request_hash = digest(search_request)
        result_hash = search_result_digest(result)
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            self._require_lease(connection, request, lease)
            inserted = connection.execute(
                """
                INSERT INTO semantic_runs.searches (
                    tenant_id, semantic_run_id, search_ordinal, attempt_number,
                    request_json, request_digest, result_digest, result_summary, completed_at,
                    replay_payload_version, replay_payload, tool_result_digest,
                    elapsed_milliseconds
                ) VALUES (%s, %s, %s, %s, %s::jsonb, %s, %s, %s::jsonb, %s,
                          %s, %s::jsonb, %s, %s)
                ON CONFLICT (tenant_id, semantic_run_id, search_ordinal) DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    search_ordinal,
                    attempt_number,
                    search_request.model_dump_json(),
                    request_hash,
                    result_hash,
                    json.dumps(redacted_search_summary(result)),
                    now,
                    None if replay_payload is None else replay_payload.version,
                    None if replay_payload is None else replay_payload.model_dump_json(),
                    tool_result_digest,
                    elapsed_milliseconds,
                ),
            ).rowcount
            row = connection.execute(
                """
                SELECT request_digest, result_digest, replay_payload_version,
                       replay_payload, tool_result_digest
                FROM semantic_runs.searches
                WHERE tenant_id = %s AND semantic_run_id = %s AND search_ordinal = %s
                """,
                (str(request.tenant_id), str(request.semantic_run_id), search_ordinal),
            ).fetchone()
            replay_matches = (
                row is not None
                and row[2] == (None if replay_payload is None else replay_payload.version)
                and (
                    (row[3] is None and replay_payload is None)
                    or (
                        row[3] is not None
                        and replay_payload is not None
                        and digest(_validate_json(SearchReplayPayload, row[3]))
                        == digest(replay_payload)
                    )
                )
                and row[4] == tool_result_digest
            )
            if row is None or tuple(row[:2]) != (request_hash, result_hash) or not replay_matches:
                raise SemanticRunConflict("replayed Search receipt changed")
            if inserted:
                connection.execute(
                    """
                    UPDATE semantic_runs.runs SET search_count = search_count + 1, updated_at = %s
                    WHERE tenant_id = %s AND semantic_run_id = %s
                    """,
                    (now, str(request.tenant_id), str(request.semantic_run_id)),
                )

    def fail_inflight(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        attempt_number: int,
        outcome: SemanticRunOutcome,
    ) -> None:
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            self._require_lease(connection, request, lease)
            updated = connection.execute(
                """
                UPDATE semantic_runs.attempts
                SET status = 'failed', error_code = %s, completed_at = %s
                WHERE tenant_id = %s AND semantic_run_id = %s AND attempt_number = %s
                  AND status = 'inflight'
                """,
                (
                    outcome.error_code,
                    now,
                    str(request.tenant_id),
                    str(request.semantic_run_id),
                    attempt_number,
                ),
            ).rowcount
            if updated != 1:
                raise SemanticJournalError(
                    "inflight provider attempt is missing or already settled"
                )
            self._write_terminal(connection, request, outcome, now)

    def mark_terminal(
        self,
        request: SemanticRunRequest,
        lease: SemanticRunLease,
        outcome: SemanticRunOutcome,
    ) -> None:
        now = self._clock.now()
        with self._connect() as connection, connection.transaction():
            self._require_lease(connection, request, lease)
            self._write_terminal(connection, request, outcome, now)

    def _write_terminal(
        self,
        connection: Connection[Any],
        request: SemanticRunRequest,
        outcome: SemanticRunOutcome,
        now: Any,
    ) -> None:
        row = connection.execute(
            """
            SELECT status, terminal_outcome FROM semantic_runs.runs
            WHERE tenant_id = %s AND semantic_run_id = %s
            FOR UPDATE
            """,
            (str(request.tenant_id), str(request.semantic_run_id)),
        ).fetchone()
        if row is None:
            raise SemanticJournalError("semantic run receipt is missing")
        if row[0] == JournalRunStatus.COMPLETED.value:
            existing = _validate_json(SemanticRunOutcome, row[1])
            if existing.model_copy(update={"replayed": False}) != outcome.model_copy(
                update={"replayed": False}
            ):
                raise SemanticRunConflict("terminal semantic outcome changed")
            return
        connection.execute(
            """
            UPDATE semantic_runs.runs
            SET status = 'completed', terminal_outcome = %s::jsonb, updated_at = %s
            WHERE tenant_id = %s AND semantic_run_id = %s
            """,
            (
                outcome.model_dump_json(),
                now,
                str(request.tenant_id),
                str(request.semantic_run_id),
            ),
        )

    def _locked_run(self, cursor: Any, request: SemanticRunRequest) -> dict[str, Any]:
        cursor.execute(
            """
            SELECT run.*, clock_timestamp() AS database_now
            FROM semantic_runs.runs AS run
            WHERE tenant_id = %s AND semantic_run_id = %s
            FOR UPDATE
            """,
            (str(request.tenant_id), str(request.semantic_run_id)),
        )
        row = cursor.fetchone()
        if row is None:
            raise SemanticJournalError("semantic run receipt is missing")
        return cast(dict[str, Any], row)

    def _require_lease(
        self,
        connection: Connection[Any],
        request: SemanticRunRequest,
        lease: SemanticRunLease,
    ) -> None:
        row = connection.execute(
            """
            SELECT lease_owner, lease_generation, lease_until,
                   clock_timestamp() AS database_now
            FROM semantic_runs.runs
            WHERE tenant_id = %s AND semantic_run_id = %s
            FOR UPDATE
            """,
            (str(request.tenant_id), str(request.semantic_run_id)),
        ).fetchone()
        if row is None:
            raise SemanticJournalError("semantic run receipt is missing")
        self._validate_lease_row(
            {
                "lease_owner": row[0],
                "lease_generation": row[1],
                "lease_until": row[2],
                "database_now": row[3],
            },
            lease,
        )

    @staticmethod
    def _validate_lease_row(row: dict[str, Any], lease: SemanticRunLease) -> None:
        if (
            row["lease_owner"] != lease.owner
            or int(row["lease_generation"]) != lease.generation
            or row["lease_until"] is None
            or row["lease_until"] <= row["database_now"]
        ):
            raise SemanticRunLeaseLost("semantic run coordinator lease expired or was superseded")

    def _snapshot(
        self,
        cursor: Any,
        request: SemanticRunRequest,
        run: dict[str, Any],
    ) -> JournalSnapshot:
        cursor.execute(
            """
            SELECT * FROM semantic_runs.attempts
            WHERE tenant_id = %s AND semantic_run_id = %s
            ORDER BY attempt_number
            """,
            (str(request.tenant_id), str(request.semantic_run_id)),
        )
        attempts = tuple(
            JournalAttempt(
                attempt_number=int(row["attempt_number"]),
                attempt_id=row["attempt_id"],
                request_digest=row["request_digest"],
                status=JournalAttemptStatus(row["status"]),
                response=(
                    None
                    if row["response_json"] is None
                    else _validate_json(SemanticTurnResponse, row["response_json"])
                ),
                error_code=row["error_code"],
            )
            for row in cursor.fetchall()
        )
        cursor.execute(
            """
            SELECT * FROM semantic_runs.searches
            WHERE tenant_id = %s AND semantic_run_id = %s
            ORDER BY search_ordinal
            """,
            (str(request.tenant_id), str(request.semantic_run_id)),
        )
        searches = tuple(
            JournalSearch(
                search_ordinal=int(row["search_ordinal"]),
                attempt_number=int(row["attempt_number"]),
                request=_validate_json(SearchRequest, row["request_json"]),
                result_digest=row["result_digest"],
                replay_payload=_loaded_search_replay_payload(row),
                tool_result_digest=row["tool_result_digest"],
                elapsed_milliseconds=row["elapsed_milliseconds"],
            )
            for row in cursor.fetchall()
        )
        return JournalSnapshot(
            goal_lookups=tuple(
                _validate_json(GoalLookupReceipt, item) for item in run["goal_lookups"]
            ),
            goal_context=(
                None
                if run["goal_context"] is None
                else _validate_json(GoalSnapshot, run["goal_context"])
            ),
            goal_disposition=(
                None
                if run["goal_disposition"] is None
                else _validate_json(GoalDisposition, run["goal_disposition"])
            ),
            status=JournalRunStatus(run["status"]),
            semantic_calls=int(run["semantic_calls"]),
            search_count=int(run["search_count"]),
            repair_count=int(run["repair_count"]),
            attempts=attempts,
            searches=searches,
            investigation_context=(
                None
                if run["investigation_context"] is None
                else _validate_json(
                    InvestigationActivation,
                    run["investigation_context"],
                )
            ),
            object_state_context=(
                None
                if run["object_state_context"] is None
                else _validate_json(
                    ObjectLocalStateSnapshot,
                    unpack_run_snapshot(
                        cursor, str(request.tenant_id), run["object_state_context"]
                    ),
                )
            ),
            terminal_outcome=(
                None
                if run["terminal_outcome"] is None
                else _validate_json(SemanticRunOutcome, run["terminal_outcome"])
            ),
        )


def _attempt_id(request: SemanticRunRequest, attempt_number: int) -> str:
    payload = f"{request.tenant_id}:{request.semantic_run_id}:{attempt_number}".encode()
    return f"sattempt_{hashlib.sha256(payload).hexdigest()[:32]}"


def _loaded_search_replay_payload(row: dict[str, Any]) -> SearchReplayPayload | None:
    version = row["replay_payload_version"]
    payload = row["replay_payload"]
    if version is None and payload is None:
        return None
    if version != 1 or payload is None:
        raise SemanticJournalError("unsupported or incomplete Search replay receipt")
    return _validate_json(SearchReplayPayload, payload)


def _validate_json[Model: BaseModel](model: type[Model], value: object) -> Model:
    return model.model_validate_json(json.dumps(value))
