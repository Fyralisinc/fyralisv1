"""Web boundaries retain native authentication, wire responses and request identity."""

import asyncio
import json

import pytest
from fyralis_gateway_web import WebChannel
from pydantic import SecretStr

from fyralis.foundation import PrincipalContext
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.product.gateway_application import (
    NativeWebRequest,
    NativeWebResponse,
    ProductGatewayApplication,
)
from fyralis.product.session import ProductBrowserSessionApp
from tests.product.test_pilot_journey_boundaries import scene as scene

PRINCIPAL = PrincipalContext(
    tenant_id="gateway-web", principal_id="ceo", policy_version=1, compartments=frozenset()
)
SECRET = "gateway-browser-session-secret-0123456789"
ORIGIN = "https://gateway.example"


def exchange(app, method, path, headers=(), body=b""):
    sent = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(
        app(
            {
                "type": "http",
                "method": method,
                "path": path,
                "headers": list(headers),
                "query_string": b"",
            },
            receive,
            send,
        )
    )
    return sent


def test_browser_session_guards_precede_single_core_exchange_and_logout(monkeypatch):
    native = []

    async def fixed_native(scope, receive, send):
        native.append((scope, await receive()))
        await send(
            {
                "type": "http.response.start",
                "status": 409,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": b'{"error":"native_review_changed"}'})

    channel = WebChannel(
        InstallationIdentity("gateway-web", "configured-ceo", 1),
        PRINCIPAL,
        ProductGatewayApplication(None, native_http=fixed_native),
    )
    calls = []
    invoke = channel.core.invoke_async

    async def counted(binding, inbound):
        calls.append(inbound)
        return await invoke(binding, inbound)

    monkeypatch.setattr(channel.core, "invoke_async", counted)
    tokens = iter(("web-session", "web-csrf"))
    browser = ProductBrowserSessionApp(
        channel,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        token_factory=lambda: next(tokens),
        require_session_context=True,
    )
    assert exchange(browser, "GET", "/work")[0]["status"] == 401
    bootstrap = exchange(
        browser,
        "POST",
        "/session",
        (
            (b"origin", ORIGIN.encode()),
            (b"authorization", ("Bearer " + SECRET).encode()),
        ),
    )
    assert bootstrap[0]["status"] == 201
    view = json.loads(bootstrap[1]["body"])
    cookie = dict(bootstrap[0]["headers"])[b"set-cookie"].split(b";", 1)[0]
    headers = (
        (b"cookie", cookie),
        (b"x-fyralis-session-context", view["session_context"].encode()),
    )
    assert exchange(browser, "POST", "/work", headers)[0]["status"] == 403
    stale = ((b"cookie", cookie), (b"x-fyralis-session-context", b"stale"))
    assert exchange(browser, "GET", "/work", stale)[0]["status"] == 401
    assert calls == native == []
    headers += ((b"origin", ORIGIN.encode()), (b"x-fyralis-csrf", b"web-csrf"))
    body = b'{"command_id":"native-command","expected_version":7}'
    response = exchange(browser, "POST", "/work/native-work/control", headers, body)
    assert response[0]["status"] == 409
    assert response[1]["body"] == b'{"error":"native_review_changed"}'
    assert len(calls) == len(native) == 1
    assert native[0][1]["body"] == body
    assert dict(native[0][0]["headers"])[b"authorization"] == ("Bearer " + SECRET).encode()
    assert (
        dict(response[0]["headers"])[b"x-fyralis-session-context"]
        == view["session_context"].encode()
    )
    assert exchange(browser, "DELETE", "/session", headers)[0]["status"] == 200
    assert exchange(browser, "GET", "/work", headers)[0]["status"] == 401
    assert len(calls) == 1


@pytest.mark.parametrize(
    "path",
    [
        "/ask",
        "/ask/threads/draft",
        "/ask/native/events",
        "/work/native/control",
        "/workflows/authoring/native/commands",
        "/work/staff-cases/confirm",
        "/workspace/follow-ups/record",
        "/workspace/attention/native/read",
        "/artifacts",
        "/media/contributions",
        "/human-reports",
        "/analytics/receivables",
        "/company/home",
        "/runtime-settings",
        "/unknown",
    ],
)
def test_fixed_native_dispatch_receives_every_business_family_once(path):
    calls = []

    async def native(scope, receive, send):
        calls.append(scope["path"])
        await send({"type": "http.response.start", "status": 403, "headers": []})
        await send({"type": "http.response.body", "body": b"native denied"})

    channel = WebChannel(
        InstallationIdentity("gateway-web", "configured-ceo", 1),
        PRINCIPAL,
        ProductGatewayApplication(None, native_http=native),
    )
    sent = exchange(channel, "POST", path)
    assert calls == [path]
    assert sent == [
        {"type": "http.response.start", "status": 403, "headers": []},
        {"type": "http.response.body", "body": b"native denied"},
    ]


def test_wire_contract_is_closed_and_cannot_select_authority_or_handler():
    wire = NativeWebRequest("POST", "/ask", b"", (), b'{"request_id":"native-id"}')
    assert NativeWebRequest.from_json(wire.to_json()) == wire
    for field in ("principal", "tenant_id", "session", "native_http", "receive", "send"):
        injected = json.loads(wire.to_json()) | {field: "attacker-selected"}
        with pytest.raises(ValueError, match="closed"):
            NativeWebRequest.from_json(json.dumps(injected))
    response = NativeWebResponse(409, (), bytes(range(256)))
    assert json.loads(response.to_json())["body_sha256"] == response.body_sha256


def test_actual_native_ask_typed_core_cold_read_and_cancel_keep_native_ids(scene, monkeypatch):
    from hashlib import sha256

    from fyralis.product.ask import ProductAskApplication
    from tests.product.test_ask_application import turn

    api = scene.app._app
    captured = []
    invoke = api.web_channel.core.invoke_async

    async def counted(binding, inbound):
        assert isinstance(inbound, NativeWebRequest)
        restored = NativeWebRequest.from_json(inbound.to_json())
        assert restored == inbound
        output = await invoke(binding, restored)
        assert isinstance(output.native_result, NativeWebResponse)
        assert output.native_result.body_sha256 == sha256(output.native_result.body).hexdigest()
        captured.append(output.native_result)
        return output

    monkeypatch.setattr(api.web_channel.core, "invoke_async", counted)
    # An invalid native request remains correctable through the real HTTP parser.
    malformed = exchange(scene.app, "POST", "/ask", scene.headers, b'{"principal":"attacker"}')
    assert malformed[0]["status"] == 400
    issued = turn("gateway-web-native")
    sent = exchange(scene.app, "POST", "/ask", scene.headers, issued.model_dump_json().encode())
    assert sent[0]["status"] == 202
    receipt = json.loads(sent[1]["body"])
    request_id = receipt["conversation_id"]
    assert request_id == "product-ask:gateway-web-native"
    cold = ProductAskApplication(scene.runtime.answering, conversation=api._ask._conversation)
    completed = cold.run(scene.viewer, request_id)
    assert completed.status == 200 and "scope confirmation" in completed.payload["answer"]
    calls = len(scene.author.turns)
    first = exchange(scene.app, "GET", "/ask/" + request_id, scene.headers)
    # Rebuild only the transport/core binding; durable native owners remain installed.
    previous = api.web_channel
    api.web_channel = WebChannel(
        previous.binding.installation, scene.viewer, previous.binding.application
    )
    second = exchange(scene.app, "GET", "/ask/" + request_id, scene.headers)
    assert first[1]["body"] == second[1]["body"]
    assert json.loads(second[1]["body"]) == completed.payload
    assert len(scene.author.turns) == calls
    pending = api._ask.accept(
        scene.viewer, turn("gateway-web-cancel").model_copy(update={"thread_id": "web-cancel-chat"})
    )
    assert pending.status == 202
    cancelled = exchange(
        scene.app, "POST", "/ask/product-ask:gateway-web-cancel/cancel", scene.headers, b"{}"
    )
    assert cancelled[0]["status"] == 200
    assert json.loads(cancelled[1]["body"])["status"] == "cancelled"
    assert (
        api._ask.questions.read(scene.viewer, "product-ask:gateway-web-cancel")["status"]
        == "cancelled"
    )
    assert len(captured) == 3  # Malformed, admission, first read; cold binding replaced spy.
    assert exchange(scene.app, "GET", "/ask/" + request_id)[0]["status"] == 401
    assert len(scene.author.turns) == calls


def test_multiframe_native_human_body_over_16k_preserves_tail_and_disconnect():
    from types import SimpleNamespace

    from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp

    effects = []

    def interact(principal, question_id, command):
        effects.append((principal, question_id, command.command_id))
        return {"accepted": command.command_id}

    native = ProductHumanInquiryHttpApp(
        SimpleNamespace(interact=interact), authenticate=lambda _: PRINCIPAL
    )
    channel = WebChannel(
        InstallationIdentity("gateway-web", "configured-ceo", 1),
        PRINCIPAL,
        ProductGatewayApplication(None, native_http=native),
    )
    command = json.dumps(
        {"command_id": "human-native-tail", "expected_revision": 1, "action": "decline"}
    ).encode()

    async def send_frames(frames):
        sent = []
        incoming = iter(frames)

        async def receive():
            return next(incoming)

        async def send(message):
            sent.append(message)

        await channel(
            {
                "type": "http",
                "method": "POST",
                "path": "/human-questions/question-native/actions",
                "headers": [(b"content-type", b"application/json")],
            },
            receive,
            send,
        )
        return sent

    prefix = {"type": "http.request", "body": b" " * 18_000, "more_body": True}
    sent = asyncio.run(send_frames([prefix, {"type": "http.request", "body": command}]))
    assert sent[0]["status"] == 200
    assert json.loads(sent[1]["body"]) == {"accepted": "human-native-tail"}
    assert effects == [(PRINCIPAL, "question-native", "human-native-tail")]
    disconnected = asyncio.run(send_frames([prefix, {"type": "http.disconnect"}]))
    assert disconnected == []
    assert len(effects) == 1
    too_large = asyncio.run(
        send_frames(
            [
                {"type": "http.request", "body": b" " * 60_000, "more_body": True},
                {"type": "http.request", "body": b" " * 41_000 + command},
            ]
        )
    )
    assert too_large[0]["status"] == 413 and len(effects) == 1


def test_web_render_delivery_is_exact_scoped_and_never_presentation(monkeypatch):
    from dataclasses import replace
    from datetime import UTC, datetime

    from fyralis.gateway.contracts.channel import ChannelOutput
    from fyralis.product.gateway_application import native_web_authority_headers

    async def native(scope, receive, send):
        assert dict(scope["headers"])[b"authorization"] == b"Bearer ephemeral-secret"
        await send({"type": "http.response.start", "status": 202, "headers": []})
        await send({"type": "http.response.body", "body": b'{"status":"pending"}'})

    channel = WebChannel(
        InstallationIdentity("gateway-web", "configured-ceo", 1),
        PRINCIPAL,
        ProductGatewayApplication(None, native_http=native),
    )
    delivered = []
    invoke = channel.core.invoke_async
    deliver = channel.core.deliver

    async def observe_request(binding, inbound):
        serialized = inbound.to_json()
        assert "secret" not in serialized and b"authorization" not in repr(inbound).encode()
        assert all(key != b"authorization" for key, _ in inbound.headers)
        return await invoke(binding, NativeWebRequest.from_json(serialized))

    async def observe_delivery(binding, plan):
        receipt = await deliver(binding, plan)
        delivered.append((plan, receipt))
        return receipt

    monkeypatch.setattr(channel.core, "invoke_async", observe_request)
    monkeypatch.setattr(channel.core, "deliver", observe_delivery)
    sent = exchange(channel, "POST", "/ask", ((b"authorization", b"Bearer ephemeral-secret"),))
    assert sent[0]["status"] == 202
    plan, receipt = delivered[0]
    assert plan.payload == sent[1]["body"]
    assert receipt.state == "http_written" and receipt.assurance == "http_write"
    assert not channel.core.presented(channel.binding, plan, receipt, datetime.now(UTC))
    forged = replace(receipt, state="sent", assurance="explicit_native_review")
    assert not channel.core.presented(channel.binding, plan, forged, datetime.now(UTC))
    assert native_web_authority_headers.get() == ()
    with pytest.raises(PermissionError, match="active transport"):
        asyncio.run(channel.binding.port.deliver(plan))
    forged_plan = replace(plan, payload=b"different")
    with pytest.raises(PermissionError):
        asyncio.run(channel.core.deliver(channel.binding, forged_plan))
    for key in (b"authorization", b"cookie", b"x-fyralis-csrf", b"x-fyralis-session-context"):
        with pytest.raises(ValueError, match="credentials"):
            NativeWebRequest("POST", "/ask", b"", ((key, b"secret"),), b"{}")
    assert (
        channel.core.render(
            channel.binding, ChannelOutput(NativeWebResponse(202, (), plan.payload))
        ).payload_sha256
        == plan.payload_sha256
    )


def test_parallel_exchanges_keep_authority_and_delivery_sinks_separate():
    async def native(scope, receive, send):
        body = (await receive())["body"]
        await asyncio.sleep(0)
        assert dict(scope["headers"])[b"authorization"] == b"Bearer " + body
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await asyncio.sleep(0)
        await send({"type": "http.response.body", "body": body})

    channel = WebChannel(
        InstallationIdentity("gateway-web", "configured-ceo", 1),
        PRINCIPAL,
        ProductGatewayApplication(None, native_http=native),
    )

    async def one(body):
        sent = []

        async def receive():
            return {"type": "http.request", "body": body}

        async def send(message):
            await asyncio.sleep(0)
            sent.append(message)

        await channel(
            {
                "type": "http",
                "method": "POST",
                "path": "/ask",
                "headers": [(b"authorization", b"Bearer " + body)],
            },
            receive,
            send,
        )
        assert sent[1]["body"] == body
        return sent

    async def parallel():
        return await asyncio.gather(one(b"first-exchange"), one(b"second-exchange"))

    first, second = asyncio.run(parallel())
    assert first[1]["body"] != second[1]["body"]


def test_finite_normalization_retains_native_id_body_digest_and_scoped_thread():
    from hashlib import sha256

    from fyralis_gateway_web import WebChannelPort

    port = WebChannelPort("ceo")
    installation = InstallationIdentity("gateway-web", "configured-ceo", 1)
    body = b'{"request_id":"native-original","thread_id":"native-thread","principal":"forged"}'
    wire = NativeWebRequest("POST", "/ask", b"", (), body)
    first = port.normalize(wire, installation)
    again = WebChannelPort("ceo").normalize(wire, installation)
    assert first.event_id == again.event_id
    assert first.native_request_reference == "native-original"
    assert first.body_sha256 == sha256(body).hexdigest()
    assert first.sender_reference == "ceo"
    assert first.native_context_references == ("native-thread",)
    assert first.conversation_reference == again.conversation_reference
    assert first.authority_cutoff_at is None
    assert (
        first.event_id
        != port.normalize(wire, InstallationIdentity("gateway-web", "other", 1)).event_id
    )
    assert (
        first.conversation_reference
        != WebChannelPort("other").normalize(wire, installation).conversation_reference
    )
    changed = port.normalize(NativeWebRequest("POST", "/ask", b"", (), body + b" "), installation)
    assert changed.event_id == first.event_id and changed.body_sha256 != first.body_sha256
    # Existing native conflict checks, rather than a new gateway effect ledger,
    # own the same-ID/different-body rejection exercised through real Ask above.


def test_web_host_identity_survives_fresh_process_hash_seeds_and_permission_changes():
    import os
    import subprocess
    import sys

    script = r"""
import hashlib, json
from fyralis.app import GoalHostPolicy
from fyralis.app.gateway_runtime import web_installation_identity
from fyralis.foundation import PrincipalContext
principal = PrincipalContext(tenant_id="web-identity", principal_id="ceo",
    policy_version=1, compartments=frozenset({"finance", "sales"}))
owners = ["owner-alpha", "owner-beta", "owner-gamma", "owner-delta", "owner-epsilon"]
policy = GoalHostPolicy(principal=principal, actor_object_id="native-ceo",
    product_goal_owner_object_ids=frozenset(owners),
    human_report_owner_object_ids=frozenset(owners))
changed = principal.model_copy(update={"policy_version": 2,
    "compartments": frozenset({"operations", "new-source-access"})})
reordered = policy.model_copy(update={"product_goal_owner_object_ids": frozenset(reversed(owners)),
    "human_report_owner_object_ids": frozenset(reversed(owners))})
changed_policy = policy.model_copy(update={"principal": changed,
    "product_goal_owner_object_ids": frozenset({"owner-new"}),
    "human_report_owner_object_ids": frozenset()})
print(json.dumps({
    "identity": web_installation_identity(policy.principal, str(policy.actor_object_id)).installation_id,
    "reordered": web_installation_identity(reordered.principal, str(reordered.actor_object_id)).installation_id,
    "changed_permissions": web_installation_identity(changed_policy.principal, str(changed_policy.actor_object_id)).installation_id,
    "old_policy_digest": hashlib.sha256(policy.model_dump_json().encode()).hexdigest(),
}))
"""
    results = []
    for seed in ("1", "2"):
        raw = subprocess.check_output(
            [sys.executable, "-c", script], env={**os.environ, "PYTHONHASHSEED": seed}, text=True
        )
        results.append(json.loads(raw))
    assert results[0]["old_policy_digest"] != results[1]["old_policy_digest"]
    expected = results[0]["identity"]
    for result in results:
        assert (
            result["identity"] == result["reordered"] == result["changed_permissions"] == expected
        )


def test_web_host_identity_separates_tenant_principal_actor_and_canonical_frames():
    from fyralis.app.gateway_runtime import web_installation_identity

    native = web_installation_identity(PRINCIPAL, "native-ceo")
    variants = [
        web_installation_identity(
            PRINCIPAL.model_copy(update={"tenant_id": "other"}), "native-ceo"
        ),
        web_installation_identity(
            PRINCIPAL.model_copy(update={"principal_id": "other"}), "native-ceo"
        ),
        web_installation_identity(PRINCIPAL, "other-actor"),
        web_installation_identity(PRINCIPAL, None),
    ]
    assert all(item.installation_id != native.installation_id for item in variants)
    assert len({item.installation_id for item in variants}) == len(variants)
    left = PRINCIPAL.model_copy(update={"tenant_id": "a", "principal_id": "bc"})
    right = PRINCIPAL.model_copy(update={"tenant_id": "ab", "principal_id": "c"})
    assert (
        web_installation_identity(left, "d").installation_id
        != web_installation_identity(right, "d").installation_id
    )
    assert (
        web_installation_identity(PRINCIPAL, None).installation_id
        != web_installation_identity(PRINCIPAL, "None").installation_id
    )
    assert native.generation == 1 and native.tenant_id == str(PRINCIPAL.tenant_id)
