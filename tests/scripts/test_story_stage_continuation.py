import json
from types import SimpleNamespace

import pytest

from fyralis.answering import QuestionNotAnswered
from scripts import run_story_stage_continuation as runner


def test_checkpoint_prefix_excludes_ingested_but_failed_next_batch():
    rows = [
        {"event_type": "run_invocation", "status": "partial", "details": {"next_ordinal": 81}},
        {"event_type": "run_invocation", "status": "started", "details": {"next_ordinal": 81}},
        {"event_type": "run_invocation", "status": "failed", "details": {"next_ordinal": 101}},
    ]
    lines = [json.dumps(row) + "\n" for row in rows]
    assert runner.journal_prefix(lines, 81) == lines[:1]
    with pytest.raises(ValueError):
        runner.journal_prefix(lines, 101)


def test_abstention_is_a_failed_question_result_not_a_success_or_story_exception(monkeypatch):
    def abstain(*args, **kwargs):
        raise QuestionNotAnswered("abstained_no_write")

    monkeypatch.setattr(runner.story, "ask_question", abstain)
    result = runner.attempted_question(None, None, {"id": "Q7"}, None, SimpleNamespace(calls=0))
    assert not result["answered"]
    assert result["error"] == "abstained_no_write"


def test_unexpected_runtime_failure_is_not_swallowed_as_question_abstention(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("broken persistence")

    monkeypatch.setattr(runner.story, "ask_question", fail)
    with pytest.raises(RuntimeError, match="broken persistence"):
        runner.attempted_question(None, None, {"id": "Q7"}, None, SimpleNamespace(calls=0))
