"""Delivery success and known accounting are independent; failed delivery still stops."""

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest

from fyralis.foundation.pursuit_allowance import PursuitDispatchDenied
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.pursuit_dispatch import PursuitDispatch, PursuitGatewayAllowance
from scripts.serve_company_preview import AskCalls
from tests.tools.test_dispatch import NOW


def terminal_receipt():
    response = {
        "id": "resp-native",
        "status": "completed",
        "usage": {"input_tokens": 3, "output_tokens": 4},
    }
    return (
        "data: " + json.dumps({"type": "response.completed", "response": response}) + "\n\n"
    ).encode()


def test_terminal_receipt_settles_usage_but_delivery_failure_stops_host_and_gateway(tmp_path):
    calls = AskCalls(tmp_path / "host", calls=2)
    settled = []
    reserved = []
    calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None)
    allowance = SimpleNamespace(deadline=NOW + timedelta(hours=1))
    scope = PursuitDispatch(
        "known-undelivered",
        lambda *args: reserved.append(args),
        lambda key, **value: settled.append(value),
        lambda: allowance,
        False,
        lambda: None,
    )
    gateway = PursuitGatewayAllowance(
        scope,
        model="synthetic",
        record_response=lambda *args: None,
        now=lambda: NOW,
        host_reserve=calls.reserve_http,
        host_finish=calls.finish_http,
    )
    try:
        key = gateway.reserve("work", True, b'{"input":"synthetic"}')
        gateway.finish(key, True, terminal_receipt(), 200, "BrokenPipeError")
        assert settled[-1]["known"] is True
        usage = calls.budget.snapshot()
        assert usage["physical_calls"] == usage["reported_turns"] == 1
        assert usage["input_tokens"] == 3 and usage["reserved_input_tokens"] == 0
        assert calls._blocked
        with pytest.raises(PursuitDispatchDenied, match="stopped"):
            gateway.reserve("work", True, b"{}")
        assert len(reserved) == 1
    finally:
        calls.close()
    # A restart can verify the known charge, while preserving the failed-delivery hold.
    reopened = AskCalls(tmp_path / "host", calls=2, resume=True)
    try:
        assert reopened.budget.snapshot()["reported_turns"] == 1 and reopened._blocked
    finally:
        reopened.close()


@pytest.mark.parametrize(
    "raw",
    [
        b'{"usage":{"input_tokens":3,"output_tokens":4}}',
        (
            b'data: {"type":"response.in_progress","response":{"status":"in_progress",'
            b'"usage":{"input_tokens":3,"output_tokens":4}}}\n'
        ),
        (
            b'data: {"type":"response.completed","response":{"id":"r","status":"completed",'
            b'"usage":{"input_tokens":3}}}\n'
        ),
    ],
)
def test_nonterminal_or_incomplete_usage_stays_unknown_on_failed_delivery(tmp_path, raw):
    calls = AskCalls(tmp_path / "host", calls=1)
    calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None)
    try:
        key = calls.reserve_http(b'{"input":"synthetic"}')
        calls.finish_http(key, raw, 200, "BrokenPipeError")
        assert calls._blocked and calls.budget.snapshot()["reported_turns"] == 0
        assert calls.budget.snapshot()["reserved_input_tokens"] > 0
    finally:
        calls.close()
