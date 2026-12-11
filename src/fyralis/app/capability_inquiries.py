"Small coordinator over native Learning, canonical inquiries and human source intake."

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import TYPE_CHECKING, Annotated, Any, Literal, cast
from uuid import uuid4

from psycopg import Connection
from pydantic import Field

from fyralis.app.goal_declarations import GoalDeclarationAuthorizer, GoalDeclarationGrant
from fyralis.app.human_goal_evidence import append_human_report
from fyralis.app.human_requests import HumanInteraction, HumanRequestStore, IssuedInquiryAction
from fyralis.evidence import EvidenceCommandConflict, EvidenceLedger
from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    RunId,
    SystemClock,
)
from fyralis.retrieval import PostgresRetrieval, RetrievalSnapshot
from fyralis.semantic_loop import (
    CapabilityHumanQuestion,
    CapabilityNeed,
    CapabilityReference,
    CapabilityRequestAssessment,
    CurrentInquiry,
    HumanInquiryNeed,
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


class WorkflowAnswerApplied(Contract):
    """A signed workflow reply already attached to its inquiry by native intake."""

    kind: Literal["workflow_answer_applied"] = "workflow_answer_applied"
    investigation_id: str


class CapabilityReviewIncomplete(LearningRunIndeterminate):
    "A saved review cannot settle by replay; its original journals remain intact."

    def __init__(self, run: RunId) -> None:
        self.learning_run_id = run
        super().__init__(
            f"Review {run} has no complete result. Its original run is preserved; "
            "repeating this command cannot restart reasoning. "
            "Explicitly assess the current request again "
            "to start a separate review within the existing authorization and"
            " allowance."
        )


ORDINARY_QUESTION_OWNER_KINDS = ("organization", "system", "project")


class CapabilityHumanAnswer(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    question_id: Annotated[str, Field(min_length=1)]
    response_text: Annotated[str, Field(min_length=1, max_length=20_000)]
    corrects_evidence_id: EvidenceId | None = Field(default=None, exclude_if=lambda v: v is None)


class CapabilityIssuedQuestion(Contract):
    question_id: str
    investigation_id: str
    question: str
    resolution_need: str
    human_question: CapabilityHumanQuestion
    action: IssuedInquiryAction | None = Field(default=None, exclude_if=lambda value: value is None)


class HumanQuestionCard(CapabilityIssuedQuestion):
    state: str
    revision: int
    next_eligible_at: str


class CapabilityAnswerReceipt(Contract):
    evidence_id: EvidenceId
    question_id: str
    investigation_id: str
    replayed: bool


class HumanReferralSaved(CapabilityAnswerReceipt):
    state: Literal["answered"] = "answered"


class HumanContextOption(Contract):
    object_id: ObjectId
    name: str


class HumanContextOptions(Contract):
    owners: tuple[HumanContextOption, ...]
    subjects: tuple[HumanContextOption, ...] = ()


class HumanProcessingHold(Contract):
    kind: Literal["needs_context"] = "needs_context"
    message: str = "Your report is saved. Add a concrete example or select a supported subject, then request review."


class HumanReportNeedsContext(ValueError):
    pass


class HumanReportStatus(Contract):
    evidence_id: EvidenceId
    status: Literal["none", "pending", "blocked", "complete"]
    review: CapabilityInquiryReview | None = None
    issue: HumanProcessingHold | None = None
    current: tuple[CurrentInquiry, ...] = ()


class HumanContribution(Contract):
    evidence_id: EvidenceId
    text: str
    question_id: str | None = None
    status: Literal["none", "pending", "blocked", "complete"]
    current: tuple[CurrentInquiry, ...] = ()
    issue: HumanProcessingHold | None = None
    owner_object_id: ObjectId | None = None
    subject_object_ids: tuple[ObjectId, ...] = ()
    occurred_at: str | None = None


class HumanInquiryService:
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
        self.requests = HumanRequestStore(connect, self._clock)
        self.media: Any = None
        self.existing_staff_question: (
            Callable[[PrincipalContext, tuple[EvidenceId, ...], CapabilityHumanQuestion], bool]
            | None
        ) = None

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
                "WHERE v.tenant_id=%s AND v.scope_digest=%s AND "
                "v.capability_id=%s AND "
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
        "An operational provider grant must precede this complete input visibility check."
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
        need: CapabilityNeed | HumanInquiryNeed,
        snapshot: RetrievalSnapshot,
    ) -> tuple[ScientificLearningFrontierRequest, ScientificLearningSeedRequest]:
        return (
            ScientificLearningFrontierRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                learning_run_id=run,
                learning_scope="company",
                capability_need=need if isinstance(need, CapabilityNeed) else None,
                human_need=need if isinstance(need, HumanInquiryNeed) else None,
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
        registered = self.requests.origin(principal.tenant_id, run)
        if registered is not None:
            return (
                ScientificLearningFrontierRequest.model_validate_json(json.dumps(registered[0])),
                ScientificLearningSeedRequest.model_validate_json(json.dumps(registered[1])),
            )
        discovery = LearningDiscoveryRequest.model_validate_json(json.dumps(row[0]))
        need = discovery.capability_need or discovery.human_need
        if need is None or discovery.capability_snapshot is None:
            raise PermissionError("Not an issued targeted inquiry review")
        origin = discovery.capability_principal
        if origin is None or origin.tenant_id != principal.tenant_id:
            raise PermissionError("Capability review origin is absent or inaccessible")
        return self._requests(origin, run, need, discovery.capability_snapshot)

    @staticmethod
    def _review_run_id(principal: PrincipalContext, command_id: str) -> RunId:
        return RunId(
            "capability-review:"
            + _digest([str(principal.tenant_id), str(principal.principal_id), command_id])[:32]
        )

    def contact_grant(
        self, principal: PrincipalContext, owner: ObjectId
    ) -> GoalDeclarationGrant | None:
        grant = None if self._authorizer is None else self._authorizer(principal, owner)
        return grant if grant and grant.required_compartments <= principal.compartments else None

    def review(
        self,
        principal: PrincipalContext,
        need: CapabilityNeed | HumanInquiryNeed,
        command_id: str,
        *,
        loop: PostgresScientificLearningLoop | None = None,
        continue_work_result: bool = False,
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
            if (frontier.capability_need or frontier.human_need) != need:
                raise ValueError("Review command payload changed")
        reviewer = loop or self._loop
        resume = False
        if saved is not None and continue_work_result:
            with self._connect() as connection:
                paused = connection.execute(
                    "SELECT budget_checkpoint->>'reason' FROM semantic_runs.learning_passes "
                    "WHERE tenant_id=%s AND learning_run_id=%s AND status='budget_paused'",
                    (str(principal.tenant_id), str(run)),
                ).fetchone()
            resume = paused is not None and paused[0] in {"time_budget", "question_yield"}
            if resume:
                reviewer.preflight_pass()
        try:
            result = reviewer.run_pass_with_tools(frontier, seed, resume_budget_paused=resume)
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
        human_question = output.human_question
        if human_question and isinstance(need, HumanInquiryNeed):
            issued = self._issue_question(
                frontier,
                seed,
                self.get_question(principal, outcome.seed_id),
                output.basis_entry_version_ids,
            )
            if not issued:
                human_question = None
        elif human_question is None:
            for investigation_id in outcome.investigation_ids:
                self.requests.retire_unneeded(seed, investigation_id, outcome.seed_id)
        return CapabilityInquiryReview(
            learning_run_id=run,
            result=result,
            assessment=output.request_assessment,
            question_id=outcome.seed_id if human_question else None,
            investigation_id=outcome.investigation_ids[0] if outcome.investigation_ids else None,
            question=human_question.question if human_question else None,
            resolution_need=output.proposal.resolution_test if output.proposal else None,
            human_question=human_question,
        )

    def _issued(
        self,
        principal: PrincipalContext,
        question_id: str,
        *,
        require_delivery: bool = False,
        reply_basis: tuple[set[EvidenceId], set[ObjectId]] | None = None,
    ) -> tuple[LearningHypothesisRequest, LearningHypothesisOutput]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT "
                "seed.learning_run_id,attempt.response_json,attempt.response_digest,"
                "request.state='superseded' AND request.revision=1, request.question_id IS NOT NULL,"
                "request.issued_action"
                " "
                "FROM semantic_runs.learning_seeds seed JOIN "
                "semantic_runs.attempts attempt "
                "ON attempt.tenant_id=seed.tenant_id AND "
                "attempt.semantic_run_id=seed.seed_id "
                "LEFT JOIN semantic_runs.human_requests request "
                "ON request.tenant_id=seed.tenant_id AND request.question_id=seed.seed_id "
                "WHERE seed.tenant_id=%s AND seed.seed_id=%s AND "
                "seed.status='completed' "
                "AND seed.terminal_outcome->>'disposition'<>'admission_rejected' "
                "AND attempt.status='completed' ORDER BY attempt.attempt_number "
                "DESC LIMIT 1",
                (str(principal.tenant_id), question_id),
            ).fetchone()
        if row is None or _digest(row[1]) != row[2]:
            raise PermissionError("Issued capability question is absent or changed")
        requests = self._saved_requests(principal, RunId(row[0]))
        if requests is None:
            raise PermissionError("Issued capability review is absent")
        frontier, seed = requests
        context = self._loop.completed_question_context(frontier, seed, question_id)
        output = LearningHypothesisOutput.model_validate_json(json.dumps(row[1]))
        if (
            output.human_question is not None
            and output.human_question.observation_to_record is not None
            and (require_delivery or principal != seed.principal)
            and (not row[4] or not self.may_assign_work(seed.principal, context))
        ):
            raise PermissionError("The assignment has no current delivery authority")
        if row[3] and (require_delivery or principal != seed.principal):
            raise PermissionError("No human question was issued")
        if principal != seed.principal:
            question = output.human_question
            if question is None:
                raise PermissionError("No human question was issued")
            owner = self._question_owner(seed.principal, context)
            grant = None if self._authorizer is None else self._authorizer(principal, owner)
            if (
                grant is None
                or grant.actor_object_id != question.recipient_object_id
                or (
                    not grant.required_compartments <= principal.compartments
                    or principal.compartments != seed.principal.compartments
                )
            ):
                raise PermissionError("Only the authorized named recipient can read this question")
            self._authorize_disclosure(
                principal,
                seed.principal,
                context,
                conversation_prefix=row[5],
                reply_basis=reply_basis if context.capability_need is None else None,
            )
        elif reply_basis is not None and context.capability_need is None:
            self._authorize_disclosure(
                principal,
                seed.principal,
                context,
                conversation_prefix=row[5],
                reply_basis=reply_basis,
            )
        return context, output

    def capture_pass(
        self,
        frontier: ScientificLearningFrontierRequest,
        seed: ScientificLearningSeedRequest,
        result: NativeLearningPassOutcome,
    ) -> None:
        "Project only completed native questions; no inference or new semantic owner."
        for outcome in result.outcomes:
            if (
                outcome.disposition in {"admission_rejected", "publication_pending"}
                or len(outcome.investigation_ids) != 1
            ):
                continue
            with self._connect() as c:
                row = c.execute(
                    "SELECT a.response_json,a.response_digest FROM semantic_runs.attempts a "
                    "JOIN semantic_runs.learning_seeds s ON s.tenant_id=a.tenant_id "
                    "AND s.seed_id=a.semantic_run_id WHERE a.tenant_id=%s AND s.seed_id=%s "
                    "AND s.learning_run_id=%s AND s.status='completed' AND a.status='completed' "
                    "AND s.terminal_outcome->'investigation_ids' = jsonb_build_array(%s::text) "
                    "ORDER BY a.attempt_number DESC LIMIT 1",
                    (
                        str(seed.tenant_id),
                        outcome.seed_id,
                        str(frontier.learning_run_id),
                        outcome.investigation_ids[0],
                    ),
                ).fetchone()
            if row is None or _digest(row[0]) != row[1]:
                continue
            self._loop.completed_question_context(frontier, seed, outcome.seed_id)
            output = LearningHypothesisOutput.model_validate_json(json.dumps(row[0]))
            if output.human_question is None:
                self.requests.retire_unneeded(seed, outcome.investigation_ids[0], outcome.seed_id)
                continue
            if output.proposal is None:
                continue
            self._issue_question(
                frontier,
                seed,
                CapabilityIssuedQuestion(
                    question_id=outcome.seed_id,
                    investigation_id=outcome.investigation_ids[0],
                    question=output.human_question.question,
                    resolution_need=output.proposal.resolution_test
                    or output.human_question.condition,
                    human_question=output.human_question,
                    action=self._action_from_decision(output),
                ),
                output.basis_entry_version_ids,
            )

    def _issue_question(
        self,
        frontier: ScientificLearningFrontierRequest,
        seed: ScientificLearningSeedRequest,
        question: CapabilityIssuedQuestion,
        basis_entry_version_ids: tuple[str, ...],
    ) -> bool:
        is_assignment = question.human_question.observation_to_record is not None
        if is_assignment:
            saved = self._loop._load_learning_conversation(seed, question.question_id)
            if saved is None or not self.may_assign_work(seed.principal, saved[1]):
                return False
        covered = False
        if self.existing_staff_question is not None:
            supporting_entries = sorted(
                {
                    *basis_entry_version_ids,
                    *(r.entry_version_id for r in question.human_question.routing_observations),
                }
            )
            with self._connect() as c:
                rows = c.execute(
                    "SELECT DISTINCT unnest(basis_evidence_ids) "
                    "FROM semantic_runs.object_local_state_entry_versions "
                    "WHERE tenant_id=%s AND entry_version_id=ANY(%s)",
                    (str(seed.tenant_id), supporting_entries),
                ).fetchall()
            covered = self.existing_staff_question(
                seed.principal, tuple(EvidenceId(row[0]) for row in rows), question.human_question
            )
        self.requests.issue(frontier, seed, question, covered_by_staff_work=covered)
        return (
            not is_assignment
            or self.requests.metadata(seed.tenant_id, question.question_id)["state"] != "superseded"
        )

    @staticmethod
    def _action_from_decision(output: LearningHypothesisOutput) -> IssuedInquiryAction | None:
        action = output.next_action
        if (
            action is None
            or action.assignment is None
            or action.assignment.target_object_id is None
        ):
            return None
        question = output.human_question
        assert question is not None and question.observation_to_record is not None
        ready = next(option for option in action.options if option.kind == "assign")
        return IssuedInquiryAction(
            operation=action.assignment.operation,
            target_object_id=action.assignment.target_object_id,
            expected_result=question.observation_to_record,
            support_entry_version_ids=tuple(
                dict.fromkeys(
                    ref.entry_version_id
                    for ref in (*ready.observations, *question.routing_observations)
                )
            ),
        )

    def may_assign_work(
        self,
        principal: PrincipalContext,
        context: LearningHypothesisRequest,
    ) -> bool:
        try:
            owner = self._question_owner(principal, context)
        except PermissionError:
            return False
        grant = self.contact_grant(principal, owner)
        return grant is not None and grant.may_assign_field_observation

    def review_report(
        self, principal: PrincipalContext, evidence_id: EvidenceId
    ) -> CapabilityInquiryReview:
        """Reconsider the original observation even when intake produced no State delta."""
        evidence = self._evidence.get(principal.tenant_id, evidence_id, principal)
        if evidence is None or str(evidence.candidate.source_instance_id) not in {
            "fyralis:human-feedback:v1",
            "fyralis:human-media:v1",
        }:
            raise PermissionError("Observation unavailable")
        attrs = self.authorize_report(principal, evidence_id)
        owner = ObjectId(attrs["owner_object_id"])
        subjects = tuple(ObjectId(i) for i in json.loads(attrs.get("subject_object_ids", "[]")))
        command = "observation:" + str(evidence_id)
        prior = self._saved_requests(principal, self._review_run_id(principal, command))
        if prior is not None:
            need = prior[0].human_need
            assert need is not None
        else:
            snapshot = self._retrieval.freeze_snapshot(
                principal.tenant_id, principal, self._review_run_id(principal, command)
            )
            identifiers = self.contribution_evidence_ids(principal, evidence_id)
            source_owners: tuple[ObjectId, ...] = ()
            if not subjects:
                # State belongs to the subject of each claim, not necessarily the reporting
                # company. Reuse only owners actually supported by this captured contribution.
                with self._connect() as c:
                    source_owners = tuple(
                        ObjectId(r[0])
                        for r in c.execute(
                            "SELECT DISTINCT object_id FROM semantic_runs.object_local_state_entry_versions "
                            "WHERE tenant_id=%s AND formation_mode='observed' "
                            "AND basis_evidence_ids && %s::text[] ORDER BY object_id LIMIT 7",
                            (str(principal.tenant_id), list(identifiers)),
                        ).fetchall()
                    )
            states = self._loop._object_states.load(
                principal.tenant_id,
                principal,
                snapshot,
                tuple(dict.fromkeys((*subjects, *source_owners, owner))),
            )
            entries = [
                e
                for t in states.targets
                if t.current is not None
                for e in t.current.active_entries
                if e.formation_mode == "observed"
                and (
                    not subjects
                    or t.object_id in subjects
                    or set(subjects).intersection(e.grounded_object_ids)
                    or set(identifiers).intersection(e.basis_evidence_ids)
                )
            ]
            entries.sort(
                key=lambda e: (
                    not set(identifiers).intersection(e.basis_evidence_ids),
                    e.entry_version_id,
                )
            )
            anchors = tuple(sorted({e.entry_version_id for e in entries[:64]}))
            if not anchors:
                raise HumanReportNeedsContext(
                    "Observation needs an accessible company State anchor"
                )
            need = HumanInquiryNeed(
                report_owner_object_id=owner,
                requested_outcome=(
                    "Understand what this attributed observation changes about company work."
                ),
                materiality=(
                    "A voluntary report may correct a belief, reveal a constraint "
                    "or identify a useful direction."
                ),
                source_entry_version_ids=anchors,
                focus_object_ids=tuple(
                    sorted(
                        subjects
                        or {
                            owner,
                            *(
                                t.object_id
                                for t in states.targets
                                if t.current is not None
                                and any(
                                    e.formation_mode == "observed"
                                    and set(identifiers).intersection(e.basis_evidence_ids)
                                    for e in t.current.active_entries
                                )
                            ),
                        }
                    )
                ),
                resume_investigation_id=self._open_report_inquiry(
                    principal, attrs.get("investigation_id")
                ),
                answer_evidence_id=evidence_id,
                answer_evidence_ids=identifiers
                if str(evidence.candidate.source_instance_id) == "fyralis:human-media:v1"
                or len(identifiers) > 1
                else (),
            )
        return self.review(principal, need, command)

    def context_options(
        self,
        principal: PrincipalContext,
        owners: frozenset[ObjectId],
        query: str = "",
        selected: str | None = None,
        *,
        reporting: bool = True,
    ) -> HumanContextOptions:
        from fyralis.objects import ObjectRegistry

        if len(query) > 200:
            raise ValueError("Narrow the subject name to 200 characters")
        objects = ObjectRegistry(self._connect, self._evidence)
        permitted = []
        for identifier in sorted(owners):
            grant = self._authorizer(principal, identifier) if self._authorizer else None
            obj = (
                objects.get(principal.tenant_id, identifier, principal)
                if (grant or not reporting)
                else None
            )
            if obj is not None and (
                not reporting
                or (grant is not None and grant.required_compartments <= principal.compartments)
            ):
                permitted.append(HumanContextOption(object_id=identifier, name=obj.canonical_name))
        candidates = []
        if query.strip() and permitted:
            with self._connect() as c:
                rows = c.execute(
                    "SELECT object_id FROM objects.objects WHERE tenant_id=%s "
                    "AND strpos(lower(canonical_name),lower(%s))>0 ORDER BY canonical_name,object_id LIMIT 20",
                    (str(principal.tenant_id), query.strip()),
                ).fetchall()
            for (identifier,) in rows:
                obj = objects.get(principal.tenant_id, ObjectId(identifier), principal)
                if obj is not None:
                    candidates.append(
                        HumanContextOption(object_id=obj.object_id, name=obj.canonical_name)
                    )
        if selected and permitted:
            obj = objects.get(principal.tenant_id, ObjectId(selected), principal)
            if obj is not None and all(c.object_id != obj.object_id for c in candidates):
                candidates.insert(
                    0, HumanContextOption(object_id=obj.object_id, name=obj.canonical_name)
                )
        return HumanContextOptions(owners=tuple(permitted), subjects=tuple(candidates[:20]))

    def _report_attributes(self, principal: PrincipalContext, evidence: Any) -> dict[str, str]:
        attrs = dict(evidence.candidate.attributes)
        if str(evidence.candidate.source_instance_id) == "fyralis:human-media:v1":
            if self.media is None:
                raise PermissionError("media contribution service unavailable")
            attrs = self.media.evidence_attributes(principal, evidence.evidence_id)
        return attrs

    def authorize_report(
        self, principal: PrincipalContext, identifier: EvidenceId
    ) -> dict[str, str]:
        item = self._evidence.get(principal.tenant_id, identifier, principal)
        if item is None:
            raise PermissionError("Report unavailable")
        attrs = self._report_attributes(principal, item)
        refs = tuple(EvidenceId(i) for i in json.loads(attrs.get("related_evidence_ids", "[]")))
        if len(self._evidence.get_many(principal.tenant_id, refs, principal)) != len(refs):
            raise PermissionError("Report context source is unavailable")
        from fyralis.objects import ObjectRegistry

        objects = ObjectRegistry(self._connect, self._evidence)
        subjects = json.loads(attrs.get("subject_object_ids", "[]"))
        if any(objects.get(principal.tenant_id, ObjectId(i), principal) is None for i in subjects):
            raise PermissionError("Report subject is unavailable")
        if attrs.get("investigation_id"):
            self._open_report_inquiry(principal, attrs["investigation_id"])
        return attrs

    def _open_report_inquiry(
        self, principal: PrincipalContext, identifier: str | None
    ) -> str | None:
        if not identifier:
            return None
        items = self._loop._investigations.read_current(principal, (identifier,))
        if not items or items[0].status == "unavailable":
            raise PermissionError("Report inquiry unavailable")
        return identifier if items[0].status == "open" else None

    def reconsider_report(
        self, principal: PrincipalContext, identifier: EvidenceId
    ) -> HumanReportStatus:
        attrs = self.authorize_report(principal, identifier)
        owner = ObjectId(attrs.get("owner_object_id", ""))
        grant = self._authorizer(principal, owner) if self._authorizer else None
        if (
            grant is None
            or not grant.required_compartments <= principal.compartments
            or attrs.get("authenticated_principal_id") != str(principal.principal_id)
            or attrs.get("actor_object_id") != str(grant.actor_object_id)
        ):
            raise PermissionError("Review reconsideration requires your current reporting grant")
        with self._connect() as c:
            c.execute(
                "UPDATE semantic_runs.human_request_events SET processing_state='pending',result=NULL "
                "WHERE tenant_id=%s AND principal_id=%s AND evidence_id=%s AND processing_state='blocked'",
                (str(principal.tenant_id), str(principal.principal_id), str(identifier)),
            )
        return HumanReportStatus.model_validate_json(
            json.dumps(self.report_status(principal, identifier))
        )

    def discover(self, principal: PrincipalContext, command_id: str) -> NativeLearningPassOutcome:
        run = self._review_run_id(principal, "discovery:" + command_id)
        registered = self.requests.origin(principal.tenant_id, run)
        if registered:
            saved = self._saved_requests(principal, run)
            assert saved is not None
            frontier, seed = saved
        else:
            snapshot = self._retrieval.freeze_snapshot(principal.tenant_id, principal, run)
            frontier = ScientificLearningFrontierRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                learning_scope="company",
                learning_run_id=run,
            )
            seed = ScientificLearningSeedRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                learning_scope="company",
                snapshot=snapshot,
            )
        result = self._loop.run_pass_with_tools(frontier, seed)
        self.capture_pass(frontier, seed, result)
        return result

    def inbox(self, principal: PrincipalContext) -> list[dict[str, Any]]:
        if self._authorizer is None:
            return []
        with self._connect() as c:
            ids = c.execute(
                (
                    "SELECT question_id FROM semantic_runs.human_requests WHERE "
                    "tenant_id=%s AND "
                    "state IN ('open','snoozed') AND next_eligible_at<=%s ORDER BY "
                    "created_at "
                    "LIMIT 100"
                ),
                (str(principal.tenant_id), self._clock.now()),
            ).fetchall()
        result = []
        for (identifier,) in ids:
            try:
                context, output = self._issued(principal, identifier)
                grant = self._authorizer(principal, self._question_owner(principal, context))
                if (
                    output.human_question is None
                    or grant is None
                    or grant.actor_object_id != output.human_question.recipient_object_id
                ):
                    continue
                inquiry = self._loop._investigations.read_current(
                    principal, (self.get_question(principal, identifier).investigation_id,)
                )
                if not inquiry or inquiry[0].status != "open":
                    continue
                card = self.card(principal, identifier)
                if card["state"] in {"open", "snoozed"}:
                    result.append(card)
            except PermissionError:
                continue
        return result

    def reports(self, principal: PrincipalContext) -> list[dict[str, Any]]:
        with self._connect() as c:
            rows = c.execute(
                (
                    "SELECT evidence_id FROM semantic_runs.human_request_events WHERE"
                    " tenant_id=%s AND principal_id=%s AND evidence_id IS NOT NULL "
                    "ORDER BY created_at DESC LIMIT 30"
                ),
                (str(principal.tenant_id), str(principal.principal_id)),
            ).fetchall()
        result = []
        for (identifier,) in rows:
            try:
                status = self.report_status(principal, EvidenceId(identifier))
                item = self._evidence.get(principal.tenant_id, EvidenceId(identifier), principal)
                if item is None:
                    continue
                result.append(
                    HumanContribution.model_validate_json(
                        json.dumps(
                            {
                                "evidence_id": identifier,
                                "text": item.candidate.content,
                                "question_id": dict(item.candidate.attributes).get("question_id"),
                                "status": status["status"],
                                "current": status["current"],
                                "issue": status["issue"],
                                "owner_object_id": dict(item.candidate.attributes).get(
                                    "owner_object_id"
                                ),
                                "subject_object_ids": json.loads(
                                    dict(item.candidate.attributes).get("subject_object_ids", "[]")
                                ),
                                "occurred_at": dict(item.candidate.attributes).get("occurred_at")
                                or None,
                            }
                        )
                    ).model_dump(mode="json")
                )
            except PermissionError:
                continue
        return result

    def card(self, principal: PrincipalContext, question_id: str) -> dict[str, Any]:
        question = self.get_question(principal, question_id, require_delivery=True)
        return HumanQuestionCard.model_validate_json(
            json.dumps(
                {
                    **question.model_dump(mode="json"),
                    **self.requests.metadata(principal.tenant_id, question_id),
                }
            )
        ).model_dump(mode="json")

    def report_status(self, principal: PrincipalContext, evidence_id: EvidenceId) -> dict[str, Any]:
        item = self._evidence.get(principal.tenant_id, evidence_id, principal)
        if item is None:
            raise PermissionError("Report unavailable")
        attrs = self.authorize_report(principal, evidence_id)
        if "question_id" in attrs:
            self.get_question(principal, attrs["question_id"])
        elif str(item.candidate.source_instance_id) not in {
            "fyralis:human-feedback:v1",
            "fyralis:human-media:v1",
        }:
            raise PermissionError("Report has no issued question")
        with self._connect() as c:
            row = c.execute(
                (
                    "SELECT processing_state,result FROM "
                    "semantic_runs.human_request_events WHERE"
                    " tenant_id=%s AND evidence_id=%s"
                ),
                (str(principal.tenant_id), str(evidence_id)),
            ).fetchone()
        if row is None:
            raise PermissionError("Report unavailable")
        result = row[1]
        issue = None
        if row[0] == "blocked" and result is not None:
            issue = HumanProcessingHold.model_validate(result)
            result = None
        identifiers: tuple[str, ...] = ()
        if result is not None and result.get("kind") == "workflow_answer_applied":
            applied = WorkflowAnswerApplied.model_validate(result)
            if row[0] != "complete" or applied.investigation_id != attrs.get("investigation_id"):
                raise PermissionError("Completed workflow reply unavailable")
            identifiers = (applied.investigation_id,)
            result = None
        elif result is not None:
            result = CapabilityInquiryReview.model_validate_json(json.dumps(result)).model_dump(
                mode="json"
            )
            saved = self._saved_requests(principal, RunId(result["learning_run_id"]))
            if saved is None:
                raise PermissionError("Completed review unavailable")
            self._loop.completed_input(*saved)
            for outcome in result["result"]["outcomes"]:
                context = self._loop._load_learning_conversation(saved[1], outcome["seed_id"])
                if context is not None:
                    self._authorize_disclosure(principal, saved[1].principal, context[1])
            identifiers = tuple(
                dict.fromkeys(
                    identifier
                    for outcome in result["result"]["outcomes"]
                    for identifier in outcome["investigation_ids"]
                )
            )
        current = self._loop._investigations.read_current(principal, identifiers)
        return HumanReportStatus.model_validate_json(
            json.dumps(
                {
                    "evidence_id": str(evidence_id),
                    "status": row[0],
                    "review": result,
                    "issue": issue.model_dump(mode="json") if issue else None,
                    "current": [item.model_dump(mode="json") for item in current],
                }
            )
        ).model_dump(mode="json")

    def interact(
        self, principal: PrincipalContext, question_id: str, command: HumanInteraction
    ) -> dict[str, Any]:
        context, output = self._issued(principal, question_id, require_delivery=True)
        grant = (
            None
            if self._authorizer is None
            else self._authorizer(principal, self._question_owner(principal, context))
        )
        if (
            output.human_question is None
            or grant is None
            or grant.actor_object_id != output.human_question.recipient_object_id
        ):
            raise PermissionError("Only the named person may change this interaction")
        if command.action == "referral":
            if not command.referral or not command.referral.strip():
                raise ValueError("Name who may know and why; Fyralis will review the referral")
            # A referral is an attributed answer, not permission to contact someone new.
            saved = self.submit_answer(
                principal,
                CapabilityHumanAnswer(
                    command_id="referral:" + command.command_id,
                    question_id=question_id,
                    response_text="I suggest asking: " + command.referral,
                ),
            )
            return HumanReferralSaved(**saved.model_dump()).model_dump(mode="json")
        return cast(dict[str, Any], self.requests.interact(principal, question_id, command))

    def _question_owner(
        self, principal: PrincipalContext, context: LearningHypothesisRequest
    ) -> ObjectId:
        if context.capability_need is not None:
            return self._loop.capabilities.get(
                principal, context.capability_need.capability, review=False
            ).record.provider_object_id
        if context.human_need is not None:
            need = context.human_need
            if need.report_owner_object_id is not None:
                return need.report_owner_object_id
            # Immutable pre-extension report requests already contain their exact original.
            # Read its declared reporting owner; never infer authority from reasoning focus.
            if need.answer_evidence_id is not None:
                original = self._evidence.get(
                    principal.tenant_id, need.answer_evidence_id, principal
                )
                if (
                    original is not None
                    and str(original.candidate.source_instance_id) == "fyralis:human-feedback:v1"
                ):
                    attrs = self.authorize_report(principal, need.answer_evidence_id)
                    return ObjectId(attrs["owner_object_id"])
            return need.focus_object_ids[0]
        owner = next(
            (o for o in context.owner_candidates if o.object_kind in ORDINARY_QUESTION_OWNER_KINDS),
            None,
        )
        if owner is None:
            raise PermissionError("Question has no issued company scope")
        return owner.object_id

    def _authorize_disclosure(
        self,
        recipient: PrincipalContext,
        origin: PrincipalContext,
        context: LearningHypothesisRequest,
        *,
        conversation_prefix: dict[str, Any] | None = None,
        reply_basis: tuple[set[EvidenceId], set[ObjectId]] | None = None,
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
                    "WHERE tenant_id=%s AND learning_run_id=(SELECT learning_run_id "
                    "FROM "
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
                        "SELECT objects.identity_visible(%s,%s,%s,%s)",
                        (
                            str(recipient.tenant_id),
                            identifier,
                            str(recipient.principal_id),
                            sorted(recipient.compartments),
                        ),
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
            if reply_basis is not None:
                evidence_ids, object_ids = reply_basis
                evidence_ids.update(EvidenceId(identifier) for identifier in evidence)
                object_ids.update(ObjectId(identifier) for identifier in objects)

    def get_question(
        self,
        principal: PrincipalContext,
        question_id: str,
        *,
        require_delivery: bool = False,
    ) -> CapabilityIssuedQuestion:
        _context, output = self._issued(principal, question_id, require_delivery=require_delivery)
        if output.human_question is None or output.proposal is None:
            raise ValueError("No human question was issued")
        saved_action = self.requests.issued_action(principal.tenant_id, question_id)
        if saved_action is not None:
            inquiry_id, instruction, action = saved_action
            question = CapabilityHumanQuestion.model_validate(
                {
                    **output.human_question.model_dump(),
                    "question": instruction,
                    "observation_to_record": action.expected_result,
                }
            )
            return CapabilityIssuedQuestion(
                question_id=question_id,
                investigation_id=inquiry_id,
                question=instruction,
                resolution_need=output.proposal.resolution_test or question.condition,
                human_question=question,
                action=action,
            )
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
            action=None if require_delivery else self._action_from_decision(output),
        )

    def submit_answer(
        self, principal: PrincipalContext, request: CapabilityHumanAnswer
    ) -> CapabilityAnswerReceipt:
        if not request.response_text.strip() or not request.command_id.strip():
            raise ValueError("Answer and command ID must not be blank")
        reply_evidence: set[EvidenceId] = set()
        reply_objects: set[ObjectId] = set()
        context, output = self._issued(
            principal,
            request.question_id,
            require_delivery=True,
            reply_basis=(reply_evidence, reply_objects),
        )
        question = output.human_question
        if question is None:
            raise ValueError("Reply to an issued human question")
        saved_requests = self._saved_requests(
            principal, RunId(request.question_id.split(":seed:")[0])
        )
        assert saved_requests is not None
        owner = self._question_owner(saved_requests[1].principal, context)
        grant = None if self._authorizer is None else self._authorizer(principal, owner)
        if (
            grant is None
            or not grant.required_compartments <= principal.compartments
            or (grant.actor_object_id != question.recipient_object_id)
        ):
            raise PermissionError("Only the authorized named recipient can answer this question")
        if request.corrects_evidence_id is not None:
            original = self._evidence.get(
                principal.tenant_id, request.corrects_evidence_id, principal
            )
            attrs = {} if original is None else dict(original.candidate.attributes)
            if attrs.get("question_id") != request.question_id or attrs.get(
                "actor_object_id"
            ) != str(grant.actor_object_id):
                raise PermissionError("Correct only your own accessible answer to this question")
        with self._connect() as connection:
            row = connection.execute(
                "SELECT terminal_outcome,learning_run_id FROM "
                "semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND seed_id=%s",
                (str(principal.tenant_id), request.question_id),
            ).fetchone()
        if row is None:
            raise PermissionError("Issued question outcome is absent")
        inquiry_ids = row[0]["investigation_ids"]
        if len(inquiry_ids) != 1:
            raise ValueError("Human question must link one canonical inquiry")
        saved_action = self.requests.issued_action(principal.tenant_id, request.question_id)
        if saved_action is not None and saved_action[0] != inquiry_ids[0]:
            raise PermissionError("The action does not belong to this inquiry")
        inquiry_id = saved_action[0] if saved_action is not None else inquiry_ids[0]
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
                    ("SELECT 1 FROM evidence.append_receipts WHERE tenant_id=%s AND command_id=%s"),
                    (str(principal.tenant_id), command),
                ).fetchone()
                appended = append_human_report(
                    cast(Any, borrowed),
                    connection,
                    principal,
                    grant,
                    clock=self._clock,
                    kind="capability_clarification"
                    if context.capability_need
                    else "inquiry_answer",
                    command=command,
                    text=request.response_text,
                    snapshot=frozen,
                    evidence_ids=tuple(
                        sorted(reply_evidence | {EvidenceId(r[0]) for r in sources})
                    ),
                    object_ids=tuple(
                        sorted(
                            {
                                *reply_objects,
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
                        ("investigation_id", inquiry_id),
                        *(
                            (("action_target_object_id", str(saved_action[2].target_object_id)),)
                            if saved_action is not None
                            else ()
                        ),
                        *(
                            (
                                ("capability_id", context.capability_need.capability.capability_id),
                                (
                                    "capability_version",
                                    str(context.capability_need.capability.version),
                                ),
                            )
                            if context.capability_need
                            else ()
                        ),
                        ("condition", question.condition),
                        *(
                            ((("corrects_evidence_id", str(request.corrects_evidence_id)),))
                            if request.corrects_evidence_id
                            else ()
                        ),
                        ("response_kind", "attributed_capability_report_not_verified_performance"),
                    ),
                )
                if context.capability_need is None:
                    self.requests.reply(
                        connection, principal, request, appended.evidence.evidence_id
                    )
                assert self._authorizer is not None
                if self._authorizer(principal, owner) != grant:
                    raise PermissionError("Capability reply permission changed")
                return CapabilityAnswerReceipt(
                    evidence_id=appended.evidence.evidence_id,
                    question_id=request.question_id,
                    investigation_id=inquiry_id,
                    replayed=prior is not None,
                )
        except EvidenceCommandConflict as error:
            raise ValueError("Answer command payload changed") from error

    def review_source_group(
        self, principal: PrincipalContext, evidence_id: EvidenceId
    ) -> CapabilityInquiryReview:
        identifiers = self.contribution_evidence_ids(principal, evidence_id)
        command = "media-source:" + str(evidence_id)
        prior = self._saved_requests(principal, self._review_run_id(principal, command))
        if prior is not None:
            need = prior[0].human_need
            assert need is not None
            return self.review(principal, need, command)
        with self._connect() as c:
            focus = c.execute(
                "SELECT DISTINCT object_id FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s AND basis_evidence_ids && %s::text[] ORDER BY object_id LIMIT 8",
                (str(principal.tenant_id), list(identifiers)),
            ).fetchall()
        if not focus:
            raise HumanReportNeedsContext("Source group needs a supported company State anchor")
        snapshot = self._retrieval.freeze_snapshot(
            principal.tenant_id, principal, self._review_run_id(principal, command)
        )
        states = self._loop._object_states.load(
            principal.tenant_id, principal, snapshot, tuple(ObjectId(r[0]) for r in focus)
        )
        anchors = tuple(
            sorted(
                {
                    e.entry_version_id
                    for t in states.targets
                    if t.current is not None
                    for e in t.current.active_entries
                    if e.formation_mode == "observed"
                    and set(identifiers).intersection(e.basis_evidence_ids)
                }
            )
        )[:64]
        if not anchors:
            raise HumanReportNeedsContext("Source group has no current accessible State anchor")
        need = HumanInquiryNeed(
            requested_outcome="Understand what these captured source readings change about company work.",
            materiality="Preserve machine-reading uncertainty while identifying consequential mechanisms, missing facts and useful next inquiries.",
            source_entry_version_ids=anchors,
            focus_object_ids=tuple(ObjectId(r[0]) for r in focus),
            answer_evidence_id=evidence_id,
            answer_evidence_ids=identifiers,
        )
        return self.review(principal, need, command)

    def contribution_evidence_ids(
        self, principal: PrincipalContext, evidence_id: EvidenceId
    ) -> tuple[EvidenceId, ...]:
        with self._connect() as c:
            row = c.execute(
                "SELECT media_evidence_ids FROM semantic_runs.human_request_events WHERE tenant_id=%s AND evidence_id=%s",
                (str(principal.tenant_id), str(evidence_id)),
            ).fetchone()
        identifiers = tuple(EvidenceId(i) for i in row[0]) if row and row[0] else (evidence_id,)
        if evidence_id not in identifiers or len(set(identifiers)) != len(identifiers):
            raise ValueError("Contribution source group is invalid")
        if len(self._evidence.get_many(principal.tenant_id, identifiers, principal)) != len(
            identifiers
        ):
            raise PermissionError("Contribution source group is unavailable")
        return identifiers

    def ingest_report(
        self,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
        *,
        runner: "SharedIdentityBatchRunner",
    ) -> None:
        evidence = self._evidence.get(principal.tenant_id, evidence_id, principal)
        with self._connect() as c:
            media_source = c.execute(
                "SELECT 1 FROM semantic_runs.human_request_events WHERE tenant_id=%s AND evidence_id=%s AND action='media_source'",
                (str(principal.tenant_id), str(evidence_id)),
            ).fetchone()
        if evidence is None or (
            not media_source
            and str(evidence.candidate.source_instance_id)
            not in {
                "fyralis:human-feedback:v1",
                "fyralis:human-media:v1",
                "fyralis:human-inquiry-answers:v1",
                "fyralis:human-capability-clarifications:v1",
            }
        ):
            raise PermissionError("Human report unavailable")
        identifiers = self.contribution_evidence_ids(principal, evidence_id)
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT r.identity_ready,b.status,r.event_id,r.status,r.evidence_id "
                "FROM evidence.route_outbox r LEFT JOIN "
                "workflow_assimilation.batch_members m "
                "USING(tenant_id,event_id) LEFT JOIN "
                "workflow_assimilation.batches b "
                "USING(tenant_id,batch_id) WHERE r.tenant_id=%s AND "
                "r.evidence_id=ANY(%s) "
                "AND r.semantic_route='assimilate' ORDER BY array_position(%s::text[],r.evidence_id)",
                (str(principal.tenant_id), list(identifiers), list(identifiers)),
            ).fetchall()
        if len(rows) != len(identifiers):
            raise ValueError("Contribution requires one original native intake route per source")
        if any(route[1] is not None and route[1] != "complete" for route in rows):
            raise ValueError(
                "Existing answer batch requires explicit recovery; no automatic resume"
            )
        if not all(route[1] == "complete" and route[3] == "published" for route in rows):
            frozen_routes = (
                tuple(route[2] for route in rows) if any(route[0] for route in rows) else None
            )
            processed = runner.run(
                principal,
                identifiers,
                route_event_ids=frozen_routes,
                claim_mixed_routes=frozen_routes is not None
                and not all(route[0] for route in rows),
            )
            if not processed.acknowledged or processed.batch.status != "complete":
                raise ValueError(
                    "Native answer intake did not complete; no reassessment dispatched"
                )

    def process_answer(
        self,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
        *,
        runner: "SharedIdentityBatchRunner",
    ) -> CapabilityInquiryReview | WorkflowAnswerApplied:
        "Explicitly selected processing; never resume an unfinished source batch or pause."
        evidence = self._evidence.get(principal.tenant_id, evidence_id, principal)
        if evidence is None or str(evidence.candidate.source_instance_id) not in {
            "fyralis:human-capability-clarifications:v1",
            "fyralis:human-media:v1",
            "fyralis:human-inquiry-answers:v1",
        }:
            raise PermissionError("Capability answer is absent or inaccessible")
        attrs = self._report_attributes(principal, evidence)
        context, issued_output = self._issued(principal, attrs["question_id"])
        with self._connect() as connection:
            origin = connection.execute(
                "SELECT learning_run_id FROM semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND seed_id=%s",
                (str(principal.tenant_id), attrs["question_id"]),
            ).fetchone()
        saved = self._saved_requests(principal, RunId(origin[0])) if origin else None
        if saved is None or saved[1].principal != principal:
            raise PermissionError("Process answers as the original Learning principal")
        question = issued_output.human_question
        direct = (
            context.capability_need is None
            and question is not None
            and question.observation_to_record is not None
            and str(evidence.candidate.source_instance_id) == "fyralis:human-inquiry-answers:v1"
            and self._work_result_route(principal, evidence_id) is not None
        )
        if direct:
            self._issued(principal, attrs["question_id"], require_delivery=True)
        else:
            self.ingest_report(principal, evidence_id, runner=runner)
        original_need = context.capability_need or context.human_need
        from .workflow_evidence_needs import (
            WorkflowInquiryDecision,
            is_reviewed_workflow_question,
            reviewed_loop,
        )

        workflow_answer = isinstance(
            original_need, HumanInquiryNeed
        ) and is_reviewed_workflow_question(
            self,
            principal,
            original_need,
            attrs["question_id"],
        )
        if workflow_answer:
            investigation_id = attrs["investigation_id"]
            linked = runner.app.investigations.read_current_with_state_evidence(
                principal,
                (investigation_id,),
            )
            if linked and evidence_id in linked[0][1]:
                return WorkflowAnswerApplied(investigation_id=investigation_id)
        if original_need is None:
            with self._connect() as c:
                focus = c.execute(
                    (
                        "SELECT focus_object_ids FROM semantic_runs.investigations WHERE "
                        "tenant_id=%s"
                        " AND investigation_id=%s"
                    ),
                    (str(principal.tenant_id), attrs["investigation_id"]),
                ).fetchone()
            if focus is None:
                raise PermissionError("Inquiry unavailable")
            if direct and question is not None:
                anchors = (
                    *(item.entry_version_id for item in question.routing_observations),
                    *issued_output.basis_entry_version_ids,
                )
            else:
                anchors = tuple(
                    sorted({e.entry_version_id for t in context.trajectories for e in t.entries})
                )
            original_need = HumanInquiryNeed(
                requested_outcome=context.hypothesis,
                materiality=context.why_useful,
                source_entry_version_ids=tuple(sorted(tuple(dict.fromkeys(anchors))[:64])),
                focus_object_ids=tuple(focus[0]),
            )
        command = "answer:" + str(evidence_id)
        prior = self._saved_requests(principal, self._review_run_id(principal, command))
        if prior is not None:
            # The answer may itself have resolved the inquiry. Replay the originally frozen
            # decision rather than changing a saved command when that inquiry progresses.
            need = prior[0].capability_need or prior[0].human_need
            assert need is not None
        else:
            with self._connect() as connection:
                inquiry = connection.execute(
                    "SELECT status FROM semantic_runs.investigations "
                    "WHERE tenant_id=%s AND investigation_id=%s",
                    (str(principal.tenant_id), attrs["investigation_id"]),
                ).fetchone()
            need = original_need.model_copy(
                update={
                    "resume_investigation_id": attrs["investigation_id"]
                    if inquiry and inquiry[0] == "open"
                    else None,
                    "answer_evidence_id": evidence_id,
                    "answered_question": issued_output.human_question.question
                    if issued_output.human_question is not None
                    else None,
                    **(
                        {
                            "answer_evidence_ids": self.contribution_evidence_ids(
                                principal, evidence_id
                            )
                        }
                        if str(evidence.candidate.source_instance_id) == "fyralis:human-media:v1"
                        or len(self.contribution_evidence_ids(principal, evidence_id)) > 1
                        else {"answer_evidence_ids": ()}
                    ),
                }
            )
            if isinstance(need, HumanInquiryNeed):
                need = HumanInquiryNeed.model_validate_json(
                    json.dumps(
                        {
                            **need.model_dump(mode="json"),
                            "report_owner_object_id": self._question_owner(principal, context),
                        }
                    )
                )
            else:
                need = CapabilityNeed.model_validate_json(need.model_dump_json())
        if workflow_answer:
            return self.review(
                principal,
                need,
                command,
                loop=reviewed_loop(
                    runner.app, WorkflowInquiryDecision(None, reply=evidence), clock=self._clock
                ),
            )
        review = self.review(principal, need, command, continue_work_result=direct)
        if direct and review.result.status == "completed":
            applied = runner.app.investigations.read_current_with_state_evidence(
                principal,
                (attrs["investigation_id"],),
            )
            if not applied or evidence_id not in applied[0][1]:
                raise ValueError("Signed work result review did not update the original inquiry")
            self._acknowledge_work_result(principal, evidence_id)
        return review

    def _work_result_route(
        self,
        principal: PrincipalContext,
        evidence_id: EvidenceId,
    ) -> tuple[str, str] | None:
        with self._connect() as connection:
            return connection.execute(
                "SELECT r.event_id,r.status FROM evidence.route_outbox r "
                "WHERE r.tenant_id=%s AND r.evidence_id=%s AND r.semantic_route='assimilate' "
                "AND NOT r.identity_ready AND r.reassessment_of_event_id IS NULL AND NOT EXISTS ("
                "SELECT 1 FROM workflow_assimilation.batch_members b "
                "WHERE b.tenant_id=r.tenant_id AND b.event_id=r.event_id)",
                (str(principal.tenant_id), str(evidence_id)),
            ).fetchone()

    def _acknowledge_work_result(
        self, principal: PrincipalContext, evidence_id: EvidenceId
    ) -> None:
        """A scoped work-result review consumes its held evidence route after publication."""
        route = self._work_result_route(principal, evidence_id)
        if route is None:
            raise ValueError("Signed work result no longer has its scoped intake route")
        event_id, status = route
        if status == "published":
            return
        owner = f"signed-work-result:{uuid4()}"
        with self._connect() as connection, connection.transaction():
            ledger = self._evidence.on_connection(connection)
            events = ledger.claim_identity_sources(
                principal.tenant_id, (evidence_id,), owner, self._clock.now() + timedelta(minutes=1)
            )
            if tuple(event.event_id for event in events) != (event_id,):
                raise ValueError("Signed work result intake route changed")
            ledger.acknowledge_outbox_batch(principal.tenant_id, (event_id,), owner)


# Historical public name delegates to the same implementation and persisted receipts.
CapabilityInquiryService = HumanInquiryService
HumanAnswer = CapabilityHumanAnswer
HumanInquiryReview = CapabilityInquiryReview
