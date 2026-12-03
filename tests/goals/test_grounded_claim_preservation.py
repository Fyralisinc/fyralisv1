"""One source can ground several facts without erasing their distinct meanings."""

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
)
from fyralis.semantic_loop.goal_gap import GoalGapIntervention
from fyralis.semantic_loop.goal_gap_admission import project_goal_gap_grounding


@pytest.mark.parametrize("already_rendered", [False, True])
def test_gap_projection_preserves_each_grounded_claim_when_sources_overlap(already_rendered):
    source = RunHandle(kind=HandleKind.EVIDENCE, token="source")
    other = RunHandle(kind=HandleKind.EVIDENCE, token="other")
    person = RunHandle(kind=HandleKind.OBJECT, token="person")
    brief = "Public exposure was reported; functional validation remains unverified."
    condition = "A colleague reported public exposure; functional validation is still unknown."
    reason = "The setup owner requested confirmation after the reported public exposure."
    segments = (
        AnswerSegment(
            text="The database change was applied.", factual=True, citation_handles=(source,)
        ),
    )
    if already_rendered:
        segments += (AnswerSegment(text=brief, factual=True, citation_handles=(source, other)),)
    answer = AnswerCall(
        segments=segments,
        coverage_statement="Reported partial progress with specific remaining unknowns.",
        goal_gap=GoalGapAnswerDetails(
            brief=GoalGapBrief(title="Explorer progress", position=brief, basis_evidence=(source,)),
            conditions=(
                GoalGapCondition(
                    label="Functional validation",
                    summary=condition,
                    status="unknown",
                    basis_evidence=(source, other),
                    interventions=(
                        GoalGapIntervention(
                            person=person,
                            kind="confirm",
                            reason=reason,
                            action="Confirm the functional validation result.",
                            intended_effect="Resolve the remaining functional uncertainty.",
                            priority="uncertain",
                            priority_reason="No deadline is established.",
                            basis_evidence=(source,),
                        ),
                    ),
                ),
            ),
        ),
    ).outcome()
    projected = project_goal_gap_grounding(answer)
    assert projected.segments[: len(segments)] == segments
    assert projected.goal_gap == answer.goal_gap
    expected = ((brief, {source}), (condition, {source, other}), (reason, {source}))
    for text, basis in expected:
        matching = [s for s in projected.segments if s.factual and s.text == text]
        assert len(matching) == 1
        assert basis <= set(matching[0].citation_handles)
    assert project_goal_gap_grounding(projected) is projected
