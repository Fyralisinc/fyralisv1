"""Transport-neutral Product Ask question submission and recovery."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from fyralis.answering import GroundedAnswer, QuestionAnsweringService, QuestionRequest
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, RunId
from fyralis.semantic_loop import SemanticExecutionConfig


class ProductQuestionCoordinator:
    """Own the one plain-question Product Ask contract used by every transport."""

    def __init__(self, answering: QuestionAnsweringService) -> None:
        self.answering = answering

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
        message_context: str | None = None,
        message_work_id: str | None = None,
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
            state_candidate_version_ids=(
                (state_entry_version_id,) if state_entry_version_id else ()
            ),
            message_context=message_context,
            message_work_id=message_work_id,
            message_goal_version_id=message_goal_version_id,
            actor_context=actor_context,
            actor_object_id=actor_object_id,
            goal_id=goal_id,
            # Actor orientation must not become a hard Evidence object filter.
            context_object_ids=(),
            context_evidence_ids=context_evidence_ids,
            config=SemanticExecutionConfig(
                provider_id=self.answering.product_config.provider_id,
                model_version=self.answering.product_config.model_version,
                product_question=True,
                prompt_version="product-ask-v25-recent-company-recall",
                bootstrap_max_characters=36_000,
                search_max_results=12,
                search_max_characters=8_000,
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
    ) -> dict[str, Any]:
        store = self.store
        if store is None:
            raise RuntimeError("Durable Product Ask requests are unavailable")
        snapshot = self.answering.freeze_product_request(request)
        frozen = request.model_copy(update={"snapshot": snapshot})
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
                finalize=finalize,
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
