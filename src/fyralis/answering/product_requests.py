"""Recoverable product requests over the existing protected Question release.

This is an operational journal, not a semantic answer cache or company truth store.
A session advisory lock prevents two hosts from dispatching the same request. All
saved reads reauthorize the native receipt, or re-read a selected current State.
"""

import json
import logging
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, cast

from psycopg import Connection
from psycopg.rows import dict_row

from fyralis.answering.errors import QuestionNotAnswered
from fyralis.answering.goal_gap_store import gap_principal_digest
from fyralis.answering.types import (
    GroundedAnswer,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedQuestionAnswer,
)
from fyralis.foundation import PrincipalContext
from fyralis.retrieval import RetrievalError

ConnectionFactory = Callable[[], Connection[Any]]

if TYPE_CHECKING:
    from fyralis.answering.service import QuestionAnsweringService


class ProductRequestConflict(QuestionNotAnswered):
    pass


class PostgresProductRequests:
    def __init__(self, connect: ConnectionFactory) -> None:
        self._connect = connect

    def cancelled(self, principal: PrincipalContext, request_id: str) -> bool:
        with self._connect() as c:
            return bool(
                cast(tuple[bool], c.execute(
                    "SELECT EXISTS (SELECT 1 FROM semantic_runs.product_ask_requests "
                    "WHERE tenant_id=%s AND request_id=%s AND principal_digest=%s "
                    "AND (status='cancelled' OR (status IN ('pending','running') "
                    "AND created_at < clock_timestamp() - interval '20 minutes')))",
                    (str(principal.tenant_id), request_id, gap_principal_digest(principal)),
                ).fetchone())[0]
            )

    def submit(
        self, request: QuestionRequest, body_digest: str, selected: str | None
    ) -> dict[str, Any]:
        with self._connect() as c:
            c.execute(
                """
                INSERT INTO semantic_runs.product_ask_requests
                (tenant_id,request_id,principal_digest,body_digest,question_request,state_entry_version_id,status)
                VALUES (%s,%s,%s,%s,%s::jsonb,%s,'pending') ON CONFLICT DO NOTHING
                """,
                (
                    str(request.tenant_id),
                    str(request.question_run_id),
                    gap_principal_digest(request.principal),
                    body_digest,
                    request.model_dump_json(),
                    selected,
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
        self, principal: PrincipalContext, goal_id: str, goal_version_id: str,
        *, cursor: str | None = None,
    ) -> dict[str, Any]:
        """Discover native IDs only; each reply still uses its protected saved reader."""
        before = None
        if cursor is not None:
            row = self.read(principal, cursor)
            request = row["question_request"]
            if (row["status"] != "completed" or request.get("goal_id") != goal_id
                    or request.get("message_goal_version_id") != goal_version_id):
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
                (str(principal.tenant_id), gap_principal_digest(principal), goal_id,
                 goal_version_id, before, before, cursor),
            ).fetchall()
        ids = [row[0] for row in rows[:32]]
        return {"request_ids": ids, "next_cursor": ids[-1] if len(rows) > 32 else None}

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
        self, service: "QuestionAnsweringService", principal: PrincipalContext, request_id: str,
        *, lookup_only: bool = False,
        finalize: Callable[[QuestionRequest, GroundedAnswer], dict[str, Any]] | None = None,
    ) -> GroundedAnswer | None:
        row = self.read(principal, request_id)
        if row["status"] not in {"pending", "running"}:
            return None
        # Session lock is released on host loss. The native journal separately fences
        # model attempts and preserves inflight/indeterminate work across recovery.
        with self._connect() as lock:
            key = json.dumps([str(principal.tenant_id), request_id])
            if not cast(tuple[bool], lock.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))", (key,)
            ).fetchone())[0]:
                return None
            lock.commit()
            try:
                row = self.read(principal, request_id)
                if row["status"] not in {"pending", "running"}:
                    return None
                with self._connect() as c:
                    c.execute(
                        """
                        UPDATE semantic_runs.product_ask_requests SET
                        status='running',updated_at=clock_timestamp() WHERE tenant_id=%s AND
                        request_id=%s AND status IN ('pending','running')
                        """,
                        (str(principal.tenant_id), request_id),
                    )
                request = QuestionRequest.model_validate_json(json.dumps(row["question_request"]))
                started = time.perf_counter()
                try:
                    from fyralis.answering.stored_answers import clarify_subject, stored_answer

                    if row["answer"] is not None:
                        answer = self._saved_answer(service, principal, row)
                        receipt = (
                            QuestionReleaseReceipt.model_validate_json(
                                json.dumps(row["release_receipt"])
                            )
                            if row["release_receipt"] is not None else None
                        )
                        lookup_ms = prepare_ms = synthesis_ms = 0.0
                    else:
                        answer = stored_answer(
                            service, request, state_entry_version_id=row["state_entry_version_id"]
                        )
                        lookup_ms = (time.perf_counter() - started) * 1000
                        if answer is None and lookup_only:
                            # Release the session lock/connection before waiting for generation.
                            # The ordinary worker owns preparation, inference and recovery.
                            return None
                        receipt = None
                        prepare_ms = synthesis_ms = 0.0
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
                            prepare_ms = (time.perf_counter() - preparing) * 1000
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
                                str(principal.tenant_id), request_id,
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
                            if finalize is not None and request.user_message else None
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
                                request_id, lookup_ms, prepare_ms, synthesis_ms,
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
            finally:
                lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))
        return None

    def retry_message(
        self, service: "QuestionAnsweringService", principal: PrincipalContext, request_id: str,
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
            staged = {**current, "report": {**report, "status": "unconfirmed",
                "message": (
                    "Fyralis could not confirm that your update was saved. Retry here safely."
                ),
                "retry": {"goal_id": request.goal_id,
                          "goal_version_id": request.message_goal_version_id}}}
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
            if row["release_receipt"] is not None else answer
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
            try:
                service.reauthorize(
                    principal, ReleasedQuestionAnswer(answer=answer, receipt=receipt),
                    # A conversation preserves its as-answered reply after its own report
                    # changes processing coverage. Full current input access is still checked.
                    require_current_coverage=(
                        receipt.request.user_message is None
                        and receipt.request.context_owner_object_id is None
                    ),
                )
            except RetrievalError as error:
                raise QuestionNotAnswered("Saved answer inputs are no longer available") from error
            return answer
        from fyralis.answering.stored_answers import clarify_subject, stored_answer

        request = QuestionRequest.model_validate_json(json.dumps(row["question_request"]))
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
