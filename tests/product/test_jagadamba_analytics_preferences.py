"""Exercise durable personal analytics preferences through the signed product routes."""

import asyncio
import csv
import io
import json
from base64 import b64encode

from pydantic import SecretStr

from fyralis.product import ProductGoalBrowserHttpApp
from scripts.serve_company_preview import preview_host
from tests.support.analytics_fixtures import FIXTURES
from tests.support.analytics_host import mount


def test_signed_analytics_watch_and_finding_followup(connection_factory, tmp_path):
    installation = mount(connection_factory, tmp_path)
    origin = "http://127.0.0.1:5219"
    bearer = "synthetic-jagadamba-preference-session"
    domain = "/api/analytics/inventory"
    preferences = domain + "/preferences"

    def signed(role):
        policy, runtime = next(
            (policy, runtime) for name, policy, runtime in installation.roles if name == role
        )
        app = preview_host(
            ProductGoalBrowserHttpApp(
                runtime,
                bearer_secret=SecretStr(bearer),
                policy=policy,
                origin=origin,
                secure_cookie=False,
                require_session_context=True,
                analytics_access=installation.access[role],
            ),
            tmp_path,
            analytics_writes=True,
        )

        def request(method, path, payload=None, *, csrf=True):
            messages = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(payload).encode()}

            async def send(message):
                messages.append(message)

            asyncio.run(
                app(
                    {
                        "type": "http",
                        "method": method,
                        "path": path,
                        "headers": headers + (csrf_headers if csrf else []),
                        "query_string": b"",
                    },
                    receive,
                    send,
                )
            )
            return (
                messages[0]["status"],
                dict(messages[0]["headers"]),
                json.loads(messages[1]["body"]),
            )

        headers = [(b"origin", origin.encode())]
        csrf_headers = [(b"authorization", f"Bearer {bearer}".encode())]
        status, issued, session = request("POST", "/api/session")
        assert status == 201
        headers.extend(
            (
                (b"cookie", issued[b"set-cookie"].split(b";", 1)[0]),
                (b"x-fyralis-session-context", session["session_context"].encode()),
            )
        )
        csrf_headers = [(b"x-fyralis-csrf", session["csrf_token"].encode())]
        return request

    executive = signed("executive-1")
    assert executive("GET", preferences)[2]["revision"] == 0
    importer = signed("importer")
    body = (FIXTURES / "inventory.csv").read_bytes()
    assert (
        importer(
            "POST",
            domain + "/import",
            {
                "command_id": "record-the-complete-inventory",
                "content_base64": b64encode(body).decode(),
                "media_type": "text/csv",
                "expected_rows": sum(1 for _ in csv.DictReader(io.StringIO(body.decode()))),
                "as_of": "2026-12-02T12:00:00Z",
            },
        )[0]
        == 201
    )
    findings = executive("GET", domain)[2]["findings"]
    overdue = next(finding for finding in findings if finding["category"] == "overdue_transfer")
    finding = overdue["finding_id"]
    assert overdue["unit"] == "t"
    watch = {
        "command_id": "track-heavy-transfers",
        "expected_revision": 0,
        "operation": "watch",
        "preset": "overdue_transfer",
        "threshold": "5",
        "unit": "t",
    }
    assert executive("POST", preferences, watch, csrf=False)[0] == 403
    status, _, tracked = executive("POST", preferences, watch)
    assert status == 200 and tracked["revision"] == 1
    assert finding in tracked["watchlist"][0]["matching_findings"]

    note = {
        "command_id": "note-for-transfer",
        "expected_revision": 0,
        "operation": "note",
        "finding_id": finding,
        "note": "Waiting for the receiving dock to confirm.",
    }
    status, _, conflict = executive("POST", preferences, note)
    assert status == 409 and conflict["error"] == "analytics_preference_changed"
    assert executive("GET", preferences)[2]["revision"] == 1
    note["expected_revision"] = 1
    assert executive("POST", preferences, note)[2]["revision"] == 2
    assert executive("POST", preferences, note)[2]["revision"] == 2

    reopened = signed("executive-1")
    reminder = {
        "command_id": "review-unconfirmed-transfer",
        "expected_revision": 2,
        "operation": "remind",
        "finding_id": finding,
        "at": "2020-01-01T00:00:00Z",
    }
    _, _, followed = reopened("POST", preferences, reminder)
    assert followed["findings"][0]["note"] == note["note"]
    assert followed["findings"][0]["due"]
    assert importer("GET", preferences)[2]["findings"] == []
    assert signed("foreign")("GET", preferences)[0] == 403
    installation.set_access("executive-1", "inventory", granted=False)
    assert reopened("GET", preferences)[0] == 403
    assert reopened("POST", preferences, reminder)[0] == 403
    installation.set_access("executive-1", "inventory", granted=True)
    assert reopened("GET", preferences)[2] == followed
    assert installation.model_calls == 0
