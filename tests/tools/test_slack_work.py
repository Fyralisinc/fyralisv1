"""Controlled HTTP + real action journal; no Slack account or external send."""

import json
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.operations import OperationalHttpClient
from fyralis.connectors.operations.slack_work import slack_work_bindings
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import (
    PostgresActionExecutor,
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
)
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P


@pytest.fixture
def slack():
    state = {
        "calls": [],
        "writes": [],
        "messages": {},
        "readback_fail": False,
        "preflight_fail": False,
        "open_readback_fail": False,
        "lose_ack": False,
        "post_error": None,
        "members": ["UACTOR", "UROHAN"],
        "members_cursor": "",
        "on_members": None,
        "history_cursor": "",
        "users": {
            native: {
                "id": native,
                "name": "rohan",
                "real_name": "Rohan",
                "deleted": False,
                "is_bot": False,
                "profile": {"email": native.lower() + "@example.test"},
            }
            for native in ("UROHAN", "UOTHER", "UPRIVATE")
        },
        "channels": {
            "D123": {"id": "D123", "is_im": True, "user": "UROHAN"},
            "DOTHER": {"id": "DOTHER", "is_im": True, "user": "UOTHER"},
            "C123": {"id": "C123", "is_im": False, "name": "security-review"},
        },
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, payload, status=200):
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parts = urlsplit(self.path)
            query = {key: values[0] for key, values in parse_qs(parts.query).items()}
            state["calls"].append(("GET", parts.path, query))
            if parts.path == "/api/users.info":
                if state["preflight_fail"]:
                    return self.reply({}, 503)
                return self.reply({"ok": True, "user": state["users"][query["user"]]})
            if parts.path == "/api/conversations.info":
                if state["open_readback_fail"] and any(
                    path == "/api/conversations.open" for path, _ in state["writes"]
                ):
                    return self.reply({}, 503)
                return self.reply({"ok": True, "channel": state["channels"][query["channel"]]})
            if parts.path == "/api/conversations.members":
                members = (
                    state["members"]
                    if query["channel"] == "D123"
                    else ["UACTOR", state["channels"][query["channel"]]["user"]]
                )
                if state["on_members"] is not None:
                    state["on_members"]()
                return self.reply(
                    {
                        "ok": True,
                        "members": members,
                        "response_metadata": {"next_cursor": state["members_cursor"]},
                    }
                )
            if parts.path in {"/api/conversations.history", "/api/conversations.replies"}:
                if state["readback_fail"]:
                    return self.reply({}, 503)
                messages = [
                    message
                    for message in state["messages"].values()
                    if message.get("channel", query["channel"]) == query["channel"]
                ]
                if query.get("oldest"):
                    messages = [m for m in messages if m["ts"] >= query["oldest"]]
                if query.get("latest"):
                    messages = [m for m in messages if m["ts"] <= query["latest"]]
                if query.get("ts"):
                    messages = [m for m in messages if m.get("thread_ts", m["ts"]) == query["ts"]]
                return self.reply(
                    {
                        "ok": True,
                        "messages": messages,
                        "has_more": bool(state["history_cursor"]),
                        "response_metadata": {"next_cursor": state["history_cursor"]},
                    }
                )
            self.reply({}, 404)

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["calls"].append(("POST", self.path, payload))
            state["writes"].append((self.path, payload))
            if self.path == "/api/conversations.open":
                found = [
                    channel
                    for channel in state["channels"].values()
                    if channel.get("is_im") and channel.get("user") == payload["users"]
                ]
                if len(found) != 1:
                    return self.reply({"ok": False, "error": "users_not_found"})
                return self.reply({"ok": True, "channel": found[0]})
            if self.path == "/api/chat.postMessage":
                if state["post_error"]:
                    return self.reply({"ok": False, "error": state["post_error"]})
                ts = "1780000000." + str(len(state["messages"]) + 1).zfill(6)
                message = {
                    "ts": ts,
                    "text": payload["text"],
                    "user": "UACTOR",
                    "channel": payload["channel"],
                }
                if "thread_ts" in payload:
                    message["thread_ts"] = payload["thread_ts"]
                state["messages"][ts] = message
                if state["lose_ack"]:
                    return self.reply({"ok": False, "error": "internal_error"})
                return self.reply({"ok": True, "channel": payload["channel"], "ts": ts})
            self.reply({}, 404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield state, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def install(connect, url, *, granted=("UROHAN", "UOTHER", "C123")):
    labels = {key: AccessLabel(tenant_id=P.tenant_id) for key in (*granted, "UPRIVATE")}
    labels["UPRIVATE"] = AccessLabel(
        tenant_id=P.tenant_id, required_compartments=frozenset({"private-personnel"})
    )
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only"))
    )
    connection = ToolConnection(
        connection_id="slack",
        tenant_id=P.tenant_id,
        provider="slack",
        actor_id="UACTOR",
        generation=1,
    )
    bindings = slack_work_bindings("slack", client, labels)
    grants = {
        binding.ref: ToolGrant(
            grant_id=binding.ref.tool_id,
            issuer_id="company-admin",
            tenant_id=P.tenant_id,
            principal_id=P.principal_id,
            tool=binding.ref,
            connection_id="slack",
            connection_generation=1,
            effect=binding.effect,
            resource_ids=frozenset(granted),
            valid_until=NOW + timedelta(hours=1),
        )
        for binding in bindings
    }
    dispatcher = ToolDispatcher(
        connections=lambda _: connection,
        grants=lambda p, ref: grants.get(ref),
        effects=PostgresActionExecutor(connect),
        clock=FrozenClock(NOW),
    )
    for binding in bindings:
        dispatcher.register(binding)
    return dispatcher, {b.ref.tool_id: b for b in bindings}, grants


def request(bindings, name, command, *, corrects=None, **args):
    return ToolInvocation(
        command_id=command,
        corrects_command_id=corrects,
        tool=bindings[name].ref,
        arguments_json=json.dumps(args),
    )


def test_search_preserves_ambiguous_names_and_all_scoped_labels(slack, action_database):
    state, url = slack
    dispatcher, bindings, grants = install(action_database, url)
    name = "slack.people.search"
    result = dispatcher.invoke(
        P, request(bindings, name, "search", resource_ids=["UROHAN", "UOTHER"], query="Rohan")
    )
    assert result.status == "completed", result
    data = json.loads(result.data_json)
    assert {candidate["resource_id"] for candidate in data["candidates"]} == {"UROHAN", "UOTHER"}
    assert data["complete"] and len(state["calls"]) == 2
    before = len(state["calls"])
    denied = dispatcher.invoke(
        P,
        request(
            bindings, name, "private-search", resource_ids=["UROHAN", "UPRIVATE"], query="Rohan"
        ),
    )
    assert denied.status == "rejected" and len(state["calls"]) == before
    grant = grants[bindings[name].ref]
    grants[grant.tool] = grant.model_copy(
        update={"resource_ids": frozenset({"UROHAN", "UPRIVATE"})}
    )
    assert (
        dispatcher.invoke(
            P, request(bindings, name, "private-label", resource_ids=["UPRIVATE"], query="Rohan")
        ).status
        == "rejected"
    )
    assert len(state["calls"]) == before


def test_channel_discovery_is_explicitly_bounded(slack, action_database):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)
    result = dispatcher.invoke(
        P,
        request(
            bindings, "slack.channels.search", "channel", resource_ids=["C123"], query="security"
        ),
    )
    assert result.status == "completed", result
    assert json.loads(result.data_json)["scope_resource_ids"] == ["C123"]
    assert len(state["calls"]) == 1


def test_open_then_post_new_dm_and_read_thread_without_channel_grant(slack, action_database):
    state, url = slack
    dispatcher, bindings, grants = install(action_database, url, granted=("UROHAN",))
    opened = dispatcher.invoke(P, request(bindings, "slack.dm.open", "open", resource_id="UROHAN"))
    assert opened.status == "completed", opened
    data = json.loads(opened.data_json)
    assert data["conversation_id"] == "D123" and data["member_ids"] == ["UACTOR", "UROHAN"]
    assert opened.resources[0].resource_id == "UROHAN"
    posted = request(
        bindings,
        "slack.dm.post",
        "post",
        resource_id="UROHAN",
        conversation_id="D123",
        text="Please send F-77 R3 execution evidence.",
    )
    result = dispatcher.invoke(P, posted)
    assert result.status == "completed", result
    assert dispatcher.invoke(P, posted).data_json == result.data_json
    assert len(state["writes"]) == 2
    assert all(grant.resource_ids == {"UROHAN"} for grant in grants.values())
    ts = json.loads(result.data_json)["native_id"]
    reply = dispatcher.invoke(
        P,
        request(
            bindings,
            "slack.dm.post",
            "reply",
            resource_id="UROHAN",
            conversation_id="D123",
            text="The previous attachment was R2; please provide R3.",
            thread_ts=ts,
        ),
    )
    assert reply.status == "completed", reply
    observed = dispatcher.invoke(
        P,
        request(
            bindings,
            "slack.dm.thread.read",
            "thread",
            resource_id="UROHAN",
            conversation_id="D123",
            thread_ts=ts,
        ),
    )
    assert observed.status == "completed", observed
    assert len(json.loads(json.loads(observed.data_json)["content_json"])["messages"]) == 2


@pytest.mark.parametrize("fault", ["wrong_recipient", "extra_member", "incomplete_members"])
def test_wrong_destination_is_rejected_then_corrected_successfully(slack, action_database, fault):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)
    args = {"resource_id": "UROHAN", "conversation_id": "D123", "text": "Current report please."}
    if fault == "wrong_recipient":
        args["conversation_id"] = "DOTHER"
    elif fault == "extra_member":
        state["members"].append("UOTHER")
    else:
        state["members_cursor"] = "more"
    bad = request(bindings, "slack.dm.post", "bad:" + fault, **args)
    rejected = dispatcher.invoke(P, bad)
    assert rejected.status == "rejected", rejected
    assert not state["writes"]
    args["conversation_id"] = "D123"
    state["members"] = ["UACTOR", "UROHAN"]
    state["members_cursor"] = ""
    right = request(bindings, "slack.dm.post", "right:" + fault, corrects=bad.command_id, **args)
    assert dispatcher.invoke(P, right).status == "completed"
    assert len(state["writes"]) == 1


@pytest.mark.parametrize("operation", ["open", "post"])
def test_acknowledged_effect_recovers_after_restart_without_repost(
    slack, action_database, operation
):
    state, url = slack
    state["open_readback_fail" if operation == "open" else "readback_fail"] = True
    dispatcher, bindings, _ = install(action_database, url)
    args = {"resource_id": "UROHAN"}
    if operation == "post":
        args.update({"conversation_id": "D123", "text": "Send R3 evidence."})
    action = request(bindings, "slack.dm." + operation, "recover:" + operation, **args)
    assert dispatcher.invoke(P, action).status == "uncertain"
    state["open_readback_fail"] = state["readback_fail"] = False
    dispatcher, _, _ = install(action_database, url)
    confirmed = dispatcher.invoke(P, action, reconcile=True)
    assert confirmed.status == "completed", confirmed
    assert len(state["writes"]) == 1
    assert dispatcher.invoke(P, action).data_json == confirmed.data_json


def test_unknown_message_ack_is_never_blindly_reposted(slack, action_database):
    state, url = slack
    state["lose_ack"] = True
    dispatcher, bindings, _ = install(action_database, url)
    action = request(
        bindings,
        "slack.dm.post",
        "lost-ack",
        resource_id="UROHAN",
        conversation_id="D123",
        text="Send current evidence.",
    )
    assert dispatcher.invoke(P, action).status == "uncertain"
    assert dispatcher.invoke(P, action).status == "uncertain"
    assert dispatcher.invoke(P, action, reconcile=True).status == "uncertain"
    assert len(state["writes"]) == 1 and len(state["messages"]) == 1


def test_revocation_between_membership_and_send_prevents_effect(slack, action_database):
    state, url = slack
    dispatcher, bindings, grants = install(action_database, url)
    tool = bindings["slack.dm.post"].ref
    state["on_members"] = lambda: grants.update(
        {tool: grants[tool].model_copy(update={"revoked": True})}
    )
    action = request(
        bindings,
        "slack.dm.post",
        "revoked",
        resource_id="UROHAN",
        conversation_id="D123",
        text="Send current evidence.",
    )
    assert dispatcher.invoke(P, action).status == "rejected"
    assert not state["writes"]


def test_known_provider_rejection_allows_explicit_corrected_command(slack, action_database):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)
    state["post_error"] = "thread_not_found"
    action = request(
        bindings,
        "slack.dm.post",
        "bad-thread",
        resource_id="UROHAN",
        conversation_id="D123",
        text="Send R3.",
        thread_ts="1780000000.000999",
    )
    assert dispatcher.invoke(P, action).status == "rejected"
    state["post_error"] = None
    corrected = request(
        bindings,
        "slack.dm.post",
        "corrected-thread",
        corrects=action.command_id,
        resource_id="UROHAN",
        conversation_id="D123",
        text="Send R3.",
    )
    assert dispatcher.invoke(P, corrected).status == "completed"
    assert len(state["messages"]) == 1


def test_history_pagination_and_wrong_conversation_does_not_read_messages(slack, action_database):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)
    state["history_cursor"] = "next"
    result = dispatcher.invoke(
        P,
        request(
            bindings, "slack.dm.history.read", "page", resource_id="UROHAN", conversation_id="D123"
        ),
    )
    assert result.status == "completed", result
    assert json.loads(result.data_json)["next_cursor"] == "next"
    assert not json.loads(result.data_json)["complete"]
    before = len([call for call in state["calls"] if call[1] == "/api/conversations.history"])
    denied = dispatcher.invoke(
        P,
        request(
            bindings,
            "slack.dm.history.read",
            "wrong-read",
            resource_id="UROHAN",
            conversation_id="DOTHER",
        ),
    )
    assert denied.status == "rejected"
    assert (
        len([call for call in state["calls"] if call[1] == "/api/conversations.history"]) == before
    )


@pytest.mark.parametrize(
    "field,bad_value",
    [
        ("user", "UOTHER"),
        ("text", "Different request"),
        ("channel", "DOTHER"),
        ("thread_ts", "1780000000.999999"),
    ],
)
def test_readback_must_match_author_text_conversation_and_thread(
    slack, action_database, field, bad_value
):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)

    def corrupt_readback():
        for message in state["messages"].values():
            message[field] = bad_value

    state["on_members"] = corrupt_readback
    action = request(
        bindings,
        "slack.dm.post",
        "readback:" + field,
        resource_id="UROHAN",
        conversation_id="D123",
        text="Current R3 report.",
    )
    assert dispatcher.invoke(P, action).status == "uncertain"
    assert len(state["writes"]) == 1
    state["on_members"] = None
    for message in state["messages"].values():
        message.update({"user": "UACTOR", "text": "Current R3 report.", "channel": "D123"})
        message.pop("thread_ts", None)
    recovered = dispatcher.invoke(P, action, reconcile=True)
    assert recovered.status == "completed", recovered
    output = json.loads(recovered.data_json)
    assert json.loads(output["content_json"])["channel"] == "D123"
    assert len(state["writes"]) == 1


@pytest.mark.parametrize("field,bad_value", [("deleted", True), ("is_bot", True), ("id", "UOTHER")])
def test_invalid_recipient_can_be_corrected_before_any_open(
    slack, action_database, field, bad_value
):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)
    state["users"]["UROHAN"][field] = bad_value
    bad = request(bindings, "slack.dm.open", "invalid-recipient:" + field, resource_id="UROHAN")
    assert dispatcher.invoke(P, bad).status == "rejected"
    assert not state["writes"]
    state["users"]["UROHAN"].update({"id": "UROHAN", "deleted": False, "is_bot": False})
    corrected = request(
        bindings,
        "slack.dm.open",
        "valid-recipient:" + field,
        corrects=bad.command_id,
        resource_id="UROHAN",
    )
    assert dispatcher.invoke(P, corrected).status == "completed"
    assert len(state["writes"]) == 1


def test_acknowledged_open_waits_for_complete_verified_membership(slack, action_database):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)
    state["members"] = ["UROHAN", "UOTHER"]
    action = request(bindings, "slack.dm.open", "opened-wrong-members", resource_id="UROHAN")
    assert dispatcher.invoke(P, action).status == "uncertain"
    assert len(state["writes"]) == 1
    state["members"] = ["UACTOR", "UROHAN"]
    assert dispatcher.invoke(P, action, reconcile=True).status == "completed"
    assert len(state["writes"]) == 1


def test_revocation_after_acknowledgment_preserves_uncertainty_and_recovers(slack, action_database):
    state, url = slack
    dispatcher, bindings, grants = install(action_database, url)
    ref = bindings["slack.dm.post"].ref
    original = grants[ref]

    def revoke_after_post():
        if state["messages"]:
            grants[ref] = original.model_copy(update={"revoked": True})

    state["on_members"] = revoke_after_post
    action = request(
        bindings,
        "slack.dm.post",
        "revoked-after-ack",
        resource_id="UROHAN",
        conversation_id="D123",
        text="Send current evidence.",
    )
    assert dispatcher.invoke(P, action).status == "uncertain"
    assert len(state["messages"]) == 1
    state["on_members"] = None
    grants[ref] = original
    assert dispatcher.invoke(P, action, reconcile=True).status == "completed"
    assert len(state["writes"]) == 1


def test_reply_payload_cannot_escape_recipient_grant_or_input_audience(slack, action_database):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url, granted=("UROHAN",))
    other = request(
        bindings,
        "slack.dm.post",
        "other-recipient",
        resource_id="UOTHER",
        conversation_id="DOTHER",
        text="Send report.",
    )
    assert dispatcher.invoke(P, other).status == "rejected" and not state["calls"]
    private = request(
        bindings,
        "slack.dm.post",
        "private-content",
        resource_id="UROHAN",
        conversation_id="D123",
        text="Protected security detail.",
    )
    result = dispatcher.invoke(
        P,
        private,
        input_labels=(
            AccessLabel(tenant_id=P.tenant_id, required_compartments=frozenset({"security"})),
        ),
    )
    assert result.status == "rejected" and result.feedback.code == "destination_denied"
    assert not state["calls"]


def test_unavailable_preflight_is_correctable_without_claiming_an_unknown_write(
    slack, action_database
):
    state, url = slack
    dispatcher, bindings, _ = install(action_database, url)
    state["preflight_fail"] = True
    action = request(
        bindings,
        "slack.dm.post",
        "unavailable-preflight",
        resource_id="UROHAN",
        conversation_id="D123",
        text="Send R3 report.",
    )
    result = dispatcher.invoke(P, action)
    assert result.status == "rejected" and result.feedback.code == "slack_read_unavailable"
    assert result.feedback.retry_not_before is None
    assert not state["writes"]
    read = dispatcher.invoke(
        P,
        request(
            bindings,
            "slack.people.search",
            "unavailable-standalone-read",
            resource_ids=["UROHAN"],
            query="Rohan",
        ),
    )
    assert read.status == "rejected" and read.feedback.code == "provider_unavailable"
    assert read.feedback.retry_not_before == NOW + timedelta(seconds=1)
    state["preflight_fail"] = False
    corrected = request(
        bindings,
        "slack.dm.post",
        "restored-preflight",
        corrects=action.command_id,
        resource_id="UROHAN",
        conversation_id="D123",
        text="Send R3 report.",
    )
    assert dispatcher.invoke(P, corrected).status == "completed"
    assert len(state["writes"]) == 1
