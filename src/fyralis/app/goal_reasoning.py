"""Drive existing Goal publications inside an already active model conversation.

No new provider, store or publication authority. Each nested question retains its own native
journal, correction allowance, input closure and Goal/assessment publication fences.
"""

from collections.abc import Callable, Generator
from contextlib import ExitStack, suppress
from typing import Any, cast

from fyralis.answering import (
    GoalNextResolveRequest,
    GoalNextRun,
    QuestionAnsweringService,
    QuestionNotAnswered,
    QuestionRequest,
    ReleasedQuestionAnswer,
)
from fyralis.app.goal_gaps import GoalGapService, GoalGapStatus
from fyralis.app.goal_next import GoalNextService
from fyralis.foundation import FyralisError, PrincipalContext
from fyralis.retrieval import ContextEvidence
from fyralis.semantic_loop import (
    LearningRunInput,
    SemanticConversation,
    SemanticConversationTurn,
    SemanticLoop,
    SemanticTurnResponse,
)


class GoalReasoningSession:
    def __init__(
        self,
        answering: QuestionAnsweringService,
        loop: SemanticLoop,
        steps: Generator[QuestionRequest, ReleasedQuestionAnswer, Any],
        *,
        deferred: bool = False,
        principal: PrincipalContext | None = None,
    ) -> None:
        self._answering, self._loop, self._steps = answering, loop, steps
        self._stack = ExitStack()
        self._answer_steps: Any = None
        self._conversation: SemanticConversation | None = None
        self.turn: SemanticConversationTurn | None = None
        self.result: Any = None
        self.principal = principal
        self.started = False
        self.before_start: Callable[[], LearningRunInput] | None = None
        self.learning_run_inputs: tuple[LearningRunInput, ...] = ()
        self.completed = False
        self.dispatched = False
        if not deferred:
            self.start()

    def start(self) -> None:
        if self.started:
            return
        if self.before_start is not None:
            self.learning_run_inputs = (self.before_start(),)
        self.started = True
        try:
            self._advance()
        except Exception as error:
            self.fail(error)
            raise

    def _advance(self, released: ReleasedQuestionAnswer | None = None) -> None:
        while True:
            try:
                question = next(self._steps) if released is None else self._steps.send(released)
            except StopIteration as done:
                self.completed, self.result, self.turn = True, done.value, None
                return
            if self.principal is not None and self.principal != question.principal:
                raise PermissionError("A native reasoning session cannot cross principal scopes")
            self.principal = question.principal
            self._answer_steps = self._answering.answer_steps(question)
            request = next(self._answer_steps)
            self._conversation = self._stack.enter_context(self._loop.conversation(request))
            if self._conversation.turn is not None:
                self.turn = self._conversation.turn
                return
            released = self._release()

    def _release(self) -> ReleasedQuestionAnswer:
        assert self._conversation is not None and self._conversation.outcome is not None
        try:
            self._answer_steps.send(self._conversation.outcome)
        except StopIteration as done:
            released = cast(ReleasedQuestionAnswer, done.value)
        else:
            raise RuntimeError("A Goal question must have exactly one native semantic execution")
        self._stack.close()
        return released

    def accept(self, response: SemanticTurnResponse) -> None:
        if self._conversation is None or self.completed:
            raise ValueError("No pending Goal reasoning turn")
        try:
            self._conversation.accept(response)
            if self._conversation.turn is None:
                self._advance(self._release())
            else:
                self.turn = self._conversation.turn
        except Exception as error:
            self.fail(error)
            raise

    def authorize_original(self, item: ContextEvidence) -> None:
        if self.principal is None or self.turn is None:
            raise PermissionError("No active Goal principal")
        try:
            self._answering.reauthorize_original(
                self.principal, self.turn.current_turn().context, item
            )
        except (QuestionNotAnswered, FyralisError) as error:
            raise ValueError(str(error)) from error

    def fail(self, error: Exception) -> None:
        # Let the existing services persist failure/indeterminate status. Never restart inference.
        try:
            if self._conversation is not None and self._conversation.outcome is None:
                with suppress(Exception):
                    self._conversation.fail(error)
            self._steps.throw(error)
        except (Exception, StopIteration):
            pass
        finally:
            self.turn = None
            self.close()

    def close(self) -> None:
        self._stack.close()
        if self._answer_steps is not None:
            self._answer_steps.close()
        self._steps.close()


def goal_update_steps(
    gaps: GoalGapService,
    next_service: GoalNextService,
    principal: PrincipalContext,
    refresh_ids: tuple[str, ...],
    *,
    learning_inputs: Callable[[], tuple[LearningRunInput, ...]] = lambda: (),
) -> Generator[QuestionRequest, ReleasedQuestionAnswer, list[dict[str, Any]]]:
    results = []
    for refresh_id in refresh_ids:
        gap = yield from gaps.refresh_steps(
            principal, refresh_id, learning_run_inputs=learning_inputs()
        )
        item = {"gap": gap.model_dump(mode="json")}
        if gap.status == "completed":
            current = gaps.get(principal, gap.goal_id, include_connections=False)
            if current.goal.standing == "declared" and next_service.authorized(
                principal, current.goal
            ):
                assert current.current_gap.assessment_id is not None
                command = GoalNextResolveRequest(
                    command_id="automatic:" + str(current.current_gap.assessment_id),
                    expected_goal_version_id=current.goal.version_id,
                    expected_gap_assessment_id=current.current_gap.assessment_id,
                )
                result = yield from next_service.resolve_steps(principal, gap.goal_id, command)
                item["next"] = result.model_dump(mode="json")
        results.append(item)
    return results


class GoalReasoningCoordinator:
    """Same conversation for related understanding, Gap and Next; native writers stay separate."""

    def __init__(
        self,
        model: Any,
        answering: QuestionAnsweringService,
        loop: SemanticLoop,
        gaps: GoalGapService,
        next_service: GoalNextService,
    ) -> None:
        self._model, self._answering, self._loop = model, answering, loop
        self._gaps, self._next = gaps, next_service

    def pending(
        self,
        principal: PrincipalContext,
        *,
        limit: int = 1,
        goal_ids: tuple[str, ...] = (),
    ) -> GoalReasoningSession:
        refreshes = (
            () if limit == 0
            else self._gaps.pending_refresh_ids(principal, limit=limit, goal_ids=goal_ids)
        )
        commands = self._next.pending_commands(
            principal, limit=max(0, limit - len(refreshes)), goal_ids=goal_ids
        )

        def steps() -> Generator[QuestionRequest, ReleasedQuestionAnswer, Any]:
            results = yield from goal_update_steps(
                self._gaps,
                self._next,
                principal,
                refreshes,
                learning_inputs=lambda: session.learning_run_inputs,
            )
            for goal_id, command in commands:
                result = yield from self._next.resolve_steps(
                    principal,
                    goal_id,
                    command,
                    learning_run_inputs=session.learning_run_inputs,
                )
                results.append({"next": result.model_dump(mode="json")})
            return results

        session = GoalReasoningSession(
            self._answering,
            self._loop,
            steps(),
            deferred=bool(refreshes or commands),
            principal=principal,
        )
        return session

    def run_session(self, session: GoalReasoningSession) -> Any:
        try:
            if not session.completed:
                session.dispatched = True
                self._model.run_goal_reasoning_with_tools(session)
            if not session.completed:
                raise ValueError("Goal reasoning ended with unpublished native work")
            return session.result
        except Exception as error:
            session.fail(error)
            raise
        finally:
            session.close()

    def run_cycle(
        self,
        worker: Any,
        principal: PrincipalContext,
        *,
        limit: int = 1,
        goal_ids: tuple[str, ...] = (),
        **options: Any,
    ) -> dict[str, Any]:
        session = self.pending(principal, limit=limit, goal_ids=goal_ids)
        try:
            result = worker.run_once(
                principal,
                **options,
                **({} if session.completed else {"goal_reasoning": session}),
            )
            # Research may be not due or durably paused; Goal maintenance remains independent.
            # Never dispatch another call after an attempted combined conversation fails.
            if not session.completed and not session.dispatched:
                # A fresh Goal-only conversation cannot see the interrupted research's context.
                session.before_start = None
                self.run_session(session)
            if not session.completed:
                result["status"] = "needs_attention"
            result["goal_reasoning"] = {
                "completed": session.completed,
                "results": session.result,
            }
            return cast(dict[str, Any], result)
        except Exception as error:
            session.fail(error)
            raise
        finally:
            session.close()

    def refresh(self, principal: PrincipalContext, refresh_id: str) -> GoalGapStatus:
        session = GoalReasoningSession(
            self._answering,
            self._loop,
            goal_update_steps(self._gaps, self._next, principal, (refresh_id,)),
        )
        return GoalGapStatus.model_validate(self.run_session(session)[0]["gap"])

    def resolve(
        self,
        principal: PrincipalContext,
        goal_id: str,
        command: GoalNextResolveRequest,
    ) -> GoalNextRun:
        session = GoalReasoningSession(
            self._answering,
            self._loop,
            self._next.resolve_steps(principal, goal_id, command),
        )
        return cast(GoalNextRun, self.run_session(session))
