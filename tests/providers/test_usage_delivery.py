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


def test_verified_native_cli_delivery_loss_preserves_only_the_remaining_host_allowance(tmp_path):
    from fyralis.providers.conversation_usage import SETTLED_NATIVE_CLI_DELIVERY_LOSS

    calls = AskCalls(tmp_path / "host", calls=2)
    calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None)
    scope = PursuitDispatch(
        "native-assimilation",
        lambda *_: None,
        lambda *_, **__: None,
        lambda: SimpleNamespace(deadline=NOW + timedelta(hours=1)),
        False,
        lambda: None,
    )

    def gateway():
        return PursuitGatewayAllowance(
            scope,
            model="synthetic",
            now=lambda: NOW,
            record_response=lambda *_: None,
            host_reserve=calls.reserve_http,
            host_finish=calls.finish_http,
        )

    try:
        first = gateway()
        contact = first.reserve("ask", True, b"{}")
        first.finish(contact, True, terminal_receipt(), 200, SETTLED_NATIVE_CLI_DELIVERY_LOSS)
        assert not calls._blocked
        assert calls.budget.snapshot()["physical_calls"] == 1
        with pytest.raises(PursuitDispatchDenied, match="stopped"):
            first.reserve("ask", True, b"{}")

        next_stage = gateway()
        contact = next_stage.reserve("ask", True, b"{}")
        next_stage.finish(contact, True, terminal_receipt(), 200, None)
        usage = calls.budget.snapshot()
        assert usage["physical_calls"] == usage["reported_turns"] == 2
        assert usage["unknown_input_calls"] == usage["reserved_input_tokens"] == 0
        with pytest.raises(PursuitDispatchDenied, match="exhausted"):
            next_stage.reserve("ask", True, b"{}")
        receipt = json.loads((calls.directory / "call-0001-response.json").read_text())
        assert receipt["failure"] == SETTLED_NATIVE_CLI_DELIVERY_LOSS
    finally:
        calls.close()


@pytest.mark.parametrize("native_resume", [True, False])
def test_input_reservation_refusal_can_shorten_only_an_accounted_native_stage(
    tmp_path,
    monkeypatch,
    native_resume,
):
    from datetime import UTC, datetime
    from http.client import HTTPConnection
    from io import BytesIO
    from subprocess import CompletedProcess
    from urllib.parse import urlsplit

    from fyralis.providers.codex_transport import (
        CodexCliInputReservation,
        native_assimilation_recovery,
    )
    from fyralis.providers.pursuit_dispatch import pursuit_dispatch

    calls = AskCalls(tmp_path / "host", calls=2, input_tokens=2048)
    auth = tmp_path / "synthetic-auth.json"
    auth.write_text("{}")
    calls.configure_pursuits(CodexCliConfig(model="synthetic"), lambda: None, auth_source=auth)
    settled, upstream = [], []

    class Upstream:
        def __init__(self, *_args, **_kwargs):
            upstream.append("contact")

        def request(self, *_args, **_kwargs):
            pass

        def getresponse(self):
            payload = BytesIO(terminal_receipt())
            payload.status = 200
            payload.getheaders = lambda: [("Content-Type", "text/event-stream")]
            return payload

        def close(self):
            pass

    def cli(args, *_args, **_kwargs):
        base = urlsplit(next(arg for arg in args if ".base_url=" in arg).split('"')[1])
        connection = HTTPConnection(base.netloc, timeout=3)
        endpoint = base.path + "/responses"
        try:
            connection.request("POST", endpoint, b'{"model":"synthetic"}')
            response = connection.getresponse()
            assert b"response.completed" in response.read()
            large = json.dumps({"model": "synthetic", "input": "x" * 1500}).encode()
            connection.request("POST", endpoint, large)
            denied = connection.getresponse()
            assert denied.status == 403
            denied.read()
        finally:
            connection.close()
        return CompletedProcess(args, 1, "", "host input reservation denied")

    monkeypatch.setattr(
        "fyralis.providers.qualified_transport.http.client.HTTPSConnection", Upstream
    )
    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", cli)
    scope = PursuitDispatch(
        "synthetic",
        lambda *_: None,
        lambda _, **receipt: settled.append(receipt),
        lambda: SimpleNamespace(deadline=datetime.now(UTC) + timedelta(minutes=10)),
        False,
        lambda: None,
    )
    token = native_assimilation_recovery.set(native_resume)
    try:
        with pursuit_dispatch(scope), pytest.raises(CodexCliInputReservation) as stopped:
            calls.pursuit_transport.runner("ask")(("synthetic-cli", "-"), "", tmp_path, 120)
        assert stopped.value.usage_settled is native_resume
        assert upstream == ["contact"]
        assert len(settled) == 2 and all(row["known"] for row in settled)
        assert settled[-1]["receipt"] == {"provider_dispatched": False}
        assert calls.budget.snapshot()["physical_calls"] == 1
        assert calls.budget.admission_status()["remaining_calls"] == 1
    finally:
        native_assimilation_recovery.reset(token)
        calls.close()
