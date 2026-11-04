"""Small coordinator over native Learning, canonical inquiries and human source intake."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Annotated, Any, cast

from psycopg import Connection
from pydantic import Field

from fyralis.app.goal_declarations import GoalDeclarationAuthorizer
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.evidence import EvidenceCommandConflict, EvidenceLedger
from fyralis.foundation import Clock, Contract, EvidenceId, PrincipalContext, RunId, SystemClock
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    CapabilityHumanQuestion,
    CapabilityNeed,
    CapabilityReference,
    CapabilityRequestAssessment,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningRunIndeterminate,
    NativeLearningPassOutcome,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
    SemanticRunConflict,
)
from fyralis.semantic_loop import scientific_learning_digest as _digest

if TYPE_CHECKING:
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner


class CapabilityInquiryReview(Contract):
    learning_run_id: RunId
    result: NativeLearningPassOutcome
    assessment: CapabilityRequestAssessment | None = None
    question_id: str | None = None
    investigation_id: str | None = None
    question: str | None = None
    resolution_need: str | None = None
    human_question: CapabilityHumanQuestion | None = None


class CapabilityReviewIncomplete(LearningRunIndeterminate):
    """A saved review cannot settle by replay; its original journals remain intact."""

    def __init__(self, run: RunId) -> None:
        self.learning_run_id = run
        super().__init__(
            f"Review {run} has no complete result. Its original run is preserved; "
            "repeating this command cannot restart reasoning. "
            "Explicitly assess the current request again "
            "to start a separate review within the existing authorization and allowance."
        )


class CapabilityHumanAnswer(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    question_id: Annotated[str, Field(min_length=1)]
    response_text: Annotated[str, Field(min_length=1, max_length=20_000)]


class CapabilityIssuedQuestion(Contract):
    question_id: str
    investigation_id: str
    question: str
    resolution_need: str
    human_question: CapabilityHumanQuestion


class CapabilityAnswerReceipt(Contract):
    evidence_id: EvidenceId
    question_id: str
    investigation_id: str
    replayed: bool


class CapabilityInquiryService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        loop: PostgresScientificLearningLoop,
        retrieval: PostgresRetrieval,
        evidence: EvidenceLedger,
        authorizer: GoalDeclarationAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect, self._loop = connect, loop
        self._retrieval, self._evidence = retrieval, evidence
        self._authorizer, self._clock = authorizer, clock or SystemClock()

    def authorize_capability_disclosure(
        self, origin: PrincipalContext, recipient: PrincipalContext, reference: CapabilityReference
    ) -> None:
        """Check a complete capability basis for an already granted operational recipient.

        This grants no access or writer identity: the caller must first enforce its provider
        role grant. Ordinary capability reads remain exactly principal-bound.
        """
        try:
            self._loop.capabilities.get(origin, reference, review=False)
        except SemanticRunConflict as error:
            raise PermissionError("Capability original input is inaccessible") from error
        if recipient == origin:
            return
        if recipient.tenant_id != origin.tenant_id or recipient.compartments != origin.compartments:
            raise PermissionError("Capability disclosure requires the same authorized access scope")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT p.context,p.conversation_prefix FROM "
                "semantic_runs.capability_versions v JOIN "
                "semantic_runs.capability_publications p "
                "USING(tenant_id,scope_digest,publication_id) "
                "WHERE v.tenant_id=%s AND v.scope_digest=%s AND v.capability_id=%s AND "
                "v.version=%s",
                (
                    *self._loop.capabilities._scope(origin),
                    reference.capability_id,
                    reference.version,
                ),
            ).fetchone()
        if row is None:
            raise PermissionError("Capability publication is absent")
        context = LearningHypothesisRequest.model_validate_json(json.dumps(row[0]))
        try:
            self._authorize_disclosure(recipient, origin, context, conversation_prefix=row[1])
        except SemanticRunConflict as error:
            raise PermissionError("Capability original input is inaccessible") from error

    def authorize_review_disclosure(
        self, origin: PrincipalContext, recipient: PrincipalContext, seed_id: str
    ) -> LearningHypothesisRequest:
        """An operational provider grant must precede this complete input visibility check."""
        try:
            context, _output = self._issued(origin, seed_id)
        except SemanticRunConflict as error:
            raise PermissionError("Review original input is inaccessible") from error
        if recipient != origin:
            if (
                recipient.tenant_id != origin.tenant_id
                or recipient.compartments != origin.compartments
            ):
                raise PermissionError("Review disclosure requires the same authorized access scope")
            try:
                self._authorize_disclosure(recipient, origin, context)
            except SemanticRunConflict as error:
                raise PermissionError("Review original input is inaccessible") from error
        return context

    def _requests(
        self,
        principal: PrincipalContext,
        run: RunId,
        need: CapabilityNeed,
        snapshot: RetrievalSnapshot,
    ) -> tuple[ScientificLearningFrontierRequest, ScientificLearningSeedRequest]:
        return (
            ScientificLearningFrontierRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                learning_run_id=run,
                learning_scope="company",
                capability_need=need,
                capability_snapshot=snapshot,
            ),
            ScientificLearningSeedRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                learning_scope="company",
                snapshot=snapshot,
            ),
        )

    def _saved_requests(
        self, principal: PrincipalContext, run: RunId
    ) -> tuple[ScientificLearningFrontierRequest, ScientificLearningSeedRequest] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT model_request FROM semantic_runs.learning_batches "
                "WHERE tenant_id=%s AND learning_run_id=%s",
                (str(principal.tenant_id), str(run)),
            ).fetchone()
        if row is None:
            return None
        discovery = LearningDiscoveryRequest.model_validate_json(json.dumps(row[0]))
        if discovery.capability_need is None or discovery.capability_snapshot is None:
            raise PermissionError("Not a capability inquiry review")
        origin = discovery.capability_principal
        if origin is None or origin.tenant_id != principal.tenant_id:
            raise PermissionError("Capability review origin is absent or inaccessible")
        return self._requests(origin, run, discovery.capability_need, discovery.capability_snapshot)

    @staticmethod
    def _review_run_id(principal: PrincipalContext, command_id: str) -> RunId:
        return RunId(
            "capability-review:"
            + _digest([str(principal.tenant_id), str(principal.principal_id), command_id])[:32]
        )

    def review(
        self, principal: PrincipalContext, need: CapabilityNeed, command_id: str
    ) -> CapabilityInquiryReview:
        if not command_id.strip():
            raise ValueError("Review command must not be blank")
        run = self._review_run_id(principal, command_id)
        saved = self._saved_requests(principal, run)
        if saved is None:
            snapshot = self._retrieval.freeze_snapshot(principal.tenant_id, principal, run)
            frontier, seed = self._requests(principal, run, need, snapshot)
        else:
            frontier, seed = saved
            if seed.principal != principal:
                raise PermissionError("Review belongs to another principal")
            if frontier.capability_need != need:
                raise ValueError("Review command payload changed")
        try:
            result = self._loop.run_pass_with_tools(frontier, seed)
        except LearningRunIndeterminate as error:
            raise CapabilityReviewIncomplete(run) from error
        if result.status != "completed":
            return CapabilityInquiryReview(learning_run_id=run, result=result)
        # Also reauthorizes completed/replayed input, including uncited source reads.
        self._loop.completed_input(frontier, seed)
        if len(result.outcomes) != 1:
            raise ValueError("Capability review must settle exactly one assessment question")
        outcome = result.outcomes[0]
        if outcome.disposition == "admission_rejected":
            return CapabilityInquiryReview(learning_run_id=run, result=result)
        _context, output = self._issued(principal, outcome.seed_id)
        return CapabilityInquiryReview(
            learning_run_id=run,
            result=result,
            assessment=output.request_assessment,
            question_id=outcome.seed_id if output.human_question else None,
            investigation_id=outcome.investigation_ids[0] if outcome.investigation_ids else None,
            question=output.human_question.question if output.human_question else None,
            resolution_need=output.proposal.resolution_test if output.proposal else None,
            human_question=output.human_question,
        )

    def _issued(
        self, principal: PrincipalContext, question_id: str
    ) -> tuple[LearningHypothesisRequest, LearningHypothesisOutput]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT seed.learning_run_id,attempt.response_json,attempt.response_digest "
                "FROM semantic_runs.learning_seeds seed JOIN semantic_runs.attempts attempt "
                "ON attempt.tenant_id=seed.tenant_id AND attempt.semantic_run_id=seed.seed_id "
                "WHERE seed.tenant_id=%s AND seed.seed_id=%s AND seed.status='completed' "
                "AND seed.terminal_outcome->>'disposition'<>'admission_rejected' "
                "AND attempt.status='completed' ORDER BY attempt.attempt_number DESC LIMIT 1",
                (str(principal.tenant_id), question_id),
            ).fetchone()
        if row is None or _digest(row[1]) != row[2]:
            raise PermissionError("Issued capability question is absent or changed")
        requests = self._saved_requests(principal, RunId(row[0]))
        if requests is None:
            raise PermissionError("Issued capability review is absent")
        frontier, seed = requests
        self._loop.completed_input(frontier, seed)
        saved = self._loop._load_learning_conversation(seed, question_id)
        if saved is None or saved[1].capability_need is None:
            raise PermissionError("Issued capability question context is absent")
        context = saved[1]
        output = LearningHypothesisOutput.model_validate_json(json.dumps(row[1]))
        if principal != seed.principal:
            question = output.human_question
            if question is None or context.capability_need is None:
                raise PermissionError("No human question was issued")
            target = self._loop.capabilities.get(seed.principal, context.capability_need.capability)
            grant = (
                None
                if self._authorizer is None
                else self._authorizer(principal, target.record.provider_object_id)
            )
            if (
                grant is None
                or grant.actor_object_id != question.recipient_object_id
                or (
                    not grant.required_compartments <= principal.compartments
                    or principal.compartments != seed.principal.compartments
                )
            ):
                raise PermissionError("Only the authorized named recipient can read this question")
            self._authorize_disclosure(principal, seed.principal, context)
        return context, output

    def _authorize_disclosure(
        self,
        recipient: PrincipalContext,
        origin: PrincipalContext,
        context: LearningHypothesisRequest,
        *,
        conversation_prefix: dict[str, Any] | None = None,
    ) -> None:
        """Authorize the complete immutable input for a named human, without sharing a writer.

        Receipt reference fields cover discovery, uncited reads, source pages and nested programs.
        Ordinary capability reads and all Learning writes retain their exact original principal.
        """
        with self._loop.capabilities.authorization_boundary():
            payloads = [context.model_dump(mode="json")]
            if conversation_prefix is not None:
                payloads.append(conversation_prefix)
            states: set[str] = set()
            evidence: set[str] = set()
            objects: set[str] = set()
            seen: set[CapabilityReference] = set()
            inquiries: set[str] = set()
            with self._connect() as connection:
                batch = connection.execute(
                    "SELECT model_request FROM semantic_runs.learning_batches "
                    "WHERE tenant_id=%s AND learning_run_id=(SELECT learning_run_id FROM "
                    "semantic_runs.learning_seeds WHERE tenant_id=%s AND seed_id=%s)",
                    (str(origin.tenant_id), str(origin.tenant_id), context.seed_id),
                ).fetchone()
            if batch is None:
                raise PermissionError("Question input receipt is absent")
            payloads.append(batch[0])

            def references(value: Any) -> None:
                if isinstance(value, list):
                    for item in value:
                        references(item)
                elif isinstance(value, dict):
                    if "capability_id" in value and "version" in value:
                        ref = CapabilityReference.model_validate_json(
                            json.dumps(
                                {
                                    "capability_id": value["capability_id"],
                                    "version": value["version"],
                                }
                            )
                        )
                        if ref not in seen:
                            seen.add(ref)
                            self._loop.capabilities.get(origin, ref, review=False)
                            with self._connect() as connection:
                                publication = connection.execute(
                                    "SELECT p.context,p.conversation_prefix FROM "
                                    "semantic_runs.capability_versions v JOIN "
                                    "semantic_runs.capability_publications p "
                                    "USING(tenant_id,scope_digest,publication_id) "
                                    "WHERE v.tenant_id=%s AND v.scope_digest=%s "
                                    "AND v.capability_id=%s AND v.version=%s",
                                    (
                                        *self._loop.capabilities._scope(origin),
                                        ref.capability_id,
                                        ref.version,
                                    ),
                                ).fetchone()
                            assert publication is not None
                            payloads.extend(publication)
                    goal_context = value.get("goal_context")
                    if goal_context is not None:
                        from fyralis.semantic_loop import LearningGoalContext

                        if self._loop._goal_reader is None:
                            raise PermissionError("Question Goal context reader is absent")
                        goals = LearningGoalContext.model_validate_json(json.dumps(goal_context))
                        self._loop._goal_reader.authorize_completed(
                            recipient, goals.model_copy(update={"principal": recipient})
                        )
                    for key, item in value.items():
                        values = item if isinstance(item, list) else [item]
                        if key.endswith(("entry_version_id", "entry_version_ids")):
                            states.update(v for v in values if isinstance(v, str))
                        if key.endswith(("investigation_id", "investigation_ids")):
                            inquiries.update(v for v in values if isinstance(v, str))
                        if key.endswith(("evidence_id", "evidence_ids")):
                            evidence.update(v for v in values if isinstance(v, str))
                        if key in {"object_id", "object_ids"} or key.endswith(
                            ("_object_id", "_object_ids")
                        ):
                            objects.update(v for v in values if isinstance(v, str))
                        references(item)

            while payloads:
                references(payloads.pop())
            from psycopg.rows import dict_row

            from fyralis.semantic_loop import inquiry_writers_visible as _inquiry_writers_visible

            snapshot = self._retrieval.freeze_snapshot(
                recipient.tenant_id, recipient, RunId("capability-question-disclosure")
            )
            with self._connect() as connection, connection.cursor(row_factory=dict_row) as cursor:
                if not _inquiry_writers_visible(
                    cursor, recipient.tenant_id, recipient, tuple(inquiries), snapshot
                ):
                    raise PermissionError("Question inquiry input is inaccessible to recipient")
                evidence.update(self._loop.capabilities._state_evidence_ids(cursor, origin, states))
                for identifier in objects:
                    visible = cursor.execute(
                        "SELECT objects.identity_visible(%s,%s,'',%s)",
                        (str(recipient.tenant_id), identifier, sorted(recipient.compartments)),
                    ).fetchone()
                    if visible is None or not visible["identity_visible"]:
                        raise PermissionError(
                            "Question input identity is inaccessible to recipient"
                        )
            if any(
                self._evidence.get(recipient.tenant_id, EvidenceId(e), recipient) is None
                for e in evidence
            ):
                raise PermissionError("Question input source is inaccessible to recipient")

    def get_question(
        self, principal: PrincipalContext, question_id: str
    ) -> CapabilityIssuedQuestion:
        _context, output = self._issued(principal, question_id)
        if output.human_question is None or output.proposal is None:
            raise ValueError("No human question was issued")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND seed_id=%s",
                (str(principal.tenant_id), question_id),
            ).fetchone()
        if row is None or len(row[0]["investigation_ids"]) != 1:
            raise ValueError("Issued question must link one canonical inquiry")
        assert output.proposal.resolution_test is not None
        return CapabilityIssuedQuestion(
            question_id=question_id,
            investigation_id=row[0]["investigation_ids"][0],
            question=output.human_question.question,
            resolution_need=output.proposal.resolution_test,
            human_question=output.human_question,
        )

    def submit_answer(
        self, principal: PrincipalContext, request: CapabilityHumanAnswer
    ) -> CapabilityAnswerReceipt:
        if not request.response_text.strip() or not request.command_id.strip():
            raise ValueError("Answer and command ID must not be blank")
        context, output = self._issued(principal, request.question_id)
        question, need = output.human_question, context.capability_need
        if question is None or need is None:
            raise ValueError("Reply to an issued human question")
        saved_requests = self._saved_requests(
            principal, RunId(request.question_id.split(":seed:")[0])
        )
        assert saved_requests is not None
        view = self._loop.capabilities.get(
            saved_requests[1].principal, need.capability, review=False
        )
        grant = (
            None
            if self._authorizer is None
            else self._authorizer(principal, view.record.provider_object_id)
        )
        if (
            grant is None
            or not grant.required_compartments <= principal.compartments
            or (grant.actor_object_id != question.recipient_object_id)
        ):
            raise PermissionError("Only the authorized named recipient can answer this question")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT terminal_outcome,learning_run_id FROM semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND seed_id=%s",
                (str(principal.tenant_id), request.question_id),
            ).fetchone()
        if row is None:
            raise PermissionError("Issued question outcome is absent")
        inquiry_ids = row[0]["investigation_ids"]
        if len(inquiry_ids) != 1:
            raise ValueError("Human question must link one canonical inquiry")
        snapshot = self._saved_requests(principal, RunId(row[1]))
        assert snapshot is not None
        frozen = snapshot[1].snapshot
        refs = tuple({e.entry_version_id for t in context.trajectories for e in t.entries})
        with self._connect() as connection:
            sources = connection.execute(
                "SELECT DISTINCT unnest(basis_evidence_ids) FROM "
                "semantic_runs.object_local_state_entry_versions "
                "WHERE tenant_id=%s AND entry_version_id=ANY(%s)",
                (str(principal.tenant_id), list(refs)),
            ).fetchall()
        command = (
            "capability-answer:"
            + _digest([str(principal.tenant_id), str(principal.principal_id), request.command_id])[
                :32
            ]
        )
        try:
            with self._connect() as connection, connection.transaction():

                @contextmanager
                def borrowed() -> Iterator[Connection[Any]]:
                    yield connection

                connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                    (f"append:{principal.tenant_id}:{command}",),
                )
                prior = connection.execute(
                    "SELECT 1 FROM evidence.append_receipts WHERE tenant_id=%s AND command_id=%s",
                    (str(principal.tenant_id), command),
                ).fetchone()
                appended = append_human_report(
                    cast(Any, borrowed),
                    connection,
                    principal,
                    grant,
                    clock=self._clock,
                    kind="capability_clarification",
                    command=command,
                    text=request.response_text,
                    snapshot=frozen,
                    evidence_ids=tuple(EvidenceId(r[0]) for r in sources),
                    object_ids=tuple(
                        sorted(
                            {
                                *(o.object_id for o in context.owner_candidates),
                                question.recipient_object_id,
                            }
                        )
                    ),
                    attributes=(
                        ("request_digest", _digest(request.model_dump(mode="json"))),
                        ("authenticated_principal_id", str(principal.principal_id)),
                        ("actor_object_id", str(grant.actor_object_id)),
                        ("question_id", request.question_id),
                        ("investigation_id", inquiry_ids[0]),
                        ("capability_id", need.capability.capability_id),
                        ("capability_version", str(need.capability.version)),
                        ("condition", question.condition),
                        ("response_kind", "attributed_capability_report_not_verified_performance"),
                    ),
                )
                assert self._authorizer is not None
                if self._authorizer(principal, view.record.provider_object_id) != grant:
                    raise PermissionError("Capability reply permission changed")
                return CapabilityAnswerReceipt(
                    evidence_id=appended.evidence.evidence_id,
                    question_id=request.question_id,
                    investigation_id=inquiry_ids[0],
                    replayed=prior is not None,
                )
        except EvidenceCommandConflict as error:
            raise ValueError("Answer command payload changed") from error

    def process_answer(
        self,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
        *,
        runner: "SharedIdentityBatchRunner",
    ) -> CapabilityInquiryReview:
        """Explicitly selected processing; never resume an unfinished source batch or pause."""
        evidence = self._evidence.get(principal.tenant_id, evidence_id, principal)
        if evidence is None or str(evidence.candidate.source_instance_id) != (
            "fyralis:human-capability-clarifications:v1"
        ):
            raise PermissionError("Capability answer is absent or inaccessible")
        attrs = dict(evidence.candidate.attributes)
        context, _ = self._issued(principal, attrs["question_id"])
        with self._connect() as connection:
            origin = connection.execute(
                "SELECT learning_run_id FROM semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND seed_id=%s",
                (str(principal.tenant_id), attrs["question_id"]),
            ).fetchone()
        saved = self._saved_requests(principal, RunId(origin[0])) if origin else None
        if saved is None or saved[1].principal != principal:
            raise PermissionError("Process answers as the original Learning principal")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT r.identity_ready,b.status,r.event_id,r.status "
                "FROM evidence.route_outbox r LEFT JOIN workflow_assimilation.batch_members m "
                "USING(tenant_id,event_id) LEFT JOIN workflow_assimilation.batches b "
                "USING(tenant_id,batch_id) WHERE r.tenant_id=%s AND r.evidence_id=%s "
                "AND r.semantic_route='assimilate'",
                (str(principal.tenant_id), str(evidence_id)),
            ).fetchall()
        if len(rows) != 1:
            raise ValueError("Answer requires one original native intake route")
        route = rows[0]
        if route[1] is not None and route[1] != "complete":
            raise ValueError(
                "Existing answer batch requires explicit recovery; no automatic resume"
            )
        if route[1] != "complete" or route[3] != "published":
            processed = runner.run(
                principal,
                (evidence_id,),
                **({"route_event_ids": (route[2],)} if route[0] else {}),
            )
            if not processed.acknowledged or processed.batch.status != "complete":
                raise ValueError(
                    "Native answer intake did not complete; no reassessment dispatched"
                )
        assert context.capability_need is not None
        command = "answer:" + str(evidence_id)
        prior = self._saved_requests(principal, self._review_run_id(principal, command))
        if prior is not None:
            # The answer may itself have resolved the inquiry. Replay the originally frozen
            # decision rather than changing a saved command when that inquiry progresses.
            need = prior[0].capability_need
            assert need is not None
        else:
            with self._connect() as connection:
                inquiry = connection.execute(
                    "SELECT status FROM semantic_runs.investigations "
                    "WHERE tenant_id=%s AND investigation_id=%s",
                    (str(principal.tenant_id), attrs["investigation_id"]),
                ).fetchone()
            need = context.capability_need.model_copy(
                update={
                    "resume_investigation_id": attrs["investigation_id"]
                    if inquiry and inquiry[0] == "open"
                    else None,
                    "answer_evidence_id": evidence_id,
                }
            )
        return self.review(principal, need, command)
