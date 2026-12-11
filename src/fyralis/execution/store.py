"""Short PostgreSQL transitions; no database lock is held during external contact."""

import json
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.execution.contracts import (
    Status,
    WorkControlCommandReceipt,
    WorkFrame,
    WorkInput,
    WorkRequest,
    interrupt_parallel_reads,
)
from fyralis.execution.maintenance import reassess_maintenance
from fyralis.execution.runner import settle_exact_checks
from fyralis.foundation import AccessLabel, Contract, PrincipalContext, can_read
from fyralis.tools import ToolInvocation, ToolRef, ToolResult, canonical_json


class WorkConflict(ValueError):
    pass


class WorkNotFound(KeyError):
    """No work row exists for this exact tenant, principal and identifier."""


@dataclass(frozen=True)
class WorkLease:
    frame: WorkFrame
    fence: int


def _work_request_digest(request: WorkRequest) -> str:
    return sha256(canonical_json(request.model_dump(mode="json")).encode()).hexdigest()


class _WorkRevisionWait(Contract):
    decision_id: str
    expires_at: datetime
    tool: ToolRef
    request_digest: str

    def matches(self, request: WorkRequest) -> bool:
        return self.request_digest == _work_request_digest(request)


class WorkEventFacts(Contract):
    """Historical status and the exact native decision that a revision consumed."""

    event_format: Literal["facts-v1"] = "facts-v1"
    status: Status
    revision_wait: _WorkRevisionWait | None = None

    @classmethod
    def from_frame(cls, frame: WorkFrame) -> "WorkEventFacts":
        wait = frame.wait
        revision_wait = None
        if frame.status == "waiting" and wait and wait.native_decision_id and frame.pending:
            revision_wait = _WorkRevisionWait(
                decision_id=wait.native_decision_id,
                expires_at=wait.expires_at,
                tool=frame.pending.tool,
                request_digest=_work_request_digest(frame.request),
            )
        return cls(status=frame.status, revision_wait=revision_wait)


class _WorkApprovalBasis(Contract):
    approval_format: Literal["basis-v1"] = "basis-v1"
    version: int
    request: WorkRequest
    pending: ToolInvocation
    inputs: tuple[WorkInput, ...]
    results: tuple[ToolResult, ...]
    invalidated_commands: tuple[str, ...]


class PostgresWorkStore:
    def __init__(self, connect: Callable[[], Connection[Any]]):
        self.connect = connect
        self.before_complete: (
            Callable[[Connection[Any], PrincipalContext, WorkFrame], WorkFrame] | None
        ) = None

    @staticmethod
    def key(principal: PrincipalContext, work_id: str) -> tuple[str, str, str]:
        return str(principal.tenant_id), str(principal.principal_id), work_id

    @staticmethod
    def read_event_facts(raw: str) -> WorkEventFacts:
        if "event_format" in json.loads(raw):
            return WorkEventFacts.model_validate_json(raw)
        return WorkEventFacts.from_frame(WorkFrame.model_validate_json(raw))

    @staticmethod
    def read_approval_basis(raw: str) -> _WorkApprovalBasis | WorkFrame:
        if "approval_format" in json.loads(raw):
            return _WorkApprovalBasis.model_validate_json(raw)
        return WorkFrame.model_validate_json(raw)

    @staticmethod
    def command_result(frame: WorkFrame, kind: str) -> str:
        if kind == "native_decision" and frame.pending is not None:
            return _WorkApprovalBasis(
                version=frame.version,
                request=frame.request,
                pending=frame.pending,
                inputs=frame.inputs,
                results=frame.results,
                invalidated_commands=frame.invalidated_commands,
            ).model_dump_json()
        return canonical_json({"version": frame.version})

    def _load(
        self,
        conn: Connection[Any],
        principal: PrincipalContext,
        work_id: str,
        *,
        lock: bool = False,
        check_labels: bool = True,
    ) -> dict[str, Any]:
        with conn.cursor(row_factory=dict_row) as cursor:
            row = cursor.execute(
                "SELECT * FROM tool_execution.work WHERE tenant_id=%s "
                "AND principal_id=%s AND work_id=%s" + (" FOR UPDATE" if lock else ""),
                self.key(principal, work_id),
            ).fetchone()
        if row is None:
            raise WorkNotFound("Work is unavailable")
        frame = WorkFrame.model_validate_json(row["frame_json"])
        if check_labels and any(
            not can_read(label, principal) for label in frame.effective_labels()
        ):
            raise PermissionError("Current access does not cover the work inputs")
        row["frame"] = frame
        return row

    def _write(
        self,
        conn: Connection[Any],
        principal: PrincipalContext,
        old: dict[str, Any],
        frame: WorkFrame,
        event: str,
        *,
        fence: int | None = None,
        lease_until: datetime | None = None,
    ) -> WorkFrame:
        if old["frame"].status != "completed":
            frame = settle_exact_checks(frame)
        if frame.status == "completed" and old["frame"].status != "completed":
            if frame.request.goal_completion is not None and self.before_complete is None:
                raise WorkConflict(
                    "Goal completion requires the installed native finalization gate"
                )
            if self.before_complete is not None:
                frame = self.before_complete(conn, principal, frame)
        frame = WorkFrame.model_validate_json(frame.model_dump_json())
        frame = frame.model_copy(update={"version": old["version"] + 1})
        raw = frame.model_dump_json()
        key = self.key(principal, frame.request.command_id)
        conn.execute(
            "UPDATE tool_execution.work SET frame_json=%s,version=%s,fence=%s,"
            "lease_until=%s,updated_at=clock_timestamp() WHERE tenant_id=%s "
            "AND principal_id=%s AND work_id=%s",
            (raw, frame.version, old["fence"] if fence is None else fence, lease_until, *key),
        )
        conn.execute(
            "INSERT INTO tool_execution.work_events "
            "(tenant_id,principal_id,work_id,version,event,frame_json) VALUES (%s,%s,%s,%s,%s,%s)",
            (
                *key,
                frame.version,
                event,
                WorkEventFacts.from_frame(frame).model_dump_json(exclude_none=True),
            ),
        )
        return frame

    def submit(
        self,
        principal: PrincipalContext,
        request: WorkRequest,
        labels: tuple[AccessLabel, ...] = (),
        inputs: tuple[WorkInput, ...] = (),
    ) -> WorkFrame:
        if any(not can_read(label, principal) for label in labels):
            raise PermissionError("Work inputs are not readable")
        intent = canonical_json(
            {
                "request": request.model_dump(mode="json"),
                "labels": [label.model_dump(mode="json") for label in labels],
                "inputs": [item.model_dump(mode="json") for item in inputs],
            }
        )
        frame = WorkFrame(request=request, labels=labels, inputs=inputs)
        key = self.key(principal, request.command_id)
        with self.connect() as conn:
            inserted = conn.execute(
                "INSERT INTO tool_execution.work "
                "(tenant_id,principal_id,work_id,intent_json,frame_json) VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT DO NOTHING RETURNING work_id",
                (*key, intent, frame.model_dump_json()),
            ).fetchone()
            if inserted:
                conn.execute(
                    "INSERT INTO tool_execution.work_events "
                    "(tenant_id,principal_id,work_id,version,event,frame_json) "
                    "VALUES (%s,%s,%s,1,'submitted',%s)",
                    (*key, WorkEventFacts.from_frame(frame).model_dump_json(exclude_none=True)),
                )
            try:
                row = self._load(conn, principal, request.command_id)
            except WorkNotFound:
                raise WorkConflict(
                    "Goal execution is unavailable under this operator scope."
                ) from None
            if row["intent_json"] != intent:
                raise WorkConflict("Command already names different work or input closure")
            return cast(WorkFrame, row["frame"])

    def read(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        with self.connect() as conn:
            return cast(WorkFrame, self._load(conn, principal, work_id)["frame"])

    def committed_reply(
        self,
        principal: PrincipalContext,
        *,
        frame: WorkFrame | None = None,
    ) -> tuple[str, int, str] | None:
        params: tuple[object, ...] = (str(principal.tenant_id), str(principal.principal_id))
        selection = ""
        if frame is not None:
            selection = " AND e.work_id=%s AND e.version<=%s"
            params += (frame.request.command_id, frame.version)
        with self.connect() as conn:
            # Retrieve the exact committed command rather than inferring a reply
            # from a user-visible transcript or an approval with a text note.
            return conn.execute(
                "SELECT e.work_id, e.version, c.intent_json::jsonb->>'message' "
                "FROM tool_execution.work_events e JOIN tool_execution.work_commands c "
                "USING (tenant_id, principal_id, work_id) "
                "WHERE e.tenant_id=%s AND e.principal_id=%s AND e.event='reply' "
                "AND c.intent_json::jsonb->>'kind'='reply' "
                "AND c.intent_json::jsonb->>'decision' IS NULL "
                "AND c.intent_json::jsonb->>'version'=(e.version - 1)::text "
                "AND c.result_json::jsonb->>'version'=e.version::text "
                "AND length(c.intent_json::jsonb->>'message') BETWEEN 1 AND 4000"
                + selection
                + " ORDER BY e.happened_at DESC, e.work_id, e.version DESC LIMIT 1",
                params,
            ).fetchone()

    def cancellation_context(self, principal: PrincipalContext, work_id: str) -> WorkFrame:
        """Internal owner-only stop context; this is never a disclosure projection."""
        with self.connect() as conn:
            return cast(
                WorkFrame, self._load(conn, principal, work_id, check_labels=False)["frame"]
            )

    def control_acknowledgement(
        self, principal: PrincipalContext, work_id: str, command_id: str
    ) -> WorkControlCommandReceipt:
        with self.connect() as conn:
            saved = conn.execute(
                "SELECT intent_json::jsonb->>'kind',(result_json::jsonb->>'version')::bigint "
                "FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s AND command_id=%s",
                (*self.key(principal, work_id), command_id),
            ).fetchone()
        if saved is None:
            raise WorkNotFound("Control acknowledgement is unavailable")
        return WorkControlCommandReceipt.model_validate(
            {
                "work_id": work_id,
                "command_id": command_id,
                "operation": saved[0],
                "committed_version": saved[1],
            }
        )

    def expire(self, principal: PrincipalContext, work_id: str, now: datetime) -> WorkFrame:
        with self.connect() as conn:
            row = self._load(conn, principal, work_id, lock=True)
            frame = cast(WorkFrame, row["frame"])
            if frame.status in {"queued", "running", "waiting"} and (
                frame.request.deadline <= now
                or (frame.wait is not None and frame.wait.expires_at <= now)
            ):
                if (
                    frame.request.maintenance is not None
                    and frame.request.deadline > now
                    and frame.outcome is not None
                    and frame.wait is not None
                    and frame.wait.reason == "external_event"
                ):
                    outcome = reassess_maintenance(frame, now)
                    frame = frame.model_copy(
                        update={
                            "status": "queued",
                            "wait": None,
                            "outcome": outcome,
                            "plan_needs_revision": frame.request.planning_required,
                            "messages": (
                                *frame.messages,
                                "Refresh the mandate's expiring source observations.",
                            ),
                        }
                    )
                    return self._write(
                        conn, principal, row, frame, "freshness_due", fence=row["fence"] + 1
                    )
                if frame.request.maintenance is not None and frame.outcome is not None:
                    frame = frame.model_copy(update={"outcome": reassess_maintenance(frame, now)})
                frame = frame.model_copy(
                    update={
                        "status": "needs_attention",
                        "messages": (
                            *frame.messages,
                            "Work deadline or wait expired; review before continuing.",
                        ),
                    }
                )
                return self._write(conn, principal, row, frame, "expired", fence=row["fence"] + 1)
            return frame

    def claim(
        self, principal: PrincipalContext, work_id: str, now: datetime, duration: timedelta
    ) -> WorkLease | None:
        with self.connect() as conn:
            row = self._load(conn, principal, work_id, lock=True)
            frame = cast(WorkFrame, row["frame"])
            if frame.status not in {"queued", "running"}:
                return None
            if row["lease_until"] is not None and row["lease_until"] > now:
                return None
            if row["lease_until"] is not None:
                frame = interrupt_parallel_reads(
                    frame, now, AccessLabel(tenant_id=principal.tenant_id)
                )
            if frame.request.deadline <= now or frame.phase == "model_reserved":
                frame = frame.model_copy(
                    update={
                        "status": "needs_attention",
                        "messages": (
                            *frame.messages,
                            "Deadline reached or model contact interrupted; charges are preserved.",
                        ),
                    }
                )
                self._write(conn, principal, row, frame, "attention", fence=row["fence"] + 1)
                return None
            fence = row["fence"] + 1
            frame = self._write(
                conn,
                principal,
                row,
                frame.model_copy(update={"status": "running"}),
                "claimed",
                fence=fence,
                lease_until=now + duration,
            )
            return WorkLease(frame, fence)

    def assert_lease(
        self, principal: PrincipalContext, work_id: str, fence: int, now: datetime
    ) -> None:
        with self.connect() as conn:
            row = self._load(conn, principal, work_id)
            if (
                row["fence"] != fence
                or row["lease_until"] is None
                or row["lease_until"] <= now
                or row["frame"].status != "running"
                or row["frame"].request.deadline <= now
            ):
                raise WorkConflict("Work ownership expired, was cancelled or changed")

    def save(
        self,
        principal: PrincipalContext,
        lease: WorkLease,
        frame: WorkFrame,
        event: str,
        now: datetime,
        *,
        release: bool = False,
    ) -> WorkLease:
        with self.connect() as conn:
            row = self._load(conn, principal, frame.request.command_id, lock=True)
            if (
                row["fence"] != lease.fence
                or row["version"] != lease.frame.version
                or row["lease_until"] is None
                or row["lease_until"] <= now
            ):
                raise WorkConflict("Work ownership changed; discard this worker's response")
            saved = self._write(
                conn,
                principal,
                row,
                frame,
                event,
                lease_until=None if release else row["lease_until"],
            )
            return WorkLease(saved, lease.fence)

    def replay_command(
        self,
        principal: PrincipalContext,
        work_id: str,
        command_id: str,
        expected_version: int,
        intent: dict[str, object],
        *,
        check_labels: bool = True,
    ) -> WorkFrame | None:
        with self.connect() as conn:
            row = self._load(conn, principal, work_id, check_labels=check_labels)
            saved = conn.execute(
                "SELECT intent_json FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s AND command_id=%s",
                (*self.key(principal, work_id), command_id),
            ).fetchone()
            if saved is None:
                return None
            if saved[0] != canonical_json({"version": expected_version, **intent}):
                raise WorkConflict("Control command names a conflicting intent")
            return cast(WorkFrame, row["frame"])

    def command(
        self,
        principal: PrincipalContext,
        work_id: str,
        command_id: str,
        expected_version: int,
        intent: dict[str, object],
        change: Callable[[WorkFrame], WorkFrame],
        *,
        _connection: Connection[Any] | None = None,
        _lease_until: datetime | None = None,
    ) -> WorkFrame:
        payload = canonical_json({"version": expected_version, **intent})
        with nullcontext(_connection) if _connection is not None else self.connect() as conn:
            row = self._load(
                conn, principal, work_id, lock=True, check_labels=intent.get("kind") != "cancel"
            )
            key = self.key(principal, work_id)
            saved = conn.execute(
                "SELECT intent_json FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s AND command_id=%s",
                (*key, command_id),
            ).fetchone()
            if saved:
                if saved[0] != payload:
                    raise WorkConflict("Control command already names a different intent")
                # Replays return current state under the fresh visibility check.
                return cast(WorkFrame, row["frame"])
            if row["version"] != expected_version:
                raise WorkConflict("Read the current work version before changing it")
            frame = change(row["frame"])
            frame = self._write(
                conn,
                principal,
                row,
                frame,
                str(intent["kind"]),
                fence=row["fence"] + 1,
                lease_until=_lease_until,
            )
            conn.execute(
                "INSERT INTO tool_execution.work_commands "
                "(tenant_id,principal_id,work_id,command_id,intent_json,result_json) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (*key, command_id, payload, self.command_result(frame, str(intent["kind"]))),
            )
            return frame
