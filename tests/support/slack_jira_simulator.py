"""Stateful loopback company, never a company-account adapter or semantic oracle."""

import json
import threading
from contextlib import contextmanager
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


def adf(text):
    return {
        "type": "doc",
        "version": 1,
        "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}],
    }


def plaintext(value):
    if isinstance(value, dict):
        return value.get("text", "") + "".join(plaintext(v) for v in value.get("content", []))
    return ""


@contextmanager
def company(directory, *, existing_issue=None, timestamp_seconds=1794000000):
    state = {
        "calls": [],
        "writes": [],
        "messages": {},
        "comments": {},
        "comment_properties": {},
        "lose_readback": False,
        "readback_fault_used": False,
        "drop_next_comment_response": False,
        "hide_next_comment_property": False,
        "users": {
            "UMINAR": {
                "id": "UMINAR",
                "name": "mina.reyes",
                "real_name": "Mina Reyes",
                "deleted": False,
                "is_bot": False,
                "profile": {"email": "mina.reyes@cedar.example", "title": "Operations"},
            },
            "UMINAS": {
                "id": "UMINAS",
                "name": "mina.shah",
                "real_name": "Mina Shah",
                "deleted": False,
                "is_bot": False,
                "profile": {"email": "mina.shah@cedar.example", "title": "Security"},
            },
        },
        "issues": {
            "100": {
                "id": "100",
                "key": "OPS-100",
                "fields": {
                    "project": {"id": "55"},
                    "issuetype": {"id": "9"},
                    "issuelinks": [],
                    "summary": "Webhook redelivery duplicates ledger entries",
                    "description": adf(
                        "Known issue. Investigating absent event-id deduplication. "
                        "No fix or release approval recorded."
                    ),
                    "status": {"name": "Open"},
                },
            }
        },
    }

    if existing_issue is not None:
        assert existing_issue["id"] == "100"
        state["issues"]["100"] = deepcopy(existing_issue)

    def save():
        (directory / "company-state.json").write_text(json.dumps(state, indent=2))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, payload, status=200):
            save()
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parts = urlsplit(self.path)
            q = {k: v[0] for k, v in parse_qs(parts.query).items()}
            state["calls"].append(["GET", parts.path, q])
            path = parts.path
            if path == "/api/users.info":
                return self.reply({"ok": True, "user": state["users"][q["user"]]})
            if path == "/api/conversations.info":
                return self.reply(
                    {
                        "ok": True,
                        "channel": {"id": q["channel"], "is_im": True, "user": q["channel"][1:]},
                    }
                )
            if path == "/api/conversations.members":
                return self.reply(
                    {
                        "ok": True,
                        "members": ["UACTOR", q["channel"][1:]],
                        "response_metadata": {"next_cursor": ""},
                    }
                )
            if path in {"/api/conversations.history", "/api/conversations.replies"}:
                messages = [m for m in state["messages"].values() if m["channel"] == q["channel"]]
                for key, op in (("oldest", lambda a, b: a >= b), ("latest", lambda a, b: a <= b)):
                    if q.get(key):
                        messages = [m for m in messages if op(m["ts"], q[key])]
                if q.get("ts"):
                    messages = [m for m in messages if m.get("thread_ts", m["ts"]) == q["ts"]]
                return self.reply(
                    {
                        "ok": True,
                        "messages": messages,
                        "has_more": False,
                        "response_metadata": {"next_cursor": ""},
                    }
                )
            if path == "/rest/api/3/search/jql":
                assert q["jql"].startswith("project = 55 AND text ~ ")
                term = json.loads(q["jql"].split("text ~ ", 1)[1]).lower()
                terms = term.replace('"', "").split()
                issues = [
                    i
                    for i in state["issues"].values()
                    if any(
                        t
                        in (
                            i["fields"]["summary"] + " " + plaintext(i["fields"].get("description"))
                        ).lower()
                        for t in terms
                    )
                ]
                return self.reply({"issues": issues, "isLast": True})
            if path.startswith("/rest/api/3/comment/"):
                parts = path.removeprefix("/rest/api/3/comment/").split("/")
                if len(parts) == 3 and parts[1] == "properties":
                    if state["hide_next_comment_property"]:
                        state["hide_next_comment_property"] = False
                        return self.reply({}, 404)
                    value = state["comment_properties"].get(parts[0], {}).get(parts[2])
                    if value is not None:
                        return self.reply({"key": parts[2], "value": value})
                return self.reply({}, 404)
            if path.startswith("/rest/api/3/issue/"):
                tail = path.split("/issue/")[1].split("/")
                issue = state["issues"].get(tail[0])
                if issue is None:
                    return self.reply({}, 404)
                if len(tail) == 1:
                    if (
                        state["lose_readback"]
                        and not state["readback_fault_used"]
                        and tail[0] != "100"
                    ):
                        state["readback_fault_used"] = True
                        return self.reply({}, 503)
                    return self.reply(issue)
                if tail[1] == "comment":
                    comments = state["comments"].get(tail[0], [])
                    if len(tail) == 3:
                        value = next((c for c in comments if c["id"] == tail[2]), None)
                        return self.reply(value or {}, 200 if value is not None else 404)
                    start = int(q.get("startAt", "0"))
                    size = int(q.get("maxResults", "100"))
                    return self.reply(
                        {
                            "comments": comments[start : start + size],
                            "startAt": start,
                            "maxResults": size,
                            "total": len(comments),
                        }
                    )
            return self.reply({}, 404)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state["calls"].append(["POST", self.path, body])
            state["writes"].append([self.path, body])
            if self.path == "/api/conversations.open":
                return self.reply(
                    {
                        "ok": True,
                        "channel": {
                            "id": "D" + body["users"],
                            "is_im": True,
                            "user": body["users"],
                        },
                    }
                )
            if self.path == "/api/chat.postMessage":
                timestamp = (
                    timestamp_seconds() if callable(timestamp_seconds) else timestamp_seconds
                )
                ts = str(timestamp) + "." + str(len(state["messages"]) + 1).zfill(6)
                state["messages"][ts] = {"ts": ts, "user": "UACTOR", **body}
                return self.reply({"ok": True, "channel": body["channel"], "ts": ts})
            if self.path == "/rest/api/3/issue":
                native = str(200 + len(state["issues"]))
                state["issues"][native] = {
                    "id": native,
                    "key": "OPS-" + native,
                    "fields": body["fields"],
                }
                return self.reply({"id": native, "key": "OPS-" + native}, 201)
            if self.path == "/rest/api/3/issue/100/comment":
                comments = state["comments"].setdefault("100", [])
                value = {"id": str(800 + len(comments)), "body": body["body"]}
                comments.append(value)
                state["comment_properties"][value["id"]] = {
                    property["key"]: property["value"] for property in body.get("properties", [])
                }
                if state["drop_next_comment_response"]:
                    state["drop_next_comment_response"] = False
                    self.close_connection = True
                    save()
                    return
                return self.reply(value, 201)
            return self.reply({}, 404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    save()
    try:
        yield state, f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        save()
