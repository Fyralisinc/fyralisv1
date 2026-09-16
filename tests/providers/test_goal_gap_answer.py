"""Gap proposals share the answer transport but have an independent rejection boundary."""

import json
from copy import deepcopy

import pytest
from pydantic import ValidationError

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_cli import _call_schema, _parse_transport_response
from fyralis.semantic_loop import (
    GoalGapAnswerDetails,
    RunCapability,
    RunMode,
    SemanticToolName,
)
from fyralis.semantic_loop.types import QuestionUncertainty
from tests.support.providers_codex_cli import _request


def request(*, enabled=True, inquiries=()):
    base = _request()
    return base.model_copy(
        update={
            "mode": RunMode.QUESTION,
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
            "allowed_tools": (SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
            "allow_goal_gap": enabled,
            "question_uncertainties": inquiries,
        }
    )


def metadata():
    return {
        "supporting_inquiries": [
            {
                "question": "Will the required certificate arrive before launch?",
                "materiality": "Its absence blocks the declared launch.",
                "resolution_need": "Original Procurement confirmation of issuance or timing.",
                "focus_objects": ["object-1"],
                "basis_evidence": ["e1"],
                "reviewed_investigation_ids": [],
                "novelty_reason": "No equivalent inquiry was issued.",
                "reuse_investigation_id": None,
            }
        ],
        "next_review_at": "2026-10-02T00:00:00Z",
        "review_reason": "The original source schedules the verification on October 2.",
        "review_basis_evidence": ["e1"],
    }


def answer(gap):
    return {
        "calls": [
            {
                "tool": "answer",
                "segments": [
                    {
                        "text": "Atlas is approved.",
                        "factual": True,
                        "citation_handles": ["e1"],
                    }
                ],
                "coverage_statement": "Visible sources only.",
                "goal_gap": gap,
            }
        ]
    }


def parsed(raw, turn=None):
    return _parse_transport_response(turn or request(), json.dumps(raw).encode()).calls[0]


def test_gap_branch_schema_and_parser_bind_only_issued_handles():
    turn = request()
    schema = _call_schema(turn, SemanticToolName.ANSWER)
    assert "goal_gap" in schema["required"]
    details = parsed(answer(metadata()))
    assert details.goal_gap.supporting_inquiries[0].focus_objects[0].token == "object-1"
    assert details.goal_gap.supporting_inquiries[0].basis_evidence[0].token == "e1"
    assert details.goal_gap.next_review_at.isoformat() == "2026-10-02T00:00:00+00:00"
    assert details.outcome().goal_gap == details.goal_gap
    assert details.goal_gap_rejection is None
    assert "goal-gap-v2" in CodexCliProvider(CodexCliConfig()).render_prompt(turn)


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x.update(extra="unrecognized"),
        lambda x: x.update(supporting_inquiries=x["supporting_inquiries"] * 4),
        lambda x: x["supporting_inquiries"][0].update(focus_objects=["unissued"]),
        lambda x: x["supporting_inquiries"][0].update(basis_evidence=["unissued"]),
        lambda x: x["supporting_inquiries"][0].update(reviewed_investigation_ids=["invented"]),
        lambda x: x["supporting_inquiries"][0].update(reuse_investigation_id="invented"),
        lambda x: x["supporting_inquiries"][0].update(novelty_reason=None),
        lambda x: x.update(next_review_at="2026-10-02T00:00:00"),
        lambda x: x.update(review_basis_evidence=[]),
        lambda x: x.update(next_review_at=None),
    ],
)
def test_malformed_gap_preserves_valid_answer_and_rejection_digest(change):
    value = metadata()
    change(value)
    call = parsed(answer(value))
    assert call.segments[0].text == "Atlas is approved."
    assert call.goal_gap is None
    assert call.goal_gap_rejection.error_code == "goal_gap_invalid"
    assert len(call.goal_gap_rejection.proposal_digest) == 64
    assert call.outcome().goal_gap_rejection == call.goal_gap_rejection
    assert parsed(answer(deepcopy(value))).goal_gap_rejection == call.goal_gap_rejection


def test_ordinary_answer_has_no_gap_schema_prompt_or_serialized_fields():
    turn = request(enabled=False)
    assert "goal_gap" not in _call_schema(turn, SemanticToolName.ANSWER)["properties"]
    assert "goal-gap-v2" not in CodexCliProvider(CodexCliConfig()).render_prompt(turn)
    raw = answer(None)
    del raw["calls"][0]["goal_gap"]
    call = parsed(raw, turn)
    assert "goal_gap" not in call.model_dump()
    assert "goal_gap_rejection" not in call.outcome().model_dump()
    rejected = parsed(answer(metadata()), turn)
    assert rejected.goal_gap is None
    assert rejected.goal_gap_rejection.error_code == "goal_gap_not_enabled"


def test_scoped_metadata_rejection_does_not_hide_invalid_answer():
    raw = answer({"bad": "branch"})
    raw["calls"][0]["segments"][0]["citation_handles"] = []
    with pytest.raises(ValidationError):
        parsed(raw)


def test_reuse_requires_explicitly_issued_reviewed_candidate():
    inquiry = QuestionUncertainty(
        investigation_id="inq-1",
        question="Certificate timing?",
        materiality="Blocks launch",
        resolution_need="Issuance record",
    )
    turn = request(inquiries=(inquiry,))
    value = metadata()
    value["supporting_inquiries"][0].update(
        reviewed_investigation_ids=["inq-1"], reuse_investigation_id="inq-1", novelty_reason=None
    )
    assert (
        parsed(answer(value), turn).goal_gap.supporting_inquiries[0].reuse_investigation_id
        == "inq-1"
    )


def test_no_material_inquiries_or_future_boundary_is_valid():
    value = {
        "supporting_inquiries": [],
        "next_review_at": None,
        "review_reason": None,
        "review_basis_evidence": [],
    }
    assert parsed(answer(value)).goal_gap == GoalGapAnswerDetails()
