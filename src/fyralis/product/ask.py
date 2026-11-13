"""Authenticated Ask Fyralis product boundary."""

import asyncio
import hashlib
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from typing import Any, Literal
from urllib.parse import parse_qs
from uuid import uuid4

from pydantic import Field, ValidationError, model_validator

from fyralis.answering import (
    QuestionAnsweringError,
    QuestionAnsweringService,
    QuestionNotAnswered,
    QuestionRequest,
    render_citation,
)
from fyralis.execution import WorkConflict, WorkNotFound, WorkRequest, WorkService
from fyralis.foundation import Contract, ObjectId, PrincipalContext, RunId
from fyralis.objects import ObjectReader
from fyralis.semantic_loop import SemanticExecutionConfig, first_person_question, strip_citations

_MAX_BODY_BYTES = 16_384


class _GoalHistoryRequest(Contract):
    goal_id: str = Field(min_length=1, max_length=200)
    goal_version_id: str = Field(min_length=1, max_length=200)
    cursor: str | None = Field(default=None, min_length=1, max_length=256)


class ProductAskAction(Contract):
    type: Literal["set_goal_pin", "refresh_goal_next"]
    pinned: bool | None = None

    @model_validator(mode="after")
    def coherent(self) -> "ProductAskAction":
        if (self.type == "set_goal_pin") != (self.pinned is not None):
            raise ValueError("Only a Goal pin action carries a pinned value")
        return self


from fyralis.app import UnderstandingContext


class ProductAskRequest(Contract):
    understanding_context: UnderstandingContext | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    message_text: str | None = Field(
        default=None, min_length=1, max_length=4000, exclude_if=lambda v: v is None
    )
    message_context: str | None = Field(
        default=None, max_length=2200, exclude_if=lambda v: v is None
    )
    goal_version_id: str | None = Field(
        default=None, min_length=1, max_length=200, exclude_if=lambda v: v is None
    )
    work_id: str | None = Field(
        default=None, min_length=1, max_length=200, exclude_if=lambda v: v is None
    )
    work: WorkRequest | None = None
    saved_record: Literal["goal", "gap", "next", "inquiries"] | None = None
    request_id: str | None = Field(
        default=None, min_length=1, max_length=160, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$"
    )
    question: str = Field(min_length=1, max_length=4000)
    goal_id: str | None = Field(default=None, min_length=1, max_length=200)
    mode: Literal["auto", "quick_answer", "visual_query", "navigate", "action", "work"] = "auto"
    visual_type: Literal["model_diff", "goal_attention"] | None = None
    action: ProductAskAction | None = None
    state_entry_version_id: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def coherent(self) -> "ProductAskRequest":
        if (self.mode == "work") != (self.work is not None):
            raise ValueError("Work mode requires a bounded native work request")
        if self.work is not None and self.work.outcome != self.question:
            raise ValueError("Work outcome must match the submitted instruction")
        if self.goal_version_id is not None and self.goal_id is None:
            raise ValueError("A Goal version requires its Goal")
        if self.message_text is not None and not (
            self.question == self.message_text
            or self.question.startswith(self.message_text + "\n\nReading context (")
        ):
            raise ValueError("Current message must be separate from quoted context")
        if self.understanding_context is not None and (
            self.goal_id is not None
            or self.work_id is not None
            or self.work is not None
            or self.saved_record is not None
            or self.mode not in {"auto", "quick_answer"}
        ):
            raise ValueError("Understanding questions use ordinary read-only context")
        if (self.mode == "visual_query") != (self.visual_type is not None):
            raise ValueError("Visual queries require exactly one visual result type")
        if (self.mode == "action") != (self.action is not None):
            raise ValueError("Action mode requires exactly one typed proposed action")
        if self.mode in {"navigate", "action"} and self.goal_id is None:
            raise ValueError("Navigation and action modes require a Goal")
        return self

    def resolved(self) -> "ProductAskRequest":
        if self.mode != "auto":
            return self
        query = re.sub(r"[^a-z0-9]+", " ", (self.message_text or self.question).casefold()).strip()
        if self.saved_record is not None:
            return self.model_copy(update={"mode": "quick_answer"})
        if query in {"show open inquiries", "what is still unknown", "show recorded unknowns"}:
            return self.model_copy(update={"mode": "quick_answer", "saved_record": "inquiries"})
        if self.goal_id is not None:
            for kind, phrases in {
                "goal": {"what is this goal", "what is the goal", "show goal intent"},
                "gap": {"show saved assessment", "what is the current assessment"},
                "next": {"show saved next step", "what is the saved next step"},
            }.items():
                if query in phrases:
                    return self.model_copy(update={"mode": "quick_answer", "saved_record": kind})
        if query in {
            "what needs attention",
            "show what needs attention",
            "show me what needs attention",
            "which goals need attention",
            "what needs me",
            "where am i needed",
            "what needs my attention",
        }:
            return self.model_copy(update={"mode": "visual_query", "visual_type": "goal_attention"})
        if query in {
            "what changed",
            "what has changed",
            "show changes",
            "show me changes",
            "show recent changes",
        }:
            return self.model_copy(update={"mode": "visual_query", "visual_type": "model_diff"})
        if self.goal_id is not None:
            if query in {"pin", "pin goal", "pin this goal", "pin it"}:
                return self.model_copy(
                    update={
                        "mode": "action",
                        "action": ProductAskAction(type="set_goal_pin", pinned=True),
                    }
                )
            if query in {"unpin", "unpin goal", "unpin this goal", "unpin it"}:
                return self.model_copy(
                    update={
                        "mode": "action",
                        "action": ProductAskAction(type="set_goal_pin", pinned=False),
                    }
                )
            if query in {"find next", "refresh next", "refresh the next"}:
                return self.model_copy(
                    update={
                        "mode": "action",
                        "action": ProductAskAction(type="refresh_goal_next"),
                    }
                )
            if query in {
                "open goal",
                "open this goal",
                "focus goal",
                "focus this goal",
                "show goal",
                "show this goal",
            }:
                return self.model_copy(update={"mode": "navigate"})
        return self.model_copy(update={"mode": "quick_answer"})


class ProductAskHttpApp:
    def __init__(
        self,
        answering: QuestionAnsweringService,
        *,
        authenticate: Callable[[Mapping[str, str]], PrincipalContext | None],
        goal_reader: Callable[[PrincipalContext, str], Any] | None = None,
        actor_object_id: ObjectId | None = None,
        object_reader: ObjectReader | None = None,
        personal_reader: Callable[[PrincipalContext], dict[str, Any]] | None = None,
        changes_reader: Callable[[PrincipalContext, str | None], dict[str, Any]] | None = None,
        record_reader: Callable[[PrincipalContext, str | None, str], dict[str, Any]] | None = None,
        question_context_reader: Callable[[QuestionRequest], QuestionRequest] | None = None,
        conversation: Any = None,
        work: WorkService | None = None,
        question_config: SemanticExecutionConfig | None = None,
        allow_execution: bool = True,
        understanding_reader: Any = None,
        understanding_owner_object_ids: frozenset[ObjectId] = frozenset(),
    ) -> None:
        self._answering, self._authenticate, self._goal_reader = (
            answering,
            authenticate,
            goal_reader,
        )
        self._actor = actor_object_id
        if actor_object_id is not None and object_reader is None:
            raise ValueError("A configured Ask actor requires an authorized Object reader")
        self._object_reader = object_reader
        self._personal_reader = personal_reader
        self._changes_reader = changes_reader
        self._record_reader = record_reader
        self._question_context_reader = question_context_reader
        self._conversation = conversation
        self._work = work
        self._question_config = question_config
        self._allow_execution = allow_execution
        self._understanding_reader = understanding_reader
        self._understanding_owners = understanding_owner_object_ids
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._run_slots = asyncio.Semaphore(4)

    async def __call__(
        self,
        scope: Mapping[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        path = str(scope.get("path", ""))
        if scope.get("type") != "http" or not (path == "/ask" or path.startswith("/ask/")):
            await self._send(send, 404, {"error": "not_found"})
            return
        if scope.get("method") not in {"POST", "GET"}:
            await self._send(send, 405, {"error": "method_not_allowed"})
            return
        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", ())
        }
        principal = await asyncio.to_thread(self._authenticate, headers)
        if principal is None:
            await self._send(send, 401, {"error": "authentication_required"})
            return
        if scope.get("method") == "POST" and not self._allow_execution:
            await self._send(send, 403, {"error": "ask_disabled"})
            return
        try:
            started = time.perf_counter()
            if path != "/ask":
                store = self._answering.product_requests
                if store is None:
                    raise PermissionError("Ask recovery is unavailable")
                if path == "/ask/history" and scope.get("method") == "GET":
                    query = parse_qs(
                        scope.get("query_string", b"").decode(), keep_blank_values=True
                    )
                    if any(len(values) != 1 for values in query.values()):
                        await self._send(send, 400, {"error": "invalid_ask_request"})
                        return
                    history = _GoalHistoryRequest.model_validate(
                        {key: values[0] for key, values in query.items()}
                    )
                    if self._goal_reader is None:
                        raise PermissionError("Goal reading is unavailable")
                    selected = await asyncio.to_thread(
                        self._goal_reader, principal, history.goal_id
                    )
                    if selected.goal.version_id != history.goal_version_id:
                        raise PermissionError("Selected Goal version changed")
                    result = await asyncio.to_thread(
                        store.completed_for_goal,
                        principal,
                        history.goal_id,
                        history.goal_version_id,
                        cursor=history.cursor,
                    )
                    await self._send(send, 200, result)
                    return
                request_id = path.removeprefix("/ask/")
                if scope.get("method") == "GET" and request_id.endswith("/events"):
                    row = await asyncio.to_thread(store.read, principal, request_id[:-7])
                    await asyncio.to_thread(self._authorize_understanding_receipt, principal, row)
                    if not self._allow_execution and row["status"] in {"pending", "running"}:
                        await self._send(send, 422, {"error": "ask_execution_disabled"})
                        return
                    await self._events(send, principal, row)
                    return
                if scope.get("method") == "POST" and request_id.endswith("/report"):
                    if self._conversation is None:
                        raise PermissionError("Conversational reports are unavailable")
                    body = await self._body(receive)
                    retry = json.loads(body or b"{}")
                    if not isinstance(retry, dict) or set(retry) - {"goal_version_id"}:
                        await self._send(send, 400, {"error": "invalid_report_retry"})
                        return
                    version = retry.get("goal_version_id")
                    if version is not None and (
                        not isinstance(version, str) or not 1 <= len(version) <= 200
                    ):
                        await self._send(send, 400, {"error": "invalid_report_retry"})
                        return
                    row = await asyncio.to_thread(
                        store.retry_message,
                        self._answering,
                        principal,
                        request_id[:-7],
                        self._conversation.apply,
                        version,
                    )
                    await self._request_response(send, principal, row)
                    return
                if scope.get("method") == "POST" and request_id.endswith("/cancel"):
                    row = await asyncio.to_thread(store.cancel, principal, request_id[:-7])
                elif scope.get("method") == "GET" and "/" not in request_id:
                    row = await asyncio.to_thread(store.read, principal, request_id)
                    await asyncio.to_thread(self._authorize_understanding_receipt, principal, row)
                    if row["status"] in {"pending", "running"} and not self._allow_execution:
                        await self._send(send, 422, {"error": "ask_execution_disabled"})
                        return
                    if row["status"] in {"pending", "running"}:
                        self._start_request(
                            principal,
                            request_id,
                            work_id=row["question_request"].get("message_work_id"),
                            context_owner_object_id=row["question_request"].get(
                                "context_owner_object_id"
                            ),
                        )
                else:
                    await self._send(send, 405, {"error": "method_not_allowed"})
                    return
                await self._request_response(send, principal, row)
                return
            if scope.get("method") != "POST":
                await self._send(send, 405, {"error": "method_not_allowed"})
                return
            body = await self._body(receive)
            if body is None:
                await self._send(send, 413, {"error": "request_too_large"})
                return
            ask = ProductAskRequest.model_validate_json(body).resolved()
            if ask.mode == "work":
                if self._work is None or ask.work is None:
                    await self._send(send, 503, {"error": "work_unavailable"})
                    return
                frame = await asyncio.to_thread(self._work.submit, principal, ask.work)
                await self._send(
                    send,
                    202,
                    {
                        "conversation_id": "work:" + frame.request.command_id,
                        "mode": "work",
                        "query": ask.message_text or ask.question,
                        "goal_id": ask.goal_id,
                        "work": frame.model_dump(mode="json"),
                        "semantic_calls": 0,
                    },
                )
                return
            if ask.message_text is not None and self._conversation is None:
                await self._send(send, 422, {"error": "conversation_unavailable"})
                return
            conversation_id = "product-ask:" + (ask.request_id or uuid4().hex)
            if ask.saved_record is not None:
                if self._record_reader is None:
                    raise QuestionAnsweringError("Saved record reading is unavailable")
                result = await asyncio.to_thread(
                    self._record_reader, principal, ask.goal_id, ask.saved_record
                )
                await self._send(
                    send,
                    200,
                    {
                        "conversation_id": conversation_id,
                        "mode": "quick_answer",
                        "query": ask.message_text or ask.question,
                        "goal_id": ask.goal_id,
                        "semantic_calls": 0,
                        "answer_origin": "saved_" + ask.saved_record,
                        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                        **result,
                    },
                )
                return
            if ask.mode == "navigate":
                if ask.goal_id is None or self._goal_reader is None:
                    await self._send(send, 422, {"error": "navigation_unavailable"})
                    return
                await asyncio.to_thread(self._goal_reader, principal, ask.goal_id)
                await self._send(
                    send,
                    200,
                    {
                        "conversation_id": conversation_id,
                        "mode": "navigate",
                        "query": ask.message_text or ask.question,
                        "goal_id": ask.goal_id,
                        "visual_result": {"type": "goal_focus", "goal_id": ask.goal_id},
                    },
                )
                return
            if ask.mode == "visual_query":
                reader = (
                    self._personal_reader
                    if ask.visual_type == "goal_attention"
                    else self._changes_reader
                )
                if reader is not None:
                    result = await asyncio.to_thread(
                        reader,
                        principal,
                        *(() if ask.visual_type == "goal_attention" else (ask.goal_id,)),
                    )
                    await self._send(
                        send,
                        200,
                        {
                            "conversation_id": conversation_id,
                            "mode": "visual_query",
                            "query": ask.message_text or ask.question,
                            "goal_id": ask.goal_id,
                            "visual_result": result,
                        },
                    )
                    return
                await self._send(send, 422, {"error": "visual_query_unavailable"})
                return
            if ask.mode == "action":
                if ask.goal_id is None or ask.action is None or self._goal_reader is None:
                    await self._send(send, 422, {"error": "action_unavailable"})
                    return
                goal = await asyncio.to_thread(self._goal_reader, principal, ask.goal_id)
                if ask.action.type == "refresh_goal_next":
                    if goal.gap.assessment_id is None:
                        await self._send(send, 422, {"error": "action_unavailable"})
                        return
                    proposed_action = {
                        "type": "refresh_goal_next",
                        "goal_id": ask.goal_id,
                        "goal_version_id": goal.goal.version_id,
                        "gap_assessment_id": goal.gap.assessment_id,
                        "confirmation_required": True,
                    }
                else:
                    proposed_action = {
                        "type": "set_goal_pin",
                        "goal_id": ask.goal_id,
                        "goal_version_id": goal.goal.version_id,
                        "pinned": ask.action.pinned,
                        "confirmation_required": True,
                    }
                await self._send(
                    send,
                    200,
                    {
                        "conversation_id": conversation_id,
                        "mode": "action",
                        "query": ask.message_text or ask.question,
                        "goal_id": ask.goal_id,
                        "proposed_action": proposed_action,
                    },
                )
                return
            actor_context = ""
            if self._actor is not None:
                assert self._object_reader is not None
                person = await asyncio.to_thread(
                    self._object_reader.get, principal.tenant_id, self._actor, principal
                )
                if person is None:
                    raise PermissionError("Ask actor is inaccessible")
                # A named actor becomes a State subject. Add that focus only when asked.
                if first_person_question(ask.question):
                    actor_context = (
                        "The authenticated person asking is "
                        f"{json.dumps(person.canonical_name)} (Object {self._actor}). "
                        "First-person references (I, me, my) refer to that person. "
                        "A question's premise is not proof of a recorded request to this person. "
                        "Distinguish an explicit assignment from an inferred responsibility or "
                        "a proposal made by this person.\n\n"
                    )
            message_context = ask.message_context
            if ask.work_id is not None:
                if self._work is None:
                    raise PermissionError("Work context is unavailable")
                try:
                    current_work = await asyncio.to_thread(self._work.read, principal, ask.work_id)
                except WorkNotFound as error:
                    raise PermissionError("Work context is unavailable") from error
                if ask.goal_id and current_work.request.goal_id != ask.goal_id:
                    raise ValueError("The selected work belongs to a different Goal")
                work_context = (
                    "Selected native work (read under current access; this context authorizes no action):\n"
                    + json.dumps(
                        {
                            "work_id": current_work.request.command_id,
                            "outcome": current_work.request.outcome[:700],
                            "status": current_work.status,
                            "version": current_work.version,
                            "waiting_for": current_work.wait.question[:700]
                            if current_work.wait
                            else None,
                        }
                    )
                )
                message_context = work_context + (
                    "\n\nQuoted context:\n" + message_context[:600] if message_context else ""
                )
            reading = None
            if ask.understanding_context is not None:
                if self._understanding_reader is None:
                    raise PermissionError("Understanding context is unavailable")
                reading = await asyncio.to_thread(
                    self._understanding_reader, principal, ask.understanding_context
                )
                message_context = (
                    "Selected authorized subject: "
                    + reading.subject_name
                    + (
                        ". Updates since " + reading.context.since.isoformat()
                        if reading.context.since
                        else ". All currently visible updates"
                    )
                    + ". The period filters updates to understanding, not business event time. "
                    + reading.coverage
                    + ("\nQuoted context: " + message_context if message_context else "")
                )
            workflow_authoring = getattr(self._conversation, "workflow_authoring", None)
            workflow_controls = ()
            if workflow_authoring is not None and (message_context or ask.message_text):
                workflow_controls = await asyncio.to_thread(
                    workflow_authoring.authorized_controls,
                    principal,
                    message_context or "",
                    ask.message_text,
                )
            question_request = QuestionRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                question_run_id=RunId(conversation_id),
                question=ask.question,
                user_message=ask.message_text,
                state_candidate_version_ids=(
                    tuple(e.entry_version_id for e in reading.entries)
                    if reading is not None
                    else ((ask.state_entry_version_id,) if ask.state_entry_version_id else ())
                ),
                context_owner_object_id=reading.owner_object_id if reading else None,
                context_evidence_ids=tuple(
                    dict.fromkeys(e for item in reading.entries for e in item.evidence_ids)
                )[:16]
                if reading
                else (),
                message_context=message_context,
                message_work_id=ask.work_id,
                message_work_available=self._work is not None,
                message_workflow_controls=workflow_controls,
                message_goal_version_id=ask.goal_version_id,
                actor_context=actor_context or None,
                actor_object_id=self._actor if actor_context else None,
                goal_id=ask.goal_id,
                # Actor orientation must not become a hard Evidence object filter:
                # questions about a named subject may have no binding to the asker.
                context_object_ids=(),
                config=(
                    self._question_config.model_copy(
                        update={
                            "product_question": True,
                            "prompt_version": "product-ask-v35-qualified-findings",
                        }
                    )
                    if self._question_config is not None
                    else SemanticExecutionConfig(
                        provider_id=self._answering.product_config.provider_id,
                        model_version=self._answering.product_config.model_version,
                        product_question=True,
                        prompt_version="product-ask-v35-qualified-findings",
                        bootstrap_max_characters=36_000,
                        search_max_results=24,
                        search_max_characters=16_000,
                        max_search_rounds=1,
                        max_questions_per_search=1,
                        max_protocol_corrections=1,
                        max_semantic_repairs=1,
                    )
                ),
            )
            store = self._answering.product_requests
            digest = hashlib.sha256(
                ask.model_copy(update={"request_id": None}).model_dump_json().encode()
            ).hexdigest()
            existing = None
            if store is not None and ask.request_id is not None:
                # The private request reader uses this exact absence contract;
                # source/Goal authorization is not performed or caught here.
                with suppress(PermissionError):
                    existing = await asyncio.to_thread(store.read, principal, conversation_id)
                if existing is not None:
                    if existing["body_digest"] != digest:
                        raise QuestionNotAnswered(
                            "Request ID already belongs to a different question"
                        )
                    question_request = QuestionRequest.model_validate_json(
                        json.dumps(existing["question_request"])
                    )
            if (
                existing is None
                and ask.goal_id is not None
                and self._question_context_reader is not None
            ):
                question_request = await asyncio.to_thread(
                    self._question_context_reader, question_request
                )
            if store is not None:
                snapshot = await asyncio.to_thread(
                    self._answering.freeze_product_request, question_request
                )
                question_request = question_request.model_copy(update={"snapshot": snapshot})
                row = await asyncio.to_thread(
                    store.submit, question_request, digest, ask.state_entry_version_id
                )
                if row["status"] in {"pending", "running"}:
                    task = self._start_request(
                        principal,
                        conversation_id,
                        work_id=ask.work_id,
                        context_owner_object_id=row["question_request"].get(
                            "context_owner_object_id"
                        ),
                    )
                    await asyncio.wait({task}, timeout=0.35)
                    row = await asyncio.to_thread(store.read, principal, conversation_id)
                    if task.done() and not task.cancelled():
                        task.result()
                await self._request_response(send, principal, row)
                return
            answer = await asyncio.to_thread(
                self._answering.ask_product,
                question_request,
                state_entry_version_id=ask.state_entry_version_id,
            )
            effects = (
                await asyncio.to_thread(self._conversation.apply, question_request, answer)
                if self._conversation is not None and question_request.user_message
                else None
            )
            await self._send(
                send,
                200,
                {
                    **(
                        {
                            "message_receipt": effects,
                            **{
                                k: effects[k]
                                for k in ("proposed_action", "visual_result")
                                if k in effects
                            },
                        }
                        if effects
                        else {}
                    ),
                    "conversation_id": conversation_id,
                    "mode": "quick_answer",
                    "query": ask.message_text or ask.question,
                    "answer": answer.rendered_text,
                    "segments": [segment.model_dump(mode="json") for segment in answer.segments],
                    "goal_id": answer.goal_id,
                    "replayed": answer.replayed,
                    "answer_origin": answer.answer_origin,
                    "matched_question": answer.matched_question,
                    "state_entry_version_id": answer.state_entry_version_id,
                    "coverage_statement": answer.coverage_statement,
                    "semantic_calls": answer.semantic_calls,
                    "searches": answer.searches,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
        except WorkConflict:
            await self._send(send, 409, {"error": "work_version_conflict"})
        except ValidationError:
            await self._send(send, 400, {"error": "invalid_ask_request"})
        except QuestionAnsweringError:
            await self._send(send, 422, {"error": "answer_unavailable"})
        except PermissionError:
            await self._send(send, 403, {"error": "navigation_denied"})
        except Exception:
            await self._send(send, 500, {"error": "ask_unavailable"})

    async def _events(self, send: Any, principal: PrincipalContext, row: dict[str, Any]) -> None:
        """Push only a final admitted response; disconnect never cancels durable work."""
        store = self._answering.product_requests
        assert store is not None
        try:
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [
                        (b"content-type", b"text/event-stream"),
                        (b"cache-control", b"no-store"),
                    ],
                }
            )
        except OSError:
            return
        try:
            while row["status"] in {"pending", "running"}:
                task = self._start_request(
                    principal,
                    row["request_id"],
                    work_id=row["question_request"].get("message_work_id"),
                    context_owner_object_id=row["question_request"].get("context_owner_object_id"),
                )
                await asyncio.wait({task}, timeout=15)
                row = await asyncio.to_thread(store.read, principal, row["request_id"])
                if task.done() and not task.cancelled():
                    task.result()
                if row["status"] in {"pending", "running"}:
                    try:
                        await send(
                            {
                                "type": "http.response.body",
                                "body": b": waiting\n\n",
                                "more_body": True,
                            }
                        )
                    except OSError:
                        return
                    if task.done():
                        await asyncio.sleep(0.25)
            messages = []

            async def capture(message: dict[str, Any]) -> None:
                messages.append(message)

            await self._request_response(capture, principal, row)
            body = messages[-1]["body"]
        except Exception:
            body = b'{"status":"failed","error":"answer_unavailable"}'
        try:
            await send({"type": "http.response.body", "body": b"data: " + body + b"\n\n"})
        except OSError:
            return

    def _start_request(
        self,
        principal: PrincipalContext,
        request_id: str,
        *,
        work_id: str | None = None,
        context_owner_object_id: str | None = None,
    ) -> asyncio.Task[Any]:
        store = self._answering.product_requests
        assert store is not None
        key = str(principal.tenant_id) + ":" + request_id
        task = self._tasks.get(key)
        if task is None or task.done():

            async def run() -> Any:
                async def authorize_selected_work() -> None:
                    if context_owner_object_id is not None:
                        await asyncio.to_thread(
                            self._authorize_understanding_receipt,
                            principal,
                            {
                                "question_request": {
                                    "context_owner_object_id": context_owner_object_id
                                }
                            },
                        )
                    if work_id is not None:
                        if self._work is None:
                            raise PermissionError("Work context is unavailable")
                        await asyncio.to_thread(self._work.read, principal, work_id)

                await authorize_selected_work()
                started = time.perf_counter()
                direct = await asyncio.to_thread(
                    store.run,
                    self._answering,
                    principal,
                    request_id,
                    lookup_only=True,
                    **(
                        {"finalize": self._conversation.apply}
                        if self._conversation is not None
                        else {}
                    ),
                )
                lookup_ms = (time.perf_counter() - started) * 1000
                if direct is not None:
                    logging.getLogger(__name__).info(
                        "ask_timing request=%s lookup_ms=%.3f queue_ms=0 origin=stored",
                        request_id,
                        lookup_ms,
                    )
                    return direct
                queued = time.perf_counter()
                async with self._run_slots:
                    await authorize_selected_work()
                    logging.getLogger(__name__).info(
                        "ask_timing request=%s lookup_ms=%.3f queue_ms=%.3f origin=generated",
                        request_id,
                        lookup_ms,
                        (time.perf_counter() - queued) * 1000,
                    )
                    return await asyncio.to_thread(
                        store.run,
                        self._answering,
                        principal,
                        request_id,
                        **(
                            {"finalize": self._conversation.apply}
                            if self._conversation is not None
                            else {}
                        ),
                    )

            task = asyncio.create_task(run())
            self._tasks[key] = task
            task.add_done_callback(
                lambda done: self._tasks.pop(key, None) if self._tasks.get(key) is done else None
            )
        return task

    def _authorize_understanding_receipt(
        self, principal: PrincipalContext, row: dict[str, Any]
    ) -> None:
        owner = row["question_request"].get("context_owner_object_id")
        if owner is not None and (
            ObjectId(owner) not in self._understanding_owners
            or self._object_reader is None
            or self._object_reader.get(principal.tenant_id, ObjectId(owner), principal) is None
        ):
            raise PermissionError("Saved understanding scope is no longer available")

    async def _request_response(
        self,
        send: Any,
        principal: PrincipalContext,
        row: dict[str, Any],
        *,
        fresh_answer: Any = None,
    ) -> None:
        await asyncio.to_thread(self._authorize_understanding_receipt, principal, row)
        store = self._answering.product_requests
        assert store is not None
        selected_work = None
        selected_work_id = (row.get("question_request") or {}).get("message_work_id")
        if selected_work_id is not None:
            if self._work is None:
                raise PermissionError("Work context is unavailable")
            try:
                selected_work = await asyncio.to_thread(
                    self._work.read, principal, selected_work_id
                )
            except WorkNotFound as error:
                raise PermissionError("Work context is unavailable") from error
        try:
            answer = await asyncio.to_thread(store.answer, self._answering, principal, row)
        except QuestionAnsweringError:
            # Historical reply signatures remain strict. Independently reauthorize only
            # the current operational receipt, never the unavailable prose or its sources.
            saved = row.get("message_receipt") or {}
            work_refs = {key: saved[key] for key in ("workflow", "work") if saved.get(key)}
            if selected_work is not None:
                # The server-issued selected identity is also an operational receipt.
                # It remains readable when the earlier answer's coverage has changed.
                work_refs.setdefault("work", selected_work.model_dump(mode="json"))
            if row["status"] != "completed" or not work_refs or self._conversation is None:
                raise
            effects = await asyncio.to_thread(self._conversation.read, principal, work_refs)
            if not effects.get("workflow") and not effects.get("work"):
                raise
            request = QuestionRequest.model_validate_json(json.dumps(row["question_request"]))
            await self._send(
                send,
                200,
                {
                    "conversation_id": row["request_id"],
                    "status": "completed",
                    "mode": "quick_answer",
                    "query": request.user_message or request.question,
                    "goal_id": request.goal_id,
                    "answer": "",
                    "segments": [],
                    "saved_reply_unavailable": True,
                    **({"message_work_id": selected_work_id} if selected_work is not None else {}),
                    "coverage_statement": (
                        "The saved reply is unavailable. Current work is shown below."
                    ),
                    "message_receipt": {
                        **effects,
                        "action_message": (
                            "The saved reply is unavailable. This work was read from its "
                            "current native receipt."
                        ),
                    },
                },
            )
            return
        request = QuestionRequest.model_validate_json(json.dumps(row["question_request"]))
        payload = {
            "conversation_id": row["request_id"],
            "status": row["status"],
            "mode": "quick_answer",
            "query": request.user_message or request.question,
            "goal_id": request.goal_id,
            **({"message_work_id": selected_work_id} if selected_work is not None else {}),
        }
        if answer is not None:
            segments, rendered = answer.segments, answer.rendered_text
            if answer.state_entry_version_id is None:
                # Reauthorization above checks the original signed answer. Format only
                # this API projection, retaining historical rows, hashes and citations.
                clean = tuple(
                    s.model_copy(
                        update={
                            "text": strip_citations(
                                s.text,
                                issued_references=tuple(c.handle.token for c in s.citations),
                            )
                        }
                    )
                    for s in segments
                )
                if clean != segments:
                    segments = clean
                    rendered = "\n".join(
                        [
                            *(
                                s.text + "".join(render_citation(c) for c in s.citations)
                                for s in segments
                            ),
                            answer.coverage_statement,
                        ]
                    )
            payload.update(
                {
                    "answer": rendered,
                    "segments": [s.model_dump(mode="json") for s in segments],
                    "coverage_statement": answer.coverage_statement,
                    "matched_question": answer.matched_question,
                    "state_entry_version_id": answer.state_entry_version_id,
                    "answer_origin": answer.answer_origin
                    or ("synthesis" if row["release_receipt"] is not None else None),
                    "semantic_calls": answer.semantic_calls,
                    "searches": answer.searches,
                    "replayed": answer.replayed,
                    "elapsed_ms": row["elapsed_ms"],
                }
            )
        if request.user_message is not None and answer is not None:
            payload["answer_as_of"] = answer.snapshot.frozen_at.isoformat()
        if row.get("message_receipt") and self._conversation is not None:
            effects = await asyncio.to_thread(
                self._conversation.read, principal, row["message_receipt"]
            )
            payload["message_receipt"] = effects
            payload.update(
                {k: effects[k] for k in ("proposed_action", "visual_result") if k in effects}
            )
        elif row["status"] == "failed":
            payload["error"] = "answer_unavailable"
        if selected_work is not None:
            effects = payload.setdefault("message_receipt", {})
            effects.setdefault("work", selected_work.model_dump(mode="json"))
        await self._send(send, 202 if row["status"] in {"pending", "running"} else 200, payload)

    @staticmethod
    async def _body(receive: Callable[[], Awaitable[dict[str, Any]]]) -> bytes | None:
        body = bytearray()
        while True:
            message = await receive()
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > _MAX_BODY_BYTES:
                return None
            body.extend(chunk)
            if not message.get("more_body", False):
                return bytes(body)

    @staticmethod
    async def _send(
        send: Callable[[dict[str, Any]], Awaitable[None]], status: int, payload: Any
    ) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json; charset=utf-8"),
                    (b"content-length", str(len(body)).encode()),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


__all__ = ["ProductAskAction", "ProductAskHttpApp", "ProductAskRequest"]
