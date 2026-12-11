"""Transport-neutral Product Ask question submission and recovery."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, cast

from fyralis.answering import (
    GroundedAnswer,
    QuestionAnsweringService,
    QuestionRequest,
    WorkspaceAskScope,
)
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.semantic_loop import (
    AssignmentQuestionContext,
    HumanReplyTarget,
    SemanticExecutionConfig,
    WorkflowControlBinding,
)

_PRODUCT_ASK_PROMPT = "product-ask-v37-answer-basis"


class ProductQuestionCoordinator:
    """Own the one plain-question Product Ask contract used by every transport."""

    def __init__(
        self, answering: QuestionAnsweringService, *, config: SemanticExecutionConfig | None = None
    ) -> None:
        self.answering = answering
        self._config = config

    @property
    def store(self) -> Any:
        return self.answering.product_requests

    def request(
        self,
        principal: PrincipalContext,
        *,
        request_id: str,
        question: str,
        user_message: str | None = None,
        state_entry_version_id: str | None = None,
        state_candidate_version_ids: tuple[str, ...] = (),
        context_owner_object_id: ObjectId | None = None,
        display_message: str | None = None,
        thread_id: str | None = None,
        parent_request_id: str | None = None,
        workspace_scope: WorkspaceAskScope | None = None,
        message_reply_target: HumanReplyTarget | None = None,
        message_work_available: bool = False,
        message_assignment: Literal["work", "pursue_goal", "assess_goal", "add_workflow"]
        | None = None,
        message_workflow_controls: tuple[WorkflowControlBinding, ...] = (),
        message_context: str | None = None,
        message_work_id: str | None = None,
        message_assignment_context: AssignmentQuestionContext | None = None,
        message_goal_version_id: str | None = None,
        actor_context: str | None = None,
        actor_object_id: ObjectId | None = None,
        goal_id: str | None = None,
        context_evidence_ids: tuple[EvidenceId, ...] = (),
    ) -> QuestionRequest:
        return QuestionRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            question_run_id=RunId(request_id),
            question=question,
            user_message=user_message,
            display_message=display_message,
            thread_id=thread_id,
            parent_request_id=parent_request_id,
            workspace_scope=workspace_scope,
            context_owner_object_id=context_owner_object_id,
            message_reply_target=message_reply_target,
            message_work_available=message_work_available,
            message_assignment=message_assignment,
            message_workflow_controls=message_workflow_controls,
            state_candidate_version_ids=(
                (state_entry_version_id,) if state_entry_version_id else state_candidate_version_ids
            ),
            message_context=message_context,
            message_work_id=message_work_id,
            message_assignment_context=message_assignment_context,
            message_goal_version_id=message_goal_version_id,
            actor_context=actor_context,
            actor_object_id=actor_object_id,
            goal_id=goal_id,
            # Actor orientation must not become a hard Evidence object filter.
            context_object_ids=(),
            context_evidence_ids=context_evidence_ids,
            config=self._config.model_copy(
                update={
                    "product_question": True,
                    "prompt_version": _PRODUCT_ASK_PROMPT,
                }
            )
            if self._config is not None
            else SemanticExecutionConfig(
                provider_id=self.answering.product_config.provider_id,
                model_version=self.answering.product_config.model_version,
                product_question=True,
                prompt_version=_PRODUCT_ASK_PROMPT,
                bootstrap_max_characters=36_000,
                search_max_results=24,
                search_max_characters=16_000,
                max_search_rounds=1,
                max_questions_per_search=1,
                max_protocol_corrections=1,
                max_semantic_repairs=1,
            ),
        )

    def submit(
        self,
        request: QuestionRequest,
        *,
        body_digest: str,
        state_entry_version_id: str | None = None,
        select_goal: Callable[[QuestionRequest], QuestionRequest] | None = None,
        routed_row: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        store = self.store
        if store is None:
            raise RuntimeError("Durable Product Ask requests are unavailable")
        snapshot = self.answering.freeze_product_request(request)
        frozen = request.model_copy(update={"snapshot": snapshot})
        if select_goal is not None:
            frozen = select_goal(frozen)
        if routed_row is not None:
            store.advance_ask_turn(
                request.principal,
                routed_row,
                request=frozen,
                status="pending",
                control=None,
                selected=state_entry_version_id,
            )
            return self.read(request.principal, str(request.question_run_id))
        return cast(dict[str, Any], store.submit(frozen, body_digest, state_entry_version_id))

    def read(self, principal: PrincipalContext, request_id: str) -> dict[str, Any]:
        store = self.store
        if store is None:
            raise RuntimeError("Durable Product Ask requests are unavailable")
        return cast(dict[str, Any], store.read(principal, request_id))

    def run(
        self,
        principal: PrincipalContext,
        request_id: str,
        *,
        lookup_only: bool = False,
        finalize: Callable[[QuestionRequest, GroundedAnswer], dict[str, Any]] | None = None,
        prepare_goal: Callable[[QuestionRequest], QuestionRequest] | None = None,
    ) -> GroundedAnswer | None:
        store = self.store
        if store is None:
            raise RuntimeError("Durable Product Ask requests are unavailable")
        return cast(
            GroundedAnswer | None,
            store.run(
                self.answering,
                principal,
                request_id,
                lookup_only=lookup_only,
                **({"finalize": finalize} if finalize is not None else {}),
                **({"prepare_goal": prepare_goal} if prepare_goal is not None else {}),
            ),
        )

    def answer(
        self,
        principal: PrincipalContext,
        row: dict[str, Any],
    ) -> GroundedAnswer | None:
        store = self.store
        if store is None:
            raise RuntimeError("Durable Product Ask requests are unavailable")
        return cast(GroundedAnswer | None, store.answer(self.answering, principal, row))


__all__ = ["ProductQuestionCoordinator"]
