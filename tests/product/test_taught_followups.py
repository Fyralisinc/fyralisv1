"""Teach and run two follow-up methods through the same signed Ask and ERP paths."""

import asyncio
import json
from base64 import b64encode
from datetime import datetime
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

from fyralis.connectors.operations.local_formats import CSV, read_table, write_table
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.ask_turn import (
    ask_turn_schema,
    follow_up_draft_schema,
    requested_follow_up_draft,
)
from tests.support.analytics_fixtures import FIXTURES
from tests.support.analytics_host import mount, signed_analytics_session
from tests.support.jagadamba_receivables_fixtures import row

TEACH_CASH = (
    "Teach a follow-up workflow called Collect dealer promises. For an overdue invoice capture "
    "the dealer's promised amount and date, remind me on that date and again two days after "
    "each contact. Close it only once Finance posts the promised cash to that exact invoice."
)
TEACH_TRANSFER = (
    "Teach a follow-up workflow called Chase overdue transfers. Record the warehouse's expected "
    "arrival, follow up on that date and one day after each contact until ERP resolves the overdue transfer."
)
CASH_NOTE = "Record a follow-up update. For invoice I1, the dealer promised eighty rupees tomorrow."
TRANSFER_NOTE = (
    "Record a follow-up update. The warehouse says transfer TR-LATE-1 should arrive tomorrow."
)
CASH_CONTACT = "Log a follow-up. I called about invoice I1. The dealer is waiting on the bank."
TRANSFER_CONTACT = (
    "Log a follow-up. I called the warehouse about TR-LATE-1. There is still no update."
)
MODEL_MESSAGES = {
    TEACH_CASH: "receivables",
    CASH_NOTE: "receivables",
    CASH_CONTACT: "receivables",
    TEACH_TRANSFER: "inventory",
    TRANSFER_NOTE: "inventory",
    TRANSFER_CONTACT: "inventory",
}
PLUGIN = "taught-followups-live"


def test_signed_ask_teaches_two_followup_methods(tmp_path, connection_factory, pytestconfig):
    now = datetime.fromisoformat("2026-12-02T19:00:00+05:45")
    installation = mount(connection_factory, tmp_path, clock=SimpleNamespace(now=lambda: now))
    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)

    def interpret(*, message, context):
        if live:
            return live.interpret(message=message, context=context)
        assert context["follow_up"]["domain"] in {"receivables", "inventory"}
        operation = requested_follow_up_draft(message)
        assert operation is not None
        scope = context["follow_up"]
        if message in {TEACH_CASH, TEACH_TRANSFER}:
            schema = ask_turn_schema(context)
            assert "StartFollowUp" not in schema["$defs"] and "LogFollowUp" not in schema["$defs"]
            definition = {
                "operation": "teach",
                "title": "Collect dealer promises"
                if message == TEACH_CASH
                else "Chase overdue transfers",
                "preset": "overdue_receivable" if message == TEACH_CASH else "overdue_transfer",
                "evidence": "posted_cash" if message == TEACH_CASH else "finding_resolved",
                "follow_up_days": 2 if message == TEACH_CASH else 1,
            }
            expected = {"proposal": definition, "question": None}
        else:
            _, choices = follow_up_draft_schema(operation, scope)
            target = "Invoice I1 " if message in {CASH_NOTE, CASH_CONTACT} else "TR-LATE-1"
            selected = next(i for i, item in enumerate(choices, 1) if target in item["description"])
            expected = {
                "choice": selected,
                "date": "2026-12-03" if operation == "start" else None,
                "amount": "80" if message == CASH_NOTE else None,
                "question": None,
            }

        def runner(command, prompt, workspace, timeout):
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_bytes())
            if operation == "teach":
                assert set(schema["$defs"]) == {
                    "TeachFollowUp",
                    "ComparisonRule",
                    "UpperComparisonRule",
                }
            else:
                assert "finding_id" not in prompt
                assert expected["choice"] in schema["properties"]["choice"]["anyOf"][0]["enum"]
            Path(command[command.index("--output-last-message") + 1]).write_text(
                json.dumps(expected)
            )
            return CompletedProcess(command, 0, "", "")

        return CodexCliProvider(CodexCliConfig(), runner=runner).interpret_ask_turn(
            message=message,
            context=context,
        )

    async def journey():
        nonlocal now
        finance = await signed_analytics_session(installation, tmp_path, "importer", interpret)
        sales = await signed_analytics_session(installation, tmp_path, "executive-1", interpret)

        async def export(domain, rows, revision, *, at=None, tag="", total=None, status=201):
            path = f"/api/analytics/{domain}/import"
            await finance(
                "POST",
                path,
                {
                    "command_id": f"{domain}-{revision}-{tag}",
                    "expected_revision": revision,
                    "expected_rows": len(rows),
                    "content_base64": b64encode(write_table(rows, CSV)).decode(),
                    "media_type": CSV,
                    "as_of": at or now.isoformat(),
                    "expected_total": total,
                },
                status=status,
            )

        async def cash(revision, balance, *, paid=(), checked=(), status=201, tag=""):
            d = now.date().isoformat()
            rows = [
                row(
                    "balance",
                    d,
                    "D1",
                    "NPR",
                    str(balance),
                    invoice="I1",
                    issued="2026-11-01",
                    due="2026-11-15",
                ),
                row("control", d, "D1", "NPR", str(balance)),
            ]
            rows += [
                row("allocation", day, "D1", "NPR", str(amount), invoice=invoice, allocation=ref)
                for invoice, ref, amount, day in paid
            ]
            rows += [
                row("payment_control", day, "D1", "NPR", str(amount)) for day, amount in checked
            ]
            await export(
                "receivables", rows, revision, total={"NPR": str(balance)}, status=status, tag=tag
            )

        async def preferences(domain, client=None):
            return (await (client or sales)("GET", f"/api/analytics/{domain}/preferences"))[0]

        async def ask(domain, thread, text, parent=None, *, client=None, replay=None):
            client = client or sales
            body = replay or {
                "thread_id": thread,
                "request_id": f"ask-{len(messages)}",
                "message_text": text,
                "question": text,
                "analytics_context": {"domain": domain},
                **({"parent_request_id": parent["conversation_id"]} if parent else {}),
            }
            if not replay:
                messages.append(body)
            reply, _ = await client("POST", "/api/ask", body, status=(200, 202))
            for _ in range(600):
                if reply["status"] not in {"pending", "running"}:
                    break
                await asyncio.sleep(0.2)
                reply, _ = await client(
                    "GET", f"/api/ask/{reply['conversation_id']}", status=(200, 202)
                )
            assert reply["status"] == "completed", reply
            return reply

        messages = []
        await cash(None, 100)
        inventory_old = read_table((FIXTURES / "inventory-stale.csv").read_bytes(), CSV)
        await export("inventory", inventory_old, None, at="2026-12-02T10:30:00Z")

        for domain, teaching, preset, evidence, days in (
            ("receivables", TEACH_CASH, "overdue_receivable", "posted_cash", 2),
            ("inventory", TEACH_TRANSFER, "overdue_transfer", "finding_resolved", 1),
        ):
            draft = await ask(domain, domain + "-teach", teaching)
            assert draft["follow_up"]["phase"] == "draft", draft
            intent = draft["follow_up"]["preview"]["intent"]
            assert (intent["preset"], intent["evidence"], intent["follow_up_days"]) == (
                preset,
                evidence,
                days,
            )
            assert (await preferences(domain))["follow_up_methods"] == []
            denied = await ask(domain, domain + "-other", "Publish follow-up workflow")
            assert denied["follow_up"]["phase"] == "needs_correction"
            published = await ask(domain, domain + "-teach", "Publish follow-up workflow", draft)
            assert published["follow_up"]["phase"] == "published"
            assert (await preferences(domain))["follow_up_methods"][0]["follow_up_days"] == days

        for domain, update in (("receivables", CASH_NOTE), ("inventory", TRANSFER_NOTE)):
            draft = await ask(domain, domain + "-case", update)
            assert draft["follow_up"]["phase"] == "update_preview", draft
            intent = draft["follow_up"]["preview"]["intent"]
            assert intent["due_date"] == "2026-12-03"
            if domain == "receivables":
                assert intent["amount"] == "80"
            assert (await preferences(domain))["findings"] == []
            saved = await ask(domain, domain + "-case", "Confirm follow-up update", draft)
            assert saved["follow_up"]["phase"] == "saved"
            assert await ask(domain, domain + "-case", "unused", replay=messages[-1]) == saved

        async def tracked(domain):
            return (await preferences(domain))["findings"][0]["follow_up"]

        now = datetime.fromisoformat("2026-12-04T09:00:00+05:45")
        for domain, note, next_date in (
            ("receivables", CASH_CONTACT, "2026-12-06"),
            ("inventory", TRANSFER_CONTACT, "2026-12-05"),
        ):
            assert (await tracked(domain))["due"]
            status = await ask(domain, domain + "-due", "Show follow-up cases")
            assert "Follow-up due" in status["answer"]
            logged = await ask(domain, domain + "-contact", note)
            assert logged["follow_up"]["phase"] == "update_preview", logged
            confirmed = await ask(domain, domain + "-contact", "Confirm follow-up update", logged)
            assert confirmed["follow_up"]["phase"] == "saved"
            state = await tracked(domain)
            assert state["record"]["next_follow_up"] == next_date and not state["due"]

        await cash(1, 0)
        assert (await tracked("receivables"))["status"] == "checking_erp"
        prior = (("I1", "receipt-1", 25, "2026-12-03"), ("I2", "other", 500, "2026-12-03"))
        controls = (("2026-12-03", 525),)
        await cash(2, 0, paid=prior, checked=(("2026-12-03", 524),), status=422, tag="wrong-total")
        await cash(2, 0, paid=prior, checked=controls)
        part = await tracked("receivables")
        assert part["status"] == "part_paid" and part["verified_amount"] == "25"
        await cash(
            3,
            0,
            paid=(*prior, ("I1", "receipt-2", 55, "2026-12-04")),
            checked=(*controls, ("2026-12-04", 55)),
        )
        paid = await tracked("receivables")
        assert paid["status"] == "paid" and paid["verified_amount"] == "80" and paid["source_rows"]

        await export("inventory", inventory_old[:-1], 1, at="2026-12-02T11:00:00Z")
        assert (await tracked("inventory"))["status"] == "open"
        inventory_fresh = read_table((FIXTURES / "inventory.csv").read_bytes(), CSV)
        await export("inventory", inventory_fresh, 2, at="2026-12-02T12:00:00Z")
        closed = await tracked("inventory")
        assert closed["status"] == "resolved" and closed["source_rows"] == [22, 23]

        now = datetime.fromisoformat("2026-12-06T09:00:00+05:45")
        await cash(4, 55, paid=prior, checked=(*controls, ("2026-12-04", 0)))
        reopened = await signed_analytics_session(installation, tmp_path, "executive-1", interpret)
        check = await ask(
            "receivables", "receivables-reopen", "Show follow-up cases", client=reopened
        )
        assert "Partly paid" in check["answer"] and "Follow-up due" in check["answer"]
        assert (await preferences("inventory", reopened))["findings"][0]["follow_up"] == closed
        assert (await preferences("receivables", finance))["follow_up_methods"] == []
        installation.set_access("executive-1", "receivables", granted=False)
        await reopened("GET", "/api/analytics/receivables/preferences", status=403)
        assert installation.model_calls == 0

    asyncio.run(journey())
