"""Recoverable product requests over the existing protected Question release.

This is an operational journal, not a semantic answer cache or company truth store.
A session advisory lock prevents two hosts from dispatching the same request. All
saved reads reauthorize the native receipt, or re-read a selected current State.
"""

import json
import logging
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import TYPE_CHECKING, Any, cast

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.answering.errors import QuestionAnsweringError, QuestionNotAnswered
from fyralis.answering.goal_gap_store import gap_principal_digest
from fyralis.answering.types import (
    GroundedAnswer,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedQuestionAnswer,
    WorkspaceAskScope,
)
from fyralis.foundation import ObjectId, PostgresSessionLocks, PrincipalContext
from fyralis.retrieval import RetrievalError
from fyralis.semantic_loop import without_conversation_history

ConnectionFactory = Callable[[], Connection[Any]]

if TYPE_CHECKING:
    from fyralis.answering.service import QuestionAnsweringService


class ProductRequestConflict(QuestionNotAnswered):
    pass


def _check_workspace_selection(saved: Any, proposed: WorkspaceAskScope | None) -> None:
    if saved is None and proposed is None:
        return
    if (
        saved is None
        or proposed is None
        or not WorkspaceAskScope.model_validate(saved).same_selection(proposed)
    ):
        raise ProductRequestConflict(
            "Start a new conversation to discuss a different workspace or case.",
            error_code="workspace_scope_changed",
        )


class PostgresProductRequests:
    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        session_locks: PostgresSessionLocks | None = None,
    ) -> None:
        self._connect = connect
        self._session_locks = session_locks or PostgresSessionLocks(connect)

    def private_goal_writing(self, principal: PrincipalContext) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute(
                """SELECT record,revision FROM product_private.goal_writing
                WHERE tenant_id=%s AND principal_id=%s ORDER BY writing_key""",
                (str(principal.tenant_id), str(principal.principal_id)),
            ).fetchall()
        return [dict(record, revision=revision) for record, revision in rows]

    def save_private_goal_writing(self, principal: PrincipalContext, record: dict[str, Any]) -> int:
        with self._connect() as c:
            row = c.execute(
                """INSERT INTO product_private.goal_writing
                (tenant_id,principal_id,writing_key,goal_id,record,revision)
                SELECT %s,%s,%s,%s,%s::jsonb,1 WHERE %s=0
                ON CONFLICT (tenant_id,principal_id,writing_key) DO NOTHING RETURNING revision""",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    record["key"],
                    record["goal_id"],
                    json.dumps(record),
                    record["revision"],
                ),
            ).fetchone()
            if row is None:
                row = c.execute(
                    """UPDATE product_private.goal_writing SET record=%s::jsonb,
                    revision=revision+1,updated_at=clock_timestamp()
                    WHERE tenant_id=%s AND principal_id=%s AND writing_key=%s AND goal_id=%s
                    AND revision=%s RETURNING revision""",
                    (
                        json.dumps(record),
                        str(principal.tenant_id),
                        str(principal.principal_id),
                        record["key"],
                        record["goal_id"],
                        record["revision"],
                    ),
                ).fetchone()
            if row is None:
                raise ValueError("draft_changed")
            return int(row[0])

    def threads(
        self, principal: PrincipalContext, goal_id: str | None, *, cursor: str | None = None
    ) -> dict[str, Any]:
        """Private metadata only. Goal authorization is performed by the product reader."""
        before = None
        if cursor:
            before = self.thread(principal, cursor)
            if before["goal_id"] != goal_id:
                raise PermissionError("Conversation cursor belongs to another Goal")
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """SELECT thread_id,goal_id,title,updated_at::text,draft_revision,
                (draft <> '' OR COALESCE(draft_context - 'workspace_scope' <> '{}'::jsonb, false)) AS has_draft,
                draft_context->'workspace_scope' AS workspace_scope FROM product_private.ask_threads
                WHERE tenant_id=%s AND principal_id=%s AND goal_id IS NOT DISTINCT FROM %s
                AND (%s::timestamptz IS NULL OR (updated_at,thread_id) < (%s::timestamptz,%s))
                ORDER BY updated_at DESC,thread_id DESC LIMIT 33""",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    goal_id,
                    before["updated_at"] if before else None,
                    before["updated_at"] if before else None,
                    cursor,
                ),
            )
            rows = list(cur.fetchall())
        return {
            "threads": rows[:32],
            "next_cursor": rows[31]["thread_id"] if len(rows) > 32 else None,
        }

    def thread(
        self, principal: PrincipalContext, thread_id: str, *, include_latest: bool = False
    ) -> dict[str, Any]:
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """SELECT thread_id,goal_id,title,draft,draft_revision,draft_context,origin_request_id,updated_at::text
                FROM product_private.ask_threads WHERE tenant_id=%s AND thread_id=%s AND principal_id=%s""",
                (str(principal.tenant_id), thread_id, str(principal.principal_id)),
            )
            row = cur.fetchone()
            if row is None:
                raise PermissionError("Conversation is absent or inaccessible")
            cur.execute(
                """SELECT request_id FROM product_private.ask_thread_turns
                WHERE tenant_id=%s AND thread_id=%s ORDER BY position LIMIT 65""",
                (str(principal.tenant_id), thread_id),
            )
            ids = [item["request_id"] for item in cur.fetchall()]
            context = row["draft_context"] or {}
            row["workspace_scope"] = context.pop("workspace_scope", None)
            row["draft_context"] = context or None
            if include_latest:
                latest = ids[-1] if ids else row["origin_request_id"]
                # Private membership and status, never the previous answer's content.
                # The owner check above remains independent of historical reply policy.
                status = None
                if latest:
                    cur.execute(
                        "SELECT status FROM semantic_runs.product_ask_requests WHERE tenant_id=%s AND request_id=%s",
                        (str(principal.tenant_id), latest),
                    )
                    record = cur.fetchone()
                    status = record["status"] if record else None
                row.update(latest_request_id=latest, latest_request_status=status)
        if row["origin_request_id"]:
            ids.insert(0, row["origin_request_id"])
        if len(ids) > 64:
            raise QuestionNotAnswered("Conversation history exceeds the supported read limit")
        return {**row, "request_ids": ids}

    def thread_workspace_scope(
        self, principal: PrincipalContext, thread_id: str
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT draft_context->'workspace_scope' FROM product_private.ask_threads "
                "WHERE tenant_id=%s AND thread_id=%s AND principal_id=%s",
                (str(principal.tenant_id), thread_id, str(principal.principal_id)),
            ).fetchone()
        return row[0] if row is not None else None

    def older_answers(
        self, principal: PrincipalContext, goal_id: str | None, *, cursor: str | None = None
    ) -> dict[str, Any]:
        before = None
        if cursor:
            record = self.read(principal, cursor)
            if (
                record["status"] != "completed"
                or record["question_request"].get("goal_id") != goal_id
            ):
                raise PermissionError("Saved-answer cursor belongs to another Goal")
            before = record["created_at"]
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """SELECT r.request_id, COALESCE(r.question_request->>'display_message',r.question_request->>'user_message',r.question_request->>'question') AS title,
                r.created_at::text AS updated_at FROM semantic_runs.product_ask_requests r
                WHERE r.tenant_id=%s AND r.principal_digest=%s AND r.status='completed'
                AND r.question_request->>'goal_id' IS NOT DISTINCT FROM %s
                AND (%s::timestamptz IS NULL OR (r.created_at,r.request_id)<(%s::timestamptz,%s))
                AND NOT EXISTS (SELECT 1 FROM product_private.ask_thread_turns t WHERE t.tenant_id=r.tenant_id AND t.request_id=r.request_id)
                ORDER BY r.created_at DESC,r.request_id DESC LIMIT 17""",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    goal_id,
                    before,
                    before,
                    cursor,
                ),
            )
            rows = [dict(row, title=row["title"][:140]) for row in cur.fetchall()]
            return {
                "answers": rows[:16],
                "next_cursor": rows[15]["request_id"] if len(rows) > 16 else None,
            }

    def save_thread_draft(
        self,
        principal: PrincipalContext,
        thread_id: str,
        goal_id: str | None,
        draft: str,
        revision: int,
        *,
        context: dict[str, Any] | None = None,
        origin_request_id: str | None = None,
        workspace_scope: WorkspaceAskScope | None = None,
    ) -> dict[str, Any]:
        if len(draft) > 12000 or revision < 0:
            raise ValueError("invalid_draft")
        title = ""
        if origin_request_id:
            origin = self.read(principal, origin_request_id)
            if (
                origin["status"] != "completed"
                or origin["question_request"].get("goal_id") != goal_id
            ):
                raise PermissionError("Original answer is unavailable in this Goal")
            request = origin["question_request"]
            title = (
                request.get("display_message") or request.get("user_message") or request["question"]
            )[:140]
            _check_workspace_selection(request.get("workspace_scope"), workspace_scope)
        if workspace_scope is not None:
            context = {
                **(context or {}),
                "workspace_scope": workspace_scope.model_dump(mode="json"),
            }
        with self._connect() as c:
            c.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                (f"ask-thread:{principal.tenant_id}:{thread_id}",),
            )
            c.execute(
                """INSERT INTO product_private.ask_threads (tenant_id,thread_id,principal_id,goal_id)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                (str(principal.tenant_id), thread_id, str(principal.principal_id), goal_id),
            )
            saved = c.execute(
                """SELECT a.draft_context->'workspace_scope',
                EXISTS (SELECT 1 FROM product_private.ask_thread_turns t
                    WHERE t.tenant_id=a.tenant_id AND t.thread_id=a.thread_id)
                FROM product_private.ask_threads a
                WHERE a.tenant_id=%s AND a.thread_id=%s AND principal_id=%s""",
                (str(principal.tenant_id), thread_id, str(principal.principal_id)),
            ).fetchone()
            if saved is not None and (saved[0] is not None or saved[1]):
                _check_workspace_selection(saved[0], workspace_scope)
            row = c.execute(
                """UPDATE product_private.ask_threads SET draft=%s,draft_context=%s::jsonb,draft_revision=draft_revision+1,
                origin_request_id=COALESCE(origin_request_id,%s),title=CASE WHEN title='' THEN %s ELSE title END,
                updated_at=clock_timestamp() WHERE tenant_id=%s AND thread_id=%s AND principal_id=%s
                AND goal_id IS NOT DISTINCT FROM %s AND draft_revision=%s
                AND (%s::text IS NULL OR origin_request_id IS NULL OR origin_request_id=%s) RETURNING draft_revision""",
                (
                    draft,
                    json.dumps(context) if context else None,
                    origin_request_id,
                    title,
                    str(principal.tenant_id),
                    thread_id,
                    str(principal.principal_id),
                    goal_id,
                    revision,
                    origin_request_id,
                    origin_request_id,
                ),
            ).fetchone()
            if row is None:
                raise ValueError("draft_changed")
        return {"draft_revision": row[0]}

    def conversation_host_scopes(
        self, principal: PrincipalContext, parent_request_id: str
    ) -> tuple[set[ObjectId], set[str]]:
        """Resolve host-owned inputs of the exact earlier dialogue quoted by this turn."""
        with self._connect() as c:
            rows = c.execute(
                """
                WITH RECURSIVE lineage(request_id, depth) AS (
                    VALUES (%s::text, 1)
                    UNION ALL
                    SELECT r.question_request->>'parent_request_id', lineage.depth + 1
                    FROM lineage JOIN semantic_runs.product_ask_requests r
                    ON r.request_id=lineage.request_id AND r.tenant_id=%s AND r.principal_digest=%s
                    WHERE r.question_request->>'parent_request_id' IS NOT NULL AND lineage.depth <= 64
                )
                SELECT r.request_id, r.question_request->>'context_owner_object_id',
                       r.question_request->>'message_work_id', lineage.depth
                FROM lineage LEFT JOIN semantic_runs.product_ask_requests r
                ON r.request_id=lineage.request_id AND r.tenant_id=%s AND r.principal_digest=%s
                """,
                (
                    parent_request_id,
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                ),
            ).fetchall()
        if any(request_id is None or depth > 64 for request_id, _, _, depth in rows):
            raise PermissionError("Saved conversation context is unavailable")
        return (
            {ObjectId(owner) for _, owner, _, _ in rows if owner},
            {work_id for _, _, work_id, _ in rows if work_id},
        )

    def conversation_context(
        self,
        service: Any,
        principal: PrincipalContext,
        thread_id: str,
        goal_id: str | None,
        parent: str | None,
        resolve_control: Any = None,
        *,
        routing_request_id: str | None = None,
        authorize_reply: Callable[[dict[str, Any]], None] | None = None,
    ) -> str:
        thread = self.thread(principal, thread_id)
        if thread["goal_id"] != goal_id:
            raise PermissionError("Conversation belongs to another Goal")
        ids = thread["request_ids"]
        if routing_request_id is not None:
            if not ids or ids[-1] != routing_request_id:
                raise ProductRequestConflict(
                    "Conversation changed while Ask was routing the question"
                )
            ids = ids[:-1]
        if not ids and parent:
            origin = self.read(principal, parent)
            if (
                origin["question_request"].get("goal_id") != goal_id
                or origin["status"] != "completed"
            ):
                raise PermissionError("Original answer is unavailable in this Goal")
            ids = [parent]
        if len(ids) >= 64:
            raise ProductRequestConflict(
                "Conversation has reached its turn limit; start a new conversation",
                error_code="conversation_context_limit",
            )
        if (ids[-1] if ids else None) != parent:
            raise ProductRequestConflict("Conversation changed; reopen its latest messages")
        parts = []
        for request_id in ids:
            row = self.read(principal, request_id)
            if row["status"] in {"pending", "running"}:
                raise ProductRequestConflict("The preceding reply is still pending")
            # Independent invoice expectations are private verifier inputs.
            control = row.get("control_request") or {}
            if "invoice_workflow_turn" in control or "ask_route" in control:
                parts.append("Earlier invoice workflow instruction (private inputs omitted).")
                continue
            request = row["question_request"]
            parts.append(
                "Founder: "
                + (
                    request.get("display_message")
                    or request.get("user_message")
                    or request["question"]
                )
            )
            original = without_conversation_history(request["question"])
            message = request.get("display_message") or request.get("user_message")
            if message and original.startswith(message + "\n\nReading context ("):
                parts.append(
                    "Earlier quoted selection (not independent evidence): "
                    + original[len(message) :]
                )
            try:
                if authorize_reply is not None:
                    authorize_reply(row)
                if row.get("control_request"):
                    if resolve_control is None:
                        raise PermissionError("Native view reading is unavailable")
                    view = resolve_control(row["control_request"])
                    parts.append("Current authorized view for earlier request: " + json.dumps(view))
                elif row["status"] == "completed":
                    answer = self.answer(service, principal, row)
                    if answer is not None:
                        parts.append(
                            "Assistant (earlier interpretation, not company evidence): "
                            + answer.rendered_text
                        )
                else:
                    parts.append("Reply status: " + row["status"])
            except (QuestionAnsweringError, PermissionError):
                if routing_request_id is None:
                    raise
                parts.append(
                    "Earlier answer is unavailable under current access or source coverage."
                )
        context = "\n\n".join(parts)
        if len(context) > 48000:
            raise ProductRequestConflict(
                "Conversation context is too long; start a focused conversation",
                error_code="conversation_context_limit",
            )
        return context

    def record_control(
        self, request: QuestionRequest, digest: str, control: dict[str, Any]
    ) -> dict[str, Any]:
        # One transaction: a host loss can never turn a native view into a model request.
        return self.submit(request, digest, None, control=control)

    def record_ask_turn(
        self,
        request: QuestionRequest,
        digest: str,
        submitted: dict[str, Any],
    ) -> dict[str, Any]:
        return self.submit(
            request,
            digest,
            None,
            control={"ask_route": {"stage": "pending", "submitted": submitted}},
            pending_control=True,
        )

    def ask_turn_lock(
        self, principal: PrincipalContext, request_id: str
    ) -> AbstractContextManager[bool]:
        return self._session_locks.try_lock(json.dumps([str(principal.tenant_id), request_id]))

    def advance_ask_turn(
        self,
        principal: PrincipalContext,
        row: dict[str, Any],
        *,
        status: str,
        control: dict[str, Any] | None,
        request: QuestionRequest | None = None,
        selected: str | None = None,
        error_code: str | None = None,
    ) -> bool:
        """Fence a native transition on the exact prior routing control."""
        if row["status"] not in {"pending", "running"}:
            return False
        if request is not None and (
            str(request.question_run_id) != row["request_id"] or request.principal != principal
        ):
            raise ProductRequestConflict("Ask handoff changed the admitted request")
        with self._connect() as c:
            updated = c.execute(
                """
                UPDATE semantic_runs.product_ask_requests
                SET status=%s, control_request=%s::jsonb, error_code=%s,
                    question_request=COALESCE(%s::jsonb, question_request),
                    state_entry_version_id=%s, updated_at=clock_timestamp()
                WHERE tenant_id=%s AND request_id=%s AND principal_digest=%s
                  AND body_digest=%s AND status=%s AND control_request=%s::jsonb
                """,
                (
                    status,
                    None if control is None else json.dumps(control),
                    error_code,
                    None if request is None else request.model_dump_json(),
                    selected,
                    str(principal.tenant_id),
                    row["request_id"],
                    gap_principal_digest(principal),
                    row["body_digest"],
                    row["status"],
                    json.dumps(row["control_request"]),
                ),
            )
            return updated.rowcount == 1

    def replace_invoice_workflow_turn(
        self, principal: PrincipalContext, row: dict[str, Any], turn: dict[str, Any]
    ) -> bool:
        """Claim an admitted interpretation or seal its single typed result."""
        with self._connect() as c:
            updated = c.execute(
                """
                UPDATE semantic_runs.product_ask_requests
                SET control_request=%s::jsonb,updated_at=clock_timestamp()
                WHERE tenant_id=%s AND request_id=%s AND principal_digest=%s
                  AND body_digest=%s AND control_request=%s::jsonb
                """,
                (
                    json.dumps({"invoice_workflow_turn": turn}),
                    str(principal.tenant_id),
                    row["request_id"],
                    gap_principal_digest(principal),
                    row["body_digest"],
                    json.dumps(row["control_request"]),
                ),
            )
            return updated.rowcount == 1

    def handoff_invoice_workflow_question(
        self,
        principal: PrincipalContext,
        row: dict[str, Any],
        request: QuestionRequest,
    ) -> bool:
        """Move the claimed turn to ordinary read-only Ask without a second thread entry."""
        assert str(request.question_run_id) == row["request_id"] and request.user_message is None
        with self._connect() as c:
            updated = c.execute(
                """
                UPDATE semantic_runs.product_ask_requests
                SET question_request=%s::jsonb, control_request=NULL, status='pending',
                    updated_at=clock_timestamp()
                WHERE tenant_id=%s AND request_id=%s AND principal_digest=%s
                  AND body_digest=%s AND status='completed' AND control_request=%s::jsonb
                """,
                (
                    request.model_dump_json(),
                    str(principal.tenant_id),
                    row["request_id"],
                    gap_principal_digest(principal),
                    row["body_digest"],
                    json.dumps(row["control_request"]),
                ),
            )
            return updated.rowcount == 1

    def cancelled(self, principal: PrincipalContext, request_id: str) -> bool:
        with self._connect() as c:
            return bool(
                cast(
                    tuple[bool],
                    c.execute(
                        "SELECT EXISTS (SELECT 1 FROM semantic_runs.product_ask_requests "
                        "WHERE tenant_id=%s AND request_id=%s AND principal_digest=%s "
                        "AND (status='cancelled' OR (status IN ('pending','running') "
                        "AND created_at < clock_timestamp() - interval '20 minutes')))",
                        (str(principal.tenant_id), request_id, gap_principal_digest(principal)),
                    ).fetchone(),
                )[0]
            )

    def submit(
        self,
        request: QuestionRequest,
        body_digest: str,
        selected: str | None,
        *,
        control: dict[str, Any] | None = None,
        pending_control: bool = False,
    ) -> dict[str, Any]:
        with self._connect() as c:
            previous_request = None
            if request.thread_id:
                previous_request = c.execute(
                    "SELECT principal_digest,body_digest FROM semantic_runs.product_ask_requests WHERE tenant_id=%s AND request_id=%s",
                    (str(request.tenant_id), str(request.question_run_id)),
                ).fetchone()
                if previous_request is not None and previous_request != (
                    gap_principal_digest(request.principal),
                    body_digest,
                ):
                    raise ProductRequestConflict(
                        "Request ID already belongs to a different question"
                    )
                c.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                    (f"ask-thread:{request.tenant_id}:{request.thread_id}",),
                )
                c.execute(
                    """INSERT INTO product_private.ask_threads
                    (tenant_id,thread_id,principal_id,goal_id,title) VALUES (%s,%s,%s,%s,%s)
                    ON CONFLICT DO NOTHING""",
                    (
                        str(request.tenant_id),
                        request.thread_id,
                        str(request.principal.principal_id),
                        request.goal_id,
                        (request.display_message or request.user_message or request.question)[:140],
                    ),
                )
                thread = c.execute(
                    """SELECT principal_id,goal_id,origin_request_id,draft_context->'workspace_scope' FROM product_private.ask_threads
                    WHERE tenant_id=%s AND thread_id=%s FOR UPDATE""",
                    (str(request.tenant_id), request.thread_id),
                ).fetchone()
                if thread is None or thread[:2] != (
                    str(request.principal.principal_id),
                    request.goal_id,
                ):
                    raise PermissionError("Conversation is absent or inaccessible")
                if previous_request is None:
                    count_row = c.execute(
                        "SELECT count(*) FROM product_private.ask_thread_turns WHERE tenant_id=%s AND thread_id=%s",
                        (str(request.tenant_id), request.thread_id),
                    ).fetchone()
                    assert count_row is not None
                    count = count_row[0]
                    if count + bool(thread[2]) >= 64:
                        raise ProductRequestConflict(
                            "Conversation has reached its turn limit; start a new conversation",
                            error_code="conversation_context_limit",
                        )
                previous = c.execute(
                    """SELECT t.request_id,r.status FROM product_private.ask_thread_turns t
                    JOIN semantic_runs.product_ask_requests r USING (tenant_id,request_id)
                    WHERE t.tenant_id=%s AND t.thread_id=%s ORDER BY t.position DESC LIMIT 1""",
                    (str(request.tenant_id), request.thread_id),
                ).fetchone()
                if (
                    previous_request is None
                    and previous
                    and previous[0] != str(request.question_run_id)
                ) and (
                    previous[0] != request.parent_request_id
                    or previous[1]
                    in {
                        "pending",
                        "running",
                    }
                ):
                    raise ProductRequestConflict("Conversation changed; wait for the latest reply")
                if previous_request is None and (previous is not None or thread[3] is not None):
                    _check_workspace_selection(thread[3], request.workspace_scope)
            c.execute(
                """
                INSERT INTO semantic_runs.product_ask_requests
                (tenant_id,request_id,principal_digest,body_digest,question_request,state_entry_version_id,status,control_request)
                VALUES (%s,%s,%s,%s,%s::jsonb,%s,%s,%s::jsonb) ON CONFLICT DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    str(request.question_run_id),
                    gap_principal_digest(request.principal),
                    body_digest,
                    request.model_dump_json(),
                    selected,
                    "completed" if control is not None and not pending_control else "pending",
                    json.dumps(control) if control is not None else None,
                ),
            )
            if request.thread_id:
                if previous_request is None and not previous and request.parent_request_id:
                    thread = cast(tuple[Any, ...], thread)
                    origin_id = request.parent_request_id or thread[2]
                    if (
                        request.workspace_scope is not None
                        and thread[2] is not None
                        and request.parent_request_id != thread[2]
                    ):
                        raise ProductRequestConflict(
                            "Conversation changed; reopen its latest messages"
                        )
                    origin = self.read(request.principal, origin_id)
                    if (
                        origin["question_request"].get("goal_id") != request.goal_id
                        or origin["status"] != "completed"
                    ):
                        raise PermissionError("Original answer is unavailable in this Goal")
                    _check_workspace_selection(
                        origin["question_request"].get("workspace_scope"), request.workspace_scope
                    )
                    c.execute(
                        "UPDATE product_private.ask_threads SET origin_request_id=%s WHERE tenant_id=%s AND thread_id=%s AND origin_request_id IS NULL",
                        (request.parent_request_id, str(request.tenant_id), request.thread_id),
                    )
                c.execute(
                    """INSERT INTO product_private.ask_thread_turns (tenant_id,thread_id,request_id)
                    VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (str(request.tenant_id), request.thread_id, str(request.question_run_id)),
                )
                c.execute(
                    """UPDATE product_private.ask_threads SET updated_at=clock_timestamp(),
                    title=CASE WHEN title='' THEN %s ELSE title END WHERE tenant_id=%s AND thread_id=%s""",
                    (
                        (request.display_message or request.user_message or request.question)[:140],
                        str(request.tenant_id),
                        request.thread_id,
                    ),
                )
                if previous_request is None and request.workspace_scope is not None:
                    c.execute(
                        """UPDATE product_private.ask_threads SET draft_context=jsonb_set(
                        COALESCE(draft_context,'{}'::jsonb),'{workspace_scope}',%s::jsonb)
                        WHERE tenant_id=%s AND thread_id=%s""",
                        (
                            request.workspace_scope.model_dump_json(),
                            str(request.tenant_id),
                            request.thread_id,
                        ),
                    )
        row = self.read(request.principal, str(request.question_run_id))
        if row["body_digest"] != body_digest:
            raise ProductRequestConflict("Request ID already belongs to a different question")
        return row

    def read(self, principal: PrincipalContext, request_id: str) -> dict[str, Any]:
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT * FROM semantic_runs.product_ask_requests WHERE tenant_id=%s AND
                request_id=%s AND principal_digest=%s
                """,
                (str(principal.tenant_id), request_id, gap_principal_digest(principal)),
            )
            row = cur.fetchone()
        if row is None:
            raise PermissionError("Ask request is absent or inaccessible")
        return row

    def completed_for_goal(
        self,
        principal: PrincipalContext,
        goal_id: str,
        goal_version_id: str,
        *,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        """Discover native IDs only; each reply still uses its protected saved reader."""
        before = None
        if cursor is not None:
            row = self.read(principal, cursor)
            request = row["question_request"]
            if (
                row["status"] != "completed"
                or request.get("goal_id") != goal_id
                or request.get("message_goal_version_id") != goal_version_id
            ):
                raise PermissionError("Conversation cursor belongs to another Goal")
            before = row["created_at"]
        with self._connect() as c:
            rows = c.execute(
                "SELECT request_id FROM semantic_runs.product_ask_requests "
                "WHERE tenant_id=%s AND principal_digest=%s AND status='completed' "
                "AND question_request->>'goal_id'=%s "
                "AND question_request->>'message_goal_version_id'=%s "
                "AND (%s::timestamptz IS NULL OR (created_at,request_id) "
                "< (%s::timestamptz,%s::text)) "
                "ORDER BY created_at DESC,request_id DESC LIMIT 33",
                (
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    goal_id,
                    goal_version_id,
                    before,
                    before,
                    cursor,
                ),
            ).fetchall()
        ids = [row[0] for row in rows[:32]]
        return {"request_ids": ids, "next_cursor": ids[-1] if len(rows) > 32 else None}

    def management_work_origins(
        self,
        principal: PrincipalContext,
        *,
        cursor: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Find explicit Start work origin candidates; the product must reauthorize native Work."""
        before = None
        if cursor is not None:
            if not 1 <= len(cursor) <= 200:
                raise ValueError("Choose a valid Work cursor")
            prior = self.read(principal, cursor)
            if prior["question_request"].get("message_assignment") != "work":
                raise PermissionError("Work cursor belongs to another listing")
            before = prior["created_at"]
        with self._connect() as c, c.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT ask.request_id,ask.question_request->>'user_message' AS instruction,
                       ask.question_request->>'thread_id' AS thread_id,
                       ask.message_receipt->'work'->'request'->>'command_id' AS receipt_work_id,
                       ask.message_receipt->'workflow'->>'authoring_id' AS authoring_id,
                       work.created_at,work.updated_at
                FROM semantic_runs.product_ask_requests ask
                JOIN tool_execution.work work ON work.tenant_id=ask.tenant_id
                  AND work.work_id=ask.request_id AND work.principal_id=%s
                WHERE ask.tenant_id=%s AND ask.principal_digest=%s AND ask.status='completed'
                  AND ask.question_request->>'message_assignment'='work'
                  AND NULLIF(ask.question_request->>'user_message','') IS NOT NULL
                  AND (ask.message_receipt->'work'->'request'->>'command_id'=work.work_id
                    OR ask.message_receipt->'workflow'->>'authoring_id' IS NOT NULL)
                  AND (%s::timestamptz IS NULL OR (ask.created_at,ask.request_id)<(%s,%s::text))
                ORDER BY ask.created_at DESC,ask.request_id DESC LIMIT 21
                """,
                (
                    str(principal.principal_id),
                    str(principal.tenant_id),
                    gap_principal_digest(principal),
                    before,
                    before,
                    cursor,
                ),
            )
            rows = cur.fetchall()
        return list(rows[:20]), rows[19]["request_id"] if len(rows) > 20 else None

    def cancel(self, principal: PrincipalContext, request_id: str) -> dict[str, Any]:
        self.read(principal, request_id)
        with self._connect() as c:
            c.execute(
                """
                UPDATE semantic_runs.product_ask_requests SET
                status='cancelled',updated_at=clock_timestamp() WHERE tenant_id=%s AND
                request_id=%s AND principal_digest=%s AND status IN ('pending','running')
                """,
                (str(principal.tenant_id), request_id, gap_principal_digest(principal)),
            )
        return self.read(principal, request_id)

    def run(
        self,
        service: "QuestionAnsweringService",
        principal: PrincipalContext,
        request_id: str,
        *,
        lookup_only: bool = False,
        finalize: Callable[[QuestionRequest, GroundedAnswer], dict[str, Any]] | None = None,
        prepare_goal: Callable[[QuestionRequest], QuestionRequest] | None = None,
    ) -> GroundedAnswer | None:
        row = self.read(principal, request_id)
        if row["status"] not in {"pending", "running"}:
            return None
        # Session lock is released on host loss. The native journal separately fences
        # model attempts and preserves inflight/indeterminate work across recovery.
        key = json.dumps([str(principal.tenant_id), request_id])
        with self._session_locks.try_lock(key) as acquired:
            if not acquired:
                return None
            row = self.read(principal, request_id)
            if row["status"] not in {"pending", "running"}:
                return None
            request = QuestionRequest.model_validate_json(json.dumps(row["question_request"]))
            if lookup_only and request.goal_saved_selection is not None:
                return None
            with self._connect() as c:
                claimed = c.execute(
                    """
                    UPDATE semantic_runs.product_ask_requests SET
                    status='running',updated_at=clock_timestamp() WHERE tenant_id=%s AND
                    request_id=%s AND status IN ('pending','running')
                    """,
                    (str(principal.tenant_id), request_id),
                )
                if claimed.rowcount != 1:
                    return None
            started = time.perf_counter()
            try:
                from fyralis.answering.stored_answers import (
                    assignment_acknowledgement,
                    clarify_subject,
                    stored_answer,
                )

                answer: GroundedAnswer | None
                prepare_ms = synthesis_ms = 0.0
                if row["answer"] is not None:
                    answer = self._saved_answer(service, principal, row)
                    receipt = (
                        QuestionReleaseReceipt.model_validate_json(
                            json.dumps(row["release_receipt"])
                        )
                        if row["release_receipt"] is not None
                        else None
                    )
                    lookup_ms = 0.0
                else:
                    if request.goal_saved_selection is not None:
                        if prepare_goal is None:
                            raise RuntimeError("Saved Goal context preparation is unavailable")
                        with service.authorization_boundary():
                            request = prepare_goal(request)
                            if request.goal_saved_selection is not None:
                                raise RuntimeError("Saved Goal context was not prepared")
                            service.reauthorize_feedback(request)
                        with self._connect() as c:
                            prepared = c.execute(
                                "UPDATE semantic_runs.product_ask_requests "
                                "SET question_request=%s::jsonb "
                                "WHERE tenant_id=%s AND request_id=%s AND status='running'",
                                (
                                    request.model_dump_json(),
                                    str(principal.tenant_id),
                                    request_id,
                                ),
                            )
                            if prepared.rowcount != 1:
                                return None
                        prepare_ms = (time.perf_counter() - started) * 1000
                    lookup_started = time.perf_counter()
                    answer = assignment_acknowledgement(service, request) or stored_answer(
                        service, request, state_entry_version_id=row["state_entry_version_id"]
                    )
                    lookup_ms = (time.perf_counter() - lookup_started) * 1000
                    if answer is None and lookup_only:
                        # Release the session lock/connection before waiting for generation.
                        # The ordinary worker owns preparation, inference and recovery.
                        return None
                    receipt = None
                    if answer is None:
                        preparing = time.perf_counter()
                        if self.read(principal, request_id)["status"] == "cancelled":
                            return None
                        request = service.prepare_product_context(request)
                        with self._connect() as c:
                            c.execute(
                                "UPDATE semantic_runs.product_ask_requests "
                                "SET question_request=%s::jsonb "
                                "WHERE tenant_id=%s AND request_id=%s AND status='running'",
                                (
                                    request.model_dump_json(),
                                    str(principal.tenant_id),
                                    request_id,
                                ),
                            )
                        answer = clarify_subject(service, request)
                        prepare_ms += (time.perf_counter() - preparing) * 1000
                        if answer is None:
                            synthesizing = time.perf_counter()
                            release = service.ask_with_receipt(request)
                            answer, receipt = release.answer, release.receipt
                            synthesis_ms = (time.perf_counter() - synthesizing) * 1000
                # This commit is the recovery boundary before native side effects.
                with self._connect() as c:
                    staged = c.execute(
                        "UPDATE semantic_runs.product_ask_requests SET answer=%s::jsonb,"
                        "release_receipt=%s::jsonb WHERE tenant_id=%s AND request_id=%s "
                        "AND status='running'",
                        (
                            answer.model_dump_json(),
                            None if receipt is None else receipt.model_dump_json(),
                            str(principal.tenant_id),
                            request_id,
                        ),
                    )
                    if staged.rowcount != 1:
                        return None
                persisting = time.perf_counter()
                with self._connect() as c:
                    # Fence cancellation while finalizing native operations. A crash after
                    # a report append replays its stable command before completing this row.
                    status = c.execute(
                        "SELECT status FROM semantic_runs.product_ask_requests "
                        "WHERE tenant_id=%s AND request_id=%s FOR UPDATE",
                        (str(principal.tenant_id), request_id),
                    ).fetchone()
                    if status is None or status[0] != "running":
                        return None
                    message_receipt = (
                        finalize(request, answer)
                        if finalize is not None and request.user_message
                        else None
                    )
                    saved = c.execute(
                        """
                        UPDATE semantic_runs.product_ask_requests SET
                        status='completed',message_receipt=%s::jsonb,elapsed_ms=%s,updated_at=clock_timestamp()
                        WHERE tenant_id=%s AND request_id=%s AND status='running'
                        """,
                        (
                            None if message_receipt is None else json.dumps(message_receipt),
                            (time.perf_counter() - started) * 1000,
                            str(principal.tenant_id),
                            request_id,
                        ),
                    )
                    if saved.rowcount == 1:
                        logging.getLogger(__name__).info(
                            "ask_timing request=%s lookup_ms=%.3f prepare_ms=%.3f "
                            "synthesis_ms=%.3f persist_ms=%.3f",
                            request_id,
                            lookup_ms,
                            prepare_ms,
                            synthesis_ms,
                            (time.perf_counter() - persisting) * 1000,
                        )
                        return answer
            except Exception as error:
                logging.getLogger(__name__).exception("Ask request failed: %s", request_id)
                # Raw diagnostics stay server-side; never expose company content or credentials.
                code = (
                    error.error_code
                    if isinstance(error, QuestionNotAnswered) and error.error_code
                    else type(error).__name__
                )
                with self._connect() as c:
                    c.execute(
                        """
                        UPDATE semantic_runs.product_ask_requests SET
                        status='failed',error_code=%s,updated_at=clock_timestamp()
                        WHERE tenant_id=%s
                        AND request_id=%s AND status='running'
                        """,
                        (code, str(principal.tenant_id), request_id),
                    )
        return None

    def retry_message(
        self,
        service: "QuestionAnsweringService",
        principal: PrincipalContext,
        request_id: str,
        finalize: Callable[[QuestionRequest, GroundedAnswer], dict[str, Any]],
        goal_version_id: str | None = None,
    ) -> dict[str, Any]:
        row = self.read(principal, request_id)
        if row["status"] != "completed":
            raise ProductRequestConflict("Wait for this conversation turn to finish")
        answer = self.answer(service, principal, row)
        assert answer is not None
        request = QuestionRequest.model_validate_json(json.dumps(row["question_request"]))
        if not request.user_message:
            raise ProductRequestConflict("This question has no conversational report")
        with self._connect() as c:
            current = c.execute(
                "SELECT message_receipt,question_request FROM semantic_runs.product_ask_requests "
                "WHERE tenant_id=%s AND request_id=%s FOR UPDATE",
                (str(principal.tenant_id), request_id),
            ).fetchone()
            assert current is not None
            request = QuestionRequest.model_validate_json(json.dumps(current[1]))
            current = current[0] or {}
            if current.get("report", {}).get("status") == "saved_for_processing":
                return self.read(principal, request_id)
            report = current.get("report", {})
            if goal_version_id is not None and report.get("status") == "needs_review":
                request = request.model_copy(update={"message_goal_version_id": goal_version_id})
            # Commit the attempted scope before the separate native source transaction.
            # An uncertain acknowledgement must replay that attempt, even if the Goal
            # changes again. Only an explicitly rejected stale attempt can be rescoped.
            staged = {
                **current,
                "report": {
                    **report,
                    "status": "unconfirmed",
                    "message": (
                        "Fyralis could not confirm that your update was saved. Retry here safely."
                    ),
                    "retry": {
                        "goal_id": request.goal_id,
                        "goal_version_id": request.message_goal_version_id,
                    },
                },
            }
            c.execute(
                "UPDATE semantic_runs.product_ask_requests SET question_request=%s::jsonb,"
                "message_receipt=%s::jsonb WHERE tenant_id=%s AND request_id=%s",
                (
                    request.model_dump_json(),
                    json.dumps(staged),
                    str(principal.tenant_id),
                    request_id,
                ),
            )
        with self._connect() as c:
            current = c.execute(
                "SELECT message_receipt,question_request FROM semantic_runs.product_ask_requests "
                "WHERE tenant_id=%s AND request_id=%s FOR UPDATE",
                (str(principal.tenant_id), request_id),
            ).fetchone()
            assert current is not None
            if (current[0] or {}).get("report", {}).get("status") == "saved_for_processing":
                return self.read(principal, request_id)
            request = QuestionRequest.model_validate_json(json.dumps(current[1]))
            effects = finalize(request, answer)
            c.execute(
                "UPDATE semantic_runs.product_ask_requests SET message_receipt=%s::jsonb,"
                "updated_at=clock_timestamp() WHERE tenant_id=%s AND request_id=%s",
                (json.dumps(effects), str(principal.tenant_id), request_id),
            )
        return self.read(principal, request_id)

    def answer(
        self, service: "QuestionAnsweringService", principal: PrincipalContext, row: dict[str, Any]
    ) -> GroundedAnswer | None:
        if row["status"] != "completed":
            return None
        answer = self._saved_answer(service, principal, row)
        return (
            answer.model_copy(update={"answer_origin": "synthesis"})
            if row["release_receipt"] is not None
            else answer
        )

    def _saved_answer(
        self, service: "QuestionAnsweringService", principal: PrincipalContext, row: dict[str, Any]
    ) -> GroundedAnswer:
        """Authorize staged recovery and completed reading through the same current readers.

        Keep a generated answer's signed bytes unchanged here; its display origin is
        added by the public reader after receipt verification.
        """
        answer = GroundedAnswer.model_validate_json(json.dumps(row["answer"]))
        if row["release_receipt"] is not None:
            receipt = QuestionReleaseReceipt.model_validate_json(json.dumps(row["release_receipt"]))
            request = receipt.request
            # Read-only routed turns keep the employee's text in display_message.
            # Their completed answers have the same historical custody as other replies.
            completed_reply = row["status"] == "completed" and (
                request.message_assignment_context is not None
                or (request.interpreted_turn and request.display_message is not None)
            )
            try:
                service.reauthorize(
                    principal,
                    ReleasedQuestionAnswer(answer=answer, receipt=receipt),
                    require_current_coverage=(
                        request.user_message is None
                        and request.context_owner_object_id is None
                        and not completed_reply
                    ),
                )
            except RetrievalError as error:
                raise QuestionNotAnswered("Saved answer inputs are no longer available") from error
            return answer
        from fyralis.answering.stored_answers import clarify_subject, stored_answer

        request = QuestionRequest.model_validate_json(json.dumps(row["question_request"]))
        if answer.answer_origin == "assignment" and request.message_assignment is not None:
            return answer  # No generated claims; the operational receipt reopens separately.
        if answer.answer_origin == "clarification":
            current = clarify_subject(service, request.model_copy(update={"snapshot": None}))
            if current is None:
                raise QuestionNotAnswered("Matching tickets changed; ask a fresh question")
            return current
        # A direct answer cache is never a stale truth source. Read current heads and
        # complete current support, retaining the user's exact original request.
        current = stored_answer(
            service,
            request.model_copy(update={"snapshot": None}),
            state_entry_version_id=answer.state_entry_version_id,
        )
        if current is None:
            raise QuestionNotAnswered("Stored answer is no longer available")
        return current.model_copy(update={"answer_origin": answer.answer_origin})
