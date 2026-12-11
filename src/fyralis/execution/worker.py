"""Explicit host-owned polling. Construction does not start a thread or scheduler."""

from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
import logging
from typing import Any

from psycopg import Connection
from psycopg.errors import DeadlockDetected, LockNotAvailable, QueryCanceled, SerializationFailure

from fyralis.execution.contracts import WorkFrame
from fyralis.execution.service import WorkService
from fyralis.execution.store import WorkNotFound
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId

WorkPosition = tuple[datetime, str, str, str]
RETRYABLE_POLL_ERRORS = (DeadlockDetected, LockNotAvailable, QueryCanceled, SerializationFailure)


class WorkPoll:
    """Bounded, rotating enumeration; skipped principals never become a permanent prefix."""

    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self.connect = connect
        self.after: WorkPosition | None = None
        self.through: datetime | None = None

    def page(
        self,
        predicate: str,
        parameters: tuple[Any, ...],
        limit: int,
        *,
        projection: str | None = None,
        additional: tuple[str, tuple[Any, ...]] | None = None,
    ) -> list[tuple[Any, ...]]:
        if not 1 <= limit <= 100:
            raise ValueError("A worker poll must be bounded")
        position = "updated_at,tenant_id,principal_id,work_id"
        columns = position
        if projection is not None:
            # Like the predicates, this is host-owned SQL.
            columns += f",({projection}) AS needs_condition"
        order = f" ORDER BY {position} LIMIT %s"
        branches = (
            ((predicate, parameters), additional) if additional else ((predicate, parameters),)
        )

        def read_page(conn: Connection[Any]) -> list[tuple[Any, ...]]:
            cursor = f" AND ({position})>(%s,%s,%s,%s)" if self.after else ""
            selects = []
            args: list[Any] = []
            for condition, values in branches:
                selects.append(
                    f"SELECT {columns} FROM tool_execution.work WHERE {condition}"
                    f" AND updated_at<=%s{cursor}{order}"
                )
                args.extend((*values, self.through, *(self.after or ()), limit))
            if additional:
                union = " UNION ALL ".join(f"({select})" for select in selects)
                output = position + (",needs_condition" if projection is not None else "")
                query = f"SELECT {output} FROM ({union}) AS ready{order}"
                args.append(limit)
            else:
                query = selects[0]
            return conn.execute(query, args).fetchall()

        with self.connect() as conn:
            if self.through is None:
                clock = conn.execute("SELECT clock_timestamp()").fetchone()
                assert clock is not None
                self.through = clock[0]
            rows = read_page(conn)
            if not rows and self.after is not None:
                clock = conn.execute("SELECT clock_timestamp()").fetchone()
                assert clock is not None
                self.through, self.after = clock[0], None
                rows = read_page(conn)
        self.after = tuple(rows[-1][:4]) if rows else None
        if not rows:
            self.through = None
        return rows


class WorkWorker:
    def __init__(
        self,
        service: WorkService,
        *,
        principal: Callable[[TenantId, PrincipalId], PrincipalContext | None],
        observe: Callable[[PrincipalContext, str], WorkFrame] | None = None,
        before_poll: Callable[[int], None] | None = None,
        condition_predicate: str = "FALSE",
        check_condition: Callable[[PrincipalContext, WorkPosition], bool] | None = None,
    ):
        self.service, self.principal = service, principal
        self.observe = observe
        self.before_poll = before_poll
        self.condition_predicate = condition_predicate
        self.check_condition = check_condition
        self._poll = WorkPoll(service.store.connect)

    def run_once(self, *, limit: int = 8) -> tuple[WorkFrame, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("A worker poll must be bounded")
        if self.before_poll is not None:
            self.before_poll(limit)
        now = self.service.runner.clock.now()
        lease_ready = "(lease_until IS NULL OR lease_until <= %s)"
        rows = self._poll.page(
            "frame_json::jsonb->>'status' IN ('queued','running') AND " + lease_ready,
            (now,),
            limit,
            projection=self.condition_predicate if self.check_condition is not None else None,
            additional=("poll_due_at<=%s AND " + lease_ready, (now, now)),
        )
        results = []
        first_error = None
        for row in rows:
            updated, tenant, actor, work_id = row[:4]
            try:
                frame = self._tick(
                    (updated, tenant, actor, work_id), self.check_condition is not None and row[4]
                )
                if frame is not None:
                    results.append(frame)
            except RETRYABLE_POLL_ERRORS:
                logging.getLogger(__name__).exception(
                    "Work poll could not advance this assignment yet: %s",
                    work_id,
                )
            except Exception as error:
                context = f"Work poll for tenant {tenant}, actor {actor}, assignment {work_id}"
                if first_error is None:
                    error.add_note(context)
                    first_error = error
                else:
                    first_error.add_note(f"{context}: {type(error).__name__}: {error}")
        if first_error is not None:
            raise first_error
        return tuple(results)

    def _tick(self, position: WorkPosition, needs_condition: bool) -> WorkFrame | None:
        _, tenant, actor, work_id = position
        principal = self.principal(TenantId(tenant), PrincipalId(actor))
        if principal is None:
            return None
        if (
            needs_condition
            and self.check_condition is not None
            and not self.check_condition(principal, position)
        ):
            return None
        try:
            if self.observe is not None:
                frame = self.service.store.read(principal, work_id)
                if frame.request.maintenance is not None:
                    self.observe(principal, work_id)
            return self.service.tick(principal, work_id)
        except PermissionError:
            with suppress(PermissionError, WorkNotFound):
                self.service.record_execution_denial(principal, work_id)
        except WorkNotFound:
            pass
        return None
