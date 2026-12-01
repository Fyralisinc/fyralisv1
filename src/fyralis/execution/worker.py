"""Explicit host-owned polling. Construction does not start a thread or scheduler."""

from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from typing import Any

from psycopg import Connection

from fyralis.execution.contracts import WorkFrame
from fyralis.execution.service import WorkService
from fyralis.execution.store import WorkNotFound
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId


class WorkPoll:
    """Bounded, rotating enumeration; skipped principals never become a permanent prefix."""

    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        self.connect = connect
        self.after: tuple[datetime, str, str, str] | None = None
        self.through: datetime | None = None

    def page(
        self, predicate: str, parameters: tuple[Any, ...], limit: int
    ) -> list[tuple[Any, ...]]:
        if not 1 <= limit <= 100:
            raise ValueError("A worker poll must be bounded")
        base = (
            "SELECT updated_at,tenant_id,principal_id,work_id FROM tool_execution.work WHERE "
            + predicate
            + " AND updated_at<=%s"
        )
        order = " ORDER BY updated_at,tenant_id,principal_id,work_id LIMIT %s"
        with self.connect() as conn:
            if self.through is None:
                clock = conn.execute("SELECT clock_timestamp()").fetchone()
                assert clock is not None
                self.through = clock[0]
            rows = conn.execute(
                base
                + (
                    " AND (updated_at,tenant_id,principal_id,work_id)>(%s,%s,%s,%s)"
                    if self.after is not None
                    else ""
                )
                + order,
                (*parameters, self.through, *(self.after or ()), limit),
            ).fetchall()
            if not rows and self.after is not None:
                clock = conn.execute("SELECT clock_timestamp()").fetchone()
                assert clock is not None
                self.through = clock[0]
                rows = conn.execute(base + order, (*parameters, self.through, limit)).fetchall()
        self.after = tuple(rows[-1]) if rows else None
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
    ):
        self.service, self.principal = service, principal
        self.observe = observe
        self.before_poll = before_poll
        self._poll = WorkPoll(service.store.connect)

    def run_once(self, *, limit: int = 8) -> tuple[WorkFrame, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("A worker poll must be bounded")
        if self.before_poll is not None:
            self.before_poll(limit)
        now = self.service.runner.clock.now()
        rows = self._poll.page(
            "((frame_json::jsonb->>'status') IN ('queued','running') OR "
            "((frame_json::jsonb->>'status')='waiting' AND "
            "((frame_json::jsonb#>>'{wait,expires_at}')::timestamptz<=%s OR "
            "(frame_json::jsonb->'request'->>'deadline')::timestamptz<=%s))) "
            "AND (lease_until IS NULL OR lease_until <= %s)",
            (now, now, now),
            limit,
        )
        results = []
        for _, tenant, actor, work_id in rows:
            principal = self.principal(TenantId(tenant), PrincipalId(actor))
            if principal is None:
                continue
            try:
                if self.observe is not None:
                    frame = self.service.store.read(principal, work_id)
                    if frame.request.maintenance is not None:
                        self.observe(principal, work_id)
                results.append(self.service.tick(principal, work_id))
            except PermissionError:
                with suppress(PermissionError, WorkNotFound):
                    self.service.record_execution_denial(principal, work_id)
            except WorkNotFound:
                pass
        return tuple(results)
