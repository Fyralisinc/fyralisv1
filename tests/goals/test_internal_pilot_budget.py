"""Campaign continuation preserves paid-call accounting without invoking a provider."""

import hashlib
import json
import sys
from dataclasses import asdict

import pytest

from fyralis.providers.conversation_usage import ConversationUsage
from scripts import qualify_goal_internal_pilot as pilot


def saved_usage(tmp_path, **updates):
    value = asdict(ConversationUsage())
    value.update(
        physical_calls=2,
        reported_turns=2,
        prompt_bytes=123976,
        response_schema_bytes=23452,
        mcp_response_bytes=19948,
        output_bytes=3572,
        input_tokens=268238,
        cached_input_tokens=209024,
        output_tokens=7405,
        reasoning_output_tokens=3996,
    )
    value.update(updates)
    path = tmp_path / "usage.json"
    path.write_text(json.dumps(value))
    return path, value


def test_continuation_preserves_all_counters_and_total_eight_call_ceiling(tmp_path):
    path, original = saved_usage(tmp_path)
    budget, provenance = pilot.campaign_budget(path)
    assert budget.snapshot() == original
    assert provenance == {
        "prior_usage": {
            "path": str(path.resolve()),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        },
        "starting_usage": original,
    }
    for ordinal in range(3, 9):
        budget.begin_call("prompt", b"{}")
        assert budget.snapshot()["physical_calls"] == ordinal
    with pytest.raises(RuntimeError, match="allowance exhausted"):
        budget.begin_call("prompt", b"{}")
    assert budget.snapshot()["physical_calls"] == 8
    assert json.loads(path.read_text()) == original
    assert provenance["starting_usage"] == original


def test_continuation_keeps_aggregate_input_token_and_byte_guards(tmp_path):
    path, _ = saved_usage(tmp_path, input_tokens=600000)
    budget, _ = pilot.campaign_budget(path)
    with pytest.raises(RuntimeError, match="allowance exhausted"):
        budget.begin_call("prompt", b"{}")
    path, _ = saved_usage(
        tmp_path, prompt_bytes=7999999, response_schema_bytes=0, mcp_response_bytes=0
    )
    budget, _ = pilot.campaign_budget(path)
    with pytest.raises(RuntimeError, match="allowance exhausted"):
        budget.begin_call("prompt", b"{}")
    assert budget.snapshot()["physical_calls"] == 2


@pytest.mark.parametrize(
    "updates",
    [
        {"physical_calls": True},
        {"physical_calls": -1},
        {"physical_calls": 9},
        {"input_tokens": 600001},
        {"input_tokens": "268238"},
        {"prompt_bytes": None},
        {"mcp_response_bytes": 8000001},
        {"reported_turns": 3},
        {"cached_input_tokens": 300000},
        {"reasoning_output_tokens": 10000},
    ],
)
def test_malformed_or_over_budget_usage_is_rejected(tmp_path, updates):
    path, _ = saved_usage(tmp_path, **updates)
    with pytest.raises(ValueError):
        pilot.campaign_budget(path)


@pytest.mark.parametrize("value", [{}, [], {"physical_calls": 2}])
def test_usage_requires_complete_measured_counter_shape(tmp_path, value):
    path = tmp_path / "usage.json"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="exact measured counter"):
        pilot.campaign_budget(path)


def test_unknown_token_usage_remains_unknown(tmp_path):
    path, _ = saved_usage(
        tmp_path,
        reported_turns=1,
        input_tokens=None,
        cached_input_tokens=None,
        output_tokens=None,
        reasoning_output_tokens=None,
    )
    budget, _ = pilot.campaign_budget(path)
    assert budget.snapshot()["input_tokens"] is None
    budget.begin_call("prompt", b"{}")
    assert budget.snapshot()["physical_calls"] == 3


def test_invalid_prior_usage_fails_before_output_or_database_side_effects(tmp_path, monkeypatch):
    prior, _ = saved_usage(tmp_path, physical_calls=9)
    output = tmp_path / "new-run"
    monkeypatch.setattr(pilot, "load_corpus", lambda _: {})
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pilot",
            "--live",
            "--corpus",
            "unused",
            "--receipts",
            str(output),
            "--prior-usage",
            str(prior),
        ],
    )
    with pytest.raises(ValueError, match="campaign allowance"):
        pilot.main()
    assert not output.exists()


def test_fresh_campaign_remains_unchanged():
    budget, provenance = pilot.campaign_budget()
    assert budget.snapshot() == asdict(ConversationUsage())
    assert provenance["prior_usage"] is None
