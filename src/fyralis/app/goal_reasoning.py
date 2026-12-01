"""Drive existing Goal publications inside an already active model conversation.

No new provider, store or publication authority. Each nested question retains its own native
journal, correction allowance, input closure and Goal/assessment publication fences.
"""

from collections.abc import Callable, Generator
from contextlib import ExitStack
from time import monotonic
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
from fyralis.foundation import (
    EvidenceId,
    FyralisError,
    HandleKind,
    ObjectId,
    PrincipalContext,
    RunHandle,
)
from fyralis.retrieval import ContextEvidence, ContextObject, make_run_handle
from fyralis.semantic_loop import (
    LearningRunInput,
    SemanticConversation,
    SemanticConversationTurn,
    SemanticLoop,
    SemanticRunRequest,
    SemanticTurnResponse,
)

type QuestionPreparer = Callable[[QuestionRequest], None]
type GoalSteps = Generator[QuestionRequest, ReleasedQuestionAnswer, Any]


class GoalReasoningSession:
    def __init__(
        self,
        answering: QuestionAnsweringService,
        loop: SemanticLoop,
        steps: GoalSteps | Callable[[QuestionPreparer], GoalSteps],
        *,
        deferred: bool = False,
        principal: PrincipalContext | None = None,
    ) -> None:
        self._answering, self._loop = answering, loop
        self._stack = ExitStack()
        self._answer_steps: Any = None
        self._prepared_question: QuestionRequest | None = None
        self._prepared_request: SemanticRunRequest | None = None
        self._conversation: SemanticConversation | None = None
        self.turn: SemanticConversationTurn | None = None
        self.result: Any = None
        self.principal = principal
        self.started = False
        self.started_at: float | None = None
        self.before_start: Callable[[], LearningRunInput | None] | None = None
        self.learning_run_inputs: tuple[LearningRunInput, ...] = ()
        self.completed = False
        self.dispatched = False
        self.deferred: dict[str, Any] | None = None
        self._steps = steps(self._prepare_question) if callable(steps) else steps
        if not deferred:
            self.start()

    def start(self) -> None:
        if self.started:
            return
        if self.started_at is None:
            self.started_at = monotonic()
        if self.before_start is not None:
            reference = self.before_start()
            if self.deferred is not None:
                # The shared conversation is sealed, but no Goal question was started.
                # A durable resource checkpoint is host work, not a model repair.
                self.started = True
                return
            if reference is None:
                raise ValueError("Shared Goal reasoning requires a sealed Learning input")
            self.learning_run_inputs = (reference,)
        self.started = True
        try:
            self._advance()
        except BaseException as error:
            self.fail(error)
            raise

    def defer_learning(
        self,
        *,
        status: str,
        learning_run_id: str,
        pending_seed_ids: tuple[str, ...],
    ) -> None:
        """Leave native Goal work pending without importing unfinished model context."""
        if self.started or self.completed or self.turn is not None or self.learning_run_inputs:
            raise ValueError("Only an unstarted Goal session can defer pending Learning")
        if status != "budget_paused" or not pending_seed_ids:
            raise ValueError("Goal deferral requires an explicit Learning budget checkpoint")
        self._prepared_question, self._prepared_request = None, None
        self.deferred = {
            "status": "deferred",
            "reason": "shared_learning_" + status,
            "learning_run_id": learning_run_id,
            "learning_status": status,
            "pending_seed_ids": list(pending_seed_ids),
        }

    def _prepare_question(self, question: QuestionRequest) -> None:
        """Prepare one native question synchronously; never open its conversation here."""
        if self._prepared_question is not None or self._prepared_request is not None:
            raise RuntimeError("A prepared Goal question must be consumed exactly once")
        if self.principal is not None and self.principal != question.principal:
            raise PermissionError("A native reasoning session cannot cross principal scopes")
        self._answer_steps = self._answering.answer_steps(question)
        request = next(self._answer_steps)
        self._prepared_question, self._prepared_request = question, request

    def _advance(self, released: ReleasedQuestionAnswer | None = None) -> None:
        while True:
            try:
                question = next(self._steps) if released is None else self._steps.send(released)
            except StopIteration as done:
                if self._prepared_question is not None or self._prepared_request is not None:
                    raise RuntimeError(
                        "Prepared Goal question was not yielded by its workflow"
                    ) from None
                self.completed, self.result, self.turn = True, done.value, None
                return
            if self.principal is not None and self.principal != question.principal:
                raise PermissionError("A native reasoning session cannot cross principal scopes")
            self.principal = question.principal
            if self._prepared_question is None:
                self._prepare_question(question)
            if self._prepared_question != question or self._prepared_request is None:
                raise RuntimeError("Prepared Goal question does not match its native handoff")
            request = self._prepared_request
            self._prepared_question, self._prepared_request = None, None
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
        except BaseException as error:
            self.fail(error)
            raise

    def authorize_original(self, item: ContextEvidence) -> EvidenceId:
        if self.principal is None or self.turn is None:
            raise PermissionError("No active Goal principal")
        try:
            return self._answering.reauthorize_original(
                self.principal, self.turn.request.context, item
            )
        except (QuestionNotAnswered, FyralisError) as error:
            raise ValueError(str(error)) from error

    def authorize_objects(self, items: tuple[ContextObject, ...]) -> dict[str, ObjectId]:
        if self.principal is None or self.turn is None:
            raise PermissionError("No active Goal principal")
        try:
            return self._answering.reauthorize_objects(
                self.principal, self.turn.request.context, items
            )
        except (QuestionNotAnswered, FyralisError) as error:
            raise ValueError(str(error)) from error

    def object_reference(self, object_id: ObjectId) -> RunHandle:
        """Issue current-scope identity spelling, without granting eligibility or access."""
        if self.principal is None or self.turn is None:
            raise PermissionError("No active Goal principal")
        return make_run_handle(
            self.principal.tenant_id,
            self.turn.request.context.snapshot,
            HandleKind.OBJECT,
            str(object_id),
        )

    def acquire_original(self, evidence_id: EvidenceId) -> RunHandle:
        """Reissue a session-known original through this question's native exact reader.

        The provider retains only canonical identities from its actually authorized reads.
        This spelling grants nothing: the executor checks current source/document rights,
        frozen cutoff and native budgets, then journals the newly acquired input normally.
        """
        if self.principal is None or self.turn is None:
            raise PermissionError("No active Goal principal")
        handle = make_run_handle(
            self.principal.tenant_id,
            self.turn.request.context.snapshot,
            HandleKind.EVIDENCE,
            str(evidence_id),
        )
        reader = self.turn.reacquire_evidence
        if reader is None:
            raise ValueError("No native exact reader for this Goal question")
        try:
            reader(evidence_id)
        except (QuestionNotAnswered, FyralisError) as error:
            raise ValueError(str(error)) from error
        return handle

    def fail(self, error: BaseException) -> None:
        self._prepared_question, self._prepared_request = None, None
        # Preserve native recovery ownership and the primary failure even if its receipt fails.
        if self._conversation is not None and self._conversation.outcome is None:
            try:
                self._conversation.fail(error)
            except BaseException as secondary:
                if secondary is not error:
                    error.add_note(
                        "Goal conversation failure receipt also failed: " + type(secondary).__name__
                    )
        try:
            self._steps.throw(error)
        except StopIteration:
            pass
        except BaseException as secondary:
            if secondary is not error:
                error.add_note("Goal failure receipt also failed: " + type(secondary).__name__)
        finally:
            self.turn = None
            self.close(error=error)

    def close(self, *, error: BaseException | None = None) -> None:
        self._prepared_question, self._prepared_request = None, None
        primary = error
        actions = [self._stack.close]
        if self._answer_steps is not None:
            actions.append(self._answer_steps.close)
        actions.append(self._steps.close)
        for action in actions:
            try:
                action()
            except BaseException as secondary:
                if primary is None:
                    primary = secondary
                elif secondary is not primary:
                    primary.add_note("Goal cleanup also failed: " + type(secondary).__name__)
        if error is None and primary is not None:
            raise primary


def goal_update_steps(
    gaps: GoalGapService,
    next_service: GoalNextService,
    principal: PrincipalContext,
    refresh_ids: tuple[str, ...],
    *,
    learning_inputs: Callable[[], tuple[LearningRunInput, ...]] = lambda: (),
    prepare_question: QuestionPreparer | None = None,
) -> Generator[QuestionRequest, ReleasedQuestionAnswer, list[dict[str, Any]]]:
    results = []
    for refresh_id in refresh_ids:
        gap = yield from gaps.refresh_steps(
            principal, refresh_id, learning_run_inputs=learning_inputs()
        )
        item = {"gap": gap.model_dump(mode="json")}
        if gap.status == "completed":
            # Only standing/authority chooses whether to propose Next. Its ordinary
            # preparation below owns the complete current Gap/feedback check.
            goal, _, _ = gaps._current_goal(principal, gap.goal_id)
            if goal.standing == "declared" and next_service.authorized(principal, goal):
                assert gap.assessment_id is not None
                command = GoalNextResolveRequest(
                    command_id="automatic:" + str(gap.assessment_id),
                    expected_goal_version_id=goal.version_id,
                    expected_gap_assessment_id=gap.assessment_id,
                )
                result = yield from next_service.resolve_steps(
                    principal,
                    gap.goal_id,
                    command,
                    learning_run_inputs=learning_inputs(),
                    prepare_question=prepare_question,
                )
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
            ()
            if limit == 0
            else self._gaps.pending_refresh_ids(principal, limit=limit, goal_ids=goal_ids)
        )
        commands = self._next.pending_commands(
            principal, limit=max(0, limit - len(refreshes)), goal_ids=goal_ids
        )

        def steps(prepare_question: QuestionPreparer) -> GoalSteps:
            results = yield from goal_update_steps(
                self._gaps,
                self._next,
                principal,
                refreshes,
                learning_inputs=lambda: session.learning_run_inputs,
                prepare_question=prepare_question,
            )
            for goal_id, command in commands:
                result = yield from self._next.resolve_steps(
                    principal,
                    goal_id,
                    command,
                    learning_run_inputs=session.learning_run_inputs,
                    prepare_question=prepare_question,
                )
                results.append({"next": result.model_dump(mode="json")})
            return results

        session = GoalReasoningSession(
            self._answering,
            self._loop,
            steps,
            deferred=bool(refreshes or commands),
            principal=principal,
        )
        return session

    def run_session(self, session: GoalReasoningSession) -> Any:
        primary_error: BaseException | None = None
        try:
            if session.deferred is not None:
                raise ValueError("Deferred shared Goal work requires a fresh independent session")
            if not session.completed:
                session.dispatched = True
                from fyralis.providers.pursuit_dispatch import model_call

                model_call(lambda: self._model.run_goal_reasoning_with_tools(session))
            if not session.completed:
                raise ValueError("Goal reasoning ended with unpublished native work")
            return session.result
        except BaseException as error:
            primary_error = error
            session.fail(error)
            raise
        finally:
            session.close(error=primary_error)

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
        primary_error: BaseException | None = None
        try:
            result = worker.run_once(
                principal,
                **options,
                **({} if session.completed else {"goal_reasoning": session}),
            )
            # Research may be not due or durably paused; Goal maintenance remains independent.
            # Never dispatch another call after an attempted combined conversation fails.
            if not session.completed and not session.dispatched and session.deferred is None:
                # A fresh Goal-only conversation cannot see the interrupted research's context.
                session.before_start = None
                self.run_session(session)
            if not session.completed and session.deferred is None:
                result["status"] = "needs_attention"
            result["goal_reasoning"] = {
                "completed": session.completed,
                "results": session.result,
                **({"deferred": session.deferred} if session.deferred is not None else {}),
            }
            return cast(dict[str, Any], result)
        except BaseException as error:
            primary_error = error
            session.fail(error)
            raise
        finally:
            session.close(error=primary_error)

    def refresh(self, principal: PrincipalContext, refresh_id: str) -> GoalGapStatus:
        session = GoalReasoningSession(
            self._answering,
            self._loop,
            lambda prepare_question: goal_update_steps(
                self._gaps,
                self._next,
                principal,
                (refresh_id,),
                prepare_question=prepare_question,
            ),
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
            lambda prepare_question: self._next.resolve_steps(
                principal, goal_id, command, prepare_question=prepare_question
            ),
        )
        return cast(GoalNextRun, self.run_session(session))
