"""Validate optional assessment proposals without rejecting the factual answer."""

from fyralis.foundation import RunHandle
from fyralis.semantic_loop.goal_gap import reject_goal_gap
from fyralis.semantic_loop.types import AnswerOutcome, AnswerSegment, SemanticTurnRequest

CURRENT_GAP_GROUNDING = "Host Goal grounding contract: goal-gap-v14."
PURSUIT_GAP_GROUNDING = "Host Goal grounding contract: goal-gap-v16."


def has_current_gap_grounding(turn: SemanticTurnRequest) -> bool:
    """Current host-issued provenance; never inferred from untrusted question text."""
    return turn.allow_goal_gap and turn.instructions.startswith(
        (CURRENT_GAP_GROUNDING + "\n", PURSUIT_GAP_GROUNDING + "\n")
    )


def project_goal_gap_grounding(answer: AnswerOutcome) -> AnswerOutcome:
    """Express an authored grounded fact with its own sources, retaining extra prose.

    Eligibility and source checks remain owned by validate_goal_gap. This pure projection
    never attaches a new citation to an unrelated authored paragraph or rewrites its facts.
    """
    details = answer.goal_gap
    if details is None:
        return answer
    grounded = []
    if details.brief is not None:
        grounded.append((details.brief.position, details.brief.basis_evidence))
    for condition in details.conditions:
        grounded.append((condition.summary, condition.basis_evidence))
        grounded.extend((item.reason, item.basis_evidence) for item in condition.interventions)
    additions: list[AnswerSegment] = []
    for text, basis in grounded:
        if not any(
            segment.factual
            and segment.text == text
            and set(basis) <= set(segment.citation_handles)
            for segment in (*answer.segments, *additions)
        ):
            additions.append(AnswerSegment(text=text, factual=True, citation_handles=basis))
    return (
        answer.model_copy(update={"segments": (*answer.segments, *additions)})
        if additions
        else answer
    )


def _project_structured_goal_grounding(
    answer: AnswerOutcome,
    state_support: dict[str, frozenset[RunHandle]],
) -> AnswerOutcome:
    """Render only authored structured claims with their own chosen support."""
    claims = []
    if answer.goal_next is not None and answer.goal_next.recommendation is not None:
        item = answer.goal_next.recommendation
        versions = tuple(
            dict.fromkeys(
                (
                    *getattr(item, "state_entry_version_ids", ()),
                    *getattr(item, "capability_entry_version_ids", ()),
                    *(
                        (getattr(item, "existing_work_state_version_id", None),)
                        if getattr(item, "existing_work_state_version_id", None)
                        else ()
                    ),
                )
            )
        )
        originals = sorted(
            {handle for version in versions for handle in state_support.get(version, ())},
            key=str,
        )
        basis = tuple(dict.fromkeys((*item.basis_evidence, *originals)))
        claims.append((item.rationale, basis, versions))
    if answer.goal_outcome is not None:
        outcome = answer.goal_outcome
        claims.extend((text, basis, ()) for text, basis in outcome.grounded_claims)
    additions: list[AnswerSegment] = []
    for text, basis, versions in claims:
        if not any(
            s.factual == bool(basis)
            and s.text == text
            and set(basis) <= set(s.citation_handles)
            and set(versions) <= set(s.state_entry_version_ids)
            for s in (*answer.segments, *additions)
        ):
            additions.append(
                AnswerSegment(
                    text=text,
                    factual=bool(basis),
                    citation_handles=basis,
                    state_entry_version_ids=versions,
                )
            )
    return answer.model_copy(update={"segments": (*answer.segments, *additions)})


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
        if turn.goal_assessment_context is not None and answer.goal_gap_rejection is None:
            return answer.model_copy(update={"goal_gap_rejection": reject_goal_gap(
                {}, "goal_achievement_required"
            )})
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
    invalid_intervention = any(
        i.person not in people or not set(i.basis_evidence) <= evidence for i in interventions
    )
    invalid_input = (
        any(
            not set(item.focus_objects) <= objects
            or not set(item.basis_evidence) <= evidence
            or not set(item.reviewed_investigation_ids) <= inquiries
            for item in details.supporting_inquiries
        )
        or any(not set(item.basis_evidence) <= evidence for item in details.conditions)
        or not set(details.review_basis_evidence) <= evidence
        or (details.brief is not None and not set(details.brief.basis_evidence) <= evidence)
    )
    invalid_review = (
        details.next_review_at is not None
        and details.next_review_at <= turn.context.snapshot.frozen_at
    )
    if (
        has_current_gap_grounding(turn)
        and turn.allow_goal_gap
        and not invalid_capability
        and not invalid_intervention
        and not invalid_input
        and not invalid_review
    ):
        answer = project_goal_gap_grounding(answer)
    factual = {
        h for segment in answer.segments if segment.factual for h in segment.citation_handles
    }
    if invalid_capability:
        code = "goal_gap_capability_or_step_not_issued"
    elif not turn.allow_goal_gap:
        code = "goal_gap_not_enabled"
    elif turn.goal_assessment_context is not None and details.achievement is None:
        code = "goal_achievement_required"
    elif any(i.investigation_id not in inquiries or not set(i.basis_evidence) <= factual for i in details.answered_inquiries):
        code = "goal_inquiry_answer_not_issued_or_cited"
    elif details.achievement is not None and not set(
        details.achievement.basis_evidence
    ) <= factual:
        code = "goal_achievement_basis_not_factually_cited"
    elif invalid_intervention:
        code = "goal_gap_intervention_person_or_evidence_not_issued"
    elif any(not set(i.basis_evidence) <= factual for i in interventions):
        code = "goal_gap_intervention_basis_not_factually_cited"
    elif invalid_input:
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
    elif invalid_review:
        code = "goal_gap_review_not_future"
    if code is None:
        return answer
    return answer.model_copy(
        update={
            "goal_gap": None,
            "goal_gap_rejection": reject_goal_gap(details.model_dump(mode="json"), code),
        }
    )
