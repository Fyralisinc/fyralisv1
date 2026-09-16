"""Validate optional assessment proposals without rejecting the factual answer."""

from fyralis.semantic_loop.goal_gap import reject_goal_gap
from fyralis.semantic_loop.types import AnswerOutcome, SemanticTurnRequest


def validate_goal_gap(answer: AnswerOutcome, turn: SemanticTurnRequest) -> AnswerOutcome:
    details = answer.goal_gap
    if details is None:
        return answer
    code = None
    objects = {item.handle for item in turn.context.resolved_objects}
    objects.update(item.object_handle for item in turn.object_local_states)
    objects.update(
        item.handle for result in turn.search_results for item in result.results.resolved_objects
    )
    evidence = set(turn.model_evidence_handles)
    inquiries = {
        item.investigation_id
        for item in turn.question_uncertainties
        if item.investigation_id is not None
    }
    if not turn.allow_goal_gap:
        code = "goal_gap_not_enabled"
    elif (
        any(
            not set(item.focus_objects) <= objects
            or not set(item.basis_evidence) <= evidence
            or not set(item.reviewed_investigation_ids) <= inquiries
            for item in details.supporting_inquiries
        )
        or not set(details.review_basis_evidence) <= evidence
    ):
        code = "goal_gap_input_not_issued"
    elif (
        details.next_review_at is not None
        and details.next_review_at <= turn.context.snapshot.frozen_at
    ):
        code = "goal_gap_review_not_future"
    if code is None:
        return answer
    return answer.model_copy(
        update={
            "goal_gap": None,
            "goal_gap_rejection": reject_goal_gap(details.model_dump(mode="json"), code),
        }
    )
