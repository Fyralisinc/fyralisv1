"""Authenticated factual replies become original source events, never Goal mutations."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any, cast

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.answering import PostgresGoalGapStore, QuestionAnsweringService
from fyralis.app.goal_declarations import GoalDeclarationAuthorizer, GoalDeclarationGrant
from fyralis.app.goal_gap_inquiries import read_inquiry_admission
from fyralis.app.human_goal_evidence import append_goal_report
from fyralis.evidence import (
    EvidenceCommandConflict,
)
from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    PrincipalContext,
    RunId,
    SystemClock,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
from fyralis.semantic_loop import PostgresGoalStore, goal_digest

GoalClarificationAuthorizer = GoalDeclarationAuthorizer


class HumanGoalClarificationRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    assessment_id: Annotated[str, Field(min_length=1)]
    goal_version_id: Annotated[str, Field(min_length=1)]
    question_id: Annotated[str, Field(min_length=1)]
    response_text: Annotated[str, Field(min_length=1, max_length=20_000)]

    @model_validator(mode="after")
    def meaningful(self) -> "HumanGoalClarificationRequest":
        if not self.command_id.strip() or not self.response_text.strip():
            raise ValueError("Clarification response and command ID must not be blank")
        return self


class GoalClarificationReceipt(Contract):
    evidence_id: EvidenceId
    goal_id: str
    goal_version_id: str
    assessment_id: str
    question_id: str
    replayed: bool = False


class GoalClarificationDenied(PermissionError):
    pass


class GoalClarificationConflict(ValueError):
    pass


class GoalClarificationService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        answering: QuestionAnsweringService,
        store: PostgresGoalGapStore,
        authorizer: GoalDeclarationAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._answering, self._store = connect, answering, store
        self._authorizer, self._clock = authorizer, clock or SystemClock()

    def _grant(self, principal: PrincipalContext, owner: Any) -> GoalDeclarationGrant:
        grant = None if self._authorizer is None else self._authorizer(principal, owner)
        if grant is None or not grant.required_compartments <= principal.compartments:
            raise GoalClarificationDenied("Clarification is not authorized")
        return grant

    def submit(
        self,
        principal: PrincipalContext,
        request: HumanGoalClarificationRequest,
        *,
        expected_goal_id: str | None = None,
    ) -> GoalClarificationReceipt:
        command = (
            "goal-clarification:"
            + goal_digest(
                [
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    request.command_id,
                ]
            )[:32]
        )
        with self._connect() as connection:
            replay = (
                connection.execute(
                    "SELECT 1 FROM evidence.append_receipts WHERE tenant_id=%s AND command_id=%s",
                    (str(principal.tenant_id), command),
                ).fetchone()
                is not None
            )
        assessment = self._store.get_assessment(principal, request.assessment_id)
        if (
            assessment is None
            or assessment.goal_version_id != request.goal_version_id
            or (expected_goal_id is not None and assessment.goal_id != expected_goal_id)
        ):
            raise GoalClarificationDenied("Assessment is absent or inaccessible")
        try:
            self._answering.reauthorize(
                principal, assessment.released, require_current_coverage=not replay
            )
        except Exception as error:
            raise GoalClarificationDenied("Assessment input is no longer authorized") from error
        links = read_inquiry_admission(self._connect, principal, assessment.assessment_id)
        if request.question_id not in {
            assessment.root_id,
            *(q.investigation_id for q in links.questions),
        }:
            raise GoalClarificationDenied("Question does not belong to the assessment")
        command = (
            "goal-clarification:"
            + goal_digest(
                [
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    request.command_id,
                ]
            )[:32]
        )
        try:
            with self._connect() as connection, connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

                @contextmanager
                def borrowed() -> Iterator[Connection[Any]]:
                    yield connection

                connect = cast(Any, borrowed)
                retrieval = PostgresRetrieval(connect, clock=self._clock)
                context = retrieval.bootstrap(
                    principal.tenant_id,
                    principal,
                    BootstrapRequest(
                        mode=BootstrapMode.ANSWER,
                        scope_id=RunId(command),
                        question="Authorize human reply to a selected Goal inquiry.",
                    ),
                    in_write_transaction=True,
                )
                goals = PostgresGoalStore(connect, clock=self._clock).load(
                    principal.tenant_id,
                    principal,
                    context.snapshot,
                    goal_ids=(assessment.goal_id,),
                )
                if len(goals.goals) != 1:
                    raise GoalClarificationDenied("Goal is absent or inaccessible")
                goal = goals.goals[0]
                grant = self._grant(principal, goal.owner_object_id)
                prior = connection.execute(
                    "SELECT 1 FROM evidence.append_receipts WHERE tenant_id=%s AND command_id=%s",
                    (str(principal.tenant_id), command),
                ).fetchone()
                if prior is None and (
                    goal.version_id != request.goal_version_id or goal.status != "active"
                ):
                    raise GoalClarificationConflict(
                        "Clarification requires the current active Goal version"
                    )
                appended = append_goal_report(
                    connect,
                    connection,
                    principal,
                    grant,
                    clock=self._clock,
                    kind="clarification",
                    command=command,
                    text=request.response_text,
                    evidence_ids=assessment.released.receipt.evidence_ids,
                    object_ids=assessment.released.receipt.object_ids,
                    snapshot=assessment.released.answer.snapshot,
                    attributes=(
                        ("clarification_request_digest", goal_digest(request)),
                        ("authenticated_principal_id", str(principal.principal_id)),
                        ("actor_object_id", str(grant.actor_object_id)),
                        ("goal_id", goal.goal_id),
                        ("goal_version_id", request.goal_version_id),
                        ("assessment_id", request.assessment_id),
                        ("question_id", request.question_id),
                        ("response_kind", "factual_clarification_not_goal_revision"),
                    ),
                )
                if self._grant(principal, goal.owner_object_id) != grant:
                    raise GoalClarificationDenied("Clarification permission changed")
                return GoalClarificationReceipt(
                    evidence_id=appended.evidence.evidence_id,
                    goal_id=assessment.goal_id,
                    goal_version_id=request.goal_version_id,
                    assessment_id=request.assessment_id,
                    question_id=request.question_id,
                    replayed=prior is not None,
                )
        except EvidenceCommandConflict as error:
            raise GoalClarificationConflict("Clarification command payload changed") from error

        except PermissionError as error:
            raise GoalClarificationDenied(str(error)) from error
