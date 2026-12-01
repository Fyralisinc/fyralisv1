"""Typed callers cannot bypass the metadata-only rejection boundary."""

from datetime import UTC, datetime

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.goal_gap_admission import validate_goal_gap
from tests.providers.test_goal_gap_answer import answer, metadata, parsed, request


def test_valid_gap_keeps_identical_root_answer_and_details():
    original = parsed(answer(metadata())).outcome()
    assert validate_goal_gap(original, request()) is original


def test_intervention_requires_issued_person_and_factual_support_then_corrects():
    value = metadata()
    value["conditions"][0]["interventions"] = [
        {
            "person": "object-1",
            "kind": "confirm",
            "reason": "The source requests this input.",
            "action": "Confirm the release scope.",
            "intended_effect": "Resolve scope uncertainty.",
            "priority": "uncertain",
            "priority_reason": "No current deadline is established.",
            "basis_evidence": ["e1"],
        }
    ]
    turn = request()
    import json

    from fyralis.providers.codex_cli import _parse_transport_response
    from fyralis.providers.wire_references import IssuedReferenceError

    raw = json.dumps(answer(value)).encode()
    # Wire containment preserves the ordinary answer, while the native strict
    # path identifies the exact Person field and its currently eligible choices.
    wire_denied = parsed(answer(value), turn)
    assert wire_denied.goal_gap is None
    assert wire_denied.goal_gap_rejection.error_code == "goal_gap_invalid"
    assert wire_denied.segments[0].text == "Atlas is approved."
    with pytest.raises(IssuedReferenceError) as failure:
        _parse_transport_response(turn, raw, strict_goal_gap=True)
    assert failure.value.field == "goal_gap.conditions[0].interventions[0].person"
    assert failure.value.kind == "Person"
    assert failure.value.eligible == ()
    obj = turn.context.resolved_objects[0].model_copy(update={"kind": "person"})
    person_turn = turn.model_copy(
        update={"context": turn.context.model_copy(update={"resolved_objects": (obj,)})}
    )
    # Construct a valid typed proposal, then recheck it against the current non-Person
    # catalog. The wire decoder separately rejects wrong-kind references before this guard.
    candidate = parsed(answer(value), person_turn).outcome()
    denied = validate_goal_gap(candidate, turn)
    assert (
        denied.goal_gap_rejection.error_code
        == "goal_gap_intervention_person_or_evidence_not_issued"
    )
    turn = person_turn
    assert validate_goal_gap(candidate, turn).goal_gap.conditions[0].interventions
    nonfactual = candidate.model_copy(
        update={
            "segments": tuple(s.model_copy(update={"factual": False}) for s in candidate.segments)
        }
    )
    assert (
        validate_goal_gap(nonfactual, turn).goal_gap_rejection.error_code
        == "goal_gap_intervention_basis_not_factually_cited"
    )
    value["conditions"][0]["status"] = "satisfied"
    assert parsed(answer(value), turn).goal_gap is None


def test_old_condition_serialization_keeps_its_exact_shape():
    from fyralis.semantic_loop.goal_gap import GoalGapCondition

    original = {
        "label": "Review",
        "summary": "No current observation.",
        "status": "unknown",
        "basis_evidence": [{"kind": "evidence", "token": "e1"}],
    }
    import json

    condition = GoalGapCondition.model_validate_json(json.dumps(original))
    assert not condition.interventions
    assert condition.model_dump(mode="json") == original


@pytest.mark.parametrize(
    "field,value",
    [
        ("focus_objects", (RunHandle(kind=HandleKind.OBJECT, token="unissued"),)),
        ("basis_evidence", (RunHandle(kind=HandleKind.EVIDENCE, token="unissued"),)),
        ("reviewed_investigation_ids", ("unissued",)),
    ],
)
def test_unissued_typed_proposal_preserves_root(field, value):
    original = parsed(answer(metadata())).outcome()
    proposal = original.goal_gap.supporting_inquiries[0].model_copy(update={field: value})
    details = original.goal_gap.model_copy(update={"supporting_inquiries": (proposal,)})
    output = validate_goal_gap(original.model_copy(update={"goal_gap": details}), request())
    assert output.segments == original.segments
    assert output.coverage_statement == original.coverage_statement
    assert output.goal_gap is None
    assert output.goal_gap_rejection.error_code == "goal_gap_input_not_issued"


def test_disabled_and_past_review_reject_metadata_only():
    original = parsed(answer(metadata())).outcome()
    disabled = validate_goal_gap(original, request(enabled=False))
    assert disabled.segments == original.segments
    assert disabled.goal_gap_rejection.error_code == "goal_gap_not_enabled"
    details = original.goal_gap.model_copy(
        update={"next_review_at": datetime(2026, 1, 1, tzinfo=UTC)}
    )
    past = validate_goal_gap(original.model_copy(update={"goal_gap": details}), request())
    assert past.goal_gap is None
    assert past.segments == original.segments
    assert past.goal_gap_rejection.error_code == "goal_gap_review_not_future"


def test_search_issued_objects_are_valid_metadata_focus():
    from fyralis.semantic_loop.types import (
        SemanticInformationNeed,
        SemanticSearchContext,
        SemanticSearchRequest,
        SemanticSearchResult,
    )

    turn = request()
    obj = turn.context.resolved_objects[0]
    context = turn.context.model_copy(update={"resolved_objects": ()})
    search = SemanticSearchResult(
        ordinal=1,
        request=SemanticSearchRequest(questions=("Atlas?",)),
        results=SemanticSearchContext(resolved_objects=(obj,)),
        information_needs=(
            SemanticInformationNeed(ordinal=1, question="Atlas?", programs_attempted=1),
        ),
        result_count=1,
        new_result_count=1,
    )
    turn = turn.model_copy(
        update={"context": context, "object_local_states": (), "search_results": (search,)}
    )
    original = parsed(answer(metadata())).outcome()
    assert validate_goal_gap(original, turn) is original


def test_brief_requires_issued_and_factually_cited_support():
    original = parsed(answer(metadata())).outcome()
    handle = RunHandle(kind=HandleKind.EVIDENCE, token="uncited")
    brief = original.goal_gap.brief.model_copy(update={"basis_evidence": (handle,)})
    candidate = original.model_copy(
        update={"goal_gap": original.goal_gap.model_copy(update={"brief": brief})}
    )
    denied = validate_goal_gap(candidate, request())
    assert denied.goal_gap_rejection.error_code == "goal_gap_input_not_issued"
    turn = request().model_copy(
        update={"model_evidence_handles": (*request().model_evidence_handles, handle)}
    )
    denied = validate_goal_gap(candidate, turn)
    assert denied.goal_gap_rejection.error_code == "goal_gap_brief_basis_not_cited"
    assert denied.segments == original.segments
    corrected = validate_goal_gap(original, turn)
    assert corrected.goal_gap.brief is not None


def test_current_grounding_projects_an_intervention_fact_with_its_own_basis():
    from fyralis.semantic_loop import AnswerSegment
    from fyralis.semantic_loop.goal_gap_admission import CURRENT_GAP_GROUNDING

    original = parsed(answer(metadata())).outcome()
    turn = request()
    person = turn.context.resolved_objects[0].model_copy(update={"kind": "person"})
    source = RunHandle(kind=HandleKind.EVIDENCE, token="recruiting-original")
    turn = turn.model_copy(
        update={
            "instructions": CURRENT_GAP_GROUNDING + "\n" + turn.instructions,
            "context": turn.context.model_copy(update={"resolved_objects": (person,)}),
            "model_evidence_handles": (*turn.model_evidence_handles, source),
        }
    )
    from fyralis.semantic_loop.goal_gap import GoalGapIntervention

    intervention = GoalGapIntervention(
        person=person.handle,
        kind="confirm",
        reason="Anne reported that she led recruiting and described the interview stages.",
        action="Confirm the current hiring decision and ownership handoff.",
        intended_effect="Resolve whether senior ownership is staffed.",
        priority="uncertain",
        priority_reason="Current sequencing is unconfirmed.",
        basis_evidence=(source,),
    )
    condition = original.goal_gap.conditions[0].model_copy(
        update={"interventions": (intervention,)}
    )
    original = original.model_copy(
        update={
            "segments": (
                AnswerSegment(
                    text="The back-test cost was 275 MB per evaluation.",
                    factual=True,
                    citation_handles=original.segments[0].citation_handles,
                ),
            ),
            "goal_gap": original.goal_gap.model_copy(update={"conditions": (condition,)}),
        }
    )
    projected = validate_goal_gap(original, turn)
    assert projected.goal_gap == original.goal_gap and projected.goal_gap_rejection is None
    assert projected.segments[0] == original.segments[0]
    intervention_segment = next(s for s in projected.segments if s.text == intervention.reason)
    assert intervention_segment.text == intervention.reason
    assert intervention_segment.factual
    assert intervention_segment.citation_handles == (source,)
    assert source not in projected.segments[0].citation_handles
    assert validate_goal_gap(projected, turn) is projected
    # Historical inputs keep the old explicit factual-basis rule.
    legacy = turn.model_copy(update={"instructions": request().instructions})
    assert validate_goal_gap(original, legacy).goal_gap_rejection.error_code == (
        "goal_gap_intervention_basis_not_factually_cited"
    )
    # Invalid Person and source membership still reject before any projection.
    wrong_person = turn.model_copy(
        update={
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": (person.model_copy(update={"kind": "company"}),),
                }
            )
        }
    )
    rejected = validate_goal_gap(original, wrong_person)
    assert rejected.goal_gap is None and rejected.segments == original.segments
    wrong_source = turn.model_copy(
        update={"model_evidence_handles": request().model_evidence_handles}
    )
    rejected = validate_goal_gap(original, wrong_source)
    assert rejected.goal_gap is None and rejected.segments == original.segments
