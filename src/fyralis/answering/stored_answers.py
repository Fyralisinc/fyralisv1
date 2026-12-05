"""Read existing qualified State; this module never calls a model or writes facts."""

import re
from typing import TYPE_CHECKING

from fyralis.answering.errors import (
    QuestionCitationError,
    QuestionNotAnswered,
)
from fyralis.answering.types import GroundedAnswer, QuestionRequest, ReleasedAnswerSegment
from fyralis.foundation import HandleKind
from fyralis.retrieval import make_run_handle

if TYPE_CHECKING:
    from fyralis.answering.service import QuestionAnsweringService


def assignment_acknowledgement(
    service: "QuestionAnsweringService", request: QuestionRequest
) -> GroundedAnswer | None:
    """The operation receipt, rather than generated prose, will report admission."""
    if request.message_assignment is None:
        return None
    text = (
        "Your workflow request is below."
        if request.message_assignment == "add_workflow"
        else "Your assignment request is below."
    )
    return GroundedAnswer(
        tenant_id=request.tenant_id,
        question_run_id=request.question_run_id,
        question=request.question,
        snapshot=service.freeze_product_request(request),
        segments=(ReleasedAnswerSegment(text=text, factual=False),),
        coverage_statement="Current status comes from the saved assignment.",
        rendered_text=text,
        answer_origin="assignment",
        resolved_object_names=(),
        semantic_calls=0,
        searches=0,
        goal_id=request.goal_id,
        goal_version_id=request.message_goal_version_id,
    )


def clarify_subject(
    service: "QuestionAnsweringService", request: QuestionRequest
) -> GroundedAnswer | None:
    """Do not let generation silently choose among matching ticket identities.

    This is a bounded ambiguity check on authorized current candidates, not an intent
    classifier. The existing explicit-key source reader completes the corrected request.
    """
    if (
        request.user_message is not None
        or request.goal_id is not None
        or service._state_reader is None
        or request.message_assignment_context is not None
        or not request.config.product_question
        or not re.search(r"\b(?:ticket|issue)\b", request.question, re.I)
        or re.search(r"\b(?:tickets|issues|each|every|any|all)\b", request.question, re.I)
        or re.search(r"(?<![\w-])[A-Z][A-Z0-9]+-\d+(?![\w-])", request.question, re.I)
    ):
        return None
    state_reader = service._state_reader
    assert state_reader is not None
    snapshot = service.freeze_product_request(request)

    def candidates() -> tuple[str, ...]:
        found = state_reader.search(
            request.tenant_id,
            request.principal,
            snapshot,
            request.question,
            candidate_entry_version_ids=request.state_candidate_version_ids,
            embedding_discovery=False,
            max_objects=6,
            max_entries=12,
            max_characters=8000,
        )
        entries = (
            entry
            for target in found.targets
            if target.current is not None
            for entry in target.current.active_entries
        )
        return tuple(
            sorted(
                {
                    key.upper()
                    for entry in entries
                    for key in re.findall(
                        r"(?<![\w-])[A-Z][A-Z0-9]+-\d+(?![\w-])",
                        (entry.dimension or "") + " " + entry.statement,
                    )
                }
            )
        )

    choices = candidates()
    if len(choices) < 2:
        return None
    # Recheck full current support before exposing even candidate identities.
    if candidates() != choices:
        raise QuestionNotAnswered("Matching ticket records changed; ask again")
    text = (
        "Which ticket do you mean: "
        + ", ".join(choices)
        + "? Include its ticket key so I can check the correct original records."
    )
    note = "The ticket is ambiguous. No ticket was selected and no answer was generated."
    return GroundedAnswer(
        tenant_id=request.tenant_id,
        question_run_id=request.question_run_id,
        question=request.question,
        snapshot=snapshot,
        answer_origin="clarification",
        segments=(ReleasedAnswerSegment(text=text, factual=False),),
        coverage_statement=note,
        rendered_text=text + "\n" + note,
        resolved_object_names=(),
        semantic_calls=0,
        searches=0,
    )


def stored_answer(
    service: "QuestionAnsweringService",
    request: QuestionRequest,
    *,
    state_entry_version_id: str | None,
) -> GroundedAnswer | None:
    from fyralis.answering.service import _released_citation, render_citation
    from fyralis.semantic_loop import (
        broader_state_requested,
        first_person_question,
        recent_company_question,
        requires_originals,
    )

    if request.goal_saved_selection is not None:
        raise QuestionNotAnswered("Saved Goal context needs native preparation")
    if request.interpreted_turn and state_entry_version_id is None:
        return None
    # A State-only answer cannot account for an additional saved judgment. The
    # ordinary one-author synthesis owns the combined meaning and full receipt.
    if request.message_assignment_context is not None or (
        request.goal_saved_context is not None and request.goal_saved_context.records
    ):
        return None
    if service._state_reader is None:
        if state_entry_version_id is not None:
            raise QuestionNotAnswered("Stored answer lookup is unavailable")
        return None
    # An explicit source-verification request needs original text even if a State
    # question contains the same words. Explicit selection asks to read that record.
    if state_entry_version_id is None and (
        requires_originals(request.question)
        or first_person_question(request.question)
        or recent_company_question(request.question)
        or broader_state_requested(request.question)
    ):
        return None
    snapshot = service._bootstrapper.freeze_snapshot(
        request.tenant_id, request.principal, request.question_run_id, snapshot=request.snapshot
    )
    matches = service._state_reader.lookup_answers(
        request.tenant_id,
        request.principal,
        snapshot,
        request.question,
        entry_version_id=state_entry_version_id,
    )
    matched_by_embedding = False
    if (
        not matches
        and request.user_message is None
        and state_entry_version_id is None
        and service._question_index is not None
    ):
        from fyralis.semantic_loop import ObjectLocalStateConflict

        try:
            nomination = service._question_index.equivalent(request.tenant_id, request.question)
        except ObjectLocalStateConflict:
            nomination = None
        if nomination is not None:
            # Re-read by the nominated QUESTION, not just the top version. This retains
            # ambiguity detection across owners, access scopes and duplicate questions.
            matches = service._state_reader.lookup_answers(
                request.tenant_id, request.principal, snapshot, nomination[1]
            )
            matched_by_embedding = bool(matches)
    if len(matches) != 1:
        if state_entry_version_id is not None:
            raise QuestionNotAnswered(
                "Selected answer is no longer current or accessible; search again"
            )
        return None
    match = matches[0]
    entry = match.entry
    if request.user_message is not None:

        def normalize(text: str) -> str:
            return " ".join(re.findall(r"\w+", text.casefold()))

        if normalize(request.user_message) != normalize(entry.dimension or ""):
            return None
    if request.goal_id is not None:
        if service._goal_store is None:
            raise QuestionNotAnswered("Goal reading is unavailable")
        goals = service._goal_store.load(
            request.tenant_id, request.principal, snapshot, goal_ids=(request.goal_id,)
        ).goals
        if len(goals) != 1:
            raise QuestionNotAnswered("Selected Goal is absent or inaccessible")
        goal = goals[0]
        scope = {goal.owner_object_id, *goal.grounded_object_ids, *goal.contextual_object_ids}
        if not scope.intersection({match.object_id, *entry.full_support_grounded_object_ids}):
            if state_entry_version_id is not None:
                raise QuestionNotAnswered(
                    "Selected answer is outside this Goal; ask without the Goal"
                )
            return None
    evidence_ids = entry.full_support_evidence_ids
    evidence = service._evidence_reader.get_many(request.tenant_id, evidence_ids, request.principal)
    if {item.evidence_id for item in evidence} != set(evidence_ids):
        raise QuestionCitationError("Stored answer support became inaccessible")
    metadata = (
        {}
        if service._document_catalog is None
        else {
            item.evidence_id: item
            for item in service._document_catalog.document_citations(
                request.tenant_id, evidence_ids, catalog_version=snapshot.document_catalog_version
            )
        }
    )
    citations = tuple(
        _released_citation(
            make_run_handle(request.tenant_id, snapshot, HandleKind.EVIDENCE, item.evidence_id),
            item.evidence_id,
            None,
            item.candidate.source_locator,
            metadata.get(item.evidence_id),
        )
        for item in evidence
    )
    # The selected version and its full support are reauthorized at the final boundary.
    current = service._state_reader.lookup_answers(
        request.tenant_id,
        request.principal,
        snapshot,
        request.question,
        entry_version_id=entry.entry_version_id,
    )
    if current != matches:
        raise QuestionNotAnswered("Stored answer changed or became inaccessible during release")
    # A verbatim read performs no synthesis that could span changing processing.
    # Report current processing coverage once, at release. Native model answers keep
    # their before/after coverage equality guard in the shared Question coordinator.
    coverage = service._coverage(request)
    note = (
        "Stored answer to: "
        + (entry.dimension or request.question)
        + ". This preserves the stored wording and qualifications. No new investigation was run. "
        + coverage.note
    )
    if entry.basis_quality_flags:
        note += " Source qualifications: " + ", ".join(entry.basis_quality_flags) + "."
    return GroundedAnswer(
        tenant_id=request.tenant_id,
        question_run_id=request.question_run_id,
        question=request.question,
        snapshot=snapshot,
        answer_origin="matched_state" if matched_by_embedding else "stored_state",
        matched_question=entry.dimension,
        state_entry_version_id=entry.entry_version_id,
        segments=(ReleasedAnswerSegment(text=entry.statement, factual=True, citations=citations),),
        coverage_statement=note,
        rendered_text=entry.statement
        + "".join(render_citation(c) for c in citations)
        + "\n"
        + note,
        resolved_object_names=(match.canonical_name,),
        semantic_calls=0,
        searches=0,
        goal_id=request.goal_id,
    )
