"""A finite pursuit must not truncate a newly admitted contact to a few seconds."""

import json
from datetime import UTC, datetime, timedelta
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from fyralis.foundation import PursuitDispatchDenied
from fyralis.providers.pursuit_dispatch import (
    PursuitDispatch,
    PursuitGatewayAllowance,
    pursuit_dispatch,
)
from fyralis.providers.qualified_transport import ModelGateway, QualifiedPursuitTransport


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

    def value():
        return PursuitGatewayAllowance(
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
    with pytest.raises(PursuitDispatchDenied, match=r"contact|window|time") as denied:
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
    with pytest.raises(PursuitDispatchDenied, match=r"contact|window|time") as denied:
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


@pytest.mark.parametrize("reason", ["deadline", "stopped"])
def test_qualified_runner_preserves_typed_denial_from_gateway_reservation(
    tmp_path, monkeypatch, reason
):
    now = datetime.now(UTC)
    auth = tmp_path / "synthetic-auth.json"
    auth.write_text("{}")
    receipts = tmp_path / "receipts"
    proof_revoked = False

    def require_proof():
        if proof_revoked:
            raise PermissionError("Qualification proof was revoked before the model contact")

    transport = QualifiedPursuitTransport(
        model="synthetic",
        require_proof=require_proof,
        authorize_contact=lambda _: None,
        receipts=receipts,
        auth_source=auth,
    )

    def deny(*_):
        assert not proof_revoked, "Revoked proof must block before reservation"
        raise PursuitDispatchDenied("Contact window closed before dispatch", reason="deadline")

    def cli(args, *_args, **_kwargs):
        nonlocal proof_revoked
        proof_revoked = reason == "stopped"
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
    assert stopped.value.reason == reason
    events = json.loads(next(receipts.glob("*/transport.json")).read_text())["events"]
    assert any(event.get("code") == f"pursuit_{reason}" for event in events)
    assert not any(event["event"] == "reserved" for event in events)


@pytest.mark.parametrize(
    "defect", [None, "implicit_object", "unclosed_object", "optional_property"]
)
def test_generated_jira_work_schema_is_checked_at_model_egress(monkeypatch, defect):
    from fyralis.connectors.operations.company import JiraCommentsReadInput
    from fyralis.execution import CompletionCheck
    from fyralis.execution.context import build_work_context
    from fyralis.providers.work import _work_schema
    from fyralis.tools import ToolDescription, ToolRef
    from tests.execution.test_runner import frame

    tool = ToolDescription(
        tool=ToolRef(tool_id="jira.comments.read", version=1),
        description="Read a page of comments or independently verify a saved comment.",
        effect="read",
        connection_id="jira",
        input_schema_json=json.dumps(JiraCommentsReadInput.model_json_schema()),
        output_schema_json="{}",
        resource_ids=("100",),
    )
    check = CompletionCheck(
        key="confirm",
        description="Confirm comment",
        tool=tool.tool,
        pointer="/verified",
        equals_json="true",
    )
    schema = _work_schema(
        build_work_context(frame=frame(tools=(tool.tool,), checks=(check,)), tools=(tool,))
    )
    choices = schema["properties"]["decision"]["anyOf"]
    invoke = next(choice for choice in choices if "invocation" in choice["properties"])
    arguments = invoke["properties"]["invocation"]["properties"]["arguments"]
    branch = arguments["anyOf"][0]
    if defect == "implicit_object":
        branch.pop("type")
        branch.pop("additionalProperties")
    elif defect == "unclosed_object":
        branch.pop("additionalProperties")
    elif defect == "optional_property":
        branch["required"].remove("start_at")
    payload = {
        "model": "synthetic",
        "text": {
            "format": {"type": "json_schema", "name": "codex_output_schema", "schema": schema}
        },
    }
    make, reserved, settled, host = allowance(600)
    response = b'{"usage":{"input_tokens":1,"output_tokens":2},"output":[{"type":"message"}]}'
    upstream = Mock(sock=None)
    upstream.getresponse.return_value = Mock(status=200)
    upstream.getresponse.return_value.getheaders.return_value = []
    upstream.getresponse.return_value.read1.side_effect = [response, b""]
    open_upstream = Mock(return_value=upstream)
    monkeypatch.setattr(
        "fyralis.providers.qualified_transport.http.client.HTTPSConnection", open_upstream
    )
    gateway = ModelGateway(make())
    try:
        request = Request(gateway.url + "/work_A/v1/responses", data=json.dumps(payload).encode())
        if defect:
            with pytest.raises(HTTPError) as denied:
                urlopen(request, timeout=3)
            assert denied.value.code == 403
            assert gateway.denial and "arguments.anyOf[0]" in str(gateway.denial)
            assert reserved == settled == host == []
            open_upstream.assert_not_called()
        else:
            with urlopen(request, timeout=3) as result:
                assert result.read() == response
            assert gateway.denial is None
            open_upstream.assert_called_once()
            assert len(reserved) == len(settled) == len(host) == 1
            assert settled[0][1]["known"] is True
            assert json.loads(upstream.request.call_args.kwargs["body"]) == payload
    finally:
        gateway.close()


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
        "model": "synthetic",
        "tools": [tool],
        "tool_choice": "auto",
        "text": {
            "format": {"type": "json_schema", "name": "goal-next", "schema": {"type": "object"}}
        },
    }

    class Upstream(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            response = (
                b'{"usage":{"input_tokens":1,"output_tokens":2},"output":[{"type":"message"}]}'
            )
            self.send_response(200)
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    def cli(args, *_args, **_kwargs):
        base = next(arg for arg in args if ".base_url=" in arg).split('"')[1]
        with urlopen(
            Request(base + "/responses", data=json.dumps(payload).encode()), timeout=3
        ) as result:
            assert json.load(result)["output"][0]["type"] == "message"
        return CompletedProcess(args, 0, "", "")

    from fyralis.providers.pursuit_dispatch import one_provider_contact

    monkeypatch.setattr(http.client, "HTTPSConnection", http.client.HTTPConnection)
    monkeypatch.setattr("fyralis.providers.codex_transport._run_process", cli)
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    thread = Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    transport = QualifiedPursuitTransport(
        model="synthetic",
        receipts=tmp_path / "receipts",
        auth_source=auth,
        require_proof=lambda: None,
        authorize_contact=lambda _: None,
        upstream=(f"127.0.0.1:{upstream.server_port}", "/v1"),
        host_reserve=lambda raw: metered.append(json.loads(raw)) or "contact",
    )
    scope = PursuitDispatch(
        "synthetic",
        lambda *_: None,
        lambda *_, **receipt: settlements.append(receipt),
        lambda: SimpleNamespace(deadline=deadline),
        False,
        lambda: None,
    )
    try:
        with pursuit_dispatch(scope), one_provider_contact() if structured else nullcontext():
            transport.runner("ask")(("synthetic-cli", "-"), "", tmp_path, 120)
    finally:
        upstream.shutdown()
        upstream.server_close()
        thread.join(timeout=5)

    expected = {**payload, "tools": [], "tool_choice": "none"} if structured else payload
    assert received == metered == [expected]
    assert len(settlements) == 1 and settlements[0]["known"]


def test_structured_contact_limit_applies_when_the_transport_enters_scope():
    from fyralis.providers.pursuit_dispatch import current_dispatch, one_provider_contact

    reservations = []
    scope = PursuitDispatch(
        "synthetic",
        lambda *args: reservations.append(args),
        lambda *_: None,
        lambda: None,
        False,
        lambda: None,
    )
    with one_provider_contact(), pursuit_dispatch(scope):
        admitted = current_dispatch()
        assert admitted is not None and not admitted.allow_model_tools
        admitted.reserve("first", "model")
        with pytest.raises(PursuitDispatchDenied) as denied:
            admitted.reserve("second", "model")
    assert denied.value.reason == "model_limit"
    assert reservations == [("first", "model")]
    assert current_dispatch() is None
