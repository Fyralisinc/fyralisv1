"""Authenticated factual replies become original source events, never Goal mutations."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Any, Literal, cast

from psycopg import Connection
from psycopg.errors import SerializationFailure
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, model_validator

from fyralis.answering import (
    PostgresGoalGapStore,
    QuestionAnsweringService,
)
from fyralis.app.goal_declarations import GoalDeclarationAuthorizer, GoalDeclarationGrant
from fyralis.app.goal_gap_inquiries import read_inquiry_admission
from fyralis.app.goal_gaps import GoalGapService
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.evidence import (
    EvidenceCommandConflict,
    EvidenceLedger,
)
from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    RunId,
    SystemClock,
)
from fyralis.retrieval import PostgresRetrieval, make_run_handle
from fyralis.semantic_loop import PostgresGoalStore, PostgresInvestigationStore, goal_digest

GoalClarificationAuthorizer = GoalDeclarationAuthorizer


class HumanGoalClarificationRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    assessment_id: Annotated[str, Field(min_length=1)]
    goal_version_id: Annotated[str, Field(min_length=1)]
    question_id: Annotated[str, Field(min_length=1)]
    response_text: Annotated[str, Field(min_length=1, max_length=20_000)]
    request_key: Annotated[str, Field(min_length=1, max_length=300)] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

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


class HumanFeedbackOrigin(Contract):
    """Provenance supplied by a trusted input path, never by a feedback request."""

    channel: Literal["ask", "whatsapp"]
    locator: str | None = None
    received_at: AwareDatetime | None = None
    digest: str | None = None


class HumanFeedbackRequest(Contract):
    command_id: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=20_000)
    kind: Literal["update", "correction", "suggestion"] = "update"
    goal_id: str | None = Field(default=None, min_length=1, max_length=200)
    goal_version_id: str | None = Field(default=None, min_length=1, max_length=200)
    context: str | None = Field(default=None, max_length=4000)
    owner_object_id: ObjectId | None = None
    subject_object_ids: tuple[ObjectId, ...] = Field(default=(), max_length=8)
    occurred_at: datetime | None = None
    related_evidence_ids: tuple[EvidenceId, ...] = Field(default=(), max_length=16)
    investigation_id: str | None = Field(default=None, min_length=1, max_length=200)
    corrects_evidence_id: EvidenceId | None = None

    def request_digest(self) -> str:
        payload = self.model_dump(mode="json")
        additions = {
            key: payload.pop(key)
            for key in (
                "owner_object_id",
                "subject_object_ids",
                "occurred_at",
                "related_evidence_ids",
                "investigation_id",
                "corrects_evidence_id",
            )
        }
        if not any(additions.values()):
            return goal_digest(payload)
        return goal_digest({"version": 2, "request": payload, "context": additions})

    @model_validator(mode="after")
    def meaningful(self) -> "HumanFeedbackRequest":
        if not self.command_id.strip() or not self.text.strip():
            raise ValueError("Report and command ID must not be blank")
        if self.goal_version_id is not None and self.goal_id is None:
            raise ValueError("A Goal version requires a Goal")
        if self.occurred_at is not None and self.occurred_at.tzinfo is None:
            raise ValueError("Event time requires a timezone")
        if any(
            len(values) != len(set(values))
            for values in (self.subject_object_ids, self.related_evidence_ids)
        ):
            raise ValueError("Report references must be unique")
        if self.corrects_evidence_id is not None and self.kind != "correction":
            raise ValueError("An exact correction target requires correction kind")
        return self


class GoalClarificationService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        answering: QuestionAnsweringService,
        store: PostgresGoalGapStore,
        gaps: GoalGapService,
        authorizer: GoalDeclarationAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._answering, self._store = connect, answering, store
        self._gaps = gaps
        self._authorizer, self._clock = authorizer, clock or SystemClock()

    def _grant(self, principal: PrincipalContext, owner: Any) -> GoalDeclarationGrant:
        grant = None if self._authorizer is None else self._authorizer(principal, owner)
        if grant is None or not grant.required_compartments <= principal.compartments:
            raise GoalClarificationDenied("Clarification is not authorized")
        return grant

    def submit_feedback(
        self,
        principal: PrincipalContext,
        request: HumanFeedbackRequest,
        *,
        owner_object_ids: frozenset[ObjectId],
        origin: HumanFeedbackOrigin | None = None,
    ) -> dict[str, Any]:
        """Record an attributed claim/proposal without requiring an assessed Goal."""
        if not owner_object_ids:
            raise GoalClarificationDenied("Reporting is not authorized")
        command = (
            "human-feedback:"
            + goal_digest(
                [str(principal.tenant_id), str(principal.principal_id), request.command_id]
            )[:32]
        )
        request_digest = request.request_digest()
        if origin is not None and origin.locator is not None:
            request_digest = goal_digest(
                {"request": request_digest, "origin": origin.model_dump(mode="json")}
            )
        try:
            with self._connect() as connection, connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

                @contextmanager
                def borrowed() -> Iterator[Connection[Any]]:
                    yield connection

                connect = cast(Any, borrowed)
                retrieval = PostgresRetrieval(
                    connect, clock=self._clock, in_write_transaction=lambda: True
                )
                snapshot = retrieval.freeze_snapshot(principal.tenant_id, principal, RunId(command))
                prior = connection.execute(
                    "SELECT i.evidence_id,i.attributes FROM evidence.append_receipts r "
                    "JOIN evidence.items i USING(tenant_id,evidence_id) "
                    "WHERE r.tenant_id=%s AND r.command_id=%s",
                    (str(principal.tenant_id), command),
                ).fetchone()
                attributes = [
                    ("authenticated_principal_id", str(principal.principal_id)),
                    ("feedback_kind", request.kind),
                    ("feedback_request_digest", request_digest),
                ]
                if origin is not None:
                    attributes.append(("source_channel", origin.channel))
                    if origin.digest is not None:
                        attributes.append(("original_digest", origin.digest))
                if request.goal_id:
                    goals = (
                        PostgresGoalStore(connect)
                        .load(principal.tenant_id, principal, snapshot, goal_ids=(request.goal_id,))
                        .goals
                    )
                    if len(goals) != 1 or goals[0].owner_object_id not in owner_object_ids:
                        raise GoalClarificationDenied("Goal is absent or inaccessible")
                    goal = goals[0]
                    owner = goal.owner_object_id
                    if request.owner_object_id is not None and request.owner_object_id != owner:
                        raise GoalClarificationConflict(
                            "Selected reporting scope disagrees with the Goal"
                        )
                    grant = self._grant(principal, owner)
                    if not prior and request.goal_version_id != goal.version_id:
                        raise GoalClarificationConflict(
                            "Goal changed. Review its latest version and retry."
                        )
                    attributes.extend(
                        (
                            ("goal_id", goal.goal_id),
                            ("goal_version_id", request.goal_version_id or goal.version_id),
                        )
                    )
                    view = PostgresGoalGapStore(connect).get_view(principal, goal.version_id)
                    assessment = (
                        PostgresGoalGapStore(connect).get_assessment(
                            principal, view.latest_assessment_id
                        )
                        if view and view.latest_assessment_id
                        else None
                    )
                    if assessment:
                        attributes.extend(
                            (
                                ("assessment_id", assessment.assessment_id),
                                ("question_id", assessment.root_id),
                            )
                        )
                else:
                    if request.owner_object_id is None and len(owner_object_ids) != 1:
                        raise GoalClarificationConflict("Choose an authorized reporting scope")
                    owner = request.owner_object_id or next(iter(owner_object_ids))
                    if owner not in owner_object_ids:
                        raise GoalClarificationDenied("Reporting scope is not authorized")
                    grant = self._grant(principal, owner)
                from fyralis.objects import ObjectRegistry

                objects = ObjectRegistry(connect, EvidenceLedger(connect))
                if any(
                    objects.get(principal.tenant_id, obj, principal) is None
                    for obj in (owner, *request.subject_object_ids)
                ):
                    raise GoalClarificationDenied("Report subject is unavailable")
                references = tuple(
                    dict.fromkeys(
                        (
                            *request.related_evidence_ids,
                            *(
                                (request.corrects_evidence_id,)
                                if request.corrects_evidence_id
                                else ()
                            ),
                        )
                    )
                )
                originals = EvidenceLedger(connect).get_many(
                    principal.tenant_id, references, principal
                )
                if len(originals) != len(references):
                    raise GoalClarificationDenied("Related report source is unavailable")
                if request.corrects_evidence_id:
                    corrected = next(
                        i for i in originals if i.evidence_id == request.corrects_evidence_id
                    )
                    original = dict(corrected.candidate.attributes)
                    if (
                        str(corrected.candidate.source_instance_id) != "fyralis:human-feedback:v1"
                        or original.get("authenticated_principal_id") != str(principal.principal_id)
                        or original.get("owner_object_id") != str(owner)
                    ):
                        raise GoalClarificationDenied(
                            "Correction requires your original report in this scope"
                        )
                    if original.get("source_channel") == "whatsapp" and set(
                        request.subject_object_ids
                    ) != set(json.loads(original.get("subject_object_ids", "[]"))):
                        raise GoalClarificationConflict(
                            "Select the original invoice to correct this WhatsApp report."
                        )
                if request.investigation_id:
                    from fyralis.semantic_loop import PostgresInvestigationStore

                    inquiries = PostgresInvestigationStore(connect).read_current(
                        principal, (request.investigation_id,)
                    )
                    if not inquiries or inquiries[0].status == "unavailable":
                        raise GoalClarificationDenied("Related inquiry is unavailable")
                if prior:
                    saved = dict(prior[1])
                    if (
                        EvidenceLedger(connect).get(
                            principal.tenant_id, EvidenceId(prior[0]), principal
                        )
                        is None
                    ):
                        raise GoalClarificationDenied("Report is no longer accessible")
                    if saved.get("feedback_request_digest") != request_digest:
                        raise GoalClarificationConflict(
                            "Report command payload changed; submit a new report."
                        )
                    if saved.get("actor_object_id") != str(grant.actor_object_id):
                        raise GoalClarificationDenied("Report authorship changed")
                    return {
                        "evidence_id": prior[0],
                        "replayed": True,
                        "status": "saved_for_processing",
                    }
                attributes.extend(
                    (
                        ("actor_object_id", str(grant.actor_object_id)),
                        ("owner_object_id", str(owner)),
                    )
                )
                if any(
                    (
                        request.owner_object_id,
                        request.subject_object_ids,
                        request.occurred_at,
                        request.related_evidence_ids,
                        request.investigation_id,
                        request.corrects_evidence_id,
                    )
                ):
                    attributes.extend(
                        (
                            ("feedback_digest_version", "2"),
                            (
                                "subject_object_ids",
                                json.dumps(list(map(str, request.subject_object_ids))),
                            ),
                            ("related_evidence_ids", json.dumps(list(map(str, references)))),
                            (
                                "occurred_at",
                                request.occurred_at.isoformat() if request.occurred_at else "",
                            ),
                            ("investigation_id", request.investigation_id or ""),
                            ("corrects_evidence_id", str(request.corrects_evidence_id or "")),
                        )
                    )
                # Keep the user's text verbatim. Context has a separate, explicitly quoted label.
                text = request.text
                if request.context:
                    text += (
                        "\n\nQuoted reading context (not independently verified):\n"
                        + request.context
                    )
                appended = append_human_report(
                    connect,
                    connection,
                    principal,
                    grant,
                    clock=self._clock,
                    kind="feedback",
                    command=command,
                    text=text,
                    attributes=tuple(attributes),
                    evidence_ids=references,
                    object_ids=tuple(dict.fromkeys((owner, *request.subject_object_ids))),
                    snapshot=snapshot,
                    source_locator=origin.locator if origin else None,
                    source_created_at=origin.received_at if origin else None,
                )
                connection.execute(
                    "INSERT INTO semantic_runs.human_request_events(tenant_id,principal_id,command_id,"
                    "question_id,payload_digest,action,payload,evidence_id,processing_state,created_at) "
                    "VALUES(%s,%s,%s,NULL,%s,'observation',%s,%s,'pending',%s) ON CONFLICT DO NOTHING",
                    (
                        str(principal.tenant_id),
                        str(principal.principal_id),
                        command,
                        request_digest,
                        Jsonb(request.model_dump(mode="json")),
                        str(appended.evidence.evidence_id),
                        self._clock.now(),
                    ),
                )
                if self._grant(principal, owner) != grant:
                    raise GoalClarificationDenied("Report permission changed")
                return {
                    "evidence_id": str(appended.evidence.evidence_id),
                    "replayed": prior is not None,
                    "status": "saved_for_processing",
                }
        except EvidenceCommandConflict as error:
            raise GoalClarificationConflict(
                "Report command payload changed; submit a new report."
            ) from error

    def submit(
        self,
        principal: PrincipalContext,
        request: HumanGoalClarificationRequest,
        *,
        expected_goal_id: str | None = None,
    ) -> GoalClarificationReceipt:
        assessment = self._store.get_assessment(principal, request.assessment_id)
        if (
            assessment is None
            or assessment.goal_version_id != request.goal_version_id
            or (expected_goal_id is not None and assessment.goal_id != expected_goal_id)
        ):
            raise GoalClarificationDenied("Assessment is absent or inaccessible")
        try:
            # A reply adds facts; it does not execute the old assessment. Saved
            # custody is sufficient here; Goal/question currentness is fenced below.
            self._gaps.reauthorize_assessment(principal, assessment, current=False)
        except Exception as error:
            raise GoalClarificationDenied("Assessment input is no longer authorized") from error
        links = read_inquiry_admission(self._connect, principal, assessment.assessment_id)
        question_is_issued = request.question_id in {
            assessment.root_id,
            *(q.investigation_id for q in links.questions),
        }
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
                snapshot = PostgresRetrieval(
                    connect, clock=self._clock, in_write_transaction=lambda: True
                ).freeze_snapshot(principal.tenant_id, principal, RunId(command))
                goals = PostgresGoalStore(connect, clock=self._clock).load(
                    principal.tenant_id,
                    principal,
                    snapshot,
                    goal_ids=(assessment.goal_id,),
                )
                if len(goals.goals) != 1:
                    raise GoalClarificationDenied("Goal is absent or inaccessible")
                goal = goals.goals[0]
                grant = self._grant(principal, goal.owner_object_id)
                if not question_is_issued:
                    raise GoalClarificationConflict(
                        "Question does not belong to this assessment. Reopen the Goal's "
                        "current assessment and reply to its displayed question."
                    )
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
                if prior is None:
                    current_view = PostgresGoalGapStore(connect).get_view(
                        principal, goal.version_id
                    )
                    if (
                        current_view is None
                        or current_view.latest_assessment_id != request.assessment_id
                    ):
                        raise GoalClarificationConflict(
                            "Assessment changed. Reopen the Goal's current question "
                            "before replying."
                        )
                    if request.question_id != assessment.root_id:
                        inquiries = PostgresInvestigationStore(connect)
                        inquiries.lock_writer(
                            principal.tenant_id, investigation_ids=(request.question_id,)
                        )
                        if request.question_id not in inquiries.current_open_ids(
                            principal, (request.question_id,)
                        ):
                            raise GoalClarificationConflict(
                                "Question is no longer open. Reopen the Goal's current question."
                            )
                if request.request_key:
                    actor_handle = make_run_handle(
                        principal.tenant_id,
                        assessment.released.receipt.inputs.exposure.snapshot,
                        HandleKind.OBJECT,
                        str(grant.actor_object_id),
                    )
                    details = assessment.released.answer.goal_gap
                    issued_requests = {
                        f"{assessment.assessment_id}:condition:{index}:{item_index}"
                        for index, condition in enumerate(
                            details.conditions if details else (), start=1
                        )
                        for item_index, item in enumerate(condition.interventions)
                        if item.person == actor_handle and item.kind == "confirm"
                    }
                    if (
                        request.request_key not in issued_requests
                        or request.question_id == assessment.root_id
                    ):
                        raise GoalClarificationConflict(
                            "Request context changed. Reopen the current question before replying."
                        )
                appended = append_human_report(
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
                        *((("request_key", request.request_key),) if request.request_key else ()),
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
        except SerializationFailure as error:
            raise GoalClarificationConflict(
                "Question changed while replying; reopen the current question"
            ) from error

        except PermissionError as error:
            raise GoalClarificationDenied(str(error)) from error
