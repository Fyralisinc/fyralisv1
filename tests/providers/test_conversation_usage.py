import pytest

from fyralis.providers.conversation_usage import ConversationAllowanceExceeded, ConversationBudget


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
