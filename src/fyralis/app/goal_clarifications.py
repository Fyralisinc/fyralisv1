"""Authenticated factual replies become original source events, never Goal mutations."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any, cast

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.answering import PostgresGoalGapStore, QuestionAnsweringService
from fyralis.app.goal_declarations import GoalDeclarationAuthorizer, GoalDeclarationGrant
from fyralis.app.goal_gap_inquiries import read_inquiry_admission
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceCommandConflict,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    PrincipalContext,
    RunId,
    SourceInstanceId,
    SystemClock,
)
from fyralis.objects import (
    AddSourceReferenceRequest,
    ObjectKind,
    ObjectRegistry,
    SourceReferenceInput,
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
                objects = ObjectRegistry(connect, EvidenceLedger(connect), clock=self._clock)
                actor = objects.get(principal.tenant_id, grant.actor_object_id, principal)
                if actor is None or actor.kind != ObjectKind.PERSON:
                    raise GoalClarificationDenied("Clarification requires an authenticated Person")
                if connection.execute(
                    "SELECT 1 FROM unnest(%s::text[]) AS selected(object_id) "
                    "WHERE NOT objects.identity_visible(%s,selected.object_id,'',%s) LIMIT 1",
                    (
                        list({*assessment.released.receipt.object_ids, actor.object_id}),
                        str(principal.tenant_id),
                        sorted(principal.compartments),
                    ),
                ).fetchone():
                    raise GoalClarificationDenied(
                        "Named-document identity access cannot be preserved"
                    )
                snapshot = assessment.released.answer.snapshot
                # A normal Evidence AccessLabel cannot encode named-document grants. Check
                # representability under the same groups without a named-principal exception.
                if connection.execute(
                    "SELECT 1 FROM unnest(%s::text[]) AS source(evidence_id) WHERE NOT ("
                    "evidence.document_evidence_visible_at(%s,source.evidence_id,'',%s,%s,%s) AND "
                    "evidence.current_document_evidence_visible(%s,source.evidence_id,'',%s)) "
                    "LIMIT 1",
                    (
                        list(assessment.released.receipt.evidence_ids),
                        str(principal.tenant_id),
                        sorted(principal.compartments),
                        snapshot.document_catalog_version,
                        snapshot.document_entitlement_version,
                        str(principal.tenant_id),
                        sorted(principal.compartments),
                    ),
                ).fetchone():
                    raise GoalClarificationDenied(
                        "Named-document access cannot be preserved by a clarification source"
                    )
                source = SourceInstanceId("fyralis:human-goal-clarifications:v1")
                ledger = EvidenceLedger(connect, clock=self._clock)
                ledger.register_source(
                    SourceDescriptor(
                        tenant_id=principal.tenant_id,
                        source_instance_id=source,
                        descriptor_version=1,
                        source_type="human_goal_clarification",
                        semantic_role="human factual response",
                        authority_notes=(
                            "Authenticated human response; a source claim, "
                            "not verified truth or revised intent."
                        ),
                        freshness_notes="Immutable reply tied to one assessment and Goal version.",
                        revision_capability=RevisionCapability.IMMUTABLE_EVENT,
                    )
                )
                objects.add_source_reference(
                    AddSourceReferenceRequest(
                        tenant_id=principal.tenant_id,
                        object_id=actor.object_id,
                        source_reference=SourceReferenceInput(
                            source_instance_id=source,
                            namespace="author",
                            value="person-object:" + str(actor.object_id),
                        ),
                    ),
                    command + ":author",
                )
                candidate = EvidenceCandidate(
                    tenant_id=principal.tenant_id,
                    source_instance_id=source,
                    source_item_key=command,
                    revision_key="response-v1",
                    kind=EvidenceKind.EVENT,
                    content=request.response_text,
                    author_locator="person-object:" + str(actor.object_id),
                    source_locator="fyralis://goal-clarifications/" + command,
                    access=AccessLabel(
                        tenant_id=principal.tenant_id,
                        required_compartments=principal.compartments | grant.required_compartments,
                    ),
                    attributes=(
                        ("clarification_request_digest", goal_digest(request)),
                        ("authenticated_principal_id", str(principal.principal_id)),
                        ("actor_object_id", str(actor.object_id)),
                        ("goal_id", goal.goal_id),
                        ("goal_version_id", request.goal_version_id),
                        ("assessment_id", request.assessment_id),
                        ("question_id", request.question_id),
                        ("response_kind", "factual_clarification_not_goal_revision"),
                    ),
                )
                appended = ledger.append_for_identity(candidate, command)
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
