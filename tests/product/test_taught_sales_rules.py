"""Teach exact numerical rules in signed Ask and run them from posted sales exports."""

import asyncio
import json
from base64 import b64encode
from datetime import datetime
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

from jsonschema import Draft202012Validator
from psycopg_pool import ConnectionPool

from fyralis.app.jagadamba_analytics import AnalyticsService
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.foundation import AccessLabel
from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.support.analytics_host import mount, signed_analytics_session

DOMAIN = "sales"
PRESET = "dealer_sales_decline"
PLUGIN = "taught-sales-rules-live"
TEACH = (
    "Teach a follow-up workflow called Dealer sales recovery. Compare net posted tonnes for each "
    "dealer with the same completed month last year. Open a case when sales are more than 25% "
    "below baseline. Close when they reach at least 90% of baseline. In between keep the previous "
    "state. Follow up two days after each logged contact."
)
NOTE = (
    "Record a follow-up update. Dealer D1 moved orders because a competitor offered 45-day credit. "
    "I'll call them Friday with standard terms."
)
CONTACT = "Log a follow-up. I called Dealer D1. The dealer will check next month's orders."
MODEL_MESSAGES = {TEACH: DOMAIN, NOTE: DOMAIN, CONTACT: DOMAIN}


def month(dealer, period, net, returned=0):
    posts = []
    if net + returned:
        posts.append(
            {
                "kind": "sale",
                "dealer_id": dealer,
                "date": f"{period}-12",
                "tonnes": str(net + returned),
                "posting_id": f"S-{period}",
                "posting_count": "",
            }
        )
    if returned:
        posts.append(
            {
                "kind": "return",
                "dealer_id": dealer,
                "date": f"{period}-17",
                "tonnes": str(returned),
                "posting_id": f"R-{period}",
                "posting_count": "",
            }
        )
    return [
        *posts,
        {
            "kind": "control",
            "dealer_id": dealer,
            "date": f"{period}-01",
            "tonnes": str(net),
            "posting_id": "",
            "posting_count": str(len(posts)),
        },
    ]


def test_signed_ask_teaches_validates_and_runs_sales_rule(
    tmp_path, postgres_database_url, pytestconfig
):
    now = datetime.fromisoformat("2026-12-02T19:00:00+05:45")
    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)

    def interpret(*, message, context):
        if live:
            return live.interpret(message=message, context=context)
        if message == TEACH:
            output = {
                "proposal": {
                    "operation": "teach",
                    "title": "Dealer sales recovery",
                    "preset": PRESET,
                    "evidence": "finding_resolved",
                    "follow_up_days": 2,
                    "comparison_rule": {"open_below_pct": 75, "recover_at_pct": 90},
                },
                "question": None,
            }
        else:
            assert message in {NOTE, CONTACT}
            output = {
                "choice": 1,
                "date": "2026-12-04" if message == NOTE else None,
                "amount": None,
                "question": None,
            }

        def runner(command, _prompt, _workspace, _timeout):
            schema = Path(command[command.index("--output-schema") + 1])
            Draft202012Validator(json.loads(schema.read_text())).validate(output)
            path = Path(command[command.index("--output-last-message") + 1])
            path.write_text(json.dumps(output))
            return CompletedProcess(command, 0, "", "")

        return CodexCliProvider(CodexCliConfig(), runner=runner).interpret_ask_turn(
            message=message,
            context=context,
        )

    async def journey():
        nonlocal now
        finance = await signed_analytics_session(
            installation,
            tmp_path,
            "importer",
            interpret,
            analytics_service=service,
        )
        reader = await signed_analytics_session(
            installation,
            tmp_path,
            "executive-1",
            interpret,
            analytics_service=service,
        )
        serial = 0
        root = "/api/analytics/sales"

        async def ask(text, thread, parent=None):
            nonlocal serial
            serial += 1
            reply, _ = await reader(
                "POST",
                "/api/ask",
                {
                    "thread_id": thread,
                    "request_id": f"taught-sales-{serial}",
                    "question": text,
                    "message_text": text,
                    "analytics_context": {"domain": DOMAIN},
                    **({"parent_request_id": parent["conversation_id"]} if parent else {}),
                },
            )
            for _ in range(600):
                if reply["status"] not in {"pending", "running"}:
                    break
                await asyncio.sleep(0.2)
                reply, _ = await reader("GET", f"/api/ask/{reply['conversation_id']}")
            assert reply["status"] == "completed", reply
            return reply

        async def upload(rows, prior, total, *, tag="", status=201, actor=None):
            caller = actor or finance
            result, _ = await caller(
                "POST",
                root + "/import",
                {
                    "command_id": f"posted-sales-{prior}-{tag}",
                    "expected_revision": prior,
                    "expected_rows": len(rows),
                    "content_base64": b64encode(write_table(rows, CSV)).decode(),
                    "media_type": CSV,
                    "as_of": now.isoformat(),
                    "expected_total": {"t": str(total)},
                },
                status=status,
            )
            return result

        async def preferences():
            return (await reader("GET", root + "/preferences"))[0]

        async def case():
            settings = (await preferences())["findings"]
            return next(item["follow_up"] for item in settings if item["follow_up"])

        posted = []
        for dealer, tonnage in (("D1", 60), ("D2", 75), ("D3", 89), ("D4", 90)):
            posted.extend(month(dealer, "2025-11", 100))
            posted.extend(month(dealer, "2026-11", tonnage, returned=7 if dealer == "D1" else 0))
        wrong = [
            {**entry, "posting_count": "1"}
            if entry["kind"] == "control"
            and entry["dealer_id"] == "D1"
            and entry["date"] == "2026-11-01"
            else entry
            for entry in posted
        ]
        assert "count" in (await upload(wrong, None, 714, tag="wrong-count", status=422))["detail"]
        await upload(posted, None, 714, tag="read-only", status=403, actor=reader)
        first = await upload(posted, None, 714)
        view = (await reader("GET", root))[0]
        assert [
            (item["dealer_id"], item["net_t"], item["prior_year_t"])
            for item in view["data"]["rows"]
        ] == [
            ("D1", "60", "100"),
            ("D2", "75", "100"),
            ("D3", "89", "100"),
            ("D4", "90", "100"),
        ]
        assert not (await preferences())["comparison_findings"]

        draft = await ask(TEACH, "teach-sales")
        assert draft["follow_up"]["phase"] == "draft", draft
        intent = draft["follow_up"]["preview"]["intent"]
        assert intent["comparison_rule"] == {"open_below_pct": 75, "recover_at_pct": 90}
        assert draft["follow_up"]["preview"]["validation_source"] == first["snapshot"]
        early = await ask("Publish follow-up workflow", "teach-sales", draft)
        assert early["follow_up"]["phase"] == "draft" and "Validate" in early["answer"]
        assert not (await preferences())["follow_up_methods"]
        wrong_examples = await ask(
            "Validate follow-up rule open open hold recover", "teach-sales", early
        )
        assert (
            "D2 calculates hold" in wrong_examples["answer"]
            and not wrong_examples["follow_up"]["preview"]["validation"]
        )
        good_examples = await ask(
            "Validate follow-up rule open hold hold recover", "teach-sales", wrong_examples
        )
        assert good_examples["follow_up"]["phase"] == "rule_validated", good_examples
        published = await ask("Publish follow-up workflow", "teach-sales", good_examples)
        assert published["follow_up"]["phase"] == "published"
        findings = (await preferences())["comparison_findings"]
        assert len(findings) == 1 and findings[0]["comparison_subject"] == "D1"
        candidate = findings[0]
        assert candidate["source"] == first["original"] and len(candidate["source_rows"]) == 5

        proposal = await ask(NOTE, "dealer-note")
        assert proposal["follow_up"]["phase"] == "update_preview", proposal
        assert proposal["follow_up"]["preview"]["intent"]["due_date"] == "2026-12-04"
        assert (await preferences())["findings"] == []
        await ask("Confirm follow-up update", "dealer-note", proposal)
        assert (await case())["record"]["initial_note"] == NOTE

        now = datetime.fromisoformat("2026-12-04T12:00:00+05:45")
        assert (await case())["due"]
        contact = await ask(CONTACT, "dealer-contact")
        assert contact["follow_up"]["phase"] == "update_preview", contact
        await ask("Confirm follow-up update", "dealer-contact", contact)
        assert (await case())["record"]["next_follow_up"] == "2026-12-06"

        now = datetime.fromisoformat("2027-01-04T12:00:00+05:45")
        common = [
            *posted,
            *month("D1", "2025-12", 100),
            *month("D2", "2025-12", 100),
            *month("D2", "2026-12", 108),
        ]
        await upload(common, 1, 1022)
        waiting = await case()
        assert waiting["status"] == "checking_erp" and waiting["due"] and waiting["source"] is None
        await upload([*common, *month("D1", "2026-12", 88)], 2, 1110)
        assert (await case())["status"] == "open"
        closed_export = await upload([*common, *month("D1", "2026-12", 90)], 3, 1112)
        closed = await case()
        assert closed["status"] == "resolved" and not closed["due"]
        assert closed["source"] == closed_export["original"] and len(closed["source_rows"]) == 4
        await upload([*common, *month("D1", "2026-12", 89)], 4, 1111)
        reopened = await case()
        assert reopened["status"] == "open" and reopened["due"]
        assert reopened["record"]["definition"]["comparison_rule"] == intent["comparison_rule"]
        old = await upload(
            [*common, *month("D1", "2026-12", 90)], 5, 1112, tag="obsolete", status=422
        )
        assert "superseded" in old["detail"]
        assert (await case()) == reopened

        if live:
            live.save_witness(
                {
                    "draft": intent,
                    "validation": good_examples["follow_up"]["preview"]["validation"],
                    "staff_note": NOTE,
                    "next_contact": "2026-12-06",
                    "recovered": closed,
                    "reopened_on_correction": reopened,
                }
            )

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(pool.connection, tmp_path, clock=SimpleNamespace(now=lambda: now))
        resource = "erp-sales"
        readers = {
            policy.principal
            for role, policy, _ in installation.roles
            if role in {"importer", "executive-1"}
        }
        artifacts = WorkArtifactService(
            {resource: (tmp_path / resource, AccessLabel(tenant_id=installation.issuer.tenant_id))},
            authorize=lambda principal, scope: principal in readers and scope == resource,
        )
        service = AnalyticsService(
            artifacts,
            can_import=lambda principal, domain: (
                principal == installation.issuer and domain == DOMAIN
            ),
            clock=lambda: now,
        )
        asyncio.run(journey())
