"""Typed callers cannot bypass the metadata-only rejection boundary."""

from datetime import UTC, datetime

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.goal_gap_admission import validate_goal_gap
from tests.providers.test_goal_gap_answer import answer, metadata, parsed, request


def test_valid_gap_keeps_identical_root_answer_and_details():
    original = parsed(answer(metadata())).outcome()
    assert validate_goal_gap(original, request()) is original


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
