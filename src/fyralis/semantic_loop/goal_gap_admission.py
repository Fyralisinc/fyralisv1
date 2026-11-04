"""Validate optional assessment proposals without rejecting the factual answer."""

from fyralis.foundation import RunHandle
from fyralis.semantic_loop.goal_gap import reject_goal_gap
from fyralis.semantic_loop.types import AnswerOutcome, SemanticTurnRequest


def goal_gap_people(turn: SemanticTurnRequest) -> dict[RunHandle, str]:
    """The same issued Person set for schema, correction and native admission."""
    return {
        item.handle: item.canonical_name
        for item in (
            *turn.context.resolved_objects,
            *(item for result in turn.search_results for item in result.results.resolved_objects),
        )
        if item.kind == "person"
    }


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
    evidence = {
        *turn.model_evidence_handles,
        *(
            handle
            for state in turn.object_local_states
            for entry in state.entries
            for handle in (
                *entry.supporting_evidence_handles,
                *entry.corroborating_evidence_handles,
            )
        ),
    }
    people = goal_gap_people(turn)
    interventions = tuple(i for condition in details.conditions for i in condition.interventions)
    factual = {
        h for segment in answer.segments if segment.factual for h in segment.citation_handles
    }
    inquiries = {
        item.investigation_id
        for item in turn.question_uncertainties
        if item.investigation_id is not None
    }
    issued_capabilities = {
        (view.record.capability_id, view.record.version): view.record
        for view in turn.capability_context
    }
    invalid_capability = False
    for condition in details.conditions:
        for use in condition.capability_uses:
            record = issued_capabilities.get((use.capability.capability_id, use.capability.version))
            if (
                record is None
                or record.status != "active"
                or not set(use.step_keys) <= {step.key for step in record.definition.steps}
            ):
                invalid_capability = True
    if invalid_capability:
        code = "goal_gap_capability_or_step_not_issued"
    elif not turn.allow_goal_gap:
        code = "goal_gap_not_enabled"
    elif any(
        i.person not in people or not set(i.basis_evidence) <= evidence for i in interventions
    ):
        code = "goal_gap_intervention_person_or_evidence_not_issued"
    elif any(not set(i.basis_evidence) <= factual for i in interventions):
        code = "goal_gap_intervention_basis_not_factually_cited"
    elif (
        any(
            not set(item.focus_objects) <= objects
            or not set(item.basis_evidence) <= evidence
            or not set(item.reviewed_investigation_ids) <= inquiries
            for item in details.supporting_inquiries
        )
        or any(not set(item.basis_evidence) <= evidence for item in details.conditions)
        or not set(details.review_basis_evidence) <= evidence
        or (details.brief is not None and not set(details.brief.basis_evidence) <= evidence)
    ):
        code = "goal_gap_input_not_issued"
    elif any(
        not set(item.basis_evidence)
        <= {handle for segment in answer.segments for handle in segment.citation_handles}
        for item in details.conditions
    ):
        code = "goal_gap_condition_basis_not_cited"
    elif details.brief is not None and not set(details.brief.basis_evidence) <= {
        handle
        for segment in answer.segments
        if segment.factual
        for handle in segment.citation_handles
    }:
        code = "goal_gap_brief_basis_not_cited"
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
