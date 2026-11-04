import json

import pytest

from scripts.run_changing_company_story import review_checkpoint


def test_review_accepts_explicit_continue(tmp_path):
    (tmp_path / "review-1.json").write_text(
        json.dumps({"decision": "continue", "reason": "reviewed"})
    )
    review_checkpoint(tmp_path, 1)


@pytest.mark.parametrize("decision", ["stop", "unknown"])
def test_review_stop_or_invalid_decision_raises_for_normal_runner_receipt(tmp_path, decision):
    (tmp_path / "review-2.json").write_text(json.dumps({"decision": decision, "reason": "failed"}))
    with pytest.raises((RuntimeError, ValueError)):
        review_checkpoint(tmp_path, 2)


def test_missing_review_never_authorizes_next_batch(tmp_path):
    with pytest.raises(RuntimeError, match="timed out"):
        review_checkpoint(tmp_path, 1, timeout_seconds=0)
