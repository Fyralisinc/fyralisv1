import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import pytest
from pydantic import SecretStr

from fyralis.connectors import (
    OperationalHttpClient,
    SourceRuntimeCredentialV1,
    jira_mutation_bindings,
    slack_edit_binding,
)
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import PostgresActionExecutor, ToolDispatcher, ToolInvocation
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P, setup


@pytest.fixture
def remote():
    state = {
        "writes": [],
        "fail_readback": False,
        "issue": {
            "id": "100",
            "fields": {
                "summary": "Old",
                "updated": "u1",
                "description": None,
                "status": {"id": "1"},
                "assignee": None,
            },
        },
        "message": {"ts": "1780000000.001", "text": "Old"},
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, payload=None, status=200):
            raw = json.dumps(payload).encode() if payload is not None else b""
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            path = urlsplit(self.path).path
            if state["writes"] and state["fail_readback"]:
                return self.reply({}, 503)
            if path.endswith("/transitions"):
                return self.reply({"transitions": [{"id": "9", "to": {"id": "2"}}]})
            if path.endswith("/editmeta"):
                return self.reply({"fields": {"summary": {"required": True}}})
            if path.startswith("/rest/"):
                return self.reply(state["issue"])
            return self.reply({"ok": True, "messages": [state["message"]]})

        def do_PUT(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["writes"].append((self.path, payload))
            if self.path.endswith("/assignee"):
                state["issue"]["fields"]["assignee"] = payload
            else:
                state["issue"]["fields"].update(payload["fields"])
            state["issue"]["fields"]["updated"] = "u2"
            self.reply(status=204)

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["writes"].append((self.path, payload))
            if self.path.endswith("/transitions"):
                state["issue"]["fields"]["status"] = {"id": "2"}
                return self.reply(status=204)
            state["message"]["text"] = payload["text"]
            return self.reply({"ok": True, "channel": "C123", "ts": state["message"]["ts"]})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield state, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def installed(url, connect, tool):
    client = OperationalHttpClient(
        base_url=url, credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture"))
    )
    label = AccessLabel(tenant_id=P.tenant_id)
    bindings = (
        *jira_mutation_bindings("jira", client, {"100": label}, assignees={"reviewer": label}),
        slack_edit_binding("jira", client, {"C123": label}),
    )
    binding = next(b for b in bindings if b.ref.tool_id == tool)
    _, state, _ = setup("write")
    grant = state["grant"].model_copy(
        update={
            "tool": binding.ref,
            "effect": binding.effect,
            "resource_ids": frozenset({"100", "C123", "account:reviewer"}),
        }
    )
    d = ToolDispatcher(
        connections=lambda _: state["connection"],
        grants=lambda p, t: grant,
        effects=PostgresActionExecutor(connect),
        clock=FrozenClock(NOW),
    )
    d.register(binding)
    return d, binding


CASES = [
    (
        "jira.issue.edit",
        {"resource_id": "100", "expected_updated": "u1", "summary": "New"},
        "expected_updated",
        "stale",
    ),
    (
        "jira.issue.assign",
        {"resource_id": "100", "expected_updated": "u1", "account_id": "reviewer"},
        "expected_updated",
        "stale",
    ),
    (
        "jira.issue.transition",
        {
            "resource_id": "100",
            "transition_id": "9",
            "expected_status_id": "1",
            "target_status_id": "2",
        },
        "transition_id",
        "8",
    ),
    (
        "slack.message.edit",
        {
            "resource_id": "C123",
            "message_ts": "1780000000.001",
            "text": "New",
            "expected_text": "Old",
        },
        "expected_text",
        "stale",
    ),
]


@pytest.mark.parametrize("tool,args,key,bad", CASES)
def test_native_http_mistake_correction_confirmation_and_replay(
    remote, action_database, tool, args, key, bad
):
    state, url = remote
    d, binding = installed(url, action_database, tool)
    wrong = ToolInvocation(
        command_id=tool + ":bad", tool=binding.ref, arguments_json=json.dumps({**args, key: bad})
    )
    result = d.invoke(P, wrong)
    assert result.status == "rejected" and not state["writes"]
    corrected = ToolInvocation(
        command_id=tool + ":corrected",
        corrects_command_id=wrong.command_id,
        tool=binding.ref,
        arguments_json=json.dumps(args),
    )
    result = d.invoke(P, corrected)
    assert result.status == "completed", result
    assert d.invoke(P, corrected).data_json == result.data_json and len(state["writes"]) == 1


@pytest.mark.parametrize("tool,args,key,bad", CASES)
def test_acknowledged_write_restart_reconciles_without_resending(
    remote, action_database, tool, args, key, bad
):
    state, url = remote
    d, binding = installed(url, action_database, tool)
    state["fail_readback"] = True
    request = ToolInvocation(
        command_id=tool + ":lost-readback", tool=binding.ref, arguments_json=json.dumps(args)
    )
    assert d.invoke(P, request).status == "uncertain"
    state["fail_readback"] = False
    d, _ = installed(url, action_database, tool)
    assert d.invoke(P, request, reconcile=True).status == "completed"
    assert len(state["writes"]) == 1
