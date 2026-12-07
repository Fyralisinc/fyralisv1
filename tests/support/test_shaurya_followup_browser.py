"""Opt-in signed Chrome lifecycle on a compiled Shaurya release and a disposable PostgreSQL DB.

Set FYRALIS_SHAURYA_FOLLOWUP_ASSETS to the pinned build (with release-id.json) and
FYRALIS_SHAURYA_FOLLOWUP_RECEIPTS to a new directory for screenshots and network receipts.
The existing pilot Chrome runner uses FYRALIS_PLAYWRIGHT and FYRALIS_CHROMIUM_CHANNEL.
"""

import asyncio
import json
import os
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import quote, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from scripts.serve_shaurya_demo import (
    DEMO_STAFF_NAMES,
    MORNING,
    OPERATOR,
    STAFF,
    prepare_sales_question,
    seed,
)
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.browser.pilot_journey import click, contains
from tests.support.packaged_pilot.pilot_host import Host, Session
from tests.support.test_shaurya_brief_browser import (
    INDEX,
    ROOT,
    assert_signed_read,
    link,
    observed_business_state,
    show,
    start_host,
)

RECEIPTS = os.environ.get("FYRALIS_SHAURYA_FOLLOWUP_RECEIPTS")
ASSETS = Path(os.environ.get("FYRALIS_SHAURYA_FOLLOWUP_ASSETS", ROOT / "plugins/web/client/dist"))
ROLES = (OPERATOR, STAFF, "stores")
FOLLOWUPS = "/api/workspace/follow-ups"
RECORD = FOLLOWUPS + "/record"
ATTENTION = "/api/workspace/attention"
QUESTIONS = "/api/work/web-staff-questions"


def visible_css(selector):
    return {"do": "visible", "css": selector}


def visible_time(iso, scope=""):
    return visible_css(f'{scope} time[datetime="{iso}"]'.strip())


def inbox_item(session, followup_id):
    items = session.request("GET", ATTENTION)["items"]
    return [item for item in items if item["target"].get("follow_up_id") == followup_id]


def prepare_d9_question(signed, ceo, stores):
    daily = ceo.request("GET", INDEX + "/daily")
    (case,) = [row for row in daily["cases"] if row["key"] == ["Rewa", "D9"]]
    assert case["work_ids"]
    for _ in range(10):
        existing = [
            q
            for q in stores.request("GET", QUESTIONS)["questions"]
            if q["case_id"] == case["case_id"]
        ]
        if existing:
            (question,) = existing
            assert question["recipient"] == "stores" and question["channel"] == "web"
            return question
        signed.work.work.tick(signed.principals[OPERATOR], case["work_ids"][-1])
    raise AssertionError("The Rewa D9 workflow did not issue its addressed Stores question")


def journey(browser, host, signed, connect, receipts, clock):
    sessions = {role: Session(host, role) for role in ROLES}
    ceo = sessions[OPERATOR]
    writes = []
    records = []
    phases = []

    def phase(name, *steps, role=OPERATOR, expected_posts=()):
        started = monotonic()
        confirmations = [
            {"do": "signed-response", "method": "POST", "path": path} for path in expected_posts
        ]
        result = browser.perform(
            name,
            [*steps, *confirmations],
            role=role,
            release_id=host.release.release_id,
            timeout=95,
            same_width=True,
        )
        assert result["session"]["principal"] == role
        assert not result["errors"], result["errors"]
        observed_posts = []
        for row in result["network"]:
            assert row["code"] < 500, row
            if row["method"] == "GET" or row["path"] == "/api/session":
                continue
            assert row["method"] == "POST" and row["responseBoundToRequest"], row
            assert row["code"] == 200, row
            observed_posts.append(row["path"])
            writes.append({"phase": name, "role": role, **row})
        assert sorted(observed_posts) == sorted(expected_posts), result["network"]
        phases.append(
            {
                "name": name,
                "role": role,
                "screenshot": result["screenshot"],
                "elapsed_seconds": round(monotonic() - started, 3),
            }
        )
        return result

    stores = sessions["stores"]
    question = prepare_d9_question(signed, ceo, stores)
    assert datetime.fromisoformat(question["sent_at"]) == clock.return_value
    before = observed_business_state(connect)
    front = phase(
        "ceo-sign-in",
        {"do": "login"},
        show("heading", "Morning brief"),
        show("link", "Open largest reviewed balance:", exact=False),
    )
    assert_signed_read(front, INDEX)
    for role in ROLES[1:]:
        phase(
            role + "-sign-in",
            {"do": "login"},
            link("Needs my attention"),
            show("heading", "Needs my attention"),
            role=role,
        )

    for kind, key, owner, due, instruction, brief_link, fact in (
        (
            "collections",
            ["Reed", "F-71"],
            STAFF,
            "2026-12-09",
            "Confirm when Reed expects to remit invoice F-71.",
            "Open largest reviewed balance:",
            "275,000 NPR",
        ),
        (
            "daily",
            ["Rewa", "D8"],
            "stores",
            "2026-12-10",
            "Obtain the physical stock count for Rewa at cutoff D8.",
            "Open Rewa · D8",
            "No matching source row",
        ),
    ):
        counterparty = sessions[owner]
        outsider = sessions["stores" if owner == STAFF else STAFF]
        page_path = INDEX + "/" + kind
        page = ceo.request("GET", page_path)
        (record,) = [row for row in page["domain"]["records"] if row["key"] == key]
        title = " · ".join(key)
        case_id = record["id"]
        assert case_id.startswith("source-row:") and record["native_case_id"] is None
        sid = page["subscription_id"]
        assert sid and page["local_date"] == "2026-12-07"
        address = {"workflow": kind, "subscription_id": sid, "case_id": case_id}
        context_path = RECORD + "?" + urlencode(address)
        case_path = page_path + "?" + urlencode({"subscription_id": sid, "case_id": case_id})
        detail = ceo.request("GET", case_path)
        assert detail["selected_record"]["id"] == case_id
        source = next(
            item
            for item in detail["selected_record"]["source_refs"]
            if item["row_numbers"] and item["evidence_id"]
        )
        evidence_resource = (
            page_path
            + "/cases/"
            + quote(case_id, safe="")
            + "/evidence/"
            + quote(source["evidence_id"], safe="")
        )
        evidence_path = (
            evidence_resource
            + "?"
            + urlencode({"subscription_id": sid, "snapshot_id": detail["snapshot_id"]})
        )
        original_evidence = ceo.request("GET", evidence_path)
        context = ceo.request("GET", context_path)
        assert context["eligible"] and context["follow_up"] is None
        (owner_label,) = [row["label"] for row in context["owners"] if row["id"] == owner]
        assert owner_label == ("Rita Shah (Sales)" if owner == STAFF else "Mina Thapa (Stores)")
        update_text = (
            "I spoke with Reed's accountant. I will call Wednesday for the remittance reference."
            if owner == STAFF
            else "The Rewa shift lead is retrieving the count sheet for cutoff D8."
        )
        selected = phase(
            kind + "-open-form",
            {**link(brief_link), "exact": False},
            {"do": "identity", "params": {"workflow": kind, "case": case_id, "subscription": sid}},
            show("heading", title),
            contains(fact),
            click("Request follow-up"),
            show("combobox", "Owner"),
            {"do": "select", "label": "Owner", "value": {"label": owner_label}},
            {"do": "value", "label": "Owner", "value": owner},
            {
                "do": "type",
                "role": "textbox",
                "name": "Instruction",
                "exact": False,
                "value": instruction,
            },
        )
        assert_signed_read(selected, RECORD)
        date_input = {"css": 'input[type="date"]'}
        if kind == "collections":
            phase(
                "invoice-correct-past-due-date",
                {"do": "type", **date_input, "value": "2026-12-06"},
                click("Send request"),
                visible_css('input[type="date"]:invalid'),
                show("button", "Send request"),
                {"do": "value", "role": "combobox", "name": "Owner", "value": owner},
                {
                    "do": "value",
                    "role": "textbox",
                    "name": "Instruction",
                    "exact": False,
                    "value": instruction,
                },
            )
            assert ceo.request("GET", context_path)["follow_up"] is None
        phase(
            kind + "-send",
            {"do": "type", **date_input, "value": due},
            click("Send request"),
            contains("Awaiting acceptance"),
            contains(owner_label),
            visible_time(due),
            expected_posts=[RECORD],
        )
        issued = ceo.request("GET", context_path)["follow_up"]
        assert issued["owner_id"] == owner and issued["requester_id"] == OPERATOR
        assert issued["requester_label"] == "Anil Karki (CEO)"
        assert issued["owner_label"] == owner_label
        assert issued["due_date"] == due and issued["instruction"] == instruction
        assert issued["status"] == "requested" and issued["accepted_at"] is None
        assert issued["case_id"] == case_id and issued["subscription_id"] == sid
        followup_id = issued["id"]
        native = FOLLOWUPS + "/" + quote(followup_id, safe="")
        update_path = native + "/updates"
        wrong_time = {"command_id": "pending-" + kind, "text": update_text}
        phase(
            kind + "-pending-after-reload",
            {"do": "reload"},
            show("heading", title),
            contains("Awaiting acceptance"),
            contains(owner_label),
            visible_time(due),
            {"do": "absent", "name": "Request follow-up"},
        )
        phase(
            kind + "-ceo-traces-pending-from-brief",
            link("Morning brief"),
            show("region", "Follow-ups you requested"),
            contains("Waiting for " + owner_label),
            link(issued["record_label"]),
            show("heading", issued["record_label"]),
            click("Open source record"),
            show("heading", title),
            contains("Awaiting acceptance"),
        )
        (received,) = inbox_item(counterparty, followup_id)
        assert received["unread"] and received["target"]["direction"] == "received"
        assert not inbox_item(outsider, followup_id)
        denied = outsider.request("GET", native, status=(403, 404))
        assert instruction not in json.dumps(denied)
        outsider.request("POST", native + "/accept", status=(403, 404))
        ceo.request("POST", native + "/accept", status=(403, 404))
        role_detail = counterparty.request("GET", native)
        assert role_detail["can_accept"] and role_detail["accepted_at"] is None
        assert not role_detail["can_update"] and role_detail["updates"] == []
        early = counterparty.request("POST", update_path, wrong_time, status=422)
        assert "Accept this follow-up" in early["detail"]
        assert role_detail["subscription_id"] is None and role_detail["case_id"] is None
        counterparty.request("GET", case_path, status=403)
        counterparty.request("GET", evidence_path, status=403)
        read_path = ATTENTION + "/" + quote(received["item_id"], safe="") + "/read"
        receipt = phase(
            kind + "-owner-opens-without-accepting",
            {"do": "reload"},
            {"do": "click", "text": received["title"], "within": ".shaurya-inbox-items"},
            show("heading", issued["record_label"]),
            contains(instruction),
            show("button", "Accept follow-up"),
            visible_time(due, "dl"),
            {"do": "absent", "name": "Open source record"},
            {"do": "absent", "role": "textbox", "name": "Your update"},
            role=owner,
            expected_posts=[read_path],
        )
        assert_signed_read(receipt, native)
        assert not inbox_item(counterparty, followup_id)[0]["unread"]
        assert ceo.request("GET", context_path)["follow_up"]["accepted_at"] is None
        clock.return_value += timedelta(minutes=7)
        phase(
            kind + "-owner-accepts",
            click("Accept follow-up"),
            contains("Accepted by " + owner_label),
            {"do": "absent", "name": "Accept follow-up"},
            role=owner,
            expected_posts=[native + "/accept"],
        )
        accepted = ceo.request("GET", context_path)["follow_up"]
        assert accepted["accepted_at"] and accepted["status"] == "accepted"
        assert datetime.fromisoformat(accepted["accepted_at"]) == clock.return_value
        assert datetime.fromisoformat(issued["requested_at"]) < clock.return_value
        assert accepted["id"] == followup_id and accepted["owner_id"] == owner
        assert accepted["due_date"] == due
        assert accepted["updates"] == [] and not accepted["can_update"]
        assert counterparty.request("GET", native)["can_update"]
        for wrong_author in (ceo, outsider):
            wrong_author.request("POST", update_path, wrong_time, status=(403, 404))
        stamp = visible_time(accepted["accepted_at"])
        inbox_stamp = visible_time(accepted["accepted_at"], ".shaurya-follow-up-response")
        phase(
            kind + "-owner-reopens-accepted",
            {"do": "reload"},
            contains("Accepted by " + owner_label),
            inbox_stamp,
            {"do": "absent", "name": "Accept follow-up"},
            role=owner,
        )
        refreshed = phase(
            kind + "-ceo-sees-acceptance-on-record",
            click("Refresh"),
            contains("Accepted by " + owner_label),
            stamp,
            visible_time(due),
            contains(fact),
        )
        assert_signed_read(refreshed, RECORD)
        (notice,) = inbox_item(ceo, followup_id)
        assert notice["state"] == "follow_up_accepted" and notice["unread"]
        assert notice["target"]["direction"] == "sent"
        acceptance_notice = (
            f'.shaurya-inbox-item:has-text("{notice["title"]}")'
            f':has-text("Accepted by {owner_label}")'
        )
        notified = phase(
            kind + "-ceo-opens-acceptance-notice",
            link("Needs my attention"),
            click("Refresh"),
            {"do": "click", "css": acceptance_notice},
            show("heading", accepted["record_label"]),
            contains("Accepted by " + owner_label),
            inbox_stamp,
            visible_time(due),
            contains(instruction),
            {"do": "absent", "name": "Accept follow-up"},
            {"do": "absent", "role": "textbox", "name": "Your update"},
            expected_posts=[ATTENTION + "/" + quote(notice["item_id"], safe="") + "/read"],
        )
        assert_signed_read(notified, native)
        phase(
            kind + "-ceo-returns-to-source",
            click("Open source record"),
            show("heading", title),
            show("link", "View follow-up"),
            contains(fact),
        )
        clock.return_value += timedelta(minutes=3)
        owner_updated = phase(
            kind + "-owner-posts-progress",
            {"do": "type", "label": "Your update", "value": update_text},
            click("Post update"),
            show("region", "Staff updates"),
            contains(update_text),
            role=owner,
            expected_posts=[update_path],
        )
        owner_view = counterparty.request("GET", native)
        (note,) = owner_view["updates"]
        assert note["author_id"] == owner and note["author_label"] == owner_label
        assert note["text"] == update_text and note["id"] == owner_view["latest_update_id"]
        assert datetime.fromisoformat(note["posted_at"]) == clock.return_value
        assert datetime.fromisoformat(accepted["accepted_at"]) < clock.return_value
        assert (
            owner_label in owner_updated["body"]
            and not inbox_item(counterparty, followup_id)[0]["unread"]
        )
        (updated_notice,) = inbox_item(ceo, followup_id)
        assert updated_notice["unread"] and updated_notice["item_id"] != notice["item_id"]
        assert updated_notice["detail"] == "Update from " + owner_label
        viewed = phase(
            kind + "-ceo-reads-owner-update-from-original",
            link("View follow-up"),
            {"do": "identity", "params": {"view": "alerts", "followUp": followup_id}},
            show("region", "Staff updates"),
            contains(update_text),
            visible_time(note["posted_at"]),
            contains(owner_label),
            inbox_stamp,
            visible_time(due),
            {"do": "absent", "role": "textbox", "name": "Your update"},
            expected_posts=[ATTENTION + "/" + quote(updated_notice["item_id"], safe="") + "/read"],
        )
        assert_signed_read(viewed, native)
        persisted = ceo.request("GET", native)
        assert (
            persisted["status"] == "accepted"
            and persisted["accepted_at"] == accepted["accepted_at"]
        )
        assert persisted["updates"] == [note]
        reopened = phase(
            kind + "-ceo-reopens-source",
            click("Open source record"),
            {"do": "reload"},
            show("heading", title),
            contains(fact),
            contains("Accepted by " + owner_label),
        )
        assert_signed_read(reopened, page_path)
        current = ceo.request("GET", case_path)
        assert current["selected_record"] == detail["selected_record"]
        current_original = (
            evidence_resource
            + "?"
            + urlencode({"subscription_id": sid, "snapshot_id": current["snapshot_id"]})
        )
        if current["snapshot_id"] != detail["snapshot_id"]:
            ceo.request("GET", evidence_path, status=409)
        assert ceo.request("GET", current_original) == original_evidence
        opened_original = phase(
            kind + "-ceo-verifies-original-rows",
            {"do": "click", "text": "Sources", "within": "#workflow-case-inspector"},
            click("Open " + source["artifact_id"]),
            show("dialog", "Original source"),
            {"do": "click", "text": "Exact original text", "within": ".source-drawer"},
            contains(original_evidence["content"]),
        )
        assert_signed_read(opened_original, unquote(evidence_resource))
        hidden = outsider.request("GET", native, status=(403, 404))
        assert update_text not in json.dumps(hidden)
        phase(
            kind + "-ceo-returns-to-brief",
            click("Close source"),
            link("Morning brief"),
            show("heading", "Morning brief"),
            show("region", "Follow-ups you requested"),
            show("link", accepted["record_label"]),
            contains("Update from " + owner_label),
        )
        assert not inbox_item(outsider, followup_id)
        records.append(
            {
                "record": record["label"],
                "source_record": case_id,
                "follow_up": followup_id,
                "owner": owner_label,
                "due_date": due,
                "requested_at": issued["requested_at"],
                "accepted_at": accepted["accepted_at"],
                "owner_update": note,
            }
        )

    assert observed_business_state(connect) == before
    question_id = question["question_id"]
    question_path = QUESTIONS + "/" + quote(question_id, safe="")
    assert stores.request("GET", question_path)["question"]["replies"] == []
    (addressed,) = [
        entry
        for entry in stores.request("GET", ATTENTION)["items"]
        if entry["target"].get("question_id") == question_id
    ]
    assert addressed["unread"]
    phase(
        "stores-opens-separate-d9-question",
        link("Needs my attention"),
        {"do": "click", "text": question["question"], "within": ".shaurya-inbox-items"},
        {"do": "identity", "params": {"question": question_id}},
        show("textbox", "Your reply"),
        role="stores",
        expected_posts=[ATTENTION + "/" + addressed["item_id"] + "/read"],
    )
    clock.return_value += timedelta(minutes=2)
    d9_reply = (
        "I will check the D9 ledger against the transfer slip before confirming the difference."
    )
    phase(
        "stores-replies-to-d9",
        {"do": "type", "label": "Your reply", "value": d9_reply},
        click("Send reply"),
        contains("Reply received."),
        contains(d9_reply),
        role="stores",
        expected_posts=[question_path],
    )
    (reply,) = stores.request("GET", question_path)["question"]["replies"]
    assert reply["text"] == d9_reply and reply["channel"] == "web"
    assert datetime.fromisoformat(reply["received_at"]) == clock.return_value
    nepal_time = clock.return_value.astimezone(ZoneInfo("Asia/Kathmandu"))
    displayed_date = nepal_time.strftime("%b %-d, %Y")
    displayed_time = nepal_time.strftime("%-I:%M %p")
    assert (
        datetime.fromisoformat(note["posted_at"]).astimezone(nepal_time.tzinfo).date()
        == nepal_time.date()
    )
    reopened_reply = phase(
        "stores-reopens-dated-d9-reply",
        {"do": "reload"},
        show("region", "Question and replies"),
        contains(d9_reply),
        visible_time(reply["received_at"]),
        {
            "do": "visible",
            "text": displayed_date,
            "exact": False,
            "within": 'ol[aria-label="Your replies"]',
        },
        role="stores",
    )
    assert_signed_read(reopened_reply, question_path)
    assert displayed_time in reopened_reply["body"] and "GMT+5:45" in reopened_reply["body"]
    after = observed_business_state(connect)
    ordinary_replies = "tool_execution.staff_question_replies"
    assert after[ordinary_replies][0] == before[ordinary_replies][0] + 1
    assert all(after[table] == before[table] for table in before if table != ordinary_replies)
    served = front["assets"]
    assert {Path(name).suffix for name in served} >= {".js", ".css"}
    for name, digest in served.items():
        assert sha256((ASSETS / urlsplit(name).path.lstrip("/")).read_bytes()).hexdigest() == digest
    (receipts / "result.json").write_text(
        json.dumps(
            {
                "release": host.release.release_id,
                "compiled_assets": served,
                "records": records,
                "signed_writes": writes,
                "phases": phases,
                "business_tables_unchanged_during_follow_ups": list(before),
                "ordinary_staff_reply": {
                    "case": "Rewa / D9",
                    "question_id": question_id,
                    "message_id": reply["message_id"],
                    "sent_at": question["sent_at"],
                    "received_at": reply["received_at"],
                    "nepal_date": displayed_date,
                    "nepal_time": displayed_time,
                    "changed_table": ordinary_replies,
                },
                "provider": "NoModel",
            },
            indent=2,
        )
        + "\n"
    )


@pytest.mark.skipif(not RECEIPTS, reason="set receipt directory to run signed Chrome")
def test_shaurya_followup_across_three_signed_sessions(postgres_database_url, tmp_path):
    release = SimpleNamespace(
        release_id=json.loads((ASSETS / "release-id.json").read_text())["release_id"]
    )
    assert release.release_id
    receipts = Path(RECEIPTS)
    receipts.mkdir(mode=0o700, parents=True, exist_ok=False)
    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        clock = Mock(return_value=MORNING)
        signed, sid = asyncio.run(
            seed(
                pool.connection,
                tmp_path / "fixture",
                fresh=False,
                morning=True,
                clock=SimpleNamespace(now=clock),
                staff_display_names=DEMO_STAFF_NAMES,
            )
        )
        prepare_sales_question(signed, sid)
        host = Host(tmp_path, release, ROOT, roles=ROLES)
        try:
            start_host(host, signed, roles=ROLES, assets=ASSETS, baseline=False, follow_ups=True)
            browser = PilotBrowser(
                receipts,
                {
                    "origin": host.origin,
                    "roles": list(ROLES),
                    **{role: {"credential_file": str(host.credentials[role])} for role in ROLES},
                },
            )
            try:
                journey(browser, host, signed, pool.connection, receipts, clock)
            finally:
                browser.close()
        finally:
            host.stop()
