"""A live evaluation must pause before follow-up inference after releasing its first answer."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fyralis.app.goal_gaps import GoalGapService
from fyralis.providers import CodexCliConfig, CodexCliProvider
from scripts import qualify_goal_gap_integrated as harness
from tests.providers.test_goal_gap_answer import request


def test_rendered_gap_guidance_separates_approval_from_occurrence():
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(request())
    question = GoalGapService._question(
        SimpleNamespace(desired_state="Complete the declared pursuit."), datetime.now(UTC)
    )
    for text in (prompt, question):
        assert "neither occurrence nor nonoccurrence" in text
        assert "separately evidenced earlier replacement" in text
    assert "A future scheduled check has not happened yet" not in question
    assert "GOAL_GAP_CONTRACT" not in CodexCliProvider(CodexCliConfig()).render_prompt(
        request(enabled=False)
    )


def test_review_waits_for_matching_explicit_continue(tmp_path, monkeypatch):
    waits = []

    def supply_review(seconds):
        waits.append(seconds)
        pending = json.loads((tmp_path / "first-gap-review-request.json").read_text())
        assert pending["assessment_id"] == "assessment-1"
        (tmp_path / "first-gap-review.json").write_text(json.dumps(pending["required_decision"]))

    monkeypatch.setattr(harness.time, "sleep", supply_review)
    harness.wait_for_first_gap_review(tmp_path, "assessment-1")
    assert waits == [1]


@pytest.mark.parametrize(
    "decision",
    [
        {"assessment_id": "assessment-1", "decision": "stop"},
        {"assessment_id": "other-assessment", "decision": "continue"},
    ],
)
def test_review_rejection_or_wrong_assessment_cannot_continue(tmp_path, decision):
    (tmp_path / "first-gap-review.json").write_text(json.dumps(decision))
    with pytest.raises(ValueError, match="did not authorize"):
        harness.wait_for_first_gap_review(tmp_path, "assessment-1")


def test_original_campaign_budget_counts_interrupted_call_starts(tmp_path):
    (tmp_path / "usage.json").write_text(json.dumps({"physical_calls": 3}))
    for ordinal in range(1, 5):
        (tmp_path / f"call-{ordinal:02d}-request.json").write_text("{}")
    assert harness.prior_physical_calls([tmp_path], 12) == 4
    assert harness.prior_physical_calls([tmp_path, tmp_path], 12) == 4
    with pytest.raises(ValueError, match="allowance"):
        harness.prior_physical_calls([tmp_path], 13)
