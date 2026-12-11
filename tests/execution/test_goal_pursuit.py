from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from fyralis.execution.goal_pursuit_store import GoalPursuitStore, PursuitStopped
from fyralis.execution.store import WorkConflict
from fyralis.providers.pursuit_dispatch import model_call, physical_model_request


def test_explicit_restart_uses_fresh_authority_and_preserves_closed_allowance(goal_company):
    from datetime import timedelta

    from fyralis.execution.goal_pursuit import PursuitAllowance

    _, host, p, goal, service, *_ = goal_company
    first = service.start_pursuit(
        p, "initial", "Complete this goal.", goal.goal_id, goal.version_id
    )
    service.pursuits.reserve(p, first.pursuit_id, "known-first", "model")
    current = service.pursuits.settle(p, first.pursuit_id, "known-first", known=True)
    old = service.control_pursuit(
        p,
        first.pursuit_id,
        command_id="cancel-first",
        expected_version=current.version,
        kind="cancel",
    )
    assert (
        service.start_pursuit(p, "duplicate", "Complete this goal.", goal.goal_id, goal.version_id)
        == old
    )
    grant = dict(
        authorization_id="fresh-owner-grant",
        predecessor_id=old.pursuit_id,
        goal_id=goal.goal_id,
        goal_version=goal.version_id,
        principal=p,
        allowance=PursuitAllowance(
            model_limit=2, tool_limit=4, deadline=host.clock.now() + timedelta(minutes=10)
        ),
    )
    host.pursuit_restart_authorizer = lambda principal, state, reference: (
        grant if reference == grant["authorization_id"] else None
    )
    with pytest.raises(PermissionError):
        service.restart_pursuit(
            p,
            old.pursuit_id,
            command_id="denied",
            expected_version=old.version,
            authorization_id="not-issued",
        )
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(
            pool.map(
                lambda _: service.restart_pursuit(
                    p,
                    old.pursuit_id,
                    command_id="fresh-attempt",
                    expected_version=old.version,
                    authorization_id="fresh-owner-grant",
                ),
                range(2),
            )
        )
    new = attempts[0]
    assert attempts[1] == new
    assert new.pursuit_id != old.pursuit_id and new.predecessor_id == old.pursuit_id
    assert (
        new.admission_number == 2
        and new.allowance.model_calls == 0
        and new.allowance.model_limit == 2
    )
    preserved = service.read_pursuit(p, old.pursuit_id)
    assert preserved.status == "cancelled" and preserved.allowance == old.allowance
    assert (
        service.start_pursuit(p, "again", "Complete this goal.", goal.goal_id, goal.version_id)
        == new
    )
    assert (
        service.restart_pursuit(
            p,
            old.pursuit_id,
            command_id="fresh-attempt",
            expected_version=old.version,
            authorization_id="fresh-owner-grant",
        )
        == new
    )
    paused = service.control_pursuit(
        p, new.pursuit_id, command_id="human-pause", expected_version=new.version, kind="pause"
    )
    grant.update(authorization_id="second-grant", predecessor_id=new.pursuit_id)
    with pytest.raises(WorkConflict):
        service.restart_pursuit(
            p,
            new.pursuit_id,
            command_id="cannot-bypass-pause",
            expected_version=paused.version,
            authorization_id="second-grant",
        )
    service.control_pursuit(
        p,
        new.pursuit_id,
        command_id="explicit-resume",
        expected_version=paused.version,
        kind="resume",
    )
    service.pursuits.reserve(p, new.pursuit_id, "unknown-contact", "model")
    stopped = service.pursuits.settle(p, new.pursuit_id, "unknown-contact", known=False)
    with pytest.raises(WorkConflict):
        service.restart_pursuit(
            p,
            new.pursuit_id,
            command_id="cannot-hide-unknown",
            expected_version=stopped.version,
            authorization_id="second-grant",
        )
    assert service.read_pursuit(p, new.pursuit_id).allowance.unsettled == ("unknown-contact",)


from tests.execution.test_goal_completion import goal_company as goal_company  # noqa: E402


def start(case, calls=2):
    _, host, p, goal, service, *_ = case
    original = host.preparation.host_authority
    host.preparation.host_authority = lambda p, c: replace(original(p, c), max_model_calls=calls)
    return service.start_pursuit(p, "start", "Complete this goal.", goal.goal_id, goal.version_id)


def test_concurrent_start_pause_reopen_and_idempotent_control(goal_company):
    _, host, p, goal, service, *_ = goal_company
    with ThreadPoolExecutor(max_workers=2) as pool:
        states = list(
            pool.map(
                lambda n: service.start_pursuit(
                    p, str(n), "Complete this goal.", goal.goal_id, goal.version_id
                ),
                range(2),
            )
        )
    assert states[0].pursuit_id == states[1].pursuit_id
    state = states[0]
    command = dict(command_id="pause", expected_version=state.version, kind="pause")
    paused = service.control_pursuit(p, state.pursuit_id, **command)
    assert service.control_pursuit(p, state.pursuit_id, **command) == paused
    assert GoalPursuitStore(host.connect, host.clock).read(p, state.pursuit_id) == paused
    assert (
        service.start_pursuit(p, "again", "Complete this goal.", goal.goal_id, goal.version_id)
        == paused
    )
    with pytest.raises(PursuitStopped):
        service.pursuits.reserve(p, state.pursuit_id, "new-call", "model")
    with pytest.raises(WorkConflict):
        service.control_pursuit(p, state.pursuit_id, **(command | {"kind": "cancel"}))


def test_shared_physical_cap_unknown_contact_and_default_deny(goal_company):
    _, host, p, _, service, *_ = goal_company
    state = start(goal_company)
    calls = []
    service.provider_free = False  # Explicitly test an unqualified physical adapter.
    # Installing Goal execution never grants a real transport dispatch.
    with service.dispatch_scope(p, state.pursuit_id), pytest.raises(PermissionError):
        model_call(lambda: calls.append("unqualified"))
    assert not calls and service.pursuits.read(p, state.pursuit_id).allowance.model_calls == 0
    service.provider_free = True
    with service.dispatch_scope(p, state.pursuit_id):
        model_call(lambda: calls.append("assessment"))
        model_call(lambda: calls.append("work"))
        with pytest.raises(PursuitStopped):
            model_call(lambda: calls.append("nested"))
    state = GoalPursuitStore(host.connect, host.clock).read(p, state.pursuit_id)
    assert calls == ["assessment", "work"] and state.allowance.model_calls == 2
    assert not state.allowance.unsettled
    with pytest.raises(PursuitStopped):
        service.control_pursuit(
            p,
            state.pursuit_id,
            command_id="no-refill",
            expected_version=state.version,
            kind="resume",
        )


def test_unknown_usage_is_not_refunded_or_resumed(goal_company):
    _, _, p, _, service, *_ = goal_company
    state = start(goal_company)
    service.pursuits.reserve(p, state.pursuit_id, "physical-1", "model")
    stopped = service.pursuits.settle(p, state.pursuit_id, "physical-1", known=False)
    assert stopped.allowance.model_calls == 1 and stopped.allowance.unsettled == ("physical-1",)
    with pytest.raises(PursuitStopped):
        service.control_pursuit(
            p,
            state.pursuit_id,
            command_id="resume",
            expected_version=stopped.version,
            kind="resume",
        )


def test_inline_tool_preserves_contact_and_unknown_settlement_preserves_pause(goal_company):
    from fyralis.providers.pursuit_dispatch import reserve_tool

    _, _, p, _, service, *_ = goal_company
    state = start(goal_company)
    service.provider_free = True
    with service.dispatch_scope(p, state.pursuit_id), physical_model_request():
        contact = service.read_pursuit(p, state.pursuit_id).allowance.unsettled
        reserve_tool("inline-search")
        assert service.read_pursuit(p, state.pursuit_id).allowance.unsettled == contact
    state = service.read_pursuit(p, state.pursuit_id)
    assert not state.allowance.unsettled and state.allowance.tool_calls == 1
    service.pursuits.reserve(p, state.pursuit_id, "unknown-http", "model")
    state = service.read_pursuit(p, state.pursuit_id)
    service.control_pursuit(
        p, state.pursuit_id, command_id="human-pause", expected_version=state.version, kind="pause"
    )
    settled = service.pursuits.settle(p, state.pursuit_id, "unknown-http", known=False)
    assert settled.status == "paused" and settled.allowance.unsettled == ("unknown-http",)


def test_actual_gateway_counts_each_http_contact_before_upstream(
    goal_company, tmp_path, monkeypatch
):
    import http.client
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from fyralis.providers.pursuit_dispatch import PursuitDispatch, PursuitGatewayAllowance
    from scripts.unfamiliar_work_transport import ModelGateway

    _, host, p, _, service, *_ = goal_company
    state = start(goal_company, calls=2)
    contacts = []

    class SyntheticUpstream(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            contacts.append(self.rfile.read(int(self.headers["Content-Length"])))
            response = json.dumps({"usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), SyntheticUpstream)
    thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    checks = []
    scope = PursuitDispatch(
        state.pursuit_id,
        reserve=lambda request_id, kind: service.pursuits.reserve(
            p, state.pursuit_id, request_id, kind
        ),
        settle=lambda request_id, **kw: service.pursuits.settle(
            p, state.pursuit_id, request_id, **kw
        ),
        allowance=lambda: service.read_pursuit(p, state.pursuit_id).allowance,
        provider_free=False,
        require_live_gate=lambda: checks.append("synthetic-proof-and-authority"),
    )
    allowance = PursuitGatewayAllowance(
        scope,
        model="synthetic",
        record_response=lambda request_id, raw: (
            tmp_path / request_id.replace(":", "-")
        ).write_bytes(raw),
        now=host.clock.now,
    )
    # Only this loopback fixture replaces TLS; there is no external host or credential.
    monkeypatch.setattr(http.client, "HTTPSConnection", http.client.HTTPConnection)
    gateway = ModelGateway(allowance, upstream=(f"127.0.0.1:{upstream.server_port}", "/v1"))
    statuses = []
    payload = {
        "model": "synthetic",
        "text": {
            "format": {
                "type": "json_schema",
                "schema": {
                    "type": "object",
                    "properties": {},
                    "required": [],
                    "additionalProperties": False,
                },
            }
        },
    }
    try:
        for _ in range(3):
            client = http.client.HTTPConnection("127.0.0.1", gateway.server.server_port)
            client.request(
                "POST",
                "/work_A/v1/responses",
                json.dumps(payload),
                {"Content-Type": "application/json"},
            )
            response = client.getresponse()
            statuses.append(response.status)
            response.read()
            client.close()
    finally:
        gateway.close()
        upstream.shutdown()
        upstream.server_close()
        thread.join(timeout=5)
    final = service.read_pursuit(p, state.pursuit_id)
    assert statuses == [200, 200, 403] and len(contacts) == 2
    assert final.allowance.model_calls == 2 and not final.allowance.unsettled
    assert len(list(tmp_path.glob("http-*"))) == 2 and len(checks) == 4


def test_background_goal_synthesis_cannot_bypass_pursuit_allowance(goal_company, tmp_path):
    from fyralis.answering import GoalNextResolveRequest
    from tests.support.goal_work_loop import install_world

    runtime, _, p, goal, service, state, model, _ = install_world(goal_company, tmp_path)
    with pytest.raises(PermissionError, match="shared allowance"):
        runtime.goal_gaps.refresh(p, goal.goal_id, "outside-pursuit")
    assert not model.requests
    assessed = service.advance_pursuit(p, state.pursuit_id)
    assert assessed.phase == "select" and assessed.status == "active", assessed.message
    count = len(model.requests)
    with pytest.raises(PermissionError, match="shared allowance"):
        runtime.goal_next.resolve(
            p,
            goal.goal_id,
            GoalNextResolveRequest(
                command_id="outside-next",
                expected_goal_version_id=goal.version_id,
                expected_gap_assessment_id=assessed.assessment_id,
            ),
        )
    assert len(model.requests) == count
    selected = service.advance_pursuit(p, state.pursuit_id)
    assert selected.phase == "handoff" and selected.allowance.model_calls == 2
