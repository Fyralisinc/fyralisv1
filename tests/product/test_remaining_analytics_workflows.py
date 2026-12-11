"""Signed Ask teaches and runs five workflows on independently controlled ERP revisions."""

import asyncio
import json
from base64 import b64encode
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator
from psycopg_pool import ConnectionPool

from fyralis.app.jagadamba_analytics import ANALYTICS_RESOURCES, AnalyticsService
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.foundation import AccessLabel
from fyralis.providers import CodexCliConfig, CodexCliProvider
from tests.product.expense_audit_fixture import expense_controls, expense_rows
from tests.support.analytics_host import mount, signed_analytics_session
from tests.support.jagadamba_cash_forecast_fixtures import cash_rows
from tests.support.jagadamba_freight_audit_fixtures import freight_rows
from tests.support.jagadamba_profitability_fixtures import sample_rows
from tests.support.jagadamba_working_capital_fixtures import expected_total
from tests.support.jagadamba_working_capital_fixtures import rows as capital_rows

PLUGIN = "remaining-analytics-workflows-live"

TEACH = {
    "profitability": (
        "Teach a follow-up workflow called Review low contribution margin. Compare each dealer "
        "and product's contribution NPR per tonne with its approved target. Open below 90% of "
        "target and recover at or above 100%. Follow up two days after each logged contact."
    ),
    "working_capital": (
        "Teach a follow-up workflow called Reduce excess stock capital. Compare the closing NPR "
        "stock value per plant and SKU with its approved holding ceiling. Open above 110% of "
        "the ceiling and recover at or below 105%. Follow up two days after each logged contact."
    ),
    "cash_forecast": (
        "Teach a follow-up workflow called Review projected cash shortfalls. Compare the "
        "lowest projected cash balance for each account over the forecast horizon with its "
        "approved cash reserve. Open below 90% of reserve and recover at or above 100%. "
        "Follow up two days after each logged contact."
    ),
    "freight_audit": (
        "Teach a follow-up workflow called Verify unusually expensive freight. Compare net "
        "posted freight against the approved equivalent charges for the same carrier and "
        "route. Open above 110% of approved charges and recover at or below 105%. "
        "Follow up two days after each logged contact."
    ),
    "expense_audit": (
        "Teach a follow-up workflow called Resolve accounts payable exceptions. Use the "
        "expense exceptions to track duplicate invoices, excess posted payments, approval "
        "variance and unapplied credits. Keep the case open until matching accounting "
        "records verify resolution. Follow up one day after each logged contact."
    ),
}

PRESETS = {
    "profitability": "low_contribution_margin",
    "working_capital": "inventory_capital_exposure",
    "cash_forecast": "cash_reserve_shortfall",
    "freight_audit": "freight_rate_variance",
    "expense_audit": "expense_exceptions",
}

STAFF_NOTES = {
    "profitability": (
        "Record a follow-up update. Dealer A, CEM East. Sales says the rebate was temporary. "
        "I wrote tomorrow in the group but cost sheet is with Finance till Friday, so I'll check Friday."
    ),
    "working_capital": (
        "Record a follow-up update. P1 SKU A still high. Stores says part of it moved last week, "
        "no transfer slip yet. I'll check physical vs ledger the day after tomorrow."
    ),
    "cash_forecast": (
        "Record a follow-up update. A/NPR, the incoming money is only a dealer promise. "
        "Don't mark it received. I'll check the revised cash forecast Fri 4 Dec."
    ),
    "freight_audit": (
        "Record a follow-up update. C-A on PL1-DEPOT. Transporter says the credit note is on its way. "
        "I can chase Thursday, sorry, Friday after dispatch closes."
    ),
    "expense_audit": (
        "Record a follow-up update. Friday morning for the excess payment on A1, "
        "the NPR 130 paid against NPR 100. I'll look for the posted reversal."
    ),
}
CONTACT_NOTES = {
    "profitability": (
        "Log a follow-up. Dealer A CEM East. I spoke to Sales: they say the old rebate is off, "
        "but the sales export still needs checking. Move the next check to Saturday."
    ),
    "working_capital": (
        "Log a follow-up. Stores called about P1 SKU A yesterday. Photos show material shifted to the other bay. "
        "The ledger movement isn't posted. Keep checking per the usual schedule."
    ),
    "cash_forecast": (
        "Log a follow-up. Treasury says A/NPR should have enough after a dealer deposit, "
        "but they haven't sent a revised forecast. Check again Friday."
    ),
    "freight_audit": (
        "Log a follow-up. Spoke to C-A dispatch about PL1-DEPOT. They sent a screenshot of a draft credit "
        "last Friday. Nothing posted yet. Keep the normal follow-up interval."
    ),
    "expense_audit": (
        "Log a follow-up. Accounts said A1 is sorted, but what they sent is a bank screenshot. "
        "Keep open until the reversal posts. Recheck Friday, actually Sat 5 Dec."
    ),
}
AMBIGUOUS_EXPENSE_NOTE = (
    "Record a follow-up update. Accounts says they sorted the A1 excess payment on the phone. "
    "I haven't seen it in the ledger yet. I'll check when I'm back."
)
NEXT_DATES = {
    "profitability": "2026-12-05",
    "cash_forecast": "2026-12-04",
    "expense_audit": "2026-12-05",
}

_TITLES = {
    "profitability": "Review low contribution margin",
    "working_capital": "Reduce excess stock capital",
    "cash_forecast": "Review projected cash shortfalls",
    "freight_audit": "Verify unusually expensive freight",
    "expense_audit": "Resolve accounts payable exceptions",
}
_LOWER = {"open_below_pct": 90, "recover_at_pct": 100}
_UPPER = {"open_above_pct": 110, "recover_at_pct": 105}
_BANDS = {
    "profitability": _LOWER,
    "working_capital": _UPPER,
    "cash_forecast": _LOWER,
    "freight_audit": _UPPER,
    "expense_audit": None,
}


@dataclass(frozen=True)
class Export:
    rows: list[dict]
    totals: dict[str, str]
    cutoff: str


@dataclass(frozen=True)
class Scenario:
    subject: str
    initial: Export
    missing: Export
    recovery: Export
    correction: Export
    expense: bool = False


def _scenarios() -> dict[str, Scenario]:
    first = "2026-12-02T19:00:00+05:45"
    next_month = "2027-01-02T19:00:00+05:45"
    initial_profit = sample_rows()
    missing_profit = [row for row in sample_rows(month="2026-12") if row["dealer_id"] != "A"]
    initial_stock = capital_rows()
    initial_freight = freight_rows("2026-11-01")

    def stock(data, cutoff):
        return Export(data, expected_total(data), cutoff)

    def freight(data, total, cutoff):
        physical = [
            {key: value for key, value in row.items() if key != "source_row"} for row in data
        ]
        return Export(physical, {"NPR": str(total)}, cutoff)

    def expense(stage):
        data = expense_rows(stage)
        return Export(data, expense_controls(data), first)

    return {
        "profitability": Scenario(
            "A / CEM / EAST",
            Export(initial_profit, {"NPR": "12000"}, first),
            Export([*initial_profit, *missing_profit], {"NPR": "20000"}, next_month),
            Export(
                [*initial_profit, *sample_rows(100, month="2026-12")], {"NPR": "24000"}, next_month
            ),
            Export(
                [*initial_profit, *sample_rows(80, month="2026-12")], {"NPR": "24000"}, next_month
            ),
        ),
        "working_capital": Scenario(
            "P1|A",
            stock(initial_stock, first),
            stock(
                [*initial_stock, *capital_rows("2026-12-01", a_value="1050", include_a=False)],
                next_month,
            ),
            stock([*initial_stock, *capital_rows("2026-12-01", a_value="1050")], next_month),
            stock([*initial_stock, *capital_rows("2026-12-01", a_value="1250")], next_month),
        ),
        "cash_forecast": Scenario(
            "A/NPR",
            Export(cash_rows("2026-12-02"), {"NPR": "420"}, first),
            Export(
                cash_rows("2026-12-04", [("B", 95), ("C", 110)]),
                {"NPR": "280"},
                "2026-12-04T20:00:00+05:45",
            ),
            Export(
                cash_rows("2026-12-04", [("A", 100), ("B", 95), ("C", 110)]),
                {"NPR": "420"},
                "2026-12-04T20:00:00+05:45",
            ),
            Export(
                cash_rows("2026-12-04", [("A", 80), ("B", 95), ("C", 110)]),
                {"NPR": "420"},
                "2026-12-04T20:00:00+05:45",
            ),
        ),
        "freight_audit": Scenario(
            "C-A / PL1-DEPOT [NPR]",
            freight(initial_freight, 3270, first),
            freight(
                [
                    *initial_freight,
                    *freight_rows("2026-12-01", (103, 108, 104), approved_first=False),
                ],
                6420,
                next_month,
            ),
            freight([*initial_freight, *freight_rows("2026-12-01", credit=100)], 6440, next_month),
            freight([*initial_freight, *freight_rows("2026-12-01", credit=0)], 6540, next_month),
        ),
        "expense_audit": Scenario(
            "A1",
            expense("open"),
            expense("omitted"),
            expense("resolved"),
            expense("reopened"),
            True,
        ),
    }


@pytest.mark.parametrize("domain", tuple(TEACH))
def test_signed_ask_teaches_remaining_analytics_workflows(
    domain, tmp_path, postgres_database_url, pytestconfig
):
    scenario = _scenarios()[domain]
    now = datetime.fromisoformat(scenario.initial.cutoff)
    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)
    staff_note, contact_note = STAFF_NOTES[domain], CONTACT_NOTES[domain]

    def interpret(*, message, context):
        scope = context["follow_up"]
        assert scope["domain"] == domain
        if live is not None:
            return live.interpret(message=message, context=context)
        if message == TEACH[domain]:
            output = {
                "proposal": {
                    "operation": "teach",
                    "title": _TITLES[domain],
                    "preset": PRESETS[domain],
                    "evidence": "finding_resolved",
                    "follow_up_days": 1 if scenario.expense else 2,
                    "comparison_rule": _BANDS[domain],
                },
                "question": None,
            }
        elif message == AMBIGUOUS_EXPENSE_NOTE:
            assert domain == "expense_audit"
            output = {
                "choice": 3,
                "date": None,
                "amount": None,
                "question": "What date will you be back to check the ledger? Please provide it as YYYY-MM-DD.",
            }
        else:
            starting = message == staff_note
            assert starting or message == contact_note, message
            gate = "can_start" if starting else "can_log"
            candidates = [finding for finding in scope["findings"] if finding[gate]]
            wanted = scenario.subject
            indexes = [
                index
                for index, finding in enumerate(candidates, start=1)
                if wanted in finding["description"]
                and (not scenario.expense or finding["category"] == "payment_overrun")
            ]
            assert len(indexes) == 1, candidates
            output = {
                "choice": indexes[0],
                "date": "2026-12-04" if starting else NEXT_DATES.get(domain),
                "amount": None,
                "question": None,
            }

        def runner(command, _prompt, _workspace, _timeout):
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            validator = Draft202012Validator(schema)
            validator.validate(output)
            if message in {staff_note, contact_note}:
                assert not validator.is_valid({**output, "amount": "30"})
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
        operator = await signed_analytics_session(
            installation,
            tmp_path,
            "executive-1",
            interpret,
            analytics_service=service,
        )
        limited = await signed_analytics_session(
            installation,
            tmp_path,
            "limited",
            interpret,
            analytics_service=service,
        )
        serial = 0

        async def ask(text, thread, parent=None):
            nonlocal serial
            serial += 1
            reply, _ = await operator(
                "POST",
                "/api/ask",
                {
                    "thread_id": f"remaining-{domain}-{thread}",
                    "request_id": f"analytics-rehearsal-{serial}",
                    "question": text,
                    "message_text": text,
                    "analytics_context": {"domain": domain},
                    **({"parent_request_id": parent["conversation_id"]} if parent else {}),
                },
                status=(200, 202),
            )
            for _ in range(600):
                if reply["status"] not in {"pending", "running"}:
                    break
                await asyncio.sleep(0.2)
                reply, _ = await operator("GET", f"/api/ask/{reply['conversation_id']}")
            assert reply["status"] == "completed", (domain, text, reply)
            return reply

        async def upload(
            export, prior, *, actor=finance, status=201, tag="accepted", as_expected=True
        ):
            tag = f"{domain}-source-{prior}-{tag}"
            result, _ = await actor(
                "POST",
                f"/api/analytics/{domain}/import",
                {
                    "command_id": tag,
                    "expected_revision": prior,
                    "expected_rows": len(export.rows),
                    "content_base64": b64encode(write_table(export.rows, CSV)).decode(),
                    "media_type": CSV,
                    "as_of": export.cutoff,
                    "expected_total": export.totals if as_expected else None,
                },
                status=status,
            )
            return result

        root = f"/api/analytics/{domain}"

        async def preferences():
            return (await operator("GET", root + "/preferences"))[0]

        async def case():
            (tracked,) = [
                item["follow_up"] for item in (await preferences())["findings"] if item["follow_up"]
            ]
            return tracked

        await operator("GET", root, status=404)
        await limited("GET", root, status=403)
        await upload(scenario.initial, None, actor=operator, tag="denied", status=403)
        no_control = await upload(
            scenario.initial, None, status=422, tag="no-control", as_expected=False
        )
        assert "control" in no_control["detail"].lower(), (domain, no_control)
        initial = await upload(scenario.initial, None)
        admitted = (await operator("GET", root))[0]
        assert (
            admitted["snapshot"] == initial["snapshot"]
            and admitted["original"] == initial["original"]
        )
        assert not (await preferences())["follow_up_methods"]

        draft = await ask(TEACH[domain], "teach")
        assert draft["follow_up"]["phase"] == "draft", (domain, draft)
        intent = draft["follow_up"]["preview"]["intent"]
        assert intent["preset"] == PRESETS[domain]
        assert intent["evidence"] == "finding_resolved"
        assert intent["comparison_rule"] == _BANDS[domain]
        assert intent["follow_up_days"] == (1 if scenario.expense else 2)
        ready = draft
        if not scenario.expense:
            assert draft["follow_up"]["preview"]["validation_source"] == initial["snapshot"]
            early = await ask("Publish follow-up workflow", "teach", draft)
            assert early["follow_up"]["phase"] == "draft" and "Validate" in early["answer"]
            wrong = await ask("Validate follow-up rule recover hold recover", "teach", early)
            assert wrong["follow_up"]["phase"] == "draft", (domain, wrong)
            assert "calculates open" in wrong["answer"], (domain, wrong)
            assert not (await preferences())["follow_up_methods"]
            ready = await ask("Validate follow-up rule open hold recover", "teach", wrong)
            assert ready["follow_up"]["phase"] == "rule_validated", (domain, ready)
        published = await ask("Publish follow-up workflow", "teach", ready)
        assert published["follow_up"]["phase"] == "published", (domain, published)
        assert (await preferences())["follow_up_methods"][0]["preset"] == PRESETS[domain]

        clarification = None
        if domain == "expense_audit":
            clarification = await ask(AMBIGUOUS_EXPENSE_NOTE, "staff")
            assert "follow_up" not in clarification and "?" in clarification["answer"], (
                clarification
            )
            assert not (await preferences())["findings"]
        note = await ask(staff_note, "staff", clarification)
        assert note["follow_up"]["phase"] == "update_preview", (domain, note)
        assert note["follow_up"]["preview"]["intent"]["due_date"] == "2026-12-04"
        assert not (await preferences())["findings"]
        saved = await ask("Confirm follow-up update", "staff", note)
        assert saved["follow_up"]["phase"] == "saved", (domain, saved)
        started = await case()
        assert started["record"]["initial_note"] == staff_note
        assert started["record"]["next_follow_up"] == "2026-12-04" and not started["due"]
        contact = await ask(contact_note, "contact")
        assert contact["follow_up"]["phase"] == "update_preview", (domain, contact)
        logged = await ask("Confirm follow-up update", "contact", contact)
        assert logged["follow_up"]["phase"] == "saved", (domain, logged)
        progress = await case()
        record = progress["record"]
        assert progress["status"] == "open" and not progress["due"]
        assert record["last_note"] == contact_note
        next_due = (
            NEXT_DATES.get(domain)
            or (now.date() + timedelta(days=intent["follow_up_days"])).isoformat()
        )
        assert record["next_follow_up"] == next_due

        now = max(datetime.fromisoformat(scenario.missing.cutoff), now + timedelta(days=3))
        missing = await upload(scenario.missing, 1)
        assert missing["snapshot"]["logical_revision"] == 2
        waiting = await case()
        assert waiting["status"] == ("open" if scenario.expense else "checking_erp"), (
            domain,
            waiting,
        )
        assert waiting["due"] and waiting["source"] is None and not waiting["source_rows"]
        recovery = await upload(scenario.recovery, 2)
        closed = await case()
        assert closed["status"] == "resolved", (domain, closed)
        assert closed["source"] == recovery["original"] and not closed["due"]
        assert closed["source_rows"] and all(
            2 <= row <= len(scenario.recovery.rows) + 1 for row in closed["source_rows"]
        )
        await upload(scenario.correction, 3)
        reopened = await case()
        assert reopened["status"] == "open" and reopened["due"], (domain, reopened)
        assert reopened["record"] == closed["record"]
        if live is not None:
            live.save_witness(
                {
                    "domain": domain,
                    "draft": intent,
                    "clarification": clarification["answer"] if clarification else None,
                    "staff_preview": note["follow_up"]["preview"],
                    "follow_up_preview": contact["follow_up"]["preview"],
                    "started": started,
                    "logged": progress,
                    "waiting": waiting,
                    "recovered": closed,
                    "reopened": reopened,
                }
            )
        assert installation.model_calls == 0

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(pool.connection, tmp_path, clock=SimpleNamespace(now=lambda: now))
        installation.access["importer"][domain] = "import"
        installation.access["executive-1"][domain] = "read"
        readers = {
            policy.principal
            for name, policy, _ in installation.roles
            if name in {"importer", "executive-1"}
        }
        resource = ANALYTICS_RESOURCES[domain]
        directory = tmp_path / resource
        directory.mkdir(exist_ok=True)
        workspaces = {resource: (directory, AccessLabel(tenant_id=installation.issuer.tenant_id))}
        artifacts = WorkArtifactService(
            workspaces,
            authorize=lambda principal, resource: principal in readers and resource in workspaces,
        )
        service = AnalyticsService(
            artifacts,
            can_import=lambda principal, selected: (
                principal == installation.issuer and selected == domain
            ),
            clock=lambda: now,
        )
        asyncio.run(journey())
