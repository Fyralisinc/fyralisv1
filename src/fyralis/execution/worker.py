"""Explicit host-owned polling. Construction does not start a thread or scheduler."""

from collections.abc import Callable

from fyralis.execution.contracts import WorkFrame
from fyralis.execution.service import WorkService
from fyralis.execution.store import WorkNotFound
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId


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

    def run_once(self, *, limit: int = 8) -> tuple[WorkFrame, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("A worker poll must be bounded")
        if self.before_poll is not None:
            self.before_poll(limit)
        now = self.service.runner.clock.now()
        with self.service.store.connect() as conn:
            rows = conn.execute(
                "SELECT tenant_id,principal_id,work_id FROM tool_execution.work "
                "WHERE ((frame_json::jsonb->>'status') IN ('queued','running') OR "
                "((frame_json::jsonb->>'status')='waiting' AND "
                "((frame_json::jsonb#>>'{wait,expires_at}')::timestamptz<=%s OR "
                "(frame_json::jsonb->'request'->>'deadline')::timestamptz<=%s))) "
                "AND (lease_until IS NULL OR lease_until <= %s) "
                "ORDER BY updated_at,work_id LIMIT %s",
                (now, now, now, limit),
            ).fetchall()
        results = []
        for tenant, actor, work_id in rows:
            principal = self.principal(TenantId(tenant), PrincipalId(actor))
            if principal is None:
                continue
            try:
                if self.observe is not None:
                    frame = self.service.store.read(principal, work_id)
                    if frame.request.maintenance is not None:
                        self.observe(principal, work_id)
                results.append(self.service.tick(principal, work_id))
            except (PermissionError, WorkNotFound):
                # Revocation is not a scheduler instruction to regain access or spend more.
                continue
        return tuple(results)
