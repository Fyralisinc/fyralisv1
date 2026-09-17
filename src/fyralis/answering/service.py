from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, cast

from fyralis.answering.errors import (
    QuestionCitationError,
    QuestionCoverageChanged,
    QuestionNotAnswered,
)
from fyralis.answering.types import (
    GroundedAnswer,
    QuestionReleaseReceipt,
    QuestionRequest,
    ReleasedAnswerSegment,
    ReleasedCitation,
    ReleasedQuestionAnswer,
)
from fyralis.evidence import DocumentCatalog, DocumentCitationMetadata, EvidenceReader
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, PropositionId, RunHandle
from fyralis.objects import ObjectReader
from fyralis.retrieval import (
    BootstrapMode,
    Bootstrapper,
    BootstrapRequest,
    ContextBundle,
    ContextEvidence,
    ReconciliationCoverageInput,
    RetrievalBudget,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    GOAL_READING_GUIDANCE,
    AnswerSearchCoverage,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticRunOutcome,
    SemanticRunRequest,
    strip_citations,
)
from fyralis.workflows import ReconciliationCoverageReader, SemanticRunner

if TYPE_CHECKING:
    from fyralis.semantic_loop import GoalVersion, PostgresGoalStore


class QuestionAnsweringService:
    """Read-only question orchestration and trusted answer release."""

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
    ) -> None:
        self._bootstrapper = bootstrapper
        self._semantic_runner = semantic_runner
        self._coverage_reader = coverage_reader
        self._evidence_reader = evidence_reader
        self._document_catalog = document_catalog
        self._goal_store = goal_store
        self._object_reader = object_reader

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
        self.reauthorize_feedback(request)
        coverage = self._coverage(request)
        bootstrap = BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=request.question_run_id,
            snapshot=request.snapshot,
            question=request.question,
            reconciliation_coverage=coverage,
            budget=RetrievalBudget(
                max_results=10,
                max_characters=request.config.bootstrap_max_characters,
            ),
        )
        context = self._bootstrapper.bootstrap(
            request.tenant_id,
            request.principal,
            bootstrap,
        )
        selected_goal = None
        goal_publication_sequence = None
        goal_processing_warnings: tuple[str, ...] = ()
        selected_names: dict[ObjectId, str] = {}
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
                raise QuestionNotAnswered("Selected Goal is absent or inaccessible at the snapshot")
            selected_goal = goal_context.goals[0]
            if request.goal_next_context is not None and (
                selected_goal.version_id != request.goal_next_context.goal_version_id
                or selected_goal.status != "active"
            ):
                raise QuestionNotAnswered("Next requires the selected active Goal version")
            goal_publication_sequence = goal_context.publication_sequence
            selected_names = self._goal_names(request, selected_goal)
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
            context = self._bootstrapper.bootstrap(
                request.tenant_id,
                request.principal,
                bootstrap,
            )
        outcome = self._semantic_runner.run(
            SemanticRunRequest(
                tenant_id=request.tenant_id,
                semantic_run_id=request.question_run_id,
                principal=request.principal,
                mode=RunMode.QUESTION,
                goal_next_context=request.goal_next_context,
                goal_outcome_context=request.goal_outcome_context,
                goal_feedback_context=request.goal_feedback_context,
                capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
                context=context,
                config=request.config,
            )
        )
        if self._coverage(request) != coverage:
            raise QuestionCoverageChanged(
                "semantic workflow coverage changed during the question run"
            )
        # A same-snapshot re-bootstrap rechecks current access policy immediately before release.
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
        self.reauthorize_feedback(request)
        answer = _release(request, context, outcome, self._document_catalog, self._evidence_reader)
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
                "No known unsettled semantic processing was present in the released context. ", ""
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
                    "rendered_text": answer.rendered_text.removesuffix(answer.coverage_statement)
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
                    "rendered_text": answer.rendered_text.removesuffix(answer.coverage_statement)
                    + history_coverage,
                }
            )
        if not with_receipt:
            return answer
        if outcome.question_inputs is None:
            raise QuestionNotAnswered("Question run has no complete input authorization receipt")
        released = ReleasedQuestionAnswer(
            answer=answer,
            receipt=QuestionReleaseReceipt(
                request=request.model_copy(
                    update={
                        "snapshot": context.snapshot,
                        "goal_publication_sequence": goal_publication_sequence,
                    }
                ),
                inputs=outcome.question_inputs,
                bootstrap=bootstrap.model_copy(update={"snapshot": context.snapshot}),
                coverage=coverage,
                answer_digest=hashlib.sha256(answer.model_dump_json().encode()).hexdigest(),
                goal_history=goal_history,
                goal_names=selected_names,
                goal_processing_warnings=goal_processing_warnings,
            ),
        )
        self.reauthorize(request.principal, released)
        return released

    def reauthorize_feedback(self, request: QuestionRequest) -> None:
        """Preserve every original dependency of supplied historical judgments."""
        for dependency in request.goal_feedback_inputs:
            if dependency.principal != request.principal:
                raise QuestionNotAnswered("Feedback belongs to another scope")
            inputs = dependency.inputs
            verifier = getattr(self._semantic_runner, "reauthorize_question_inputs", None)
            if verifier is None or not inputs.contexts:
                raise QuestionNotAnswered("Feedback authorization unavailable")
            verifier(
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
            visible = self._evidence_reader.get_many(
                request.tenant_id, dependency.evidence_ids, request.principal
            )
            if {e.evidence_id for e in visible} != set(dependency.evidence_ids):
                raise QuestionNotAnswered("Feedback original Evidence is inaccessible")
            if dependency.object_ids and self._object_reader is None:
                raise QuestionNotAnswered("Feedback Object authorization unavailable")
            for oid in dependency.object_ids:
                assert self._object_reader is not None
                if self._object_reader.get(request.tenant_id, oid, request.principal) is None:
                    raise QuestionNotAnswered("Feedback Object is inaccessible")

    def reauthorize(
        self,
        principal: PrincipalContext,
        released: ReleasedQuestionAnswer,
        *,
        require_current_coverage: bool = True,
    ) -> None:
        """Authorize a complete saved answer input closure; never invoke the provider."""
        receipt, answer = released.receipt, released.answer
        request = receipt.request
        self.reauthorize_feedback(request)
        if (
            receipt.version != 1
            or principal != request.principal
            or answer.tenant_id != principal.tenant_id
            or answer.question_run_id != request.question_run_id
            or answer.snapshot != request.snapshot
            or hashlib.sha256(answer.model_dump_json().encode()).hexdigest()
            != receipt.answer_digest
        ):
            raise QuestionNotAnswered("Question release receipt does not match answer or principal")
        if require_current_coverage and self._coverage(request) != receipt.coverage:
            raise QuestionCoverageChanged("Question processing coverage changed since assessment")
        self._bootstrapper.bootstrap(request.tenant_id, principal, receipt.bootstrap)
        verifier = getattr(self._semantic_runner, "reauthorize_question_inputs", None)
        if verifier is None:
            raise QuestionNotAnswered("Complete question input authorization is unavailable")
        verifier(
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
        )
        if receipt.object_ids:
            if self._object_reader is None:
                raise QuestionNotAnswered("Question Object authorization is unavailable")
            for object_id in receipt.object_ids:
                if self._object_reader.get(request.tenant_id, object_id, principal) is None:
                    raise QuestionNotAnswered("Question input Object is inaccessible")
        hydrator = getattr(self._bootstrapper, "hydrate_evidence", None)
        if receipt.evidence_ids:
            if hydrator is None:
                raise QuestionNotAnswered("Frozen question input authorization is unavailable")
            hydrated = hydrator(request.tenant_id, principal, answer.snapshot, receipt.evidence_ids)
            sources = {item.handle: item for item in hydrated.sources}
            for context in receipt.inputs.contexts:
                if any(sources.get(item.handle) != item for item in context.source_context):
                    raise QuestionNotAnswered(
                        "Question source descriptor changed or became inaccessible"
                    )
        visible = self._evidence_reader.get_many(request.tenant_id, receipt.evidence_ids, principal)
        if {item.evidence_id for item in visible} != set(receipt.evidence_ids):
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
            if (
                self._goal_store.processing_warnings(
                    request.tenant_id,
                    principal,
                    answer.snapshot,
                    head,
                )
                != receipt.goal_processing_warnings
            ):
                raise QuestionCoverageChanged("Goal processing changed since assessment")
        if require_current_coverage and self._coverage(request) != receipt.coverage:
            raise QuestionCoverageChanged("Question coverage changed during cache authorization")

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

    def _goal_names(self, request: QuestionRequest, goal: GoalVersion) -> dict[ObjectId, str]:
        assert self._object_reader is not None
        names = {}
        for object_id in dict.fromkeys((goal.owner_object_id, *goal.grounded_object_ids)):
            item = self._object_reader.get(request.tenant_id, object_id, request.principal)
            if item is None:
                raise QuestionNotAnswered("Selected Goal owner or grounding is inaccessible")
            names[object_id] = item.canonical_name
        return names

    def _coverage(self, request: QuestionRequest) -> ReconciliationCoverageInput:
        inputs = self._coverage_reader.coverage(request.tenant_id, request.principal)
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
        scope_id = f"qa-coverage-{hashlib.sha256(payload.encode()).hexdigest()[:24]}"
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
    source_locators = {
        item.evidence_id: item.candidate.source_locator
        for item in evidence_reader.get_many(request.tenant_id, evidence_ids, request.principal)
    }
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
    if details is not None:
        # One assessment owns the public narrative. Do not release a second, independently
        # generated paraphrase that can contradict the structured observation limits.
        from fyralis.semantic_loop import AnswerSegment

        source_segments = tuple(
            AnswerSegment(text=text, factual=bool(basis), citation_handles=basis)
            for text, basis in (
                (
                    f"Execution ({details.execution_outcome}): {details.execution_summary}",
                    details.execution_basis,
                ),
                (
                    f"Immediate effect ({details.immediate_effect.status}): "
                    f"{details.immediate_effect.summary}",
                    details.immediate_effect.basis_evidence,
                ),
                (
                    f"Parent effect ({details.parent_effect.status}): "
                    f"{details.parent_effect.summary}",
                    details.parent_effect.basis_evidence,
                ),
                (
                    "Observation limits: "
                    + details.observation_sufficiency
                    + " "
                    + details.concurrent_changes,
                    details.evidence_handles,
                ),
                (
                    "Review: " + details.disposition + ". " + details.disposition_reason,
                    details.evidence_handles,
                ),
            )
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
                text=strip_citations(segment.text),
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
                + "".join(_render_citation(citation) for citation in segment.citations)
                for segment in segments
            ),
            coverage,
        ]
    )
    return GroundedAnswer(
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


def _render_citation(citation: ReleasedCitation) -> str:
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
