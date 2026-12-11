"""Teach the shared comparison engine over controlled procurement exports."""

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

DOMAIN = "procurement"
PRESET = "landed_price_variance"
PLUGIN = "taught-procurement-rules-live"
TEACH = (
    "Teach a follow-up workflow called Review supplier price increases. Compare weighted landed "
    "cost per tonne for the same supplier, plant, material and grade with the same completed "
    "month last year. Open when the cost is more than 10% above baseline. Close when it is "
    "at most 5% above baseline. Between those thresholds keep the previous state. Follow up "
    "two days after each logged contact."
)
NOTE = (
    "Record a follow-up update. Supplier SUP-A says freight went up. "
    "I'll ask them for the delivery breakdown on Friday."
)
MODEL_MESSAGES = {TEACH: DOMAIN, NOTE: DOMAIN}


def landed_month(supplier, period, price, *, freight_basis="4"):
    shipment = f"{supplier}-{period}"
    standard = {
        "plant_id": "P1",
        "shipment_id": shipment,
        "currency": "NPR",
        "fx_rate_to_npr": "",
        "posted_at": f"{period}-12T10:00:00+05:45",
    }
    purchases = [
        {
            **standard,
            "record_type": "purchase",
            "row_id": shipment + "-" + str(index),
            "supplier_id": supplier,
            "material_id": "CEMENT",
            "grade": "G1",
            "quantity": quantity,
            "unit": unit,
            "amount": str(cost),
            "recoverable_credit": "",
            "allocation_tonnes": "",
        }
        for index, (quantity, unit, cost) in enumerate(
            [
                ("1", "t", price - 130),
                ("3000", "kg", 3 * (price - 90)),
            ],
            start=1,
        )
    ]
    return [
        *purchases,
        {
            **standard,
            "record_type": "freight",
            "row_id": shipment + "-freight",
            "amount": "400",
            "allocation_tonnes": freight_basis,
            "supplier_id": "",
            "material_id": "",
            "grade": "",
            "quantity": "",
            "unit": "",
            "recoverable_credit": "",
        },
    ]


def test_signed_ask_teaches_and_runs_procurement_price_variance(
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
                    "title": "Review supplier price increases",
                    "preset": PRESET,
                    "evidence": "finding_resolved",
                    "follow_up_days": 2,
                    "comparison_rule": {"open_above_pct": 110, "recover_at_pct": 105},
                },
                "question": None,
            }
        else:
            assert message == NOTE
            output = {"choice": 1, "date": "2026-12-04", "amount": None, "question": None}

        def runner(command, _prompt, _workspace, _timeout):
            schema = Path(command[command.index("--output-schema") + 1])
            Draft202012Validator(json.loads(schema.read_text())).validate(output)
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
        buyer = await signed_analytics_session(
            installation,
            tmp_path,
            "executive-1",
            interpret,
            analytics_service=service,
        )
        serial = 0
        root = "/api/analytics/procurement"

        async def ask(text, thread, parent=None):
            nonlocal serial
            serial += 1
            reply, _ = await buyer(
                "POST",
                "/api/ask",
                {
                    "thread_id": thread,
                    "request_id": f"taught-prices-{serial}",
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
                reply, _ = await buyer("GET", f"/api/ask/{reply['conversation_id']}")
            assert reply["status"] == "completed", reply
            return reply

        async def upload(rows, prior, total=None, *, tag="", status=201):
            result, _ = await finance(
                "POST",
                root + "/import",
                {
                    "command_id": f"purchase-postings-{prior}-{tag}",
                    "expected_revision": prior,
                    "expected_rows": len(rows),
                    "content_base64": b64encode(write_table(rows, CSV)).decode(),
                    "media_type": CSV,
                    "as_of": now.isoformat(),
                    "expected_total": None if total is None else str(total),
                },
                status=status,
            )
            return result

        async def preferences():
            return (await buyer("GET", root + "/preferences"))[0]

        async def case():
            return next(
                item["follow_up"] for item in (await preferences())["findings"] if item["follow_up"]
            )

        rows = [
            entry
            for supplier, price in (
                ("SUP-A", 1150),
                ("SUP-B", 1100),
                ("SUP-C", 1080),
                ("SUP-D", 1050),
            )
            for entry in (
                *landed_month(supplier, "2025-11", 1000),
                *landed_month(supplier, "2026-11", price),
            )
        ]
        assert (
            "control total"
            in (await upload(rows, None, 30319, tag="wrong-control", status=422))["detail"]
        )
        first = await upload(rows, None, 30320)
        report = (await buyer("GET", root))[0]
        prices = {
            item["supplier_id"]: item["unit_cost_npr_per_t"]
            for item in report["data"]["rows"]
            if item["month"] == "2026-11"
        }
        assert prices == {
            "SUP-A": "1150.00",
            "SUP-B": "1100.00",
            "SUP-C": "1080.00",
            "SUP-D": "1050.00",
        }

        draft = await ask(TEACH, "price-rule")
        assert draft["follow_up"]["phase"] == "draft", draft
        intent = draft["follow_up"]["preview"]["intent"]
        assert intent["comparison_rule"] == {"open_above_pct": 110, "recover_at_pct": 105}
        assert draft["follow_up"]["preview"]["validation_source"] == first["snapshot"]
        wrong = await ask("Validate follow-up rule open open hold recover", "price-rule", draft)
        assert "SUP-B / P1 / CEMENT / G1 calculates hold" in wrong["answer"]
        assert not (await preferences())["follow_up_methods"]
        validated = await ask("Validate follow-up rule open hold hold recover", "price-rule", wrong)
        assert validated["follow_up"]["phase"] == "rule_validated"
        published = await ask("Publish follow-up workflow", "price-rule", validated)
        assert published["follow_up"]["phase"] == "published"
        findings = (await preferences())["comparison_findings"]
        assert len(findings) == 1 and findings[0]["comparison_subject"].startswith("SUP-A /")
        assert len(findings[0]["source_rows"]) == 6
        assert findings[0]["snapshot_revision"] == first["snapshot"]["logical_revision"]

        draft_note = await ask(NOTE, "buyer-note")
        assert draft_note["follow_up"]["phase"] == "update_preview", draft_note
        assert draft_note["follow_up"]["preview"]["intent"]["due_date"] == "2026-12-04"
        saved = await ask("Confirm follow-up update", "buyer-note", draft_note)
        assert saved["follow_up"]["phase"] == "saved"
        assert (await case())["record"]["initial_note"] == NOTE
        now = datetime.fromisoformat("2027-01-04T12:00:00+05:45")
        common = [
            *rows,
            *landed_month("SUP-A", "2025-12", 1000),
            *landed_month("SUP-B", "2025-12", 1000),
            *landed_month("SUP-B", "2026-12", 1000),
        ]

        # An approved-looking 1000/t price with invalid freight coverage cannot close a case.
        await upload(
            [*common, *landed_month("SUP-A", "2026-12", 1000, freight_basis="3")], 1, 44720
        )
        waiting = await case()
        assert waiting["status"] == "checking_erp" and waiting["due"] and waiting["source"] is None
        await upload([*common, *landed_month("SUP-A", "2026-12", 1080)], 2, 45040)
        assert (await case())["status"] == "open"
        valid_recovery = [*common, *landed_month("SUP-A", "2026-12", 1050)]
        accepted = await upload(valid_recovery, 3, 44920)
        closed = await case()
        assert closed["status"] == "resolved" and closed["source"] == accepted["original"]
        assert len(closed["source_rows"]) == 6 and not closed["due"]
        await upload([*common, *landed_month("SUP-A", "2026-12", 1070)], 4, 45000)
        reopened = await case()
        assert reopened["status"] == "open" and reopened["due"]
        old = await upload(valid_recovery, 5, 44920, tag="obsolete", status=422)
        assert "superseded" in old["detail"]

        if live:
            live.save_witness(
                {
                    "draft": intent,
                    "validated_examples": validated["follow_up"]["preview"]["validation"],
                    "staff_update": NOTE,
                    "follow_up": "2026-12-04",
                    "invalid_freight": waiting,
                    "recovered": closed,
                    "reopened": reopened,
                }
            )

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(pool.connection, tmp_path, clock=SimpleNamespace(now=lambda: now))
        resource = "erp-procurement"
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
