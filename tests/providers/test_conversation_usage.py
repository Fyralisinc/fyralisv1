import pytest

from fyralis.providers.conversation_usage import (
    ConversationAllowanceExceeded,
    ConversationBudget,
    ConversationUsage,
)


def test_complete_transport_usage_is_separate_from_reported_tokens_and_limits_retries():
    budget = ConversationBudget(calls=2, input_bytes=100, input_tokens=50)
    budget.begin_call("é", b"{}")
    budget.observe({"event": "mcp_response_body", "bytes": 40})
    budget.record_output(b"answer")
    assert budget.snapshot()["input_tokens"] is None
    assert budget.snapshot()["prompt_bytes"] == 2
    budget.observe(
        {"cli_event": "turn.completed", "usage": {"input_tokens": 55, "output_tokens": 3}}
    )
    assert budget.snapshot()["input_tokens"] == 55
    assert budget.snapshot()["mcp_response_bytes"] == 40
    with pytest.raises(ConversationAllowanceExceeded, match="before next provider call"):
        budget.begin_call("retry", b"{}")
    assert budget.snapshot()["physical_calls"] == 1


@pytest.mark.parametrize("kind", ["calls", "bytes"])
def test_invocation_allowance_accounts_for_every_attempt_and_tool_packet(kind):
    budget = ConversationBudget(calls=1 if kind == "calls" else 2, input_bytes=20, input_tokens=50)
    budget.begin_call("prompt", b"{}")
    budget.observe({"event": "mcp_response_body", "bytes": 11})
    before = budget.snapshot()
    with pytest.raises(ConversationAllowanceExceeded, match="allowance exhausted"):
        budget.begin_call("retry", b"{}")
    assert budget.snapshot() == before


@pytest.mark.parametrize("reported", [{}, {"input_tokens": None}, {"output_tokens": 4}])
def test_missing_input_usage_keeps_reservation_and_stops_continuation(reported):
    budget = ConversationBudget(calls=3, input_bytes=100, input_tokens=100)
    ordinal = budget.begin_call("prompt", b"{}", input_token_reservation=50)
    budget.observe(
        {
            "event": "provider_completed",
            "ordinal": ordinal,
            "reserved_input_tokens": 50,
            "usage": reported,
        }
    )
    before = budget.snapshot()
    assert before["reserved_input_tokens"] == 50
    assert before["input_tokens"] is None
    assert before["unknown_input_calls"] == 1 and before["in_flight_calls"] == 0
    with pytest.raises(ConversationAllowanceExceeded) as hold:
        budget.begin_call("retry", b"{}")
    assert hold.value.error_code == "conversation_unknown_input_usage"
    assert budget.snapshot() == before


def test_unrelated_or_duplicate_report_cannot_settle_unknown_usage_or_release_other_reservation():
    budget = ConversationBudget(calls=4, input_bytes=1000, input_tokens=200)
    first = budget.begin_call("first", b"{}", input_token_reservation=50)
    second = budget.begin_call("second", b"{}", input_token_reservation=60)
    budget.finish_call(first)
    report = {
        "event": "provider_completed",
        "ordinal": second,
        "reserved_input_tokens": 9999,
        "usage": {"input_tokens": 20},
    }
    budget.observe(report)
    budget.observe(report)
    budget.observe({"event": "provider_completed", "ordinal": first, "usage": {"input_tokens": 0}})
    assert budget.snapshot()["input_tokens"] == 20
    assert budget.snapshot()["reported_input_calls"] == 1
    assert budget.snapshot()["reported_turns"] == 1
    assert budget.snapshot()["unknown_input_calls"] == 1
    assert budget.snapshot()["reserved_input_tokens"] == 50
    with pytest.raises(ConversationAllowanceExceeded, match="usage is unknown"):
        budget.begin_call("unrelated fallback", b"{}")


def test_legal_parallel_reports_settle_their_own_calls_and_explicit_zero_remains_known():
    budget = ConversationBudget(calls=3, input_bytes=1000, input_tokens=100)
    first = budget.begin_call("first", b"{}", input_token_reservation=40)
    second = budget.begin_call("second", b"{}", input_token_reservation=50)
    for ordinal, tokens in ((second, 0), (first, 12)):
        budget.observe(
            {"event": "provider_completed", "ordinal": ordinal, "usage": {"input_tokens": tokens}}
        )
    assert budget.snapshot()["input_tokens"] == 12
    assert budget.snapshot()["reported_input_calls"] == 2
    assert budget.snapshot()["unknown_input_calls"] == 0
    assert budget.snapshot()["in_flight_calls"] == 0
    assert budget.snapshot()["reserved_input_tokens"] == 0
    assert budget.begin_call("permitted next work", b"{}") == 3


def test_anonymous_parallel_reports_cannot_guess_another_calls_coverage():
    budget = ConversationBudget(calls=3, input_bytes=100, input_tokens=100)
    first = budget.begin_call("first", b"{}")
    second = budget.begin_call("second", b"{}")
    budget.observe({"cli_event": "turn.completed", "usage": {"input_tokens": 0}})
    budget.finish_call(first)
    budget.finish_call(second)
    assert budget.snapshot()["input_tokens"] is None
    assert budget.snapshot()["unknown_input_calls"] == 2


@pytest.mark.parametrize(
    "identity",
    [
        {"physical_call_ordinal": 999},
        {"ordinal": 0},
        {"physical_call_ordinal": True},
        {"call_id": "foreign-completion"},
    ],
)
def test_explicit_unknown_identity_cannot_settle_the_only_pending_call(identity):
    budget = ConversationBudget(calls=2, input_bytes=100, input_tokens=100)
    ordinal = budget.begin_call("prompt", b"{}", input_token_reservation=20)
    budget.observe({"event": "provider_completed", "usage": {"input_tokens": 0}, **identity})
    assert budget.snapshot()["reported_input_calls"] == 0
    assert budget.snapshot()["reserved_input_tokens"] == 20
    assert budget.snapshot()["in_flight_calls"] == 1
    budget.finish_call(ordinal)
    assert budget.snapshot()["unknown_input_calls"] == 1
    with pytest.raises(ConversationAllowanceExceeded, match="usage is unknown"):
        budget.begin_call("unrelated work", b"{}")


def test_historical_anonymous_and_transport_start_bound_reports_remain_valid():
    budget = ConversationBudget(calls=3, input_bytes=100, input_tokens=100)
    first = budget.begin_call("anonymous", b"{}")
    budget.observe({"cli_event": "turn.completed", "usage": {"input_tokens": 0}})
    budget.finish_call(first)
    budget.begin_call("sequential transport", b"{}")
    budget.observe({"event": "process_started", "call_id": "known-transport"})
    budget.observe(
        {
            "event": "cli_event",
            "call_id": "known-transport",
            "cli_event": "turn.completed",
            "usage": {"input_tokens": 8},
        }
    )
    budget.observe({"event": "process_completed", "call_id": "known-transport"})
    assert budget.snapshot()["reported_input_calls"] == 2
    assert budget.snapshot()["input_tokens"] == 8
    assert budget.snapshot()["unknown_input_calls"] == 0
    assert budget.begin_call("lawful continuation", b"{}") == 3


@pytest.mark.parametrize(
    "usage",
    [
        ConversationUsage(physical_calls=1, reported_turns=1, input_tokens=5),
        ConversationUsage(physical_calls=1, in_flight_calls=1),
        ConversationUsage(physical_calls=1, unknown_input_calls=1),
    ],
)
def test_saved_missing_or_interrupted_coverage_is_readable_but_never_resets_spend(usage):
    budget = ConversationBudget(calls=3, input_bytes=1000, input_tokens=100)
    budget.usage = usage
    before = budget.snapshot()
    with pytest.raises(ConversationAllowanceExceeded, match="usage is unknown"):
        budget.begin_call("resume", b"{}")
    assert budget.snapshot() == before


def test_fully_reported_saved_calls_continue_without_replaying_or_recharging():
    budget = ConversationBudget(calls=2, input_bytes=1000, input_tokens=100)
    budget.usage = ConversationUsage(
        physical_calls=1, reported_turns=1, reported_input_calls=1, input_tokens=10
    )
    assert budget.begin_call("explicit next work", b"{}") == 2
    budget.observe(
        {
            "physical_call_ordinal": 2,
            "call_id": "transport-2",
            "cli_event": "turn.completed",
            "usage": {"input_tokens": 15},
        }
    )
    budget.observe({"call_id": "transport-2", "event": "process_completed"})
    budget.finish_call(2)
    assert budget.snapshot()["input_tokens"] == 25
    assert budget.snapshot()["reported_input_calls"] == 2
    assert budget.snapshot()["unknown_input_calls"] == 0


def test_observed_byte_stop_preserves_charge_and_does_not_claim_backend_token_enforcement():
    budget = ConversationBudget(calls=2, input_bytes=20, input_tokens=100)
    ordinal = budget.begin_call("prompt", b"{}")
    budget.observe({"event": "mcp_response_body", "bytes": 13})
    with pytest.raises(ConversationAllowanceExceeded) as hold:
        budget.check_observed_input_bytes()
    assert hold.value.error_code == "conversation_input_bytes_exhausted"
    budget.record_output(b"saved checkpoint")
    budget.finish_call(ordinal)
    assert budget.snapshot()["physical_calls"] == 1
    assert budget.snapshot()["output_bytes"] == len(b"saved checkpoint")
    assert "not observable or hard-capped" in budget.admission_status()["token_enforcement"]


def test_reported_token_overrun_aborts_local_transport_and_preserves_charge(tmp_path):
    import sys

    from fyralis.providers.codex_transport import _run_process

    budget = ConversationBudget(calls=2, input_bytes=10000, input_tokens=50)
    ordinal = budget.begin_call("bounded prompt", b"{}")
    events, interactions = [], []

    def observe(event):
        events.append(event)
        budget.observe(event)

    code = 'print(\'{"type":"turn.completed","usage":{"input_tokens":55}}\', flush=True)'
    with pytest.raises(ConversationAllowanceExceeded) as hold:
        _run_process(
            (sys.executable, "-c", code),
            "bounded prompt",
            tmp_path,
            3,
            diagnostic_sink=observe,
            interaction_sink=interactions.append,
            abort=budget.check_observed_input_bytes,
        )
    budget.finish_call(ordinal)
    assert hold.value.error_code == "conversation_input_tokens_exhausted"
    assert events[-1]["event"] == "process_interrupted"
    assert not any(e["event"] == "process_completed" for e in events)
    assert budget.snapshot()["input_tokens"] == 55
    assert budget.snapshot()["physical_calls"] == 1
    assert budget.snapshot()["in_flight_calls"] == budget.snapshot()["unknown_input_calls"] == 0
    with pytest.raises(ConversationAllowanceExceeded):
        budget.begin_call("unpermitted continuation", b"{}")


@pytest.mark.parametrize("reservation", [-1, True])
def test_invalid_reservation_cannot_lower_or_corrupt_the_allowance(reservation):
    budget = ConversationBudget(calls=2, input_bytes=100, input_tokens=100)
    before = budget.snapshot()
    with pytest.raises(ValueError, match="nonnegative integer"):
        budget.begin_call("prompt", b"{}", input_token_reservation=reservation)
    assert budget.snapshot() == before


def test_media_bytes_share_the_existing_contact_allowance_and_old_ledgers_default_zero():
    budget = ConversationBudget(calls=2, input_bytes=20, input_tokens=100)
    assert ConversationUsage().media_input_bytes == 0
    legacy = budget.snapshot()
    assert "media_input_bytes" not in legacy
    assert ConversationUsage(**legacy).media_input_bytes == 0
    ordinal = budget.begin_call("read", b"{}", media_input_bytes=10)
    assert budget.snapshot()["media_input_bytes"] == 10
    assert ConversationUsage(**budget.snapshot()).media_input_bytes == 10
    budget.observe(
        {"event": "provider_completed", "ordinal": ordinal, "usage": {"input_tokens": 1}}
    )
    before = budget.snapshot()
    with pytest.raises(ConversationAllowanceExceeded):
        budget.begin_call("read", b"{}", media_input_bytes=10)
    assert budget.snapshot() == before
