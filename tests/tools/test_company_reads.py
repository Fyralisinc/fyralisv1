import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import SecretStr

from fyralis.connectors import OperationalHttpClient, jira_bindings, slack_bindings
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import ToolDispatcher, ToolInvocation, ToolRejected
from tests.tools.test_dispatch import NOW, P, setup


def test_real_paginated_company_reads_and_completeness_correction():
    state = {
        "bad": False,
        "issue_id": "100",
        "pages": 0,
        "after_identity": None,
        "comment_text": "Approved handover",
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            if parsed.path == "/rest/api/3/issue/100/comment/800":
                payload = {
                    "id": "800",
                    "body": {
                        "type": "doc",
                        "version": 1,
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": state["comment_text"]}],
                            },
                        ],
                    },
                }
            elif parsed.path.endswith("/comment") or parsed.path.endswith("/changelog"):
                state["pages"] += 1
                start = int(query["startAt"][0])
                payload = {
                    "startAt": start,
                    "total": "invalid" if state["bad"] else 2,
                    "values" if parsed.path.endswith("/changelog") else "comments": [
                        {"id": str(start)}
                    ],
                }
            elif parsed.path == "/rest/api/3/issue/100":
                payload = {"id": state["issue_id"], "key": "STR-4366"}
                if state["after_identity"] is not None:
                    state["after_identity"]()
            elif parsed.path.endswith("/transitions"):
                payload = {"transitions": [{"id": "31", "name": "Review"}]}
            elif parsed.path.endswith("conversations.replies"):
                payload = {
                    "ok": True,
                    "messages": [{"ts": "1.0"}],
                    "has_more": False,
                    "response_metadata": {"next_cursor": "next" if "cursor" not in query else ""},
                }
            else:
                kind = "user" if parsed.path.endswith("users.info") else "channel"
                payload = {"ok": True, kind: {"id": query[kind][0]}}
            raw = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        client = OperationalHttpClient(
            base_url=f"http://127.0.0.1:{server.server_port}",
            credential=SourceRuntimeCredentialV1(secret=SecretStr("fixture")),
        )
        labels = {key: AccessLabel(tenant_id=P.tenant_id) for key in ("100", "C123", "U123")}
        bindings = (*jira_bindings("jira", client, labels), *slack_bindings("jira", client, labels))
        _, authority, _ = setup()
        grants = {
            b.ref: authority["grant"].model_copy(
                update={"tool": b.ref, "effect": b.effect, "resource_ids": frozenset(labels)}
            )
            for b in bindings
        }
        dispatcher = ToolDispatcher(
            connections=lambda _: authority["connection"],
            grants=lambda p, t: grants.get(t),
            clock=FrozenClock(NOW),
        )
        for binding in bindings:
            dispatcher.register(binding)

        def call(name, **arguments):
            ref = next(b.ref for b in bindings if b.ref.tool_id == name)
            result = dispatcher.invoke(
                P, ToolInvocation(command_id=name, tool=ref, arguments_json=json.dumps(arguments))
            )
            assert result.status == "completed", result
            return json.loads(result.data_json)

        for name in ("jira.comments.read", "jira.history.read"):
            first = call(name, resource_id="100")
            assert first["next_cursor"] == "1"
            expected_issue = {"id": "100", "key": "STR-4366"}
            assert json.loads(first["content_json"])["issue"] == expected_issue
            last = call(name, resource_id="100", start_at=1)
            assert last["complete"]
            assert json.loads(last["content_json"])["issue"] == expected_issue
        state["issue_id"] = "101"
        pages = state["pages"]
        denied = dispatcher.invoke(
            P,
            ToolInvocation(
                command_id="mismatch",
                tool=next(b.ref for b in bindings if b.ref.tool_id == "jira.comments.read"),
                arguments_json='{"resource_id":"100"}',
            ),
        )
        assert denied.status == "rejected" and state["pages"] == pages
        state["issue_id"] = "100"
        assert call("jira.comments.read", resource_id="100")["next_cursor"] == "1"
        ref = next(b.ref for b in bindings if b.ref.tool_id == "jira.comments.read")
        active = grants[ref]

        def revoke_after_identity():
            grants[ref] = active.model_copy(update={"revoked": True})

        state["after_identity"] = revoke_after_identity
        pages = state["pages"]
        blocked = dispatcher.invoke(
            P,
            ToolInvocation(
                command_id="revoked-between-reads",
                tool=ref,
                arguments_json='{"resource_id":"100"}',
            ),
        )
        assert blocked.status == "rejected" and state["pages"] == pages
        grants[ref] = active
        state["after_identity"] = None
        assert call("jira.comments.read", resource_id="100", start_at=1)["complete"]
        from jsonschema import Draft202012Validator

        schema = Draft202012Validator(
            json.loads(
                next(item.describe().input_schema_json for item in bindings if item.ref == ref)
            )
        )
        incomplete = {
            "resource_id": "100",
            "comment_id": None,
            "expected_text": "Approved handover",
        }
        assert not schema.is_valid(incomplete)
        assert schema.is_valid({"resource_id": "100", "start_at": 1})
        assert schema.is_valid(
            {
                "resource_id": "100",
                "comment_id": "800",
                "expected_text": "Approved handover",
            }
        )
        from fyralis.providers.work import _closed_schema

        strict = _closed_schema(schema.schema)
        for branch in strict["anyOf"]:
            assert branch.get("type") == "object" and branch.get("additionalProperties") is False
            assert set(branch["required"]) == set(branch["properties"]) == set(strict["properties"])
        assert Draft202012Validator(strict).is_valid(
            {
                "resource_id": "100",
                "start_at": 1,
                "comment_id": None,
                "expected_text": None,
            }
        )
        assert not Draft202012Validator(strict).is_valid(incomplete | {"start_at": 0})
        with pytest.raises(ToolRejected, match="omit both"):
            dispatcher.validate_arguments(
                P,
                ToolInvocation(
                    command_id="wrong-read-mode",
                    tool=ref,
                    arguments_json=json.dumps(incomplete),
                ),
            )
        checked = call(
            "jira.comments.read",
            resource_id="100",
            comment_id="800",
            expected_text="Approved handover",
        )
        assert checked["verified"] is True and checked["native_id"] == "800"
        assert checked["text"] == "Approved handover"
        assert json.loads(checked["content_json"])["issue"] == {"id": "100", "key": "STR-4366"}
        lookup = ToolInvocation(
            command_id="verify-before-edit",
            tool=ref,
            arguments_json='{"resource_id":"100","comment_id":"800","expected_text":"Approved handover"}',
        )
        saved = dispatcher.invoke(P, lookup)
        assert saved.status == "completed"
        state["comment_text"] = "Edited after verification"
        assert dispatcher.result_is_current(P, lookup, saved)
        assert not dispatcher.result_is_current(P, lookup, saved, require_source_freshness=True)
        repeated = dispatcher.invoke(
            P, lookup.model_copy(update={"command_id": "verify-after-edit"})
        )
        assert repeated.status == "rejected" and repeated.feedback.code == "comment_mismatch"
        state["comment_text"] = "Approved handover"
        page = call("jira.comments.read", resource_id="100")
        assert "verified" not in page and "text" not in page
        for arguments in (
            {"resource_id": "100", "comment_id": "800", "expected_text": "Changed handover"},
            {"resource_id": "100", "comment_id": "800"},
        ):
            refused = dispatcher.invoke(
                P,
                ToolInvocation(
                    command_id="wrong-verification",
                    tool=ref,
                    arguments_json=json.dumps(arguments),
                ),
            )
            assert refused.status == "rejected" and refused.data_json is None
        assert call("jira.transitions.read", resource_id="100")["complete"]
        assert not call("slack.thread.read", resource_id="C123", thread_ts="1.0")["complete"]
        assert call("slack.thread.read", resource_id="C123", thread_ts="1.0", cursor="next")[
            "complete"
        ]
        assert call("slack.channel.read", resource_id="C123")["native_id"] == "C123"
        assert call("slack.user.read", resource_id="U123")["native_id"] == "U123"
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
