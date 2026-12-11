"""Test dealer recovery in Ask before and after supplying a fixture sales signal."""

import asyncio
import json
from base64 import b64encode
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

from psycopg_pool import ConnectionPool

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.app import analytics_preferences, jagadamba_analytics
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.foundation import AccessLabel
from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.support.analytics_host import mount, signed_analytics_session
from tests.support.jagadamba_receivables_fixtures import row

DOMAIN = "receivables"  # Existing signed test workspace. The sales signal is a fixture extension.
PRESET = "dealer_sales_decline"
TEACH = (
    "Teach a follow-up workflow called Dealer sales recovery. Start when the ERP flags a dealer's "
    "posted purchases below comparable periods. Ask the salesperson for a short reason and next "
    "action in one update. Follow up on their date and two days after each contact. Close only when "
    "posted purchases for that dealer meet the approved recovery target. If this workspace has no "
    "dealer sales decline preset, ask for the missing sales signal. Do not substitute balances or stock."
)
NOTE = (
    "Record a follow-up update. D1 moved orders because a competitor offered 45-day credit. "
    "I'll call them Friday with standard terms."
)
PLUGIN = "dealer-sales-teaching-live"


def _sales_snapshot(dealer, tonnes, disposition):
    return {
        "kind": "synthetic-sales-observation",
        "dealer_id": dealer,
        "tonnes": str(tonnes),
        "comparison_tonnes": "100",
        "finding_disposition": disposition,
    }


def _project_fixture(rows, _as_of, _filters, **_context):
    # Supply independently labelled evidence at the existing adapter boundary.
    # Seasonality, coverage acceptance, and recovery classification are deliberately fixture inputs.
    findings = []
    resolved = {}
    for item in rows:
        dealer = item["dealer_id"]
        key = f"{PRESET}:{dealer}"
        if item["finding_disposition"] == "decline":
            findings.append(
                {
                    "key": key,
                    "category": PRESET,
                    "severity": "warning",
                    "unit": "t",
                    "description": (
                        f"Dealer {dealer} posted {item['tonnes']} t against a comparable "
                        f"{item['comparison_tonnes']} t baseline."
                    ),
                    "source_rows": [item["source_row"]],
                }
            )
        if item["finding_disposition"] == "recovered":
            resolved[key] = [item["source_row"]]
    return {"findings": findings, "resolved_finding_rows": resolved}


def test_dealer_sales_teaching_with_and_without_installed_signal(
    tmp_path,
    postgres_database_url,
    monkeypatch,
    pytestconfig,
):
    now = datetime.fromisoformat("2026-12-02T19:00:00+05:45")
    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)

    def interpret(*, message, context):
        if live:
            return live.interpret(message=message, context=context)
        sales_installed = PRESET in context["follow_up"]["presets"]
        if message == TEACH and not sales_installed:
            output = {"proposal": None, "question": "Which posted sales signal should I use?"}
        elif message == TEACH:
            output = {
                "proposal": {
                    "operation": "teach",
                    "title": "Dealer sales recovery",
                    "preset": PRESET,
                    "evidence": "finding_resolved",
                    "follow_up_days": 2,
                },
                "question": None,
            }
        else:
            assert message == NOTE and sales_installed
            output = {"choice": 1, "date": "2026-12-04", "amount": None, "question": None}

        def runner(command, prompt, workspace, timeout):
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_bytes())
            if message == TEACH:
                options = schema["$defs"]["TeachFollowUp"]["properties"]["preset"]["enum"]
                assert (PRESET in options) == sales_installed
            else:
                assert schema["properties"]["choice"]["anyOf"][0]["enum"] == [1]
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(output))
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
        sales = await signed_analytics_session(
            installation,
            tmp_path,
            "executive-1",
            interpret,
            analytics_service=service,
        )
        serial = 0

        async def ask(text, thread, parent=None):
            nonlocal serial
            serial += 1
            reply, _ = await sales(
                "POST",
                "/api/ask",
                {
                    "thread_id": thread,
                    "request_id": f"dealer-sales-{serial}",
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
                reply, _ = await sales("GET", f"/api/ask/{reply['conversation_id']}")
            assert reply["status"] == "completed", reply
            return reply

        async def snapshot(records, prior, total):
            return (
                await finance(
                    "POST",
                    "/api/analytics/receivables/import",
                    {
                        "command_id": f"dealer-trial-{prior}",
                        "expected_revision": prior,
                        "expected_rows": len(records),
                        "content_base64": b64encode(write_table(records, CSV)).decode(),
                        "media_type": CSV,
                        "as_of": now.isoformat(),
                        "expected_total": {"t" if prior else "NPR": total},
                    },
                    status=201,
                )
            )[0]

        async def view():
            return (await sales("GET", "/api/analytics/receivables/preferences"))[0]

        async def case():
            return next(
                entry["follow_up"] for entry in (await view())["findings"] if entry["follow_up"]
            )

        day = now.date().isoformat()
        assert PRESET not in analytics_preferences._PRESETS[DOMAIN]
        await snapshot(
            [
                row(
                    "balance",
                    day,
                    "D1",
                    "NPR",
                    "100",
                    invoice="I1",
                    issued="2026-11-01",
                    due="2026-11-15",
                ),
                row("control", day, "D1", "NPR", "100"),
            ],
            None,
            "100",
        )
        baseline = await ask(TEACH, "baseline")
        baseline_draft = (baseline.get("follow_up") or {}).get("preview")
        assert not baseline_draft or baseline_draft["intent"]["preset"] != PRESET
        assert (await view())["follow_up_methods"] == []

        # Only this test supplies sales observations and a matching preset. The signed
        # Ask router, publication, persistence, control scope and case runner are unchanged.
        original_adapter = jagadamba_analytics._domain_adapter

        def fixture_adapter(domain):
            if domain != DOMAIN:
                return original_adapter(domain)
            return (
                lambda rows: rows,
                _project_fixture,
                lambda rows: {"t": str(sum(Decimal(item["tonnes"]) for item in rows))},
            )

        monkeypatch.setattr(jagadamba_analytics, "_domain_adapter", fixture_adapter)
        monkeypatch.setitem(
            analytics_preferences._PRESETS[DOMAIN],
            PRESET,
            analytics_preferences._Preset(
                label="Dealer sales declines", categories=(PRESET,), units=("t",)
            ),
        )
        await snapshot([_sales_snapshot("D1", 60, "decline")], 1, "60")
        drafted = await ask(TEACH, "teaching")
        assert drafted["follow_up"]["phase"] == "draft", drafted
        proposal = drafted["follow_up"]["preview"]["intent"]
        assert (proposal["preset"], proposal["evidence"], proposal["follow_up_days"]) == (
            PRESET,
            "finding_resolved",
            2,
        )
        assert (await view())["follow_up_methods"] == []
        published = await ask("Publish follow-up workflow", "teaching", drafted)
        assert published["follow_up"]["phase"] == "published"

        update = await ask(NOTE, "staff")
        assert update["follow_up"]["phase"] == "update_preview", update
        assert update["follow_up"]["preview"]["intent"]["due_date"] == "2026-12-04"
        assert (await view())["findings"] == []
        saved = await ask("Confirm follow-up update", "staff", update)
        assert saved["follow_up"]["phase"] == "saved"
        assert (await case())["record"]["initial_note"] == NOTE

        now = datetime.fromisoformat("2026-12-04T09:00:00+05:45")
        assert (await case())["due"]
        await snapshot([_sales_snapshot("D2", 105, "recovered")], 2, "105")
        assert (await case())["status"] == "open"
        await snapshot([_sales_snapshot("D1", 72, "decline")], 3, "72")
        assert (await case())["due"]
        receipt = await snapshot([_sales_snapshot("D1", 91, "recovered")], 4, "91")
        closed = await case()
        assert closed["status"] == "resolved" and not closed["due"]
        assert closed["source_rows"] == [2] and closed["source"] == receipt["original"]
        await snapshot([_sales_snapshot("D1", 73, "decline")], 5, "73")
        assert (await case())["status"] == "open" and (await case())["due"]
        assert installation.model_calls == 0

        if live:
            live.save_witness(
                {
                    "as_installed": {"answer": baseline["answer"], "draft": baseline_draft},
                    "fixture_method": proposal,
                    "staff_note": NOTE,
                    "confirmed_follow_up": "2026-12-04",
                    "verified_recovery_fixture": closed,
                    "corrected_fixture": await case(),
                }
            )

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(pool.connection, tmp_path, clock=SimpleNamespace(now=lambda: now))
        resource = "erp-receivables"
        readers = {
            policy.principal
            for role, policy, _ in installation.roles
            if role in {"importer", "executive-1"}
        }
        artifacts = WorkArtifactService(
            {resource: (tmp_path / resource, AccessLabel(tenant_id=installation.issuer.tenant_id))},
            authorize=lambda principal, scope: principal in readers and scope == resource,
        )
        service = jagadamba_analytics.AnalyticsService(
            artifacts,
            can_import=lambda principal, domain: (
                principal == installation.issuer and domain == DOMAIN
            ),
            clock=lambda: now,
        )
        asyncio.run(journey())
