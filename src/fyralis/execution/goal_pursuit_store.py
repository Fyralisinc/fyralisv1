"""Fenced Goal coordination, durable handoff receipts and shared reservation accounting."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import uuid4

from psycopg import Connection
from psycopg.errors import DeadlockDetected, SerializationFailure
from psycopg.types.json import Jsonb

from fyralis.execution.goal_pursuit import (
    GoalPursuit,
    GoalPursuitFailure,
    GoalPursuitRestartAuthorization,
    GoalStepBasis,
)
from fyralis.execution.store import WorkConflict
from fyralis.foundation import Clock, PrincipalContext, PursuitDispatchDenied
from fyralis.tools import canonical_json


class PursuitStopped(PursuitDispatchDenied, WorkConflict):
    pass


class GoalPursuitStore:
    def __init__(self, connect: Callable[[], Connection[Any]], clock: Clock):
        self.connect, self.clock = connect, clock
        self._claim: ContextVar[tuple[str, str] | None] = ContextVar("pursuit_claim", default=None)

    def current_claim(self, pursuit_id: str) -> str | None:
        owned = self._claim.get()
        return owned[1] if owned is not None and owned[0] == pursuit_id else None

    def renew_claim(self, p: PrincipalContext, pursuit_id: str, token: str) -> None:
        """Renew a live owner before dispatch; a lease never changes spending authority."""
        with self.connect() as connection, connection.transaction():
            state, active, until = self._load(connection, p, pursuit_id, lock=True)
            if active != token or until is None or until <= self.clock.now():
                raise WorkConflict("Pursuit lease expired or changed")
            if (
                state.status != "active"
                or state.allowance.unsettled
                or state.allowance.deadline <= self.clock.now()
            ):
                return  # The native reservation retains its precise stop reason.
            connection.execute(
                "UPDATE tool_execution.goal_pursuits SET lease_until=%s "
                "WHERE tenant_id=%s AND pursuit_id=%s AND lease_token=%s",
                (self.clock.now() + timedelta(minutes=5), str(p.tenant_id), pursuit_id, token),
            )

    def _load(
        self,
        connection: Connection[Any],
        p: PrincipalContext,
        pursuit_id: str,
        *,
        lock: bool = False,
    ) -> tuple[GoalPursuit, str | None, datetime | None]:
        row = connection.execute(
            "SELECT record,lease_token,lease_until FROM tool_execution.goal_pursuits "
            "WHERE tenant_id=%s AND pursuit_id=%s" + (" FOR UPDATE" if lock else ""),
            (str(p.tenant_id), pursuit_id),
        ).fetchone()
        if row is None:
            raise PermissionError("Pursuit is absent or inaccessible")
        return self._authorized_record(p, row[0]), row[1], row[2]

    @staticmethod
    def _authorized_record(p: PrincipalContext, record: dict[str, Any]) -> GoalPursuit:
        pursuit = GoalPursuit.model_validate_json(canonical_json(record))
        if pursuit.principal != p:
            raise PermissionError("Pursuit belongs to another operator scope")
        return pursuit

    def read(self, p: PrincipalContext, pursuit_id: str) -> GoalPursuit:
        with self.connect() as connection:
            return self._load(connection, p, pursuit_id)[0]

    def read_lineage(self, p: PrincipalContext, pursuit_id: str) -> tuple[GoalPursuit, ...]:
        """Read the original admission through the latest committed restart in one snapshot."""
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT run.record FROM tool_execution.goal_pursuits anchor "
                "JOIN tool_execution.goal_pursuits run USING (tenant_id, goal_id, goal_version) "
                "WHERE anchor.tenant_id=%s AND anchor.pursuit_id=%s "
                "ORDER BY run.admission_number",
                (str(p.tenant_id), pursuit_id),
            ).fetchall()
        runs = tuple(self._authorized_record(p, record) for (record,) in rows)
        if not any(run.pursuit_id == pursuit_id for run in runs):
            raise PermissionError("Pursuit is absent or inaccessible")
        predecessor = None
        for number, run in enumerate(runs, start=1):
            if run.predecessor_id != predecessor or run.admission_number != number:
                raise PermissionError("Pursuit restart history is inconsistent")
            predecessor = run.pursuit_id
        return runs

    def work_history(self, p: PrincipalContext, state: GoalPursuit) -> tuple[bool, int, int]:
        """Read the assignment's issued Work and writes from their owning journals."""
        lineage = (
            [state.pursuit_id]
            if state.admission_number == 1
            else [
                run.pursuit_id
                for run in self.read_lineage(p, state.pursuit_id)
                if run.admission_number <= state.admission_number
            ]
        )
        with self.connect() as connection:
            row = connection.execute(
                """
                WITH issued AS (
                    SELECT frame_json::jsonb AS frame
                    FROM tool_execution.work
                    WHERE tenant_id = %s AND principal_id = %s
                      AND frame_json::jsonb->'request'->'goal_step'->>'pursuit_id' = ANY(%s)
                ), commands AS (
                    SELECT DISTINCT invocation->>'command_id' AS command_id
                    FROM issued, jsonb_array_elements(frame->'invocations') AS invocation
                )
                SELECT EXISTS (SELECT 1 FROM issued),
                    count(*) FILTER (WHERE actions.status = 'confirmed'),
                    count(*) FILTER (WHERE actions.status IN ('submitted', 'uncertain'))
                FROM commands
                JOIN tool_execution.actions AS actions USING (command_id)
                WHERE actions.tenant_id = %s AND actions.principal_id = %s
                """,
                (
                    str(p.tenant_id),
                    str(p.principal_id),
                    lineage,
                    str(p.tenant_id),
                    str(p.principal_id),
                ),
            ).fetchone()
        assert row is not None
        return cast(tuple[bool, int, int], row)

    def find(self, p: PrincipalContext, goal_id: str, goal_version: str) -> GoalPursuit | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT pursuit_id FROM tool_execution.goal_pursuits "
                "WHERE tenant_id=%s AND goal_id=%s AND goal_version=%s "
                "ORDER BY admission_number DESC LIMIT 1",
                (str(p.tenant_id), goal_id, goal_version),
            ).fetchone()
            return None if row is None else self._load(connection, p, row[0])[0]

    def _event(
        self,
        connection: Connection[Any],
        state: GoalPursuit,
        command_id: str,
        kind: str,
        payload: dict[str, Any],
    ) -> None:
        connection.execute(
            "INSERT INTO tool_execution.goal_pursuit_events "
            "(tenant_id,pursuit_id,command_id,kind,payload) VALUES (%s,%s,%s,%s,%s)",
            (str(state.principal.tenant_id), state.pursuit_id, command_id, kind, Jsonb(payload)),
        )

    def _write(
        self,
        connection: Connection[Any],
        old: GoalPursuit,
        new: GoalPursuit,
        command_id: str,
        kind: str,
        payload: dict[str, Any] | None = None,
    ) -> GoalPursuit:
        # Revalidate every final emitted record, including nested model_copy updates.
        new = GoalPursuit.model_validate_json(
            canonical_json(new.model_dump(mode="json") | {"version": old.version + 1})
        )
        wait_fields = (
            "phase",
            "wait_reason",
            "assessment_id",
            "next_run_id",
            "work_id",
            "step",
            "destination_id",
            "inherited_work_id",
            "wake_digest",
        )
        if new.status == "waiting" and (
            old.status != "waiting"
            or any(getattr(old, key) != getattr(new, key) for key in wait_fields)
        ):
            new.validate_wait()
        connection.execute(
            "UPDATE tool_execution.goal_pursuits SET record=%s "
            "WHERE tenant_id=%s AND pursuit_id=%s",
            (Jsonb(new.model_dump(mode="json")), str(new.principal.tenant_id), new.pursuit_id),
        )
        self._event(connection, new, command_id, kind, payload or {"version": new.version})
        return new

    def create(self, p: PrincipalContext, state: GoalPursuit) -> GoalPursuit:
        state = GoalPursuit.model_validate_json(state.model_dump_json())
        state.validate_wait()
        if state.principal != p:
            raise PermissionError("Pursuit principal mismatch")
        with self.connect() as connection, connection.transaction():
            connection.execute(
                "INSERT INTO tool_execution.goal_pursuits "
                "(tenant_id,pursuit_id,principal_id,goal_id,goal_version,record,"
                "admission_number,predecessor_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (
                    str(p.tenant_id),
                    state.pursuit_id,
                    str(p.principal_id),
                    state.goal_id,
                    state.goal_version,
                    Jsonb(state.model_dump(mode="json")),
                    state.admission_number,
                    state.predecessor_id,
                ),
            )
            saved = self._load(connection, p, state.pursuit_id, lock=True)[0]
            if (
                saved.instruction != state.instruction
                or saved.assessment_only != state.assessment_only
            ):
                raise WorkConflict(
                    "An assignment with different instructions already exists for this Goal"
                )
            return saved

    def restart(
        self,
        p: PrincipalContext,
        old: GoalPursuit,
        new: GoalPursuit,
        *,
        command_id: str,
        authorization_id: str,
        authorization: dict[str, Any],
        retire_work: Callable[[Connection[Any]], None] | None = None,
        saved_handoff: dict[str, Any] | None = None,
        saved_draft: dict[str, Any] | None = None,
    ) -> GoalPursuit:
        new = GoalPursuit.model_validate_json(new.model_dump_json())
        new.validate_wait()
        with self.connect() as conn, conn.transaction():
            current, lease, until = self._load(conn, p, old.pursuit_id, lock=True)
            prior = conn.execute(
                "SELECT payload FROM tool_execution.goal_pursuit_events "
                "WHERE tenant_id=%s AND pursuit_id=%s AND command_id=%s AND kind='restart'",
                (str(p.tenant_id), old.pursuit_id, authorization_id),
            ).fetchone()
            intent = {
                "command_id": command_id,
                "expected_version": old.version,
                "authorization": authorization,
                "successor_id": new.pursuit_id,
            }
            if prior is not None:
                if prior[0] != intent:
                    raise WorkConflict(
                        "Restart authorization was already consumed with another intent"
                    )
                return self._load(conn, p, new.pursuit_id)[0]
            head = conn.execute(
                "SELECT pursuit_id FROM tool_execution.goal_pursuits "
                "WHERE tenant_id=%s AND goal_id=%s AND goal_version=%s "
                "ORDER BY admission_number DESC LIMIT 1",
                (str(p.tenant_id), old.goal_id, old.goal_version),
            ).fetchone()
            issued = GoalPursuitRestartAuthorization.model_validate_json(
                canonical_json(authorization)
            )
            retained = set(issued.retained_unsettled_requests)
            terminal_unknown = (
                {
                    row[0]
                    for row in conn.execute(
                        "SELECT command_id FROM tool_execution.goal_pursuit_events "
                        "WHERE tenant_id=%s AND pursuit_id=%s AND kind='settled_unknown' "
                        "AND command_id=ANY(%s)",
                        (str(p.tenant_id), old.pursuit_id, list(retained)),
                    ).fetchall()
                }
                if retained
                else set()
            )
            if (
                current.version != old.version
                or head != (old.pursuit_id,)
                or current.status not in {"needs_attention", "cancelled"}
                or set(current.allowance.unsettled) != retained
                or terminal_unknown != retained
                or (lease and until and until > self.clock.now())
            ):
                raise WorkConflict(
                    "Restart requires the quiescent current predecessor and settled usage"
                )
            if (
                new.admission_number != old.admission_number + 1
                or new.predecessor_id != old.pursuit_id
            ):
                raise WorkConflict("Restart lineage differs from its native predecessor")
            if retire_work is not None:
                retire_work(conn)
            if current.status != "cancelled":
                self._write(
                    conn,
                    current,
                    current.model_copy(update={"status": "cancelled"}),
                    command_id,
                    "retired_for_restart",
                )
            conn.execute(
                "INSERT INTO tool_execution.goal_pursuits "
                "(tenant_id,pursuit_id,principal_id,goal_id,goal_version,record,"
                "admission_number,predecessor_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    str(p.tenant_id),
                    new.pursuit_id,
                    str(p.principal_id),
                    new.goal_id,
                    new.goal_version,
                    Jsonb(new.model_dump(mode="json")),
                    new.admission_number,
                    new.predecessor_id,
                ),
            )
            self._event(conn, current, authorization_id, "restart", intent)
            if saved_handoff is not None:
                self._event(
                    conn, new, f"{new.pursuit_id}:handoff:{new.cycle}", "handoff", saved_handoff
                )
                if saved_draft is not None:
                    self._event(conn, new, f"draft:{new.next_run_id}", "draft", saved_draft)
            return new

    @contextmanager
    def claim(self, p: PrincipalContext, pursuit_id: str) -> Iterator[str]:
        token = uuid4().hex
        with self.connect() as connection, connection.transaction():
            _, active, until = self._load(connection, p, pursuit_id, lock=True)
            if active is not None and until is not None and until > self.clock.now():
                raise WorkConflict("Pursuit is already advancing")
            connection.execute(
                "UPDATE tool_execution.goal_pursuits SET lease_token=%s,lease_until=%s "
                "WHERE tenant_id=%s AND pursuit_id=%s",
                (token, self.clock.now() + timedelta(minutes=5), str(p.tenant_id), pursuit_id),
            )
        scope = self._claim.set((pursuit_id, token))
        try:
            yield token
        finally:
            self._claim.reset(scope)
            with self.connect() as connection:
                connection.execute(
                    "UPDATE tool_execution.goal_pursuits SET lease_token=NULL,lease_until=NULL "
                    "WHERE tenant_id=%s AND pursuit_id=%s AND lease_token=%s",
                    (str(p.tenant_id), pursuit_id, token),
                )

    def change(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        token: str,
        command_id: str,
        kind: str,
        changes: dict[str, Any],
        *,
        payload: dict[str, Any] | None = None,
        expected_version: int | None = None,
    ) -> GoalPursuit:
        with self.connect() as connection, connection.transaction():
            old, active, until = self._load(connection, p, pursuit_id, lock=True)
            if expected_version is not None and old.version != expected_version:
                raise WorkConflict("Pursuit changed before this transition")
            if active != token or until is None or until <= self.clock.now():
                raise WorkConflict("Pursuit lease expired or changed")
            if old.status == "achieved":
                return old
            if old.status in {"paused", "cancelled"}:
                changes = {**changes, "status": old.status}
            return self._write(
                connection, old, old.model_copy(update=changes), command_id, kind, payload
            )

    def receipt(
        self, p: PrincipalContext, pursuit_id: str, command_id: str, kind: str
    ) -> dict[str, Any] | None:
        with self.connect() as connection:
            pursuit, _, _ = self._load(connection, p, pursuit_id)
            row = connection.execute(
                "SELECT payload FROM tool_execution.goal_pursuit_events "
                "WHERE tenant_id=%s AND pursuit_id=%s AND command_id=%s AND kind=%s",
                (str(p.tenant_id), pursuit_id, command_id, kind),
            ).fetchone()
            if row is None:
                return None
            payload = row[0]
            if kind != "achieved" or "receipt" in payload:
                return cast(dict[str, Any], payload)
            if payload["closure_version"] != pursuit.closure_version:
                raise WorkConflict("Goal event does not identify the committed closure")
            receipt = connection.execute(
                "SELECT terminal_outcome->'goal_receipt' FROM semantic_runs.runs "
                "WHERE tenant_id=%s AND semantic_run_id=%s AND status='completed' "
                "AND terminal_outcome#>>'{goal_receipt,versions,0,goal_id}'=%s "
                "AND terminal_outcome#>>'{goal_receipt,versions,0,version_id}'=%s",
                (
                    str(p.tenant_id),
                    payload["semantic_run_id"],
                    pursuit.goal_id,
                    pursuit.closure_version,
                ),
            ).fetchone()
            if receipt is None:
                raise WorkConflict("Canonical Goal closure receipt is missing or changed")
            return {"assessment_id": payload["assessment_id"], "receipt": receipt[0]}

    def transition(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        token: str,
        command_id: str,
        kind: str,
        operation: Callable[[Connection[Any], GoalPursuit], tuple[dict[str, Any], dict[str, Any]]],
    ) -> GoalPursuit:
        """Commit prepared adoption or closure with its receipt as one local operation."""
        retries_remaining = 2
        while True:
            try:
                with self.connect() as connection, connection.transaction():
                    connection.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                    old, active, until = self._load(connection, p, pursuit_id, lock=True)
                    if (
                        active != token
                        or until is None
                        or until <= self.clock.now()
                        or old.status != "active"
                    ):
                        raise WorkConflict("Pursuit is stopped or lease changed")
                    changes, payload = operation(connection, old)
                    return self._write(
                        connection, old, old.model_copy(update=changes), command_id, kind, payload
                    )
            except (SerializationFailure, DeadlockDetected):
                if retries_remaining == 0:
                    raise
                retries_remaining -= 1

    def require_resume_capacity(self, state: GoalPursuit) -> None:
        """Read-only status uses the same retained allowance fences as resume."""
        if state.allowance.unsettled:
            raise PursuitStopped("Settle unknown requests before resuming", reason="unsettled")
        self._require_resume_budget(state, replay_completed_phase=False)

    def _require_resume_budget(self, state: GoalPursuit, *, replay_completed_phase: bool) -> None:
        if state.allowance.deadline <= self.clock.now():
            raise PursuitStopped("Resume cannot extend the deadline", reason="deadline")
        if state.allowance.model_calls >= state.allowance.model_limit:
            raise PursuitStopped("Resume cannot replenish model calls", reason="model_limit")
        if (
            not state.assessment_only
            and state.allowance.tool_calls >= state.allowance.tool_limit
            and not (state.phase == "verify" and replay_completed_phase)
        ):
            raise PursuitStopped("Resume cannot replenish tool calls", reason="tool_limit")

    def control(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        *,
        command_id: str,
        expected_version: int,
        kind: str,
        _replay_completed_phase: bool = False,
    ) -> GoalPursuit:
        with self.connect() as connection, connection.transaction():
            old, _, _ = self._load(connection, p, pursuit_id, lock=True)
            prior = connection.execute(
                "SELECT payload FROM tool_execution.goal_pursuit_events "
                "WHERE tenant_id=%s AND pursuit_id=%s AND command_id=%s AND kind='control'",
                (str(p.tenant_id), pursuit_id, command_id),
            ).fetchone()
            intent = {"kind": kind, "expected_version": expected_version}
            if prior is not None:
                if prior[0] != intent:
                    raise WorkConflict("Control command reused with changed intent")
                return old
            if old.version != expected_version or old.status in {"achieved", "cancelled"}:
                raise WorkConflict("Pursuit control requires a current nonterminal version")
            if kind not in {"pause", "resume", "cancel"}:
                raise ValueError("Unknown pursuit control")
            if kind == "resume" and old.allowance.unsettled:
                raise PursuitStopped("Settle unknown requests before resuming", reason="unsettled")
            if (
                kind == "resume"
                and old.status == "needs_attention"
                and old.failure
                and old.failure.recovery
            ):
                raise WorkConflict(
                    "Use " + old.failure.recovery + " with the current failure feedback"
                )
            if kind == "resume":
                self._require_resume_budget(old, replay_completed_phase=_replay_completed_phase)
            if kind == "resume" and old.status not in {"paused", "needs_attention"}:
                raise WorkConflict("Resume requires a pause or explicit correction")
            if kind == "resume" and old.status == "paused" and old.paused_from_status is None:
                raise WorkConflict(
                    "Legacy pause has no recorded prior status; recover its exact native wait "
                    "or obtain explicit recovery before resuming"
                )
            status: str | None = {"pause": "paused", "resume": "active", "cancel": "cancelled"}[
                kind
            ]
            if kind == "resume" and old.status == "paused":
                status = old.paused_from_status
            overlay = kind == "pause" or (kind == "resume" and old.status == "paused")
            return self._write(
                connection,
                old,
                old.model_copy(
                    update={
                        "status": status,
                        "paused_from_status": (
                            old.paused_from_status if old.status == "paused" else old.status
                        )
                        if kind == "pause"
                        else None,
                        "wait_reason": old.wait_reason if overlay else None,
                        "message": old.message if overlay else None,
                        "attempt": old.attempt
                        + int(
                            kind == "resume"
                            and old.status == "needs_attention"
                            and old.phase in {"assess", "reassess", "select"}
                            and not _replay_completed_phase
                        ),
                    }
                ),
                command_id,
                "control",
                intent,
            )

    def reserve(
        self, p: PrincipalContext, pursuit_id: str, request_id: str, kind: str
    ) -> GoalPursuit:
        """Caller invokes this at physical egress, not once per high-level model turn."""
        if kind not in {"model", "tool"}:
            raise ValueError("Unknown allowance kind")
        with self.connect() as connection, connection.transaction():
            old, _, _ = self._load(connection, p, pursuit_id, lock=True)
            if old.status != "active":
                raise PursuitStopped("Pursuit is stopped or waiting", reason="stopped")
            current, denial = self._reserve(connection, old, request_id, kind)
        if denial is not None:
            raise denial
        assert current is not None
        return current

    @staticmethod
    def owns_reply_poll(state: GoalPursuit, step: GoalStepBasis, work_id: str) -> bool:
        return (
            state.work_id == work_id
            and state.step == step
            and state.phase == "execute"
            and (
                state.status == "active"
                or (state.status == "waiting" and state.wait_reason == "work")
            )
            and not state.allowance.unsettled
        )

    def reserve_reply_poll(
        self,
        connection: Connection[Any],
        p: PrincipalContext,
        step: GoalStepBasis,
        work_id: str,
        request_id: str,
        *,
        keep_tool_calls: int = 0,
    ) -> bool:
        """Reserve one physical read jointly with the exact waiting Work command."""
        old, _, _ = self._load(connection, p, step.pursuit_id, lock=True)
        if not self.owns_reply_poll(old, step, work_id) or (
            keep_tool_calls > 0
            and old.allowance.tool_limit - old.allowance.tool_calls <= keep_tool_calls
        ):
            return False
        current, _ = self._reserve(connection, old, request_id, "tool", replay_tool=False)
        return current is not None

    def _reserve(
        self,
        connection: Connection[Any],
        old: GoalPursuit,
        request_id: str,
        kind: str,
        *,
        replay_tool: bool = True,
    ) -> tuple[GoalPursuit | None, PursuitStopped | None]:
        counter = kind + "_calls"
        cap = getattr(old.allowance, kind + "_limit")
        denial = None
        if old.allowance.deadline <= self.clock.now():
            denial = PursuitStopped("Pursuit deadline expired", reason="deadline")
        else:
            prior = connection.execute(
                "SELECT 1 FROM tool_execution.goal_pursuit_events "
                "WHERE tenant_id=%s AND pursuit_id=%s AND command_id=%s AND kind='reserved'",
                (str(old.principal.tenant_id), old.pursuit_id, request_id),
            ).fetchone()
            if prior:
                if kind == "tool":
                    # Reconciliation reuses its charge. A reply poll may never repeat its read.
                    return (old if replay_tool else None), None
                raise PursuitStopped(
                    "A reserved dispatch identity cannot be repeated", reason="duplicate_request"
                )
            if kind == "model" and old.allowance.unsettled:
                denial = PursuitStopped("Pursuit contact is unsettled", reason="unsettled")
            elif getattr(old.allowance, counter) >= cap:
                denial = PursuitStopped(
                    "Pursuit allowance exhausted",
                    reason="model_limit" if kind == "model" else "tool_limit",
                )
        if denial is None:
            allowance = old.allowance.model_copy(
                update={
                    counter: getattr(old.allowance, counter) + 1,
                    "unsettled": (request_id,) if kind == "model" else old.allowance.unsettled,
                }
            )
            return self._write(
                connection,
                old,
                old.model_copy(update={"allowance": allowance}),
                request_id,
                "reserved",
                {"kind": kind},
            ), None
        # Commit the native stop before reporting denial. The caller's wait/semantic
        # path cannot turn a known capacity stop into a new plan or dispatch.
        self._write(
            connection,
            old,
            old.model_copy(
                update={
                    "status": "needs_attention",
                    "wait_reason": denial.error_code,
                    "message": str(denial),
                    "failure": GoalPursuitFailure(kind="capacity"),
                }
            ),
            request_id,
            "dispatch_denied",
            {"kind": kind, "reason": denial.reason},
        )
        return None, denial

    def settle(
        self,
        p: PrincipalContext,
        pursuit_id: str,
        request_id: str,
        *,
        known: bool,
        receipt: dict[str, Any] | None = None,
    ) -> GoalPursuit:
        with self.connect() as connection, connection.transaction():
            old, _, _ = self._load(connection, p, pursuit_id, lock=True)
            if request_id not in old.allowance.unsettled:
                raise WorkConflict("No matching unsettled request")
            allowance = old.allowance.model_copy(
                update={
                    "unsettled": tuple(r for r in old.allowance.unsettled if r != request_id)
                    if known
                    else old.allowance.unsettled,
                }
            )
            return self._write(
                connection,
                old,
                old.model_copy(
                    update={
                        "allowance": allowance,
                        **(
                            {
                                "status": old.status
                                if old.status in {"paused", "cancelled"}
                                else "needs_attention",
                                "wait_reason": "unknown_model_usage",
                            }
                            if not known
                            else {}
                        ),
                    }
                ),
                request_id,
                "settled_known" if known else "settled_unknown",
                {"known": known, **({"receipt": receipt} if receipt is not None else {})},
            )

    def stop_work_dispatch(
        self,
        principal: PrincipalContext,
        step: GoalStepBasis,
        work_id: str,
        work_version: int,
        denial: PursuitDispatchDenied,
    ) -> None:
        """Publish a native stop for the exact active Work before the worker releases it."""
        with self.connect() as connection, connection.transaction():
            current, _, _ = self._load(connection, principal, step.pursuit_id, lock=True)
            if (
                current.status != "active"
                or current.phase != "execute"
                or current.work_id != work_id
                or current.step != step
            ):
                return
            self._write(
                connection,
                current,
                current.model_copy(
                    update={
                        "status": "needs_attention",
                        "wait_reason": denial.error_code,
                        "message": str(denial),
                        "failure": GoalPursuitFailure(
                            kind="capacity"
                            if denial.reason
                            in {"model_limit", "tool_limit", "deadline", "unsettled"}
                            else "execution"
                        ),
                    }
                ),
                f"{work_id}:dispatch-denied:{work_version}",
                "work_dispatch_denied",
                {"reason": denial.reason},
            )
