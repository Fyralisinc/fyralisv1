import hashlib

from fyralis.answering.errors import (
    QuestionCitationError,
    QuestionCoverageChanged,
    QuestionNotAnswered,
)
from fyralis.answering.types import (
    GroundedAnswer,
    QuestionRequest,
    ReleasedAnswerSegment,
    ReleasedCitation,
)
from fyralis.evidence import DocumentCatalog, DocumentCitationMetadata, EvidenceReader
from fyralis.foundation import EvidenceId, PropositionId, RunHandle
from fyralis.retrieval import (
    BootstrapMode,
    Bootstrapper,
    BootstrapRequest,
    ContextBundle,
    ContextEvidence,
    ReconciliationCoverageInput,
    RetrievalBudget,
)
from fyralis.semantic_loop import (
    AnswerSearchCoverage,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticRunOutcome,
    SemanticRunRequest,
    strip_citations,
)
from fyralis.workflows import ReconciliationCoverageReader, SemanticRunner


class QuestionAnsweringService:
    """Read-only question orchestration and trusted answer release."""

    def __init__(
        self,
        bootstrapper: Bootstrapper,
        semantic_runner: SemanticRunner,
        coverage_reader: ReconciliationCoverageReader,
        evidence_reader: EvidenceReader,
        document_catalog: DocumentCatalog | None = None,
    ) -> None:
        self._bootstrapper = bootstrapper
        self._semantic_runner = semantic_runner
        self._coverage_reader = coverage_reader
        self._evidence_reader = evidence_reader
        self._document_catalog = document_catalog

    def ask(self, request: QuestionRequest) -> GroundedAnswer:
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
        outcome = self._semantic_runner.run(
            SemanticRunRequest(
                tenant_id=request.tenant_id,
                semantic_run_id=request.question_run_id,
                principal=request.principal,
                mode=RunMode.QUESTION,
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
        _revalidate_citations(request, outcome, self._evidence_reader)
        return _release(request, context, outcome, self._document_catalog, self._evidence_reader)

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
        raise QuestionNotAnswered(f"question run ended as {outcome.disposition.value}")
    canonical = {item.handle: item.evidence_id for item in outcome.answer_citations}
    source_locators = {}
    for evidence_id in set(canonical.values()):
        record = evidence_reader.get(request.tenant_id, evidence_id, request.principal)
        if record is None:
            raise QuestionCitationError("answer citation became inaccessible during release")
        source_locators[evidence_id] = record.candidate.source_locator
    context_evidence = {item.handle: item for item in context.visible_evidence}
    segments: list[ReleasedAnswerSegment] = []
    for segment in outcome.answer.segments:
        try:
            citations = tuple(
                _released_citation(
                    handle,
                    canonical[handle],
                    context_evidence.get(handle),
                    source_locators[canonical[handle]],
                    (
                        None
                        if document_catalog is None
                        else document_catalog.document_citation(
                            request.tenant_id,
                            canonical[handle],
                            catalog_version=context.snapshot.document_catalog_version,
                        )
                    ),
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


def _revalidate_citations(
    request: QuestionRequest,
    outcome: SemanticRunOutcome,
    evidence_reader: EvidenceReader,
) -> None:
    for citation in outcome.answer_citations:
        if evidence_reader.get(request.tenant_id, citation.evidence_id, request.principal) is None:
            raise QuestionCitationError(
                "answer citation became absent or inaccessible during final release"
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
