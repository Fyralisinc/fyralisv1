from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Generator, Iterable
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from pydantic import ValidationError

from fyralis.answering.errors import (
    QuestionCitationError,
    QuestionCoverageChanged,
    QuestionInputsChanged,
    QuestionNotAnswered,
)
from fyralis.answering.steps import drive_steps
from fyralis.answering.types import (
    GroundedAnswer,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedAnswerSegment,
    ReleasedCitation,
    ReleasedQuestionAnswer,
)
from fyralis.evidence import DocumentCatalog, DocumentCitationMetadata, EvidenceReader
from fyralis.foundation import (
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    PropositionId,
    RunHandle,
)
from fyralis.objects import Object, ObjectReader
from fyralis.retrieval import (
    BootstrapMode,
    Bootstrapper,
    BootstrapRequest,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextTrigger,
    CoverageLimitations,
    EvidenceHydrator,
    ExposureResolver,
    ReconciliationCoverage,
    ReconciliationCoverageInput,
    RetrievalBudget,
    RetrievalHandleError,
    RetrievalLane,
    RetrievalNotFound,
    RetrievalSnapshot,
    Retriever,
    SearchAnchorSet,
    SearchRequest,
    make_run_handle,
)
from fyralis.semantic_loop import (
    GOAL_READING_GUIDANCE,
    AnswerSearchCoverage,
    LearningRunInput,
    PostgresCapabilityStore,
    QuestionInputClosure,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticInputDenied,
    SemanticRunOutcome,
    SemanticRunRequest,
    strip_citations,
)
from fyralis.semantic_loop import SemanticQuestionInputsChanged
from fyralis.semantic_loop import InvestigationDecisionEffect
from fyralis.semantic_loop import without_conversation_history
from fyralis.workflows import ReconciliationCoverageReader, SemanticRunner

if TYPE_CHECKING:
    from fyralis.answering.product_requests import PostgresProductRequests
    from fyralis.answering.question_index import QuestionIndex
    from fyralis.semantic_loop import GoalVersion, PostgresGoalStore, PostgresObjectLocalStateStore


def _answer_digest(answer: GroundedAnswer, *, version: int) -> str:
    # JSONB preserves object meaning, not dictionary insertion order. New receipts
    # hash the same canonical JSON shape on issuance and after persisted decoding.
    # Legacy receipts retain their original byte contract without normalization.
    payload = (
        json.dumps(
            answer.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        if version == 3
        else answer.model_dump_json()
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _product_source_references(request: QuestionRequest) -> tuple[str, ...]:
    from fyralis.semantic_loop import (
        broader_state_requested,
        source_references,
        state_retrieval_question,
    )

    current = source_references(request.question)
    if current or not (
        request.config.product_question
        and request.config.prompt_version.startswith(
            (
                "product-ask-v33-",
                "product-ask-v34-",
                "product-ask-v35-",
                "product-ask-v36-",
                "product-ask-v37-",
            )
        )
        and request.goal_id is None
        and not broader_state_requested(request.question)
    ):
        return current
    # Only the earlier user question supplies referents; assistant prose remains
    # orientation, and a selected Goal never inherits company-source restrictions.
    return source_references(state_retrieval_question(request.question))


def _product_linked_work_question(request: QuestionRequest) -> str | None:
    from fyralis.retrieval import linked_work_references

    question = request.user_message or request.question
    if (
        request.config.product_question
        and len(question) <= 1_000
        and linked_work_references(question)
    ):
        return question
    return None


@dataclass(frozen=True)
class CurrentInputAccess:
    principal: PrincipalContext
    evidence_ids: frozenset[EvidenceId]
    visible_evidence: frozenset[EvidenceId]
    object_ids: frozenset[ObjectId]
    visible_objects: frozenset[ObjectId]


class QuestionAnsweringService:
    """Shared reasoning and protected receipts for Goal workflows and Ask fallback.

    Product routing and durable requests live in product.ask, stored_answers and
    product_requests. The shared native service is active code, not a retired Ask path.
    """

    def __init__(
        self,
        bootstrapper: Bootstrapper,
        semantic_runner: SemanticRunner,
        coverage_reader: ReconciliationCoverageReader,
        evidence_reader: EvidenceReader,
        document_catalog: DocumentCatalog | None = None,
        *,
        goal_store: PostgresGoalStore | None = None,
        object_reader: ObjectReader | None = None,
        state_reader: PostgresObjectLocalStateStore | None = None,
        question_index: QuestionIndex | None = None,
        product_requests: PostgresProductRequests | None = None,
        product_config: SemanticExecutionConfig | None = None,
        ask_turn_interpreter: Callable[..., Any] | None = None,
        staff_subscription_proposer: Callable[..., Any] | None = None,
        management_brief_interpreter: Callable[..., Any] | None = None,
        capability_reader: PostgresCapabilityStore | None = None,
        learning_input_authorizer: Callable[[PrincipalContext, LearningRunInput], None]
        | None = None,
    ) -> None:
        self.capability_reader = capability_reader
        self._learning_input_authorizer = learning_input_authorizer
        self._bootstrapper = bootstrapper
        self._semantic_runner = semantic_runner
        self._coverage_reader = coverage_reader
        self._evidence_reader = evidence_reader
        self._current_input_access: ContextVar[CurrentInputAccess | None] = ContextVar(
            "current_question_input_access",
            default=None,
        )
        self._document_catalog = document_catalog
        self._goal_store = goal_store
        self._object_reader = object_reader
        self._state_reader = state_reader
        self._question_index = question_index
        self.product_requests = product_requests
        self.product_config = product_config or SemanticExecutionConfig()
        self.ask_turn_interpreter = ask_turn_interpreter
        self.staff_subscription_proposer = staff_subscription_proposer
        self.management_brief_interpreter = management_brief_interpreter

    @contextmanager
    def authorization_boundary(self) -> Generator[object, None, None]:
        """Share existing input checks within one read-only host segment.

        Callers must close this scope before yielding to a model or saving canonical
        changes. A new segment gets fresh permissions; failed nested checks discard
        tentative results through the capability reader's existing boundary.
        """
        boundary = (
            self.capability_reader.authorization_boundary()
            if self.capability_reader is not None
            else nullcontext()
        )
        try:
            with boundary as authorized:
                yield authorized
        except SemanticInputDenied as error:
            # Let the native boundary discard tentative grants before translating
            # expected denial. Receipt corruption and host faults remain faults.
            raise QuestionNotAnswered(str(error)) from error

    def _reauthorize_inputs(
        self,
        request: SemanticRunRequest,
        inputs: QuestionInputClosure,
        *,
        historical: bool,
        committed_inquiry_effects: tuple[InvestigationDecisionEffect, ...] = (),
    ) -> None:
        """Check identical receipts once inside the existing fresh read boundary."""
        verifier = getattr(self._semantic_runner, "reauthorize_question_inputs", None)
        if verifier is None or not inputs.contexts:
            raise QuestionNotAnswered("Complete question input authorization is unavailable")
        with self.authorization_boundary() as authorized:
            checked = authorized if isinstance(authorized, set) else set()
            key = (
                "question-input:"
                + hashlib.sha256(
                    json.dumps(
                        [
                            str(request.tenant_id),
                            request.principal.model_dump(mode="json"),
                            request.mode.value,
                            request.context.snapshot.model_dump(mode="json"),
                            historical,
                            [
                                effect.model_dump(mode="json")
                                for effect in committed_inquiry_effects
                            ],
                            inputs.model_dump(mode="json"),
                        ],
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                ).hexdigest()
            )
            if key not in checked:
                committed = (
                    {"committed_inquiry_effects": committed_inquiry_effects}
                    if committed_inquiry_effects
                    else {}
                )
                try:
                    verifier(request, inputs, historical=historical, **committed)
                except SemanticQuestionInputsChanged as error:
                    raise QuestionInputsChanged(str(error)) from error
                checked.add(key)

    def ask_product(
        self, request: QuestionRequest, *, state_entry_version_id: str | None = None
    ) -> GroundedAnswer:
        """Product cascade. Specialized assessments keep their native receipt path.

        Exact questions and explicitly selected current State can be released verbatim.
        Discovery rank alone never permits answer reuse. No provider attempt or semantic
        journal row is invented for a lookup that performs zero inference.
        """
        from fyralis.answering.stored_answers import (
            assignment_acknowledgement,
            clarify_subject,
            stored_answer,
        )

        answer = assignment_acknowledgement(self, request) or stored_answer(
            self,
            request,
            state_entry_version_id=state_entry_version_id,
        )
        if answer is not None:
            return answer
        request = self.prepare_product_context(request)
        clarification = clarify_subject(self, request)
        if clarification is not None:
            return clarification
        return self.ask(request).model_copy(update={"answer_origin": "synthesis"})

    def prepare_product_context(self, request: QuestionRequest) -> QuestionRequest:
        from fyralis.semantic_loop import (
            recent_company_question,
            state_retrieval_question,
        )

        # Explicit references use frozen lexical State discovery after the native
        # source reader has established identity and access; no embedding is needed.
        if (
            request.state_candidate_version_ids
            or self._question_index is None
            or _product_source_references(request)
            or _product_linked_work_question(request)
            or recent_company_question(request.question)
        ):
            return request
        from fyralis.semantic_loop import ObjectLocalStateConflict, comparison_question

        try:
            ranked = self._question_index.nominate(
                request.tenant_id,
                request.conversation_search_question or state_retrieval_question(request.question),
                answer_context=True,
                limit=32 if comparison_question(request.question) else 8,
            )
        except ObjectLocalStateConflict:
            return request
        return request.model_copy(
            update={"state_candidate_version_ids": tuple(r[0] for r in ranked)}
        )

    def freeze_product_request(self, request: QuestionRequest) -> RetrievalSnapshot:
        self.reauthorize_feedback(request)
        return self._bootstrapper.freeze_snapshot(
            request.tenant_id, request.principal, request.question_run_id, snapshot=request.snapshot
        )

    def ask(self, request: QuestionRequest) -> GroundedAnswer:
        return cast(GroundedAnswer, self._ask(request, with_receipt=False))

    def ask_with_receipt(self, request: QuestionRequest) -> ReleasedQuestionAnswer:
        return cast(ReleasedQuestionAnswer, self._ask(request, with_receipt=True))

    def _ask(
        self,
        request: QuestionRequest,
        *,
        with_receipt: bool,
    ) -> GroundedAnswer | ReleasedQuestionAnswer:
        return drive_steps(
            self.answer_steps(request, with_receipt=with_receipt), self._semantic_runner.run
        )

    def answer_steps(
        self,
        request: QuestionRequest,
        *,
        with_receipt: bool = True,
    ) -> Generator[SemanticRunRequest, SemanticRunOutcome, GroundedAnswer | ReleasedQuestionAnswer]:
        """The ordinary question preparation/release around an externally driven native turn."""
        if request.goal_saved_selection is not None:
            raise QuestionNotAnswered("Saved Goal context needs native preparation")
        with self.authorization_boundary():
            self.reauthorize_feedback(request)
            coverage = self._coverage(request)
            required = set(request.required_evidence_ids)
            if request.goal_assessment_context is not None:
                required.update(request.goal_assessment_context.required_evidence_ids)
            delivery_budget = RetrievalBudget(
                max_results=min(100, max(10, len(required))),
                max_characters=min(100_000, request.config.bootstrap_max_characters),
            )
            retrieval_question = (
                (
                    request.conversation_search_question
                    or without_conversation_history(request.question)
                )
                if request.config.product_question
                else request.question
            )
            bootstrap = BootstrapRequest(
                mode=BootstrapMode.ANSWER,
                scope_id=request.question_run_id,
                snapshot=request.snapshot,
                question=retrieval_question,
                # The actor is trusted orientation and a State nomination seed, not a
                # requirement that every source bind to the person asking.
                object_ids=(),
                reconciliation_coverage=coverage,
                budget=delivery_budget,
            )
            # Product can start from nominated State or a selected Goal's exact source
            # pointers. Reserve initial delivery for those before optional broad recall.
            from fyralis.semantic_loop import (
                explicit_source_read,
                recent_company_question,
                requires_originals,
                state_retrieval_question,
            )
            from fyralis.semantic_loop import linked_source_question

            assignment_originals = request.message_assignment_context is not None and bool(
                request.context_evidence_ids
            )
            linked_source = None
            reference_question = None
            source_reads: tuple[str, ...] = ()
            if request.config.product_question and not assignment_originals:
                reference_question = _product_linked_work_question(request)
                if reference_question is None:
                    linked_source = linked_source_question(request.question)
                if linked_source is None and reference_question is None:
                    source_reads = _product_source_references(request)
            state_candidate_version_ids = request.state_candidate_version_ids
            state_first = bool(
                request.config.product_question
                and (
                    source_reads
                    or linked_source
                    or reference_question
                    or assignment_originals
                    or request.state_candidate_version_ids
                    or request.goal_id is not None
                    or recent_company_question(request.question)
                    or (
                        requires_originals(request.question)
                        and state_retrieval_question(request.question) != retrieval_question
                    )
                )
            )
            context = (
                self._state_first_context(request, bootstrap, coverage)
                if state_first or request.goal_id is not None
                else self._bootstrapper.bootstrap(request.tenant_id, request.principal, bootstrap)
            )
            if not state_first and retrieval_question != request.question:
                # Dialogue informs the answer after ranked retrieval has issued its evidence.
                context = context.model_copy(
                    update={
                        "trigger": context.trigger.model_copy(
                            update={"question": request.question}
                        ),
                    }
                )
            if source_reads or linked_source or reference_question:
                try:
                    source_request = SearchRequest(
                        questions=(
                            reference_question
                            or linked_source
                            or "Read the explicitly requested source originals.",
                        ),
                        source_reads=source_reads,
                        snapshot=context.snapshot,
                        anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
                        budget=bootstrap.budget,
                    )
                except ValidationError as error:
                    raise QuestionNotAnswered(
                        "Source read requires an exact locator or supported issue key; "
                        "use the locator from available source metadata."
                    ) from error
                try:
                    found = (
                        cast(Retriever, self._bootstrapper)
                        .search(
                            request.tenant_id,
                            request.principal,
                            source_request,
                        )
                        .results
                    )
                except RetrievalNotFound as error:
                    if (
                        reference_question
                        or linked_source
                        or explicit_source_read(request.question)
                    ):
                        raise QuestionNotAnswered(str(error)) from error
                    # An incidental ticket/incident ID may not have its own captured record.
                    # Preserve the authorized State nomination and ordinary semantic search.
                    source_reads = ()
                    found = context
                except RetrievalHandleError as error:
                    raise QuestionNotAnswered(str(error)) from error
                if source_reads or linked_source or reference_question:
                    state_candidate_version_ids = ()
                if (
                    len(source_reads) == 1
                    and not requires_originals(request.question)
                    and self._state_reader is not None
                ):
                    discovered = self._state_reader.search(
                        request.tenant_id,
                        request.principal,
                        context.snapshot,
                        request.question,
                        candidate_entry_version_ids=request.state_candidate_version_ids,
                        embedding_discovery=False,
                    )
                    family = {item.handle for item in found.visible_evidence}
                    state_candidate_version_ids = tuple(
                        dict.fromkeys(
                            entry.entry_version_id
                            for target in discovered.targets
                            if target.current is not None
                            for entry in target.current.active_entries
                            if all(
                                make_run_handle(
                                    request.tenant_id,
                                    context.snapshot,
                                    HandleKind.EVIDENCE,
                                    str(eid),
                                )
                                in family
                                for eid in entry.full_support_evidence_ids
                            )
                        )
                    )
                # Multi-reference questions retain the existing raw family union: one
                # matching State must not silently stand in for a different requested key.
                # The exact reader above always preserves missing/ambiguous/access checks.
                # The exact originals are already read and authorized. Keep them beside
                # qualified State so a missing detail needs no duplicate read/model turn.
                context = found.model_copy(
                    update={
                        "trigger": context.trigger,
                        "unsettled_reconciliation_coverage": (
                            context.unsettled_reconciliation_coverage
                        ),
                    }
                )
            selected_goal = None
            goal_publication_sequence = None
            goal_processing_warnings: tuple[str, ...] = ()
            selected_names: dict[ObjectId, str] = {}
            selected_objects: dict[ObjectId, Object] = {}
            goal_history: tuple[GoalVersion, ...] = ()
            goal_history_complete = False
            if request.goal_id is not None:
                if self._goal_store is None or self._object_reader is None:
                    raise QuestionNotAnswered("Goal reading is unavailable")
                goal_context = self._goal_store.load(
                    request.tenant_id,
                    request.principal,
                    context.snapshot,
                    goal_ids=(request.goal_id,),
                    publication_sequence=request.goal_publication_sequence,
                )
                if len(goal_context.goals) != 1:
                    raise QuestionNotAnswered(
                        "Selected Goal is absent or inaccessible at the snapshot"
                    )
                selected_goal = goal_context.goals[0]
                if request.goal_saved_context is not None and (
                    selected_goal.version_id != request.goal_saved_context.goal_version_id
                ):
                    raise QuestionNotAnswered("Saved assessment belongs to another Goal version")
                if request.goal_next_context is not None and (
                    selected_goal.version_id != request.goal_next_context.goal_version_id
                    or selected_goal.status != "active"
                ):
                    raise QuestionNotAnswered("Next requires the selected active Goal version")
                goal_publication_sequence = goal_context.publication_sequence
                selected_names = self._goal_names(request, selected_goal, objects=selected_objects)
                goal_history = self._goal_history(
                    request, context.snapshot, selected_goal, goal_publication_sequence
                )
                goal_history_complete = len(goal_history) == selected_goal.version and all(
                    item.version == selected_goal.version - index
                    for index, item in enumerate(goal_history)
                )
                goal_processing_warnings = self._goal_store.processing_warnings(
                    request.tenant_id, request.principal, context.snapshot, selected_goal
                )
                orientation = {
                    "goal_id": selected_goal.goal_id,
                    "goal_version_id": selected_goal.version_id,
                    "owner": selected_names[selected_goal.owner_object_id],
                    "desired_state": selected_goal.desired_state,
                    "standing": selected_goal.standing,
                    "status": selected_goal.status,
                    "close_reason": selected_goal.close_reason,
                    "processing_warnings": goal_processing_warnings,
                    "target_history_newest_first": [
                        {
                            "version_id": item.version_id,
                            "version": item.version,
                            "operation": item.operation,
                            "desired_state": item.desired_state,
                            "status": item.status,
                            "close_reason": item.close_reason,
                            "recorded_at": item.created_at.isoformat(),
                            "effective_at": None
                            if item.effective_at is None
                            else item.effective_at.isoformat(),
                        }
                        for item in goal_history
                    ],
                    "target_history_complete": goal_history_complete,
                    "grounded_objects": [
                        selected_names[item] for item in selected_goal.grounded_object_ids
                    ],
                    "contextual_objects": [
                        selected_names[item]
                        for item in getattr(selected_goal, "contextual_object_ids", ())
                    ],
                }
                bootstrap = bootstrap.model_copy(
                    update={
                        "snapshot": context.snapshot,
                        "question": (
                            request.question
                            + "\nSelected pursuit (orientation, not independent Evidence):\n"
                            + json.dumps(orientation, sort_keys=True)
                            + GOAL_READING_GUIDANCE
                        ),
                    }
                )
                source_profile = (
                    bool(required)
                    or request.config.product_question
                    or (
                        bool(request.context_evidence_ids)
                        and (
                            request.goal_next_context is not None
                            or request.goal_outcome_context is not None
                        )
                    )
                    or (
                        request.config.goal_gap
                        and request.config.prompt_version.endswith(
                            (
                                ":goal-gap-v7",
                                ":goal-gap-v8",
                                ":goal-gap-v9",
                                ":goal-gap-v10",
                                ":goal-gap-v11",
                                ":goal-gap-v12",
                                ":goal-gap-v13",
                                ":goal-gap-v14",
                                ":goal-gap-v15",
                                ":goal-gap-v16",
                            )
                        )
                    )
                )
                if source_profile:
                    # Reserve the existing allowance for the selected version's original support.
                    # Optional keyword recall can continue through the ordinary Search path.
                    bootstrap = bootstrap.model_copy(
                        update={
                            "budget": RetrievalBudget(max_results=1, max_characters=256),
                        }
                    )
                context = (
                    context.model_copy(
                        update={
                            "trigger": context.trigger.model_copy(
                                update={"question": bootstrap.question}
                            )
                        }
                    )
                    if state_first or source_profile
                    else self._bootstrapper.bootstrap(
                        request.tenant_id, request.principal, bootstrap
                    )
                )
                if source_profile:
                    context = context.model_copy(
                        update={
                            "budget_report": type(context.budget_report).model_validate(
                                context.budget_report.model_dump() | delivery_budget.model_dump()
                            ),
                        }
                    )
                    context = self._selected_originals(request, context, selected_goal)
                elif request.config.goal_gap and request.config.prompt_version.endswith(
                    ":goal-gap-v6"
                ):
                    context = self._selected_originals(request, context, selected_goal)
            elif assignment_originals:
                context = self._selected_originals(request, context)
            if selected_objects:
                # These exact identities were already freshly read for Goal orientation.
                # Keep them usable even when an original binds only its document. This
                # adds identity metadata, not State, factual support or a second Search.
                objects = {item.handle: item for item in context.resolved_objects}
                for object_id, item in selected_objects.items():
                    handle = make_run_handle(
                        request.tenant_id, context.snapshot, HandleKind.OBJECT, str(object_id)
                    )
                    objects.setdefault(
                        handle,
                        ContextObject(
                            handle=handle,
                            kind=item.kind.value,
                            canonical_name=item.canonical_name,
                        ),
                    )
                context = context.model_copy(update={"resolved_objects": tuple(objects.values())})
            semantic_config = request.config
            borrowed = (
                context.budget_report.max_characters - request.config.bootstrap_max_characters
            )
            if required and borrowed > 0:
                # Mandatory originals can consume optional Search capacity, never expand
                # the admitted total. Issue the funded split to the semantic journal
                # and Search; retain the caller's exact frozen Question identity.
                rounds = request.config.max_search_rounds
                semantic_config = type(request.config).model_validate(
                    request.config.model_dump()
                    | {
                        "bootstrap_max_characters": context.budget_report.max_characters,
                        "search_max_characters": request.config.search_max_characters
                        - (borrowed + rounds - 1) // rounds,
                    }
                )
            prepared_request = SemanticRunRequest(
                capability_context=request.capability_context,
                learning_run_inputs=request.learning_run_inputs,
                tenant_id=request.tenant_id,
                semantic_run_id=request.question_run_id,
                principal=request.principal,
                mode=RunMode.QUESTION,
                question_state_entry_version_ids=state_candidate_version_ids,
                question_user_message=request.user_message,
                question_reply_target=request.message_reply_target,
                question_work_available=request.message_work_available,
                question_work_id=request.message_work_id,
                question_assignment_context=request.message_assignment_context,
                question_workflow_controls=request.message_workflow_controls,
                question_actor_context=request.actor_context,
                question_actor_object_id=request.actor_object_id,
                goal_next_context=request.goal_next_context,
                goal_outcome_context=request.goal_outcome_context,
                goal_feedback_context=request.goal_feedback_context,
                goal_saved_context=request.goal_saved_context,
                goal_assessment_context=request.goal_assessment_context,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                context=context,
                config=semantic_config,
            )
        outcome = yield prepared_request
        if self._coverage(request) != coverage:
            raise QuestionCoverageChanged(
                "semantic workflow coverage changed during the question run"
            )
        # Receipt release below reauthorizes the full input closure, including uncited
        # reads. Selecting broad new candidates cannot strengthen that check.
        if not with_receipt:
            self._bootstrapper.bootstrap(
                request.tenant_id,
                request.principal,
                bootstrap.model_copy(update={"snapshot": context.snapshot}),
            )
        if self._coverage(request) != coverage:
            raise QuestionCoverageChanged(
                "semantic workflow coverage changed during final answer release"
            )
        if selected_goal is not None:
            assert self._goal_store is not None and goal_publication_sequence is not None
            final_goals = self._goal_store.load(
                request.tenant_id,
                request.principal,
                context.snapshot,
                goal_ids=(selected_goal.goal_id,),
                publication_sequence=goal_publication_sequence,
            )
            if final_goals.goals != (selected_goal,):
                raise QuestionNotAnswered("Selected Goal support changed or became inaccessible")
            if (
                self._goal_history(
                    request, context.snapshot, selected_goal, goal_publication_sequence
                )
                != goal_history
            ):
                raise QuestionNotAnswered("Selected Goal history changed or became inaccessible")
            if self._goal_names(request, selected_goal) != selected_names:
                raise QuestionNotAnswered("Selected Goal grounding changed before release")
            if (
                self._goal_store.processing_warnings(
                    request.tenant_id, request.principal, context.snapshot, selected_goal
                )
                != goal_processing_warnings
            ):
                raise QuestionCoverageChanged("Selected Goal processing changed before release")
        with self.authorization_boundary():
            self.reauthorize_feedback(request)
            answer = _release(
                request, context, outcome, self._document_catalog, self._evidence_reader
            )
            if selected_goal is not None:
                answer = answer.model_copy(
                    update={
                        "goal_id": selected_goal.goal_id,
                        "goal_version_id": selected_goal.version_id,
                        "goal_publication_sequence": goal_publication_sequence,
                        "goal_processing_warnings": goal_processing_warnings,
                        "goal_history_version_ids": tuple(item.version_id for item in goal_history),
                        "goal_history_complete": goal_history_complete,
                    }
                )
            if goal_processing_warnings:
                goal_coverage = answer.coverage_statement.replace(
                    "No known unsettled semantic processing was present in the released context. ",
                    "",
                )
                goal_coverage = (
                    "Goal processing is incomplete: "
                    + " ".join(goal_processing_warnings)
                    + " "
                    + goal_coverage
                )
                answer = answer.model_copy(
                    update={
                        "coverage_statement": goal_coverage,
                        "rendered_text": answer.rendered_text.removesuffix(
                            answer.coverage_statement
                        )
                        + goal_coverage,
                    }
                )
            if selected_goal is not None and not goal_history_complete:
                history_coverage = (
                    "Goal target history is partial: only bounded authorized versions are shown; "
                    "missing versions do not establish that no other target changes occurred. "
                ) + answer.coverage_statement
                answer = answer.model_copy(
                    update={
                        "coverage_statement": history_coverage,
                        "rendered_text": answer.rendered_text.removesuffix(
                            answer.coverage_statement
                        )
                        + history_coverage,
                    }
                )
            if not with_receipt:
                return answer
            if outcome.question_inputs is None:
                raise QuestionNotAnswered(
                    "Question run has no complete input authorization receipt"
                )
            released = ReleasedQuestionAnswer(
                answer=answer,
                receipt=QuestionReleaseReceipt(
                    version=3,
                    request=request.model_copy(
                        update={
                            "snapshot": context.snapshot,
                            "goal_publication_sequence": goal_publication_sequence,
                        }
                    ),
                    inputs=outcome.question_inputs,
                    bootstrap=bootstrap.model_copy(update={"snapshot": context.snapshot}),
                    coverage=coverage,
                    answer_digest=_answer_digest(answer, version=3),
                    goal_history=goal_history,
                    goal_names=selected_names,
                    goal_processing_warnings=goal_processing_warnings,
                ),
            )
            self.reauthorize(request.principal, released)
            return released

    def _state_first_context(
        self,
        request: QuestionRequest,
        bootstrap: BootstrapRequest,
        coverage: ReconciliationCoverageInput,
    ) -> ContextBundle:
        """A frozen question with no invented Evidence or claim of a corpus search."""
        snapshot = self._bootstrapper.freeze_snapshot(
            request.tenant_id,
            request.principal,
            request.question_run_id,
            snapshot=request.snapshot,
        )
        return ContextBundle(
            tenant_id=request.tenant_id,
            mode=BootstrapMode.ANSWER,
            snapshot=snapshot,
            trigger=ContextTrigger(mode=BootstrapMode.ANSWER, question=request.question),
            resolved_objects=(),
            source_context=(),
            current_propositions=(),
            historical_predecessors=(),
            directly_affected_propositions=(),
            counterevidence_candidates=(),
            visible_evidence=(),
            why_retrieved=(),
            unsettled_reconciliation_coverage=ReconciliationCoverage(
                scope_id=coverage.scope_id,
                complete=coverage.complete,
                note=coverage.note,
            ),
            retrieval_coverage=CoverageLimitations(
                searched_sources=(),
                **{
                    key: getattr(snapshot, key)
                    for key in (
                        "evidence_cutoff_sequence",
                        "semantic_cutoff_version",
                        "object_cutoff_version",
                        "binding_cutoff_sequence",
                        "document_catalog_version",
                        "document_entitlement_version",
                        "access_policy_version",
                        "access_scope_digest",
                    )
                },
                omissions=(
                    "Initial context reserves delivery for selected knowledge and sources; "
                    "broad Evidence Search was deferred.",
                ),
            ),
            budget_report=BudgetReport(
                max_results=bootstrap.budget.max_results,
                max_characters=bootstrap.budget.max_characters,
                consumed_results=0,
                consumed_characters=0,
            ),
        )

    def _selected_originals(
        self, request: QuestionRequest, context: ContextBundle, goal: GoalVersion | None = None
    ) -> ContextBundle:
        """Deliver explicitly selected originals within the existing budget."""
        evidence = {item.handle: item for item in context.visible_evidence}
        objects = {item.handle: item for item in context.resolved_objects}
        sources = {item.handle: item for item in context.source_context}
        omitted = added_results = added_characters = 0
        # Optional retrieval is one bounded page; mandatory delivery can use the
        # full explicitly admitted bootstrap, including retired Search capacity.
        budget = context.budget_report.model_copy(
            update={
                "max_characters": request.config.bootstrap_max_characters,
            }
        )
        required = tuple(
            dict.fromkeys(
                (
                    *request.required_evidence_ids,
                    *(
                        request.goal_assessment_context.required_evidence_ids
                        if request.goal_assessment_context is not None
                        else ()
                    ),
                )
            )
        )
        if required:
            # Reserve the fixed packet for mandatory originals before optional bootstrap
            # hits. Keep already selected Object/State orientation and account for it.
            removed = sum(len(e.model_dump_json()) for e in evidence.values()) + sum(
                len(s.model_dump_json()) for s in sources.values()
            )
            budget = budget.model_copy(
                update={
                    "consumed_results": max(0, budget.consumed_results - len(evidence)),
                    "consumed_characters": max(0, budget.consumed_characters - removed),
                }
            )
            evidence, sources = {}, {}
        hydrator = cast(EvidenceHydrator, self._bootstrapper)
        identifiers = tuple(
            dict.fromkeys(
                (
                    *required,
                    *request.context_evidence_ids,
                    *(goal.operation_evidence_ids if goal is not None else ()),
                    *(goal.supporting_evidence_ids if goal is not None else ()),
                )
            )
        )
        hydration = (
            hydrator.hydrate_evidence(
                request.tenant_id, request.principal, context.snapshot, identifiers
            )
            if identifiers
            else None
        )
        hydrations = []
        by_handle = {} if hydration is None else {e.handle: e for e in hydration.evidence}
        for identifier in identifiers:
            item = by_handle[
                make_run_handle(
                    request.tenant_id, context.snapshot, HandleKind.EVIDENCE, str(identifier)
                )
            ]
            assert hydration is not None
            handles = {*item.context_object_handles, item.author_object_handle}
            hydrations.append(
                hydration.model_copy(
                    update={
                        "evidence": (item,),
                        "objects": tuple(o for o in hydration.objects if o.handle in handles),
                        "sources": tuple(
                            s for s in hydration.sources if s.handle == item.source_handle
                        ),
                    }
                )
            )
        # Fresh reports and later originals must not lose the fixed allowance to
        # older intent support. Arrival time never makes an old report newer.
        if request.config.prompt_version.endswith(
            (":goal-gap-v13", ":goal-gap-v14", ":goal-gap-v15", ":goal-gap-v16")
        ):
            hydrations.sort(
                key=lambda hydration: max(
                    (
                        (
                            bool((item.signal_type or "").startswith("human_goal_")),
                            item.source_created_at.timestamp()
                            if item.source_created_at
                            else float("-inf"),
                        )
                        for item in hydration.evidence
                    ),
                    default=(False, float("-inf")),
                ),
                reverse=True,
            )
        if request.priority_evidence_ids or required:
            # Native Work pins originals before optional/history leads. Preserve the
            # normal recency order for everything else and retain the same limits.
            priority = {
                make_run_handle(request.tenant_id, context.snapshot, HandleKind.EVIDENCE, str(e)): i
                for i, e in enumerate(dict.fromkeys((*required, *request.priority_evidence_ids)))
            }
            hydrations.sort(
                key=lambda h: min(
                    (priority.get(e.handle, len(priority)) for e in h.evidence),
                    default=len(priority),
                )
            )
        delivered = {
            make_run_handle(request.tenant_id, context.snapshot, HandleKind.EVIDENCE, str(e))
            for e in required
        }
        # Size the actual typed mandatory packet, including deduplicated metadata.
        # Optional hits cannot consume this reservation. Search retains at least its
        # declared minimum per round and the complete input keeps the same total cap.
        mandatory_cost = budget.consumed_characters
        seen_evidence: set[RunHandle] = set()
        seen_objects: set[RunHandle] = set(objects)
        seen_sources: set[RunHandle] = set()
        for hydration in hydrations:
            if not any(e.handle in delivered for e in hydration.evidence):
                continue
            for evidence_item in hydration.evidence:
                if evidence_item.handle not in seen_evidence:
                    mandatory_cost += len(evidence_item.model_dump_json())
                    seen_evidence.add(evidence_item.handle)
            for object_item in hydration.objects:
                if object_item.handle not in seen_objects:
                    mandatory_cost += len(object_item.model_dump_json())
                    seen_objects.add(object_item.handle)
            for source_item in hydration.sources:
                if source_item.handle not in seen_sources:
                    mandatory_cost += len(source_item.model_dump_json())
                    seen_sources.add(source_item.handle)
        shared_capacity = budget.max_characters + request.config.max_search_rounds * (
            request.config.search_max_characters - 256
        )
        if required and mandatory_cost > budget.max_characters:
            if mandatory_cost > shared_capacity:
                raise QuestionNotAnswered(
                    "Required Goal originals exceed admitted input capacity "
                    f"(required_characters={mandatory_cost}, "
                    f"maximum_shared_characters={shared_capacity}); "
                    "retain mandatory evidence and request an explicitly larger input allowance.",
                    error_code="input_incomplete",
                )
            budget = budget.model_copy(update={"max_characters": mandatory_cost})
        for hydration in hydrations:
            new_evidence = tuple(item for item in hydration.evidence if item.handle not in evidence)
            new_objects = tuple(item for item in hydration.objects if item.handle not in objects)
            new_sources = tuple(item for item in hydration.sources if item.handle not in sources)
            cost = sum(
                len(item.model_dump_json()) for item in (*new_evidence, *new_objects, *new_sources)
            )
            count = len(new_evidence)
            if (
                budget.consumed_results + added_results + count > budget.max_results
                or budget.consumed_characters + added_characters + cost > budget.max_characters
            ):
                omitted += count
                continue
            evidence.update((item.handle, item) for item in new_evidence)
            objects.update((item.handle, item) for item in new_objects)
            sources.update((item.handle, item) for item in new_sources)
            added_results += count
            added_characters += cost
        if not delivered <= set(evidence):
            raise QuestionNotAnswered(
                "Required Goal originals exceed the assessment packet "
                f"(required={len(required)}, result_limit={budget.max_results}, "
                f"character_limit={budget.max_characters}); retain mandatory evidence "
                "and request sufficient input capacity.",
                error_code="input_incomplete",
            )
        coverage = context.retrieval_coverage.model_copy(
            update={"searched_sources": tuple(sources)}
        )
        if omitted:
            coverage = coverage.model_copy(
                update={
                    "truncated": True,
                    "omissions": (
                        *coverage.omissions,
                        "Selected Goal original support exceeds bootstrap budget"
                        if goal is not None
                        else "Selected Work readbacks exceed bootstrap budget",
                    ),
                }
            )
        return context.model_copy(
            update={
                "visible_evidence": tuple(evidence.values()),
                "resolved_objects": tuple(objects.values()),
                "source_context": tuple(sources.values()),
                "retrieval_coverage": coverage,
                "budget_report": budget.model_copy(
                    update={
                        "consumed_results": budget.consumed_results + added_results,
                        "consumed_characters": budget.consumed_characters + added_characters,
                        "omitted_results": budget.omitted_results + omitted,
                        "truncated": bool(budget.omitted_results + omitted),
                        "lane_reports": tuple(
                            lane.model_copy(
                                update={
                                    "offered_results": lane.offered_results
                                    + added_results
                                    + omitted,
                                    "selected_results": lane.selected_results + added_results,
                                    "omitted_results": lane.omitted_results + omitted,
                                }
                            )
                            if lane.lane == RetrievalLane.EVIDENCE
                            else lane
                            for lane in budget.lane_reports
                        ),
                    }
                ),
            }
        )

    def reauthorize_original(
        self, principal: PrincipalContext, context: ContextBundle, item: ContextEvidence
    ) -> EvidenceId:
        selected = context.model_copy(
            update={
                "visible_evidence": (item,),
                "resolved_objects": (),
                "current_propositions": (),
                "historical_predecessors": (),
                "directly_affected_propositions": (),
            }
        )
        exposed = cast(ExposureResolver, self._bootstrapper).expose(
            principal.tenant_id, principal, selected
        )
        ids = tuple(value.evidence_id for value in exposed.evidence)
        visible = self._evidence_reader.visible_ids(principal.tenant_id, ids, principal)
        if len(ids) != 1 or visible != frozenset(ids):
            raise QuestionNotAnswered("Original Evidence is no longer authorized")
        return ids[0]

    def reauthorize_objects(
        self,
        principal: PrincipalContext,
        context: ContextBundle,
        items: tuple[ContextObject, ...],
    ) -> dict[str, ObjectId]:
        """Resolve selected exact native identities and check their current visibility."""
        if not items:
            return {}
        if self._object_reader is None:
            raise QuestionNotAnswered("Object identity authorization is unavailable")
        selected = context.model_copy(
            update={
                "visible_evidence": (),
                "resolved_objects": items,
                "current_propositions": (),
                "historical_predecessors": (),
                "directly_affected_propositions": (),
            }
        )
        exposed = cast(ExposureResolver, self._bootstrapper).expose(
            principal.tenant_id, principal, selected
        )
        ids = tuple(item.object_id for item in exposed.objects)
        visible = self._object_reader.visible_ids(principal.tenant_id, ids, principal)
        if len(ids) != len(items) or visible != frozenset(ids):
            raise QuestionNotAnswered("Object identity is no longer authorized")
        return {item.handle.token: item.object_id for item in exposed.objects}

    def prepare_current_input_access(
        self,
        principal: PrincipalContext,
        evidence_ids: tuple[EvidenceId, ...],
        object_ids: tuple[ObjectId, ...],
    ) -> CurrentInputAccess:
        """Use the normal native readers for the exact current scope of one page."""
        return CurrentInputAccess(
            principal,
            frozenset(evidence_ids),
            self._evidence_reader.visible_ids(principal.tenant_id, evidence_ids, principal),
            frozenset(object_ids) if self._object_reader is not None else frozenset(),
            self._object_reader.visible_ids(principal.tenant_id, object_ids, principal)
            if self._object_reader is not None
            else frozenset(),
        )

    @contextmanager
    def use_current_input_access(
        self, access: CurrentInputAccess | None
    ) -> Generator[None, None, None]:
        token = self._current_input_access.set(access)
        try:
            yield
        finally:
            self._current_input_access.reset(token)

    def _missing_visible_evidence(
        self, request: QuestionRequest, evidence_ids: Iterable[EvidenceId], checked: set[str]
    ) -> set[EvidenceId]:
        scope = hashlib.sha256(request.principal.model_dump_json().encode()).hexdigest()
        pending = {eid for eid in evidence_ids if f"question-evidence:{scope}:{eid}" not in checked}
        if not pending:
            return set()
        access = self._current_input_access.get()
        visible: set[EvidenceId] = set()
        unchecked = pending
        if access is not None and access.principal == request.principal:
            visible.update(access.visible_evidence & pending)
            unchecked = pending - access.evidence_ids
        if unchecked:
            visible.update(
                self._evidence_reader.visible_ids(
                    request.tenant_id,
                    tuple(sorted(unchecked)),
                    request.principal,
                )
            )
        missing = pending - visible
        if not missing:
            checked.update(f"question-evidence:{scope}:{eid}" for eid in pending)
        return missing

    def reauthorize_feedback(self, request: QuestionRequest) -> None:
        """Preserve every original dependency of supplied historical judgments."""
        # Capability and Learning dependencies share one fresh read-only check.
        # The scope ends before any model turn or canonical publication.
        with self.authorization_boundary() as authorized:
            # Reuse only current identity access within this synchronous boundary.
            # Source bodies and Object names are not inputs to these checks. The
            # existing boundary clears on failure/save and ends before a model wait.
            checked = authorized if isinstance(authorized, set) else set()
            scope = hashlib.sha256(request.principal.model_dump_json().encode()).hexdigest()
            for dependency in request.goal_feedback_inputs:
                if dependency.principal != request.principal:
                    raise QuestionNotAnswered("Feedback belongs to another scope")
            capability_views = list(request.capability_context)
            for dependency in request.goal_feedback_inputs:
                capability_views.extend(dependency.capability_context)
            if capability_views:
                if self.capability_reader is None:
                    raise QuestionNotAnswered("Capability input authorization unavailable")
                self.capability_reader.authorize_views(
                    request.principal,
                    capability_views,
                    cutoff=None
                    if request.snapshot is None
                    else request.snapshot.evidence_cutoff_sequence,
                )
            learning_inputs = list(request.learning_run_inputs)
            for dependency in request.goal_feedback_inputs:
                learning_inputs.extend(dependency.learning_run_inputs)
            for item in {item.model_dump_json(): item for item in learning_inputs}.values():
                if self._learning_input_authorizer is None:
                    raise QuestionNotAnswered("Shared Learning input authorization is unavailable")
                self._learning_input_authorizer(request.principal, item)
            evidence_ids = {
                *request.context_evidence_ids,
                *(eid for d in request.goal_feedback_inputs for eid in d.evidence_ids),
            }
            missing = self._missing_visible_evidence(request, evidence_ids, checked)
            if missing.intersection(request.context_evidence_ids):
                raise QuestionNotAnswered("Goal connection input Evidence is inaccessible")
            if missing:
                raise QuestionNotAnswered("Feedback original Evidence is inaccessible")
            context_objects = {
                *request.context_object_ids,
                *(() if request.actor_object_id is None else (request.actor_object_id,)),
            }
            object_ids = context_objects | {
                oid for dependency in request.goal_feedback_inputs for oid in dependency.object_ids
            }
            pending_objects = tuple(
                sorted(
                    (oid for oid in object_ids if f"question-object:{scope}:{oid}" not in checked),
                    key=str,
                )
            )
            if pending_objects:
                visible_objects = (
                    self._object_reader.visible_ids(
                        request.tenant_id, pending_objects, request.principal
                    )
                    if self._object_reader is not None
                    else frozenset()
                )
                missing_objects = set(pending_objects) - visible_objects
                if missing_objects.intersection(context_objects):
                    raise QuestionNotAnswered("Goal connection input Object is inaccessible")
                if missing_objects:
                    raise QuestionNotAnswered("Feedback Object is inaccessible")
                checked.update(f"question-object:{scope}:{oid}" for oid in pending_objects)
            for dependency in request.goal_feedback_inputs:
                inputs = dependency.inputs
                self._reauthorize_inputs(
                    SemanticRunRequest(
                        tenant_id=request.tenant_id,
                        semantic_run_id=inputs.exposure.snapshot.scope_id,
                        principal=request.principal,
                        mode=RunMode.QUESTION,
                        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                        context=inputs.contexts[0],
                        config=request.config,
                    ),
                    inputs,
                    historical=True,
                )

    def reauthorize_saved(
        self, principal: PrincipalContext, released: ReleasedQuestionAnswer
    ) -> None:
        """Authorize immutable history with current access to its original inputs."""
        self.reauthorize(principal, released, require_current_coverage=False)

    def reauthorize(
        self,
        principal: PrincipalContext,
        released: ReleasedQuestionAnswer,
        *,
        require_current_coverage: bool = True,
        committed_inquiry_effects: tuple[InvestigationDecisionEffect, ...] = (),
    ) -> None:
        """Authorize a complete saved answer input closure; never invoke the provider."""
        with self.authorization_boundary() as authorized:
            receipt, answer = released.receipt, released.answer
            request = receipt.request
            self.reauthorize_feedback(request)
            if (
                receipt.version not in {1, 2, 3}
                or principal != request.principal
                or answer.tenant_id != principal.tenant_id
                or answer.question_run_id != request.question_run_id
                or answer.snapshot != request.snapshot
                or _answer_digest(answer, version=receipt.version) != receipt.answer_digest
            ):
                raise QuestionNotAnswered(
                    "Question release receipt does not match answer or principal"
                )
            if require_current_coverage and not self._coverage_matches(
                request, receipt.coverage, legacy_receipt=receipt.version == 1
            ):
                raise QuestionCoverageChanged(
                    "Question processing coverage changed since assessment"
                )
            if require_current_coverage:
                self._bootstrapper.freeze_snapshot(
                    request.tenant_id,
                    principal,
                    receipt.bootstrap.scope_id,
                    snapshot=receipt.bootstrap.snapshot,
                )
            # Historical input verification below validates the frozen snapshot and
            # today's complete access. A global ACL epoch change alone must not erase
            # a conversation after access has been explicitly restored.
            self._reauthorize_inputs(
                SemanticRunRequest(
                    tenant_id=request.tenant_id,
                    semantic_run_id=request.question_run_id,
                    principal=principal,
                    mode=RunMode.QUESTION,
                    capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                    context=receipt.inputs.contexts[0],
                    config=request.config,
                ),
                receipt.inputs,
                historical=not require_current_coverage,
                committed_inquiry_effects=committed_inquiry_effects,
            )
            if receipt.object_ids:
                if self._object_reader is None:
                    raise QuestionNotAnswered("Question Object authorization is unavailable")
                required = frozenset(receipt.object_ids)
                access = self._current_input_access.get()
                objects = set(required)
                visible_objects: set[ObjectId] = set()
                if access is not None and access.principal == principal:
                    visible_objects.update(access.visible_objects & required)
                    objects.difference_update(access.object_ids)
                if objects:
                    visible_objects.update(
                        self._object_reader.visible_ids(
                            request.tenant_id,
                            tuple(sorted(objects)),
                            principal,
                        )
                    )
                if visible_objects != required:
                    raise QuestionNotAnswered("Question input Object is inaccessible")
            hydrator = getattr(self._bootstrapper, "hydrate_evidence", None)
            if not require_current_coverage:
                hydrator = getattr(self._bootstrapper, "hydrate_historical_evidence", hydrator)
            if receipt.evidence_ids:
                if hydrator is None:
                    raise QuestionNotAnswered("Frozen question input authorization is unavailable")
                # Source descriptors describe the Evidence actually exposed in a context.
                # The full supporting closure is independently authorized below; rebuilding
                # model-facing text for all of it is unnecessary for a saved-answer read.
                exposed_ids = tuple(item.evidence_id for item in receipt.inputs.exposure.evidence)
                hydrated = hydrator(request.tenant_id, principal, answer.snapshot, exposed_ids)
                sources = {item.handle: item for item in hydrated.sources}
                for context in receipt.inputs.contexts:
                    if any(sources.get(item.handle) != item for item in context.source_context):
                        raise QuestionNotAnswered(
                            "Question source descriptor changed or became inaccessible"
                        )
            checked = authorized if isinstance(authorized, set) else set()
            if self._missing_visible_evidence(request, receipt.evidence_ids, checked):
                raise QuestionNotAnswered("Question input Evidence is inaccessible")
            if receipt.goal_history:
                if self._goal_store is None or request.goal_publication_sequence is None:
                    raise QuestionNotAnswered("Goal input authorization is unavailable")
                head = receipt.goal_history[0]
                current = self._goal_store.load(
                    request.tenant_id,
                    principal,
                    answer.snapshot,
                    goal_ids=(head.goal_id,),
                    publication_sequence=request.goal_publication_sequence,
                )
                if (
                    current.goals != (head,)
                    or self._goal_history(
                        request, answer.snapshot, head, request.goal_publication_sequence
                    )
                    != receipt.goal_history
                ):
                    raise QuestionNotAnswered("Goal input history changed or became inaccessible")
                if self._goal_names(request, head) != receipt.goal_names:
                    raise QuestionNotAnswered("Goal input identity changed or became inaccessible")
                if require_current_coverage and (
                    self._goal_store.processing_warnings(
                        request.tenant_id,
                        principal,
                        answer.snapshot,
                        head,
                    )
                    != receipt.goal_processing_warnings
                ):
                    raise QuestionCoverageChanged("Goal processing changed since assessment")
            if require_current_coverage and not self._coverage_matches(
                request, receipt.coverage, legacy_receipt=receipt.version == 1
            ):
                raise QuestionCoverageChanged(
                    "Question coverage changed during cache authorization"
                )

    def _goal_history(
        self,
        request: QuestionRequest,
        snapshot: RetrievalSnapshot,
        goal: GoalVersion,
        publication_sequence: int,
    ) -> tuple[GoalVersion, ...]:
        assert self._goal_store is not None
        versions = self._goal_store.history(
            request.tenant_id,
            request.principal,
            snapshot,
            goal_id=goal.goal_id,
            publication_sequence=publication_sequence,
            limit=1 if request.goal_next_context is not None else 8,
        )
        if not versions or versions[0] != goal:
            raise QuestionNotAnswered("Selected Goal history head is inaccessible")
        selected = []
        remaining_characters = 8_000
        for version in versions:
            if len(version.desired_state) > remaining_characters:
                break
            selected.append(version)
            remaining_characters -= len(version.desired_state)
        return tuple(selected)

    def _goal_names(
        self,
        request: QuestionRequest,
        goal: GoalVersion,
        *,
        objects: dict[ObjectId, Object] | None = None,
    ) -> dict[ObjectId, str]:
        assert self._object_reader is not None
        names = {}
        for object_id in dict.fromkeys(
            (
                goal.owner_object_id,
                *goal.grounded_object_ids,
                *getattr(goal, "contextual_object_ids", ()),
            )
        ):
            item = self._object_reader.get(request.tenant_id, object_id, request.principal)
            if item is None:
                raise QuestionNotAnswered("Selected Goal owner or grounding is inaccessible")
            names[object_id] = item.canonical_name
            if objects is not None:
                objects[object_id] = item
        return names

    def _coverage(self, request: QuestionRequest) -> ReconciliationCoverageInput:
        through = getattr(self._coverage_reader, "coverage_through", None)
        if (
            request.user_message is not None
            and request.snapshot is not None
            and through is not None
        ):
            # A later report is outside this answer's frozen Evidence boundary. Changes
            # to processing of its existing inputs must still invalidate release.
            return self._combine_coverage(
                through(
                    request.tenant_id, request.principal, request.snapshot.evidence_cutoff_sequence
                )
            )
        inputs = self._coverage_reader.coverage(request.tenant_id, request.principal)
        return self._combine_coverage(inputs)

    def _coverage_matches(
        self, request: QuestionRequest, saved: ReconciliationCoverageInput, *, legacy_receipt: bool
    ) -> bool:
        current = self._coverage(request)
        if current == saved:
            return True
        # New issuance never gets the old accounting fallback. Version 1 receipts stay
        # immutable; match their entire access-filtered scope, not merely its note.
        if not legacy_receipt:
            return False
        legacy = getattr(self._coverage_reader, "legacy_coverage", None)
        return (
            legacy is not None
            and self._combine_coverage(legacy(request.tenant_id, request.principal)) == saved
        )

    @staticmethod
    def _combine_coverage(
        inputs: tuple[ReconciliationCoverageInput, ...],
    ) -> ReconciliationCoverageInput:
        pending = tuple(
            sorted(
                {proposition_id for item in inputs for proposition_id in item.pending_target_ids},
                key=str,
            )
        )
        payload = "|".join(
            (
                f"{item.scope_id}:{item.complete}:"
                f"{','.join(map(str, item.pending_target_ids))}:{item.note}"
            )
            for item in inputs
        )
        scope_id = "qa-coverage-" + hashlib.sha256(payload.encode()).hexdigest()[:24]
        incomplete = tuple(item for item in inputs if not item.complete)
        if not incomplete:
            return ReconciliationCoverageInput(
                scope_id=scope_id,
                complete=True,
                note="No known unsettled semantic processing applies at question start.",
            )
        notes = tuple(dict.fromkeys(item.note for item in incomplete))
        return ReconciliationCoverageInput(
            scope_id=scope_id,
            pending_target_ids=tuple(PropositionId(item) for item in pending),
            complete=False,
            note=" ".join(notes),
        )


def _release(
    request: QuestionRequest,
    context: ContextBundle,
    outcome: SemanticRunOutcome,
    document_catalog: DocumentCatalog | None,
    evidence_reader: EvidenceReader,
) -> GroundedAnswer:
    if outcome.disposition != SemanticDisposition.ANSWERED or outcome.answer is None:
        raise QuestionNotAnswered(
            f"question run ended as {outcome.disposition.value}", error_code=outcome.error_code
        )
    canonical = {item.handle: item.evidence_id for item in outcome.answer_citations}
    evidence_ids = tuple(sorted(set(canonical.values()), key=str))
    source_locators = evidence_reader.source_locators(
        request.tenant_id, evidence_ids, request.principal
    )
    if source_locators.keys() != set(evidence_ids):
        raise QuestionCitationError(
            "answer citation became absent or inaccessible during final release"
        )
    metadata = (
        {}
        if document_catalog is None
        else {
            item.evidence_id: item
            for item in document_catalog.document_citations(
                request.tenant_id,
                evidence_ids,
                catalog_version=context.snapshot.document_catalog_version,
            )
        }
    )
    context_evidence = {item.handle: item for item in context.visible_evidence}
    segments: list[ReleasedAnswerSegment] = []
    source_segments = outcome.answer.segments
    details = outcome.answer.goal_outcome
    if details is not None and not request.config.prompt_version.endswith(":goal-outcome-v2"):
        # One assessment owns the public narrative. Do not release a second, independently
        # generated paraphrase that can contradict the structured observation limits.
        from fyralis.semantic_loop import AnswerSegment

        source_segments = tuple(
            AnswerSegment(text=text, factual=bool(basis), citation_handles=basis)
            for text, basis in details.grounded_claims
        )
    for segment in source_segments:
        try:
            citations = tuple(
                _released_citation(
                    handle,
                    canonical[handle],
                    context_evidence.get(handle),
                    source_locators[canonical[handle]],
                    metadata.get(canonical[handle]),
                )
                for handle in segment.citation_handles
            )
        except KeyError as error:
            raise QuestionCitationError("answer citation lacks canonical Evidence") from error
        segments.append(
            ReleasedAnswerSegment(
                text=strip_citations(
                    segment.text,
                    issued_references=(
                        *(handle.token for handle in segment.citation_handles),
                        *segment.state_entry_version_ids,
                    )
                    if request.config.product_question
                    else (),
                ),
                factual=segment.factual,
                citations=citations,
            )
        )
    coverage = _trusted_coverage(
        context,
        outcome.answer_search_coverage,
        has_cited_evidence=bool(canonical),
    )
    rendered = "\n".join(
        [
            *(
                f"{segment.text}"
                + "".join(render_citation(citation) for citation in segment.citations)
                for segment in segments
            ),
            coverage,
        ]
    )
    return GroundedAnswer(
        message_interpretation=outcome.answer.message_interpretation,
        goal_next=outcome.answer.goal_next,
        goal_outcome=outcome.answer.goal_outcome,
        goal_gap=outcome.answer.goal_gap,
        goal_gap_rejection=outcome.answer.goal_gap_rejection,
        tenant_id=request.tenant_id,
        question_run_id=request.question_run_id,
        question=request.question,
        segments=tuple(segments),
        coverage_statement=coverage,
        rendered_text=rendered,
        snapshot=context.snapshot,
        resolved_object_names=tuple(item.canonical_name for item in context.resolved_objects),
        semantic_calls=outcome.semantic_calls,
        searches=outcome.searches,
        replayed=outcome.replayed,
    )


def _released_citation(
    handle: RunHandle,
    evidence_id: EvidenceId,
    evidence: ContextEvidence | None,
    source_locator: str,
    metadata: DocumentCitationMetadata | None,
) -> ReleasedCitation:
    if metadata is not None:
        return ReleasedCitation(
            handle=handle,
            evidence_id=evidence_id,
            document_key=metadata.document_key,
            document_title=metadata.document_title,
            document_revision_key=metadata.document_revision_key,
            section_key=metadata.section_key,
            section_ordinal=metadata.section_ordinal,
            section_kind=metadata.section_kind.value,
            heading_path=metadata.heading_path,
            source_locator=metadata.source_locator,
        )
    if evidence is None:
        return ReleasedCitation(
            handle=handle, evidence_id=evidence_id, source_locator=source_locator
        )
    return ReleasedCitation(
        handle=handle,
        evidence_id=evidence_id,
        document_key=evidence.document_key,
        document_title=evidence.document_title,
        document_revision_key=evidence.document_revision_key,
        section_key=evidence.section_key,
        section_ordinal=evidence.section_ordinal,
        section_kind=evidence.section_kind,
        heading_path=evidence.heading_path,
        source_locator=source_locator,
    )


def render_citation(citation: ReleasedCitation) -> str:
    if citation.document_title is None:
        return f" [Evidence {citation.evidence_id}]"
    heading = " / ".join(citation.heading_path)
    location = f", {heading}" if heading else ""
    return (
        f" [{citation.document_title}{location}; section {citation.section_ordinal}; "
        f"Evidence {citation.evidence_id}]"
    )


def _trusted_coverage(
    context: ContextBundle,
    search: AnswerSearchCoverage | None,
    *,
    has_cited_evidence: bool,
) -> str:
    semantic_coverage = context.unsettled_reconciliation_coverage
    retrieval = context.retrieval_coverage
    search = search or AnswerSearchCoverage()
    parts = []
    if (
        not has_cited_evidence
        and not search.had_visible_matches
        and not context.visible_evidence
        and not context.current_propositions
        and not context.historical_predecessors
    ):
        parts.append("No visible Evidence or Memory matched the question at the frozen snapshot.")
    parts.extend(
        [
            (
                "Canonical semantic processing is incomplete; this answer may omit "
                f"information from visible Evidence. {semantic_coverage.note}"
                if not semantic_coverage.complete
                else ("No known unsettled semantic processing was present in the released context.")
            ),
            (
                "The answer is limited to visible sources through Evidence watermark "
                f"{retrieval.evidence_cutoff_sequence} and semantic watermark "
                f"{retrieval.semantic_cutoff_version}."
            ),
        ]
    )
    omissions = tuple(dict.fromkeys((*retrieval.omissions, *search.omissions)))
    if omissions:
        parts.append("Coverage limitations: " + "; ".join(omissions) + ".")
    if search.unavailable_pathways:
        parts.append(
            "Search pathways unavailable at the frozen snapshot: "
            + ", ".join(search.unavailable_pathways)
            + "."
        )
    if search.truncated:
        parts.append("Search results were truncated by the configured Retrieval budget.")
    return " ".join(parts)
