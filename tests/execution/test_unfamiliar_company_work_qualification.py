"""G0 dispatch containment. These capture tests do not qualify the Work lifecycle."""

import json

import pytest
from pydantic import ValidationError

from scripts.qualify_unfamiliar_company_work import (
    REQUIRED,
    GateCheck,
    GateReceipt,
    require_live_gate,
)


def receipt(*, failed=None):
    return GateReceipt(
        run_id="guard-control",
        source_manifest={"source.py": "exact-source"},
        checks=tuple(
            GateCheck(
                name=name,
                status="fail" if name == failed else "pass",
                evidence="Explicit capture-transport control; not workflow proof",
            )
            for name in sorted(REQUIRED)
        ),
        native_probe={"tier": "guard control only"},
        lifecycle={"tier": "no database or provider"},
    )


@pytest.mark.parametrize("fault", ["missing", "failed", "incomplete", "foreign", "stale"])
def test_unmet_gate_blocks_before_reservation_then_exact_capture_control_can_continue(
    tmp_path, fault
):
    path = tmp_path / "gate.json"
    control = receipt()
    original = control.model_dump(mode="json")
    if fault == "failed":
        original = receipt(failed="native_capability_context").model_dump(mode="json")
    elif fault == "incomplete":
        original["checks"][0]["status"] = "not_run"
    elif fault == "foreign":
        original["run_id"] = "different-run"
    elif fault == "stale":
        original["source_manifest"] = {"source.py": "older-source"}
    if fault != "missing":
        path.write_text(GateReceipt.model_validate_json(json.dumps(original)).model_dump_json())
    reservations = []

    def capture_dispatch():
        require_live_gate(path, "guard-control", control.source_manifest)
        reservations.append("captured-contact")

    with pytest.raises((FileNotFoundError, ValueError)):
        capture_dispatch()
    assert reservations == []
    # Restore the exact proof explicitly, then traverse the same dispatch boundary.
    # This proves guard plumbing only, never a successful native/live company workflow.
    path.write_text(control.model_dump_json())
    capture_dispatch()
    assert reservations == ["captured-contact"]


def test_deleted_gate_requirement_cannot_be_presented_as_complete():
    raw = receipt().model_dump(mode="json")
    raw["checks"].pop()
    with pytest.raises(ValidationError, match="every required gate"):
        GateReceipt.model_validate_json(json.dumps(raw))


def test_duplicate_gate_cannot_replace_an_unexecuted_requirement():
    raw = receipt().model_dump(mode="json")
    raw["checks"][-1] = raw["checks"][0]
    with pytest.raises(ValidationError, match="every required gate"):
        GateReceipt.model_validate_json(json.dumps(raw))


def test_gateway_charges_each_upstream_request_and_stops_on_drift_or_unknown(tmp_path, monkeypatch):
    import http.client
    import socket
    import threading
    import time
    from types import SimpleNamespace
    from urllib.parse import urlsplit

    from scripts.unfamiliar_work_transport import LANES, ModelAllowance, ModelGateway

    gate = tmp_path / "gate.json"
    gate.write_text(receipt().model_dump_json())
    allowance = object.__new__(ModelAllowance)
    allowance.directory = tmp_path
    allowance.gate, allowance.run_id = gate, "guard-control"
    allowance.model = "capture-model"
    allowance.path = tmp_path / "ledger.jsonl"
    allowance.path.touch()
    allowance.counts = dict.fromkeys(LANES, 0)
    allowance.setup_manifest = {
        str(gate): __import__("hashlib").sha256(gate.read_bytes()).hexdigest()
    }
    allowance.started, allowance.unknown, allowance.lock = time.monotonic(), False, threading.Lock()
    monkeypatch.setattr(
        "scripts.unfamiliar_work_transport.source_manifest", lambda: receipt().source_manifest
    )
    calls = []
    bodies = [b'data: {"response":{"usage":{"input_tokens":1,"output_tokens":2}}}\n\n'] * 3

    class Upstream:
        def __init__(self, host, timeout):
            assert host == "capture.invalid"

        def request(self, *args, **kwargs):
            # Reservation is already durably present before upstream transport starts.
            assert len(allowance.path.read_text().splitlines()) == len(calls) * 2 + 2
            calls.append(args)

        def getresponse(self):
            body = [bodies.pop(0), b""]
            return SimpleNamespace(status=200, getheaders=lambda: [], read1=lambda n: body.pop(0))

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Upstream)
    gateway = ModelGateway(allowance, upstream=("capture.invalid", "/v1"))
    url = urlsplit(gateway.url)

    def dispatch():
        connection = http.client.HTTPConnection(url.hostname, url.port)
        connection.request("POST", "/ask/v1/responses", json.dumps({"model": "capture-model"}))
        response = connection.getresponse()
        body = response.read()
        status = response.status
        connection.close()
        return status, body

    try:
        with socket.create_connection(gateway.server.server_address) as sock:
            sock.sendall(b"CONNECT capture.invalid:443 HTTP/1.1\r\n\r\n")
            assert b"403" in sock.recv(1024)
        assert not getattr(allowance, "blocked", False)
        assert json.loads(allowance.path.read_text())["event"] == "model_tunnel_denied"
        assert dispatch()[0] == 200
        assert allowance.counts["ask"] == 1
        gate.write_text(receipt(failed="native_capability_context").model_dump_json())
        assert dispatch()[0] == 403
        assert len(calls) == 1
        gate.write_text(receipt().model_dump_json())
        assert dispatch()[0] == 200  # Same finite ledger continues after restored proof.
        assert allowance.counts["ask"] == 2
        bodies[0] = b'event: failed\ndata: {"error":"unavailable"}\n\n'
        assert dispatch()[0] == 200
        assert allowance.unknown
        assert dispatch()[0] == 403
        assert len(calls) == 3
        with socket.create_connection(gateway.server.server_address) as sock:
            sock.sendall(b"CONNECT slack.com:443 HTTP/1.1\r\n\r\n")
            assert b"403" in sock.recv(1024)
        assert allowance.blocked and len(calls) == 3
    finally:
        gateway.close()


def test_original_lane_and_aggregate_caps_block_before_upstream(tmp_path, monkeypatch):
    import threading
    import time

    from scripts.unfamiliar_work_transport import LANES, ModelAllowance

    allowance = object.__new__(ModelAllowance)
    allowance.directory = tmp_path
    allowance.path = tmp_path / "ledger.jsonl"
    allowance.path.touch()
    allowance.counts = dict.fromkeys(LANES, 0)
    allowance.setup_manifest = {"owned_fixture": "capture"}
    allowance.started, allowance.unknown, allowance.lock = time.monotonic(), False, threading.Lock()
    monkeypatch.setattr(allowance, "validate", lambda: None)
    allowance.counts["ask"] = 6
    with pytest.raises(RuntimeError, match="exhausted"):
        allowance.reserve("ask", True, b"{}")
    assert allowance.path.read_text() == ""
    allowance.counts = dict(LANES)
    with pytest.raises(RuntimeError, match="exhausted"):
        allowance.reserve("work_A", True, b"{}")
    assert allowance.path.read_text() == ""


def test_independent_checker_controls():
    from scripts.unfamiliar_work_oracle import negative_controls

    assert negative_controls() == {
        "valid_control": True,
        "rejected_controls": [
            "wrong_owner",
            "missing_last_clause",
            "missing_format",
            "stale_commit",
        ],
    }


def test_actual_api_reader_accepts_wait_comments_before_final_event():
    import asyncio

    from tests.support.unfamiliar_work_journey import Api

    async def streamed(scope, receive, send):
        await send({"type": "http.response.start", "status": 200})
        await send({"type": "http.response.body", "body": b": waiting\n\n", "more_body": True})
        await send({"type": "http.response.body", "body": b'data: {"status":"completed"}\n\n'})

    api = object.__new__(Api)
    api.app, api.headers, api.loop = streamed, (), asyncio.new_event_loop()
    try:
        assert api.call("GET", "/ask/control/events") == {"status": "completed"}
    finally:
        api.close()


def test_closed_contacts_reduce_next_allowance_and_bound_receipt_drift(tmp_path, monkeypatch):
    import hashlib
    import threading
    import time

    from scripts.unfamiliar_work_transport import (
        LANES,
        ModelAllowance,
        carry_allowances,
        validate_carried,
    )

    prior = tmp_path / "closed.jsonl"
    counts = dict.fromkeys(LANES, 0)
    counts["ask"] = 1
    events = [
        {"event": "authorization", "at": "2026-11-07T00:00:00+00:00"},
        {"event": "reserved", "number": 1, "lane": "ask"},
        {"event": "finished", "number": 1, "unknown_usage": False},
        {"event": "closed", "at": "2026-11-07T00:00:02+00:00", "counts": counts},
    ]
    prior.write_text("\n".join(json.dumps(e) for e in events) + "\n")
    original = prior.read_bytes()
    carried = carry_allowances([prior])
    assert carried["counts"] == counts and carried["elapsed_seconds"] == 2
    proof = receipt().model_copy(update={"native_probe": {"carried_allowances": carried}})
    validate_carried(proof)
    assert carried["ledgers"][0]["sha256"] == hashlib.sha256(original).hexdigest()
    allowance = object.__new__(ModelAllowance)
    allowance.directory = tmp_path
    allowance.path = tmp_path / "new.jsonl"
    allowance.path.touch()
    allowance.counts = dict.fromkeys(LANES, 0)
    allowance.limits = {lane: maximum - counts[lane] for lane, maximum in LANES.items()}
    allowance.lock = threading.Lock()
    allowance.started = time.monotonic()
    allowance.setup_manifest = {"fixed": "source"}
    monkeypatch.setattr(allowance, "validate", lambda: validate_carried(proof))
    for _ in range(5):
        allowance.reserve("ask", True, b"captured request; no upstream")
    with pytest.raises(RuntimeError, match="exhausted"):
        allowance.reserve("ask", True, b"no sixth fresh Ask contact")
    prior.write_bytes(original + b"\n")
    with pytest.raises(ValueError, match="prior allowance changed"):
        allowance.reserve("authoring_selection", True, b"no contact after prior receipt drift")
    assert allowance.counts["authoring_selection"] == 0
    prior.write_bytes(original)
    allowance.reserve("authoring_selection", True, b"explicit restored receipt; capture only")
    assert prior.read_bytes() == original
    for failure in ("unclosed", "unknown"):
        changed = (
            events[:-1]
            if failure == "unclosed"
            else [{**e, "unknown_usage": True} if e["event"] == "finished" else e for e in events]
        )
        prior.write_text("\n".join(json.dumps(e) for e in changed) + "\n")
        with pytest.raises(ValueError):
            carry_allowances([prior])
    prior.write_bytes(original)


def test_runner_preserves_configured_timeout_inside_original_campaign_deadline(
    tmp_path, monkeypatch
):
    import time
    from types import SimpleNamespace

    from scripts.unfamiliar_work_transport import ModelAllowance

    seen = []
    monkeypatch.setattr(
        "fyralis.providers.codex_transport._run_process",
        lambda command, prompt, workspace, timeout, **kwargs: seen.append(timeout) or "captured",
    )
    transport = SimpleNamespace(
        validate=lambda: None,
        private=tmp_path / "private",
        directory=tmp_path,
        gateway=SimpleNamespace(url="http://127.0.0.1:1"),
        real_deadline=time.monotonic() + 5400,
    )
    response = tmp_path / "response.json"
    runner = ModelAllowance.runner(transport, "authoring_selection")
    runner(("capture", "--output-last-message", str(response), "-"), "prompt", tmp_path, 300)
    assert seen == [300]
    transport.real_deadline = time.monotonic() + 2
    runner(("capture", "--output-last-message", str(response), "-"), "prompt", tmp_path, 300)
    assert 0 < seen[-1] <= 2


def test_client_disconnect_drains_one_upstream_and_settles_before_gateway_close(
    tmp_path, monkeypatch
):
    import http.client
    import socket
    import struct
    import threading
    import time
    from types import SimpleNamespace

    from scripts.unfamiliar_work_transport import ModelGateway, usage_from_body

    disconnected = threading.Event()
    finished = threading.Event()
    calls, receipts = [], []

    class Upstream:
        def __init__(self, host, timeout):
            self.index = 0

        def request(self, *args, **kwargs):
            calls.append(args)

        def getresponse(self):
            return SimpleNamespace(status=200, getheaders=lambda: [], read1=self.read)

        def read(self, size):
            self.index += 1
            if self.index == 1:
                return b'data: {"type":"response.created"}\n\n'
            if self.index == 2:
                assert disconnected.wait(2)
                return b'data: {"type":"response.output_text.delta","delta":"partial"}\n\n'
            if self.index == 3:
                time.sleep(0.1)
                return b'data: {"response":{"usage":{"input_tokens":3,"output_tokens":4}}}\n\n'
            return b""

        def close(self):
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Upstream)

    def finish(contact, inference, raw, status, failure):
        receipts.append((usage_from_body(raw), status, failure))
        finished.set()

    allowance = SimpleNamespace(
        model="capture-model",
        reserve=lambda *args: tmp_path,
        finish=finish,
        real_deadline=time.monotonic() + 10,
    )
    gateway = ModelGateway(allowance, upstream=("capture.invalid", "/v1"))
    sock = socket.create_connection(gateway.server.server_address)
    body = b'{"model":"capture-model"}'
    sock.sendall(
        b"POST /ask/v1/responses HTTP/1.0\r\nContent-Length: "
        + str(len(body)).encode()
        + b"\r\n\r\n"
        + body
    )
    received = b""
    while b"response.created" not in received:
        received += sock.recv(4096)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    sock.close()
    disconnected.set()
    gateway.close()
    assert finished.is_set()
    assert len(calls) == 1
    assert receipts[0][0] == {"input_tokens": 3, "output_tokens": 4}
    assert receipts[0][1] == 200


@pytest.mark.parametrize(
    ("prefix", "padding"),
    [
        ('{"calls":[{"tool":"update_object_state","add":[{"fact":"observed"}]', " \n"),
        ('{"calls":[{"goal_gap":{"conditions":[{"basis_evidence":["issued"]', " \t"),
    ],
    ids=["assimilation", "goal-assessment"],
)
def test_qualified_gateway_stops_stalled_json_without_settling_unknown_usage(
    monkeypatch,
    prefix,
    padding,
):
    import http.client
    from datetime import UTC, datetime, timedelta
    from types import SimpleNamespace

    from fyralis.providers.pursuit_dispatch import PursuitDispatch, PursuitGatewayAllowance
    from fyralis.providers.qualified_transport import ModelGateway

    def delta(text):
        return (
            b"data: "
            + json.dumps(
                {
                    "type": "response.output_text.delta",
                    "delta": text,
                }
            ).encode()
            + b"\n\n"
        )

    def complete():
        return (
            b'data: {"type":"response.completed","response":{"id":"r1",'
            b'"status":"completed","usage":{"input_tokens":3,"output_tokens":4}}}\n\n'
        )

    stalled_delta = delta(padding * 300)
    completed_output = delta(
        '{"text":"quoted } and escaped \\"' + " " * 1300 + '","rows":[1]}'
    ) + delta(padding * 650)
    replies = [
        [completed_output, complete()],
        [
            delta(prefix) + stalled_delta[:31],
            stalled_delta[31:],
            stalled_delta,
            delta(',"late":"too late"}'),
            complete(),
        ],
    ]
    reserves, settlements, contacts, reads = [], [], [], []

    class Upstream:
        def __init__(self, host, timeout):
            assert host == "capture.invalid"

        def request(self, method, path, **kwargs):
            contacts.append((method, path))
            self.chunks = iter(replies.pop(0))

        def getresponse(self):
            def read(size):
                chunk = next(self.chunks, b"")
                reads.append(chunk)
                return chunk

            return SimpleNamespace(status=200, getheaders=lambda: [], read1=read)

        def close(self):
            pass

    scope = PursuitDispatch(
        pursuit_id="structured-output-test",
        reserve=lambda key, kind: reserves.append((key, kind)),
        settle=lambda key, known, receipt: settlements.append((key, known, receipt)),
        allowance=lambda: SimpleNamespace(deadline=datetime.now(UTC) + timedelta(seconds=60)),
        provider_free=False,
        require_live_gate=lambda: None,
    )
    allowance = PursuitGatewayAllowance(
        scope,
        model="capture-model",
        call_timeout=5,
        record_response=lambda key, raw: None,
    )
    monkeypatch.setattr(http.client, "HTTPSConnection", Upstream)
    gateway = ModelGateway(allowance, upstream=("capture.invalid", "/v1"))

    def dispatch():
        connection = http.client.HTTPConnection(*gateway.server.server_address, timeout=5)
        try:
            connection.request(
                "POST",
                "/ask/v1/responses",
                json.dumps(
                    {
                        "model": "capture-model",
                        "stream": True,
                        "text": {
                            "format": {"type": "json_schema"},
                        },
                    }
                ),
            )
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    try:
        assert dispatch() == (200, completed_output + complete())
        assert settlements[0][1] is True
        assert settlements[0][2]["usage"] == {"input_tokens": 3, "output_tokens": 4}
        status, body = dispatch()
        assert status == 200 and b"too late" not in body
        assert len(reserves) == len(settlements) == len(contacts) == 2
        assert settlements[1][0] == reserves[1][0] and settlements[1][1] is False
        assert settlements[1][2]["failure"] == "StructuredOutputStalled"
        assert settlements[1][2]["usage"] is None
        assert not any(b"too late" in chunk for chunk in reads)
        assert dispatch()[0] == 403
        assert len(reserves) == len(contacts) == 2
    finally:
        gateway.close()


def test_exact_human_exception_retains_unknown_and_all_original_charges(tmp_path):
    import hashlib

    from scripts.unfamiliar_work_transport import carry_allowances, validate_carried

    ledger = tmp_path / "closed-unknown.jsonl"
    counts = {"ask": 1, "authoring_selection": 0, "work_A": 0, "work_B": 0, "work_C": 0}
    events = [
        {"event": "authorization", "at": "2026-11-07T00:00:00+00:00"},
        {"event": "reserved", "number": 1, "lane": "ask"},
        {"event": "finished", "number": 1, "unknown_usage": True, "usage": None},
        {
            "event": "closed",
            "at": "2026-11-07T00:00:02+00:00",
            "counts": counts,
            "unknown_usage": True,
        },
    ]
    ledger.write_text("\n".join(json.dumps(e) for e in events) + "\n")
    original = ledger.read_bytes()
    with pytest.raises(ValueError, match="Unsettled usage"):
        carry_allowances([ledger])
    authorization = tmp_path / "human-exception.json"
    accepted = {
        "kind": "unknown_usage_continuation",
        "ledger": str(ledger.resolve()),
        "ledger_sha256": hashlib.sha256(original).hexdigest(),
        "unknown_contacts": [1],
        "retain_unknown_usage": True,
        "instruction": "Explicit supplied zero-call authorization control",
    }
    authorization.write_text(json.dumps(accepted))
    carried = carry_allowances([ledger], unknown_usage_authorizations=[authorization])
    assert carried["counts"] == counts and carried["elapsed_seconds"] == 2
    assert carried["unknown_usage"][0]["contacts"] == [1]
    assert carried["unknown_usage"][0]["usage"] == "unknown"
    proof = receipt().model_copy(update={"native_probe": {"carried_allowances": carried}})
    validate_carried(proof)
    for replacement in (
        {"unknown_contacts": [2]},
        {"ledger_sha256": "foreign"},
        {"retain_unknown_usage": False},
    ):
        authorization.write_text(json.dumps({**accepted, **replacement}))
        with pytest.raises(ValueError):
            carry_allowances([ledger], unknown_usage_authorizations=[authorization])
        with pytest.raises(ValueError, match="prior allowance changed"):
            validate_carried(proof)
    authorization.write_text(json.dumps(accepted))
    validate_carried(proof)
    assert ledger.read_bytes() == original
    other = tmp_path / "new-unknown.jsonl"
    other.write_bytes(original)
    with pytest.raises(ValueError):
        carry_allowances([ledger, other], unknown_usage_authorizations=[authorization])


def test_exact_exception_allows_only_decreasing_remaining_budget(tmp_path):
    import hashlib

    from scripts.unfamiliar_work_transport import LANES, carry_allowances

    paths = []
    for name, unknown in (("original", True), ("later", False)):
        path = tmp_path / (name + ".jsonl")
        counts = dict.fromkeys(LANES, 0)
        counts["ask"] = 1
        events = [
            {"event": "authorization", "at": "2026-11-07T00:00:00+00:00"},
            {"event": "reserved", "number": 1, "lane": "ask"},
            {"event": "finished", "number": 1, "unknown_usage": unknown},
            {
                "event": "closed",
                "at": "2026-11-07T00:00:02+00:00",
                "counts": counts,
                "unknown_usage": unknown,
            },
        ]
        path.write_text("\n".join(json.dumps(e) for e in events) + "\n")
        paths.append(path)
    authorization = tmp_path / "exception.json"
    accepted = {
        "kind": "unknown_usage_continuation",
        "instruction": "Explicit capture control",
        "ledger": str(paths[0]),
        "ledger_sha256": hashlib.sha256(paths[0].read_bytes()).hexdigest(),
        "unknown_contacts": [1],
        "retain_unknown_usage": True,
        "remaining_physical_contacts": 79,
        "remaining_lanes": {**LANES, "ask": 5},
    }
    authorization.write_text(json.dumps(accepted))
    carried = carry_allowances(paths, unknown_usage_authorizations=[authorization])
    assert carried["counts"]["ask"] == 2 and carried["elapsed_seconds"] == 4
    assert carried["unknown_usage"][0]["usage"] == "unknown"
    authorization.write_text(json.dumps({**accepted, "remaining_lanes": {**LANES, "ask": 3}}))
    with pytest.raises(ValueError, match="remaining allowance"):
        carry_allowances(paths, unknown_usage_authorizations=[authorization])
