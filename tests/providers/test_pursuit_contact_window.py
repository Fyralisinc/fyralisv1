"""A finite pursuit must not truncate a newly admitted contact to a few seconds."""

from datetime import UTC, datetime, timedelta
from subprocess import CompletedProcess
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from fyralis.foundation import PursuitDispatchDenied
from fyralis.providers.pursuit_dispatch import (
    PursuitDispatch,
    PursuitGatewayAllowance,
    pursuit_dispatch,
)
from fyralis.providers.qualified_transport import QualifiedPursuitTransport


def allowance(seconds, *, proof=lambda: None):
    now = datetime.now(UTC)
    reserved, settled, host = [], [], []
    scope = PursuitDispatch(
        "synthetic",
        lambda *a: reserved.append(a),
        lambda *a, **k: settled.append((a, k)),
        lambda: SimpleNamespace(deadline=now + timedelta(seconds=seconds)),
        False,
        proof,
    )
    value = lambda: PursuitGatewayAllowance(
        scope,
        model="synthetic",
        now=lambda: now,
        call_timeout=300,
        record_response=lambda *a: None,
        host_reserve=lambda raw: host.append(raw) or "host",
    )
    return value, reserved, settled, host


def test_short_remaining_window_denies_before_any_native_or_host_reservation():
    make, reserved, settled, host = allowance(13)
    with pytest.raises(PursuitDispatchDenied, match="contact|window|time") as denied:
        make()
    assert denied.value.reason == "deadline"
    assert reserved == settled == host == []


def test_contact_window_is_checked_again_after_proof_before_physical_reservation(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr("fyralis.providers.pursuit_dispatch.time.monotonic", lambda: clock[0])

    def proof():
        if clock[0] > 1000:
            clock[0] += 2

    make, reserved, settled, host = allowance(400, proof=proof)
    gateway = make()
    clock[0] = 1101
    with pytest.raises(PursuitDispatchDenied, match="contact|window|time") as denied:
        gateway.reserve("work_A", True, b"{}")
    assert denied.value.reason == "deadline"
    assert reserved == settled == host == []


def test_sufficient_window_still_reserves_and_settles_the_same_contact():
    make, reserved, settled, host = allowance(600)
    gateway = make()
    key = gateway.reserve("work_A", True, b"{}")
    gateway.finish(key, True, b'{"usage":{"input_tokens":3,"output_tokens":4}}', 200, None)
    assert reserved == [(key, "model")]
    assert len(host) == len(settled) == 1
    assert settled[0][1]["known"] is True


def test_qualified_runner_preserves_typed_denial_from_gateway_reservation(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    auth = tmp_path / "synthetic-auth.json"
    auth.write_text("{}")
    receipts = tmp_path / "receipts"
    transport = QualifiedPursuitTransport(
        model="synthetic",
        require_proof=lambda: None,
        authorize_contact=lambda _: None,
        receipts=receipts,
        auth_source=auth,
    )

    def deny(*_):
        raise PursuitDispatchDenied("Contact window closed before dispatch", reason="deadline")

    def cli(args, *_args, **_kwargs):
        base = next(arg for arg in args if ".base_url=" in arg).split('"')[1]
        with pytest.raises(HTTPError) as response:
            urlopen(Request(base + "/responses", data=b'{"model":"synthetic"}'), timeout=2)
        assert response.value.code == 403
        return CompletedProcess(args, 1, "", "simulated CLI HTTP error")

    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", cli)
    scope = PursuitDispatch(
        "synthetic",
        deny,
        lambda *_: pytest.fail("No contact to settle"),
        lambda: SimpleNamespace(deadline=now + timedelta(minutes=10)),
        False,
        lambda: None,
    )
    with pursuit_dispatch(scope), pytest.raises(PursuitDispatchDenied) as stopped:
        transport.runner("ask")(("synthetic-cli", "-"), "", tmp_path, 120)
    assert stopped.value.reason == "deadline"
    assert "pursuit_deadline" in next(receipts.glob("*/transport.json")).read_text()


@pytest.mark.parametrize("structured", [True, False])
def test_model_tool_policy_is_enforced_on_physical_request(tmp_path, monkeypatch, structured):
    import http.client
    import json
    from contextlib import nullcontext
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    auth = tmp_path / "synthetic-auth.json"
    auth.write_text("{}")
    deadline = datetime.now(UTC) + timedelta(minutes=10)
    received, metered, settlements = [], [], []
    tool = {"type": "function", "name": "get_goal", "parameters": {}}
    payload = {
        "model": "synthetic", "tools": [tool], "tool_choice": "auto",
        "text": {"format": {"type": "json_schema", "name": "goal-next", "schema": {"type": "object"}}},
    }

    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            response = b'{"usage":{"input_tokens":1,"output_tokens":2},"output":[{"type":"message"}]}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    def cli(args, *_args, **_kwargs):
        base = next(arg for arg in args if ".base_url=" in arg).split('"')[1]
        with urlopen(Request(base + "/responses", data=json.dumps(payload).encode()), timeout=3) as result:
            assert json.load(result)["output"][0]["type"] == "message"
        return CompletedProcess(args, 0, "", "")

    from fyralis.providers.pursuit_dispatch import one_provider_contact

    monkeypatch.setattr(http.client, "HTTPSConnection", http.client.HTTPConnection)
    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", cli)
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    thread = Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    transport = QualifiedPursuitTransport(
        model="synthetic", receipts=tmp_path / "receipts", auth_source=auth,
        require_proof=lambda: None, authorize_contact=lambda _: None,
        upstream=(f"127.0.0.1:{upstream.server_port}", "/v1"),
        host_reserve=lambda raw: metered.append(json.loads(raw)) or "contact",
    )
    scope = PursuitDispatch(
        "synthetic", lambda *_: None, lambda *_, **receipt: settlements.append(receipt),
        lambda: SimpleNamespace(deadline=deadline), False, lambda: None,
    )
    try:
        with pursuit_dispatch(scope), (one_provider_contact() if structured else nullcontext()):
            transport.runner("ask")(("synthetic-cli", "-"), "", tmp_path, 120)
    finally:
        upstream.shutdown()
        upstream.server_close()
        thread.join(timeout=5)

    expected = {**payload, "tools": [], "tool_choice": "none"} if structured else payload
    assert received == metered == [expected]
    assert len(settlements) == 1 and settlements[0]["known"]
