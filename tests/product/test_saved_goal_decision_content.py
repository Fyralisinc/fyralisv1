"""Authorized decision content must survive the projection to a saved Ask record."""

import json
from types import SimpleNamespace

import pytest

from fyralis.product.goals import _saved_judgment_text, _saved_next_summary
from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.semantic_loop import GoalNextAnswer
from tests.providers.test_goal_next_answer import raw, request


@pytest.mark.parametrize(
    "kind,field",
    [
        ("question", "question"),
        ("action", "statement"),
        ("goal", "desired_state"),
    ],
)
def test_saved_next_keeps_the_complete_typed_decision_and_actual_recommendation(kind, field):
    nxt = _parse_transport_response(request(), json.dumps(raw(kind)).encode()).calls[0].goal_next
    prose = "This explanation deliberately omits the actual recommendation."
    record = SimpleNamespace(rendered_text=prose, goal_next=nxt, goal_gap=None)
    text = _saved_judgment_text(record)
    assert text.startswith(prose) and "derived judgment" in text
    assert nxt.model_dump_json() in text
    summary = _saved_next_summary(nxt)
    assert getattr(nxt.recommendation, field) in summary["text"]
    assert nxt.recommendation.rationale in summary["text"]
    assert summary["factual"] is False and summary["citations"] == []


@pytest.mark.parametrize("status", ["no_next", "insufficient_context"])
def test_saved_no_recommendation_preserves_the_actual_native_outcome(status):
    nxt = GoalNextAnswer(status=status)
    text = _saved_judgment_text(
        SimpleNamespace(
            rendered_text="Context remains bounded.",
            goal_next=nxt,
            goal_gap=None,
        )
    )
    assert nxt.model_dump_json() in text
    summary = _saved_next_summary(nxt)
    assert ("No next step" if status == "no_next" else "insufficient") in summary["text"]
    assert summary["factual"] is False and summary["citations"] == []
