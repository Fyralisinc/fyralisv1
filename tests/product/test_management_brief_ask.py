"""Teach a management brief in signed Ask and investigate one exact native finding."""

import asyncio
import json
from base64 import b64encode
from datetime import datetime
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

from jsonschema import Draft202012Validator

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.ask_turn import follow_up_draft_schema, requested_follow_up_draft
from tests.support.analytics_fixtures import FIXTURES
from tests.support.analytics_host import mount, signed_analytics_session

TEACH = (
    "Teach a management briefing for inventory and procurement. "
    "Show no more than eight open findings and put the newest findings first."
)
DOMAINS = ("inventory", "procurement")
PLUGIN = "management-brief-live"
REVIEW = "0123456789abcdef" * 2
POLICY = {"domains": list(DOMAINS), "max_items": 8, "priority": "recent"}
ASK = "/api/ask"
MANAGEMENT = f"{ASK}/management"
TEACH_TRANSFER = (
    "Teach a follow-up workflow called Chase overdue transfers. "
    "Follow up one day after each contact until ERP resolves the overdue transfer."
)
AMBIGUOUS_TRANSFER_NOTE = (
    "Record a follow-up update. Warehouse says TR-LATE-1 was unloaded. "
    "I'll check for the signed slip when they're back."
)
TRANSFER_NOTE = "For TR-LATE-1, set a follow-up for the signed slip on Friday. Thursday won't work."
TRANSFER_CONTACT = (
    "Log a follow-up. Driver sent a cropped photo for TR-LATE-1 and says it is in. "
    "Warehouse still hasn't posted anything. Check Friday morning."
)
FIRST = "2026-12-02T10:30:00Z"
OMISSION = "2026-12-04T11:00:00Z"
RECEIVED = "2026-12-04T12:00:00Z"


def _scripted_provider(response, *, check=lambda _schema, _prompt: None):
    def runner(command, prompt, workspace, timeout):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_bytes())
        check(schema, prompt)
        Draft202012Validator(schema).validate(response)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        return CompletedProcess(command, 0, "", "")

    return CodexCliProvider(CodexCliConfig(), runner=runner)


def test_signed_ask_management_reports_and_hands_off_exact_finding(
    tmp_path,
    connection_factory,
    pytestconfig,
):
    assert requested_follow_up_draft("For TR-LATE-1, should I schedule a follow-up?") is None
    now = datetime.fromisoformat(FIRST)
    installation = mount(connection_factory, tmp_path, clock=SimpleNamespace(now=lambda: now))
    installation.access["executive-1"] = dict.fromkeys(DOMAINS, "read")
    live = pytestconfig.pluginmanager.get_plugin(PLUGIN)
    drafts = []
    actions = []

    def management_interpreter(*, message, domains):
        drafts.append((message, domains))
        assert (message, domains) == (TEACH, DOMAINS)
        if live is not None:
            return live.draft_management_brief(message=message, domains=domains)

        def check(schema, prompt):
            assert schema["properties"]["domains"]["items"]["enum"] == list(DOMAINS)
            assert json.loads(prompt.splitlines()[-1]) == {
                "instruction": TEACH,
                "authorized_domains": list(DOMAINS),
            }

        return _scripted_provider(POLICY, check=check).draft_management_brief(
            message=message,
            domains=domains,
        )

    def follow_up_interpreter(*, message, context):
        actions.append(message)
        scope = context["follow_up"]
        if live is not None:
            return live.interpret(message=message, context=context)
        if message == TEACH_TRANSFER:
            result = {
                "proposal": {
                    "operation": "teach",
                    "title": "Chase overdue transfers",
                    "preset": "overdue_transfer",
                    "evidence": "finding_resolved",
                    "follow_up_days": 1,
                    "comparison_rule": None,
                },
                "question": None,
            }
        elif message == AMBIGUOUS_TRANSFER_NOTE:
            result = {
                "choice": 1,
                "date": None,
                "amount": None,
                "question": "What date should I use for checking the signed slip?",
            }
        elif message == TRANSFER_CONTACT:
            result = {"choice": 1, "date": "2026-12-04", "amount": None, "question": None}
        else:
            assert message == TRANSFER_NOTE
            _, choices = follow_up_draft_schema("start", scope)
            assert len(choices) == 1 and "TR-LATE-1" in choices[0]["description"]
            result = {"choice": 1, "date": "2026-12-04", "amount": None, "question": None}

            def check(schema, prompt):
                assert schema["properties"]["amount"] == {"type": "null"}
                assert schema["properties"]["choice"]["anyOf"][0]["enum"] == [1]
                assert choices[0]["finding_id"] not in prompt

            return _scripted_provider(result, check=check).interpret_ask_turn(
                message=message, context=context
            )
        return _scripted_provider(result).interpret_ask_turn(message=message, context=context)

    async def case():
        nonlocal now
        finance = await signed_analytics_session(
            installation, tmp_path, "importer", follow_up_interpreter
        )
        manager = await signed_analytics_session(
            installation,
            tmp_path,
            "executive-1",
            follow_up_interpreter,
            management_interpreter=management_interpreter,
        )
        limited = await signed_analytics_session(
            installation,
            tmp_path,
            "limited",
            follow_up_interpreter,
            management_interpreter=management_interpreter,
        )

        async def inventory(content, as_of, revision):
            nonlocal now
            now = datetime.fromisoformat(as_of)
            return (
                await finance(
                    "POST",
                    "/api/analytics/inventory/import",
                    {
                        "command_id": f"management-inventory-{revision}",
                        "expected_revision": revision,
                        "expected_rows": len(content.splitlines()) - 1,
                        "content_base64": b64encode(content).decode(),
                        "media_type": "text/csv",
                        "as_of": as_of,
                    },
                    status=201,
                )
            )[0]

        serial = 0

        async def ask(analytics_context, thread, text, parent=None):
            nonlocal serial
            serial += 1
            reply, _ = await manager(
                "POST",
                ASK,
                {
                    "thread_id": thread,
                    "request_id": f"management-ask-{serial}",
                    "message_text": text,
                    "question": text,
                    "analytics_context": analytics_context,
                    **({"parent_request_id": parent["conversation_id"]} if parent else {}),
                },
            )
            for _ in range(600):
                if reply["status"] not in {"pending", "running"}:
                    break
                await asyncio.sleep(0.2)
                reply, _ = await manager("GET", f"{ASK}/{reply['conversation_id']}")
            assert reply["status"] == "completed", reply
            return reply

        empty, _ = await manager("GET", MANAGEMENT)
        assert empty["revision"] == 0
        assert {source["status"] for source in empty["brief"]["sources"]} == {"missing"}
        await manager(
            "POST",
            MANAGEMENT,
            {
                "action": "investigate",
                "domain": "inventory",
                "finding_id": "from-a-missing-workspace",
                "snapshot_revision": 1,
            },
            status=422,
        )

        original = (FIXTURES / "inventory-stale.csv").read_bytes()
        first = await inventory(original, FIRST, None)
        scope = {"domain": "inventory"}
        follow_up_draft = await ask(scope, "inventory-teaching", TEACH_TRANSFER)
        assert follow_up_draft["follow_up"]["phase"] == "draft"
        published = await ask(
            scope, "inventory-teaching", "Publish follow-up workflow", follow_up_draft
        )
        assert published["follow_up"]["phase"] == "published"

        draft_command = {"action": "draft", "review_id": REVIEW, "message": TEACH}
        approval = {"action": "publish", "review_id": REVIEW}
        draft, _ = await manager("POST", MANAGEMENT, draft_command)
        taught = draft["policy"]
        assert set(taught["domains"]) == set(DOMAINS)
        assert (taught["max_items"], taught["priority"]) == (8, "recent")
        assert draft == {"review_id": REVIEW, "policy": taught, "based_on": 0, "published": False}
        assert (await manager("POST", MANAGEMENT, draft_command))[0] == draft
        assert (await manager("GET", MANAGEMENT))[0]["revision"] == 0
        await manager("POST", MANAGEMENT, {**approval, "review_id": "f" * 32}, status=404)
        await limited("POST", MANAGEMENT, approval, status=404)
        await manager(
            "POST", MANAGEMENT, {**draft_command, "message": "Use a different rule."}, status=409
        )
        briefing, _ = await manager("POST", MANAGEMENT, approval)
        assert briefing["revision"] == 1 and briefing["brief"]["policy"] == taught
        assert (await manager("POST", MANAGEMENT, approval))[0] == briefing
        assert {source["domain"]: source["status"] for source in briefing["brief"]["sources"]} == {
            "inventory": "current",
            "procurement": "missing",
        }

        item = next(
            entry for entry in briefing["brief"]["findings"] if "TR-LATE-1" in entry["description"]
        )
        assert (
            item["can_follow_up"]
            and item["source_rows"] == [22]
            and item["source"] == first["original"]
        )
        investigate = {
            "action": "investigate",
            **{key: item[key] for key in ("domain", "finding_id", "snapshot_revision")},
        }
        handoff, _ = await manager("POST", MANAGEMENT, investigate)
        assert handoff["action"] == "start_follow_up"
        assert handoff["source_rows"] == [22] and handoff["source"] == first["original"]
        exact = {
            "domain": handoff["domain"],
            "finding_id": handoff["finding_id"],
            "revision": handoff["snapshot_revision"],
        }
        clarification = await ask(exact, "inventory-investigation", AMBIGUOUS_TRANSFER_NOTE)
        assert "follow_up" not in clarification and "?" in clarification["answer"], clarification
        empty_cases, _ = await manager("GET", "/api/analytics/inventory/preferences")
        assert not empty_cases["findings"]
        planned = await ask(exact, "inventory-investigation", TRANSFER_NOTE, clarification)
        assert planned["follow_up"]["phase"] == "update_preview"
        assert planned["follow_up"]["finding_id"] == item["finding_id"]
        assert planned["follow_up"]["preview"]["snapshot_revision"] == exact["revision"]
        assert planned["follow_up"]["preview"]["intent"]["due_date"] == "2026-12-04"
        saved = await ask(exact, "inventory-investigation", "Confirm follow-up update", planned)
        assert saved["follow_up"]["phase"] == "saved"
        follow_up, _ = await manager("GET", "/api/analytics/inventory/preferences")
        selected = next(
            row for row in follow_up["findings"] if row["finding_id"] == item["finding_id"]
        )
        assert selected["follow_up"]["status"] == "open"
        assert selected["follow_up"]["record"]["initial_note"] == TRANSFER_NOTE
        pending = await ask(exact, "inventory-investigation", TRANSFER_CONTACT, saved)
        assert pending["follow_up"]["phase"] == "update_preview", pending
        assert pending["follow_up"]["preview"]["intent"]["next_follow_up"] == "2026-12-04"
        logged = await ask(exact, "inventory-investigation", "Confirm follow-up update", pending)
        assert logged["follow_up"]["phase"] == "saved"
        logged_view, _ = await manager("GET", "/api/analytics/inventory/preferences")
        logged_case = next(
            row["follow_up"]
            for row in logged_view["findings"]
            if row["finding_id"] == item["finding_id"]
        )
        assert logged_case["status"] == "open" and not logged_case["due"]
        assert logged_case["record"]["last_note"] == TRANSFER_CONTACT

        omitted = b"\n".join(original.splitlines()[:-1]) + b"\n"
        after_omission = await inventory(omitted, OMISSION, exact["revision"])
        await manager("POST", MANAGEMENT, investigate, status=422)
        stale = await ask(exact, "inventory-old-investigation", TRANSFER_NOTE)
        assert stale["follow_up"]["phase"] == "needs_correction"
        refreshing, _ = await manager("GET", MANAGEMENT)
        checking = next(
            entry
            for entry in refreshing["brief"]["findings"]
            if entry["finding_id"] == item["finding_id"]
        )
        assert checking["state"] == "checking" and not checking["can_follow_up"]
        waiting_view, _ = await manager("GET", "/api/analytics/inventory/preferences")
        waiting = next(
            row["follow_up"]
            for row in waiting_view["findings"]
            if row["finding_id"] == item["finding_id"]
        )
        assert waiting["status"] == "open" and waiting["due"] and not waiting["source_rows"]

        verified = await inventory(
            (FIXTURES / "inventory.csv").read_bytes(),
            RECEIVED,
            after_omission["snapshot"]["logical_revision"],
        )
        recovered, _ = await manager("GET", MANAGEMENT)
        assert item["finding_id"] not in {
            entry["finding_id"] for entry in recovered["brief"]["findings"]
        }
        follow_up, _ = await manager("GET", "/api/analytics/inventory/preferences")
        selected = next(
            row for row in follow_up["findings"] if row["finding_id"] == item["finding_id"]
        )
        assert selected["follow_up"]["status"] == "resolved"
        assert selected["follow_up"]["source_rows"] == [22, 23]
        assert selected["follow_up"]["source"] == verified["original"]
        await inventory(original, RECEIVED, verified["snapshot"]["logical_revision"])
        correction, _ = await manager("GET", MANAGEMENT)
        reopened = next(
            row
            for row in correction["brief"]["findings"]
            if row["finding_id"] == item["finding_id"]
        )
        assert reopened["state"] == "current" and reopened["action"] == "log_follow_up"
        assert drafts == [(TEACH, DOMAINS)]
        assert actions == [TEACH_TRANSFER, AMBIGUOUS_TRANSFER_NOTE, TRANSFER_NOTE, TRANSFER_CONTACT]
        assert installation.model_calls == 0
        if live is not None:
            live.save_witness(
                {
                    "revision": briefing["revision"],
                    "policy": briefing["brief"]["policy"],
                    "handoff": handoff,
                    "clarification": clarification["answer"],
                    "logged": logged_case,
                    "waiting": waiting,
                    "resolved": selected["follow_up"],
                    "reopened": reopened,
                }
            )

    asyncio.run(case())
