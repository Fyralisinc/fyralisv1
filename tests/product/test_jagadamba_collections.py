"""A signed collections operator can record a promise, follow up, and verify ERP cash."""

import asyncio
import json
from base64 import b64encode
from datetime import datetime
from types import SimpleNamespace

from pydantic import SecretStr

from fyralis.app.collection_promises import PromiseReading
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.product import ProductGoalBrowserHttpApp
from scripts.serve_company_preview import preview_host
from tests.product.test_local_preview_session import ORIGIN
from tests.support.analytics_host import mount
from tests.support.jagadamba_receivables_fixtures import row

ROOT = "/api/analytics/receivables"
NOTE = "Spoke to the dealer. He said he'll send eighty rupees tomorrow after lunch."
PLUGIN = "jagadamba-collections-model"


def test_signed_receivables_promise_to_posted_payment(tmp_path, connection_factory, pytestconfig):
    domain = "receivables"
    now = datetime.fromisoformat("2026-12-01T13:00:00+05:45")
    installation = mount(connection_factory, tmp_path, clock=SimpleNamespace(now=lambda: now))

    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)
    calls = []

    def interpret(*, note, currency, today):
        calls.append((note, currency, today.isoformat()))
        if live:
            return live.interpret(note=note, currency=currency, today=today)
        return PromiseReading(amount="80", due_date=datetime(2026, 12, 2).date(), question=None)

    installation.work.workflow_authoring_model = SimpleNamespace(
        interpret_collection_promise=interpret,
    )

    def session(role):
        _, policy, runtime = next(item for item in installation.roles if item[0] == role)
        secret = SecretStr(f"isolated-synthetic-collections-fixture-{role}")
        bearer = "Bearer " + secret.get_secret_value()
        app = preview_host(
            ProductGoalBrowserHttpApp(
                runtime,
                policy=policy,
                bearer_secret=secret,
                origin=ORIGIN,
                secure_cookie=False,
                require_session_context=True,
                analytics_access=installation.access[role],
            ),
            tmp_path,
            analytics_writes=True,
        )
        headers = [(b"origin", ORIGIN.encode()), (b"authorization", bearer.encode())]

        def request(method, route, body=None, *, status=200):
            events = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(body).encode()}

            async def send(event):
                events.append(event)

            asyncio.run(
                app(
                    {
                        "type": "http",
                        "method": method,
                        "path": route,
                        "headers": headers,
                        "query_string": b"",
                    },
                    receive,
                    send,
                )
            )
            assert events[0]["status"] == status, events[1]["body"]
            return json.loads(events[1]["body"]), dict(events[0]["headers"])

        session_data, cookie = request("POST", "/api/session", status=201)
        headers.pop()
        headers.extend(
            [
                (b"cookie", cookie[b"set-cookie"].split(b";", 1)[0]),
                (b"x-fyralis-csrf", session_data["csrf_token"].encode()),
                (b"x-fyralis-session-context", session_data["session_context"].encode()),
            ]
        )
        return request

    finance, sales = session("importer"), session("executive-1")
    prefs = ROOT + "/preferences"

    def export(revision, balance, *, payments=(), day_controls=(), status=201):
        day = now.date().isoformat()
        rows = [
            row(
                "balance",
                day,
                "D1",
                "NPR",
                str(balance),
                invoice="I1",
                issued="2026-11-01",
                due="2026-11-15",
            ),
            row("control", day, "D1", "NPR", str(balance)),
        ]
        rows.extend(
            dict(
                row(
                    "allocation",
                    posted[:10],
                    "D1",
                    "NPR",
                    amount,
                    invoice=invoice,
                    allocation=allocation,
                ),
                posted_at=posted if "T" in posted else "",
            )
            for invoice, allocation, amount, posted in payments
        )
        rows += [row("payment_control", day, "D1", "NPR", amount) for day, amount in day_controls]
        rows = [{"posted_at": "", **entry} for entry in rows]
        body = {
            "command_id": f"erp-{revision}-{balance}-{status}",
            "content_base64": b64encode(write_table(rows, CSV)).decode(),
            "expected_rows": len(rows),
            "as_of": now.isoformat(),
            "media_type": CSV,
            "expected_total": {"NPR": str(balance)},
            "expected_revision": revision,
        }
        finance("POST", ROOT + "/import", body, status=status)

    export(None, 100)
    result, _ = sales("GET", ROOT)
    finding_id = result["findings"][0]["finding_id"]
    preview = ROOT + "/promise-preview"
    sales("POST", preview, {"finding_id": "absent", "note": NOTE}, status=403)
    proposal, _ = sales("POST", preview, {"finding_id": finding_id, "note": NOTE})
    assert proposal == {"amount": "80", "due_date": "2026-12-02", "question": None}
    assert calls == [(NOTE, "NPR", "2026-12-01")]
    assert installation.model_calls == 0
    empty, _ = sales("GET", prefs)
    assert empty["revision"] == 0 and empty["findings"] == []
    promise = {
        "operation": "promise",
        "command_id": "promise-1",
        "expected_revision": 0,
        "snapshot_revision": 1,
        "finding_id": finding_id,
        "note": NOTE,
        "amount": proposal["amount"],
        "due_date": proposal["due_date"],
    }
    sales("POST", prefs, dict(promise, amount="800"), status=422)
    registered, _ = sales("POST", prefs, promise)
    assert sales("POST", prefs, promise)[0] == registered

    def current():
        return sales("GET", prefs)[0]["findings"][0]["collection"]

    assert current()["state"] == "awaiting_payment"
    assert current()["verified_amount"] == "0"
    now = datetime.fromisoformat("2026-12-03T09:00:00+05:45")
    assert current()["follow_up_due"]
    assert current()["state"] == "checking_erp"
    followup = {
        "operation": "collection_follow_up",
        "command_id": "contact-1",
        "expected_revision": 1,
        "finding_id": finding_id,
        "note": "Called, Finance is checking the bank feed.",
    }
    after_contact, _ = sales("POST", prefs, followup)
    assert after_contact["findings"][0]["collection"]["next_follow_up"] == "2026-12-04"
    assert not current()["follow_up_due"]

    export(1, 0)  # Balances can be cleared through a non-cash correction.
    assert current()["state"] == "checking_erp"
    assert current()["verified_amount"] == "0"

    old = ("I1", "old", "30", "2026-12-01T12:00:00+05:45")
    early = ("I1", "first", "25", "2026-12-01T14:00:00+05:45")
    other = ("I2", "unrelated", "500", "2026-12-02")
    unverified = ("I1", "pending", "40", "2026-12-03")
    payments = (old, early, other, unverified)
    controls = (("2026-12-01", "55"), ("2026-12-02", "500"))
    export(2, 0, payments=payments, day_controls=(("2026-12-01", "54"),), status=422)
    export(2, 0, payments=payments, day_controls=controls)
    assert current()["state"] == "part_paid"
    assert current()["verified_amount"] == "25"
    assert current()["source_rows"] == [5, 8]
    now = datetime.fromisoformat("2026-12-04T09:00:00+05:45")
    assert current()["follow_up_due"]
    final_payment = ("I1", "remainder", "55", "2026-12-04")
    export(
        3, 0, payments=(*payments, final_payment), day_controls=(*controls, ("2026-12-04", "55"))
    )
    paid = current()
    assert paid["state"] == "paid" and paid["verified_amount"] == "80"
    assert not paid["follow_up_due"]
    assert paid["snapshot_revision"] == 4

    # Finance's corrected export removes a reversed allocation.
    export(4, 55, payments=payments, day_controls=(*controls, ("2026-12-04", "0")))
    assert current()["state"] == "part_paid" and current()["follow_up_due"]
    assert finance("GET", prefs)[0]["findings"] == []
    assert session("executive-1")("GET", prefs)[0]["findings"][0]["collection"] == current()
    installation.set_access("executive-1", domain, granted=False)
    sales("GET", prefs, status=403)
    sales("POST", preview, {"finding_id": finding_id, "note": NOTE}, status=403)
