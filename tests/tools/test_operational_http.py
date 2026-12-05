import json
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    OperationalHttpClient,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
    jira_bindings,
    slack_bindings,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalId
from fyralis.tools import PostgresActionExecutor, ToolDispatcher, ToolInvocation
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, setup


@pytest.fixture
def remote():
    state = {
        "calls": [],
        "comments": {},
        "messages": {},
        "fail": False,
        "lose_comment_response": False,
        "readback_fail": False,
        "read_throttled": False,
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, payload, status=200):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            state["calls"].append(("GET", self.path))
            if state["read_throttled"]:
                self.send_response(429)
                self.send_header("Retry-After", "17")
                self.end_headers()
                return
            if state["readback_fail"]:
                return self.reply({}, 503)
            if self.path.startswith("/rest/api/3/issue/100/comment/"):
                key = self.path.rsplit("/", 1)[1]
                return self.reply(state["comments"][key])
            if self.path.startswith("/rest/api/3/issue/100/comment?"):
                comments = list(state["comments"].values())
                return self.reply({"comments": comments, "total": len(comments), "startAt": 0})
            if self.path.startswith("/rest/api/3/issue/100"):
                return self.reply(
                    {"id": "100", "key": "SECFIND-100", "fields": {"summary": "Review"}}
                )
            if self.path.startswith("/api/conversations.history"):
                return self.reply(
                    {"ok": True, "messages": list(state["messages"].values()), "has_more": False}
                )
            self.reply({}, 404)

        def do_POST(self):
            state["calls"].append(("POST", self.path))
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if state["fail"]:
                return self.reply({"error": "do not expose"}, 503)
            if self.path.endswith("/comment"):
                record = {"id": str(len(state["comments"]) + 1), "body": body["body"]}
                if body.get("properties"):
                    record["properties"] = body["properties"]
                state["comments"][record["id"]] = record
                if state["lose_comment_response"]:
                    self.close_connection = True
                    return
                return self.reply(record, 201)
            if self.path == "/api/chat.postMessage":
                record = {"ts": "1780000000.000001", "text": body["text"]}
                state["messages"][record["ts"]] = record
                return self.reply({"ok": True, "channel": body["channel"], "ts": record["ts"]})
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


@pytest.mark.parametrize(
    "factory,resource,tool",
    [
        (jira_bindings, "100", "jira.issue.read"),
        (slack_bindings, "C123", "slack.history.read"),
    ],
)
def test_http_operational_reader_preserves_provider_retry_time(remote, factory, resource, tool):
    state, url = remote
    state["read_throttled"] = True
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only"))
    )
    labels = {resource: AccessLabel(tenant_id=P.tenant_id)}
    binding = next(b for b in factory("jira", client, labels) if b.ref.tool_id == tool)
    _, authority, _ = setup("read")
    grant = authority["grant"].model_copy(
        update={"tool": binding.ref, "resource_ids": frozenset({resource})}
    )
    dispatcher = ToolDispatcher(
        connections=lambda _: authority["connection"],
        grants=lambda *_: grant,
        clock=FrozenClock(NOW),
    )
    dispatcher.register(binding)
    result = dispatcher.invoke(
        P,
        ToolInvocation(
            command_id="http-read-throttled",
            tool=binding.ref,
            arguments_json=json.dumps({"resource_id": resource}),
        ),
    )
    assert result.status == "rejected"
    assert result.feedback.code == "rate_limited"
    assert result.feedback.retry_not_before == NOW + timedelta(seconds=17)
    state["read_throttled"] = False
    recovered = dispatcher.invoke(
        P,
        ToolInvocation(
            command_id="http-read-recovered",
            tool=binding.ref,
            arguments_json=json.dumps({"resource_id": resource}),
        ),
    )
    assert recovered.status == "completed"
    assert len(state["calls"]) == 2


@pytest.mark.parametrize(
    "provider,resource,tool",
    [
        ("jira", "100", "jira.comment.create"),
        ("slack", "C123", "slack.message.post"),
    ],
)
def test_real_http_write_readback_and_durable_replay(
    remote, action_database, provider, resource, tool
):
    state, url = remote
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only"))
    )
    labels = {resource: AccessLabel(tenant_id=P.tenant_id)}
    bindings = (
        jira_bindings("jira", client, labels)
        if provider == "jira"
        else slack_bindings("jira", client, labels)
    )
    _, authority, _ = setup("write")
    binding = next(b for b in bindings if b.ref.tool_id == tool)
    grant = authority["grant"].model_copy(
        update={"tool": binding.ref, "resource_ids": frozenset({resource})}
    )
    d = ToolDispatcher(
        connections=lambda _: authority["connection"],
        grants=lambda p, t: grant,
        effects=PostgresActionExecutor(action_database),
        clock=FrozenClock(NOW),
    )
    d.register(binding)
    req = ToolInvocation(
        command_id=provider + "-http",
        tool=binding.ref,
        arguments_json=json.dumps({"resource_id": resource, "text": "Review this fix."}),
    )
    result = d.invoke(P, req)
    assert result.status == "completed", result
    assert d.invoke(P, req).data_json == result.data_json
    assert len([m for m, p in state["calls"] if m == "POST"]) == 1
    assert len([m for m, p in state["calls"] if m == "GET"]) == 1


def test_named_jira_publication_reuses_exact_payload_but_preserves_distinct_publications(
    remote,
    action_database,
):
    state, url = remote
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only"))
    )
    binding = next(
        b
        for b in jira_bindings("jira", client, {"100": AccessLabel(tenant_id=P.tenant_id)})
        if b.ref.tool_id == "jira.comment.publish_once"
    )
    _, authority, _ = setup("write")

    def dispatcher():
        value = ToolDispatcher(
            connections=lambda _: authority["connection"],
            grants=lambda who, tool: authority["grant"].model_copy(
                update={
                    "principal_id": who.principal_id,
                    "tool": tool,
                    "resource_ids": frozenset({"100"}),
                }
            ),
            effects=PostgresActionExecutor(action_database),
            clock=FrozenClock(NOW),
        )
        value.register(binding)
        return value

    def publish(who, command, publication, text):
        return dispatcher().invoke(
            who,
            ToolInvocation(
                command_id=command,
                tool=binding.ref,
                arguments_json=json.dumps(
                    {
                        "resource_id": "100",
                        "publication_id": publication,
                        "text": text,
                    }
                ),
            ),
        )

    other = P.model_copy(update={"principal_id": PrincipalId("second-publisher")})
    original = publish(P, "first-publication", "CU-204:v1", "Rollout pending.")
    reused = publish(other, "overlapping-publication", "CU-204:v1", "Rollout pending.")
    assert original.status == reused.status == "completed"
    assert original.data_json == reused.data_json
    conflict = publish(other, "changed-publication", "CU-204:v1", "Rollout complete.")
    assert conflict.status == "rejected" and conflict.feedback.code == "action_conflict"
    assert len(state["comments"]) == 1
    distinct = publish(other, "new-publication", "CU-204:v2", "Rollout pending.")
    assert distinct.status == "completed" and distinct.data_json != original.data_json
    assert len(state["comments"]) == 2
    assert len([m for m, p in state["calls"] if m == "POST"]) == 2


def test_named_jira_lost_response_and_revoked_readback_preserve_one_write(remote, action_database):
    state, url = remote
    state["lose_comment_response"] = True
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only"))
    )
    binding = next(
        b
        for b in jira_bindings("jira", client, {"100": AccessLabel(tenant_id=P.tenant_id)})
        if b.ref.tool_id == "jira.comment.publish_once"
    )
    _, authority, _ = setup("write")
    restore_owner = False
    follower = P.model_copy(update={"principal_id": PrincipalId("second-publisher")})

    def grant(who, tool):
        return authority["grant"].model_copy(
            update={
                "principal_id": who.principal_id,
                "tool": tool,
                "resource_ids": frozenset({"100"}),
                "revoked": who == P and bool(state["comments"]) and not restore_owner,
            }
        )

    def reopen():
        value = ToolDispatcher(
            connections=lambda _: authority["connection"],
            grants=grant,
            effects=PostgresActionExecutor(action_database),
            clock=FrozenClock(NOW),
        )
        value.register(binding)
        return value

    original = ToolInvocation(
        command_id="lost-ack-owner",
        tool=binding.ref,
        arguments_json=json.dumps(
            {"resource_id": "100", "publication_id": "CU-205:v1", "text": "Rollout pending."}
        ),
    )
    assert reopen().invoke(P, original).status == "uncertain"
    assert state["calls"] == [("POST", "/rest/api/3/issue/100/comment")]
    overlapping = original.model_copy(update={"command_id": "lost-ack-follower"})
    reused = reopen().invoke(follower, overlapping)
    assert reused.status == "completed"
    restore_owner = True
    recovered = reopen().invoke(P, original, reconcile=True)
    assert recovered.status == "completed" and recovered.data_json == reused.data_json
    assert len(state["comments"]) == len([m for m, _ in state["calls"] if m == "POST"]) == 1


def test_remote_503_never_blindly_retries_a_post(remote, action_database):
    state, url = remote
    state["fail"] = True
    client = OperationalHttpClient(
        base_url=url,
        credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only")),
        limits=SourceHttpLimitsV1(max_attempts=5),
    )
    binding = next(
        b
        for b in jira_bindings("jira", client, {"100": AccessLabel(tenant_id=P.tenant_id)})
        if b.ref.tool_id == "jira.comment.create"
    )
    _, authority, _ = setup("write")
    grant = authority["grant"].model_copy(
        update={"tool": binding.ref, "resource_ids": frozenset({"100"})}
    )
    d = ToolDispatcher(
        connections=lambda _: authority["connection"],
        grants=lambda p, t: grant,
        effects=PostgresActionExecutor(action_database),
        clock=FrozenClock(NOW),
    )
    d.register(binding)
    req = ToolInvocation(
        command_id="http-503",
        tool=binding.ref,
        arguments_json='{"resource_id":"100","text":"Review"}',
    )
    assert d.invoke(P, req).status == "uncertain"
    assert d.invoke(P, req).status == "uncertain"
    assert state["calls"] == [("POST", "/rest/api/3/issue/100/comment")]


@pytest.mark.parametrize(
    "provider,resource,tool",
    [
        ("jira", "100", "jira.comment.create"),
        ("slack", "C123", "slack.message.post"),
    ],
)
def test_acknowledged_write_recovers_readback_after_restart(
    remote,
    action_database,
    provider,
    resource,
    tool,
):
    state, url = remote
    state["readback_fail"] = True
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture-only"))
    )
    labels = {resource: AccessLabel(tenant_id=P.tenant_id)}
    bindings = (jira_bindings if provider == "jira" else slack_bindings)("jira", client, labels)
    binding = next(b for b in bindings if b.ref.tool_id == tool)
    _, authority, _ = setup("write")
    grant = authority["grant"].model_copy(
        update={"tool": binding.ref, "resource_ids": frozenset({resource})}
    )

    def restart():
        d = ToolDispatcher(
            connections=lambda _: authority["connection"],
            grants=lambda p, t: grant,
            effects=PostgresActionExecutor(action_database),
            clock=FrozenClock(NOW),
        )
        d.register(binding)
        return d

    req = ToolInvocation(
        command_id=provider + "-ack-recovery",
        tool=binding.ref,
        arguments_json=json.dumps({"resource_id": resource, "text": "Review this fix."}),
    )
    assert restart().invoke(P, req).status == "uncertain"
    state["readback_fail"] = False
    assert restart().invoke(P, req, reconcile=True).status == "completed"
    assert len([m for m, p in state["calls"] if m == "POST"]) == 1
