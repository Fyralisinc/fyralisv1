"""Opt-in signed Chrome regression for the overnight Shaurya follow-up handoff.

Set FYRALIS_SHAURYA_FOLLOWUP_MORNING_RECEIPTS to a fresh receipt directory and
FYRALIS_SHAURYA_FOLLOWUP_ASSETS to the compiled build with release-id.json.
Set FYRALIS_CHROMIUM_CHANNEL=chrome and FYRALIS_PLAYWRIGHT to the Playwright module.
Use FYRALIS_TEST_ADMIN_DSN to select the private local PostgreSQL socket.
"""

import asyncio
import json
import os
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import quote, urlencode, urlsplit

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from scripts.serve_shaurya_demo import DEMO_STAFF_NAMES, MORNING, OPERATOR, SOURCE, STAFF, seed
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.browser.pilot_journey import click, contains
from tests.support.packaged_pilot.pilot_host import Host, Session
from tests.support.shaurya_followup_morning import advance_follow_up_morning
from tests.support.test_shaurya_brief_browser import INDEX, ROOT, assert_signed_read, link, show
from tests.support.test_shaurya_followup_browser import (
    ASSETS,
    ATTENTION,
    FOLLOWUPS,
    RECORD,
    ROLES,
    inbox_item,
    start_host,
    visible_time,
)

RECEIPTS = os.environ.get("FYRALIS_SHAURYA_FOLLOWUP_MORNING_RECEIPTS")
REED = "Reed / F-71"
REWA = "Rewa / D8"
REWA_DUE = "2026-12-07"
REED_UPDATE = "Reed's accounts clerk will call Tuesday. They gave no payment amount or date."
STORES_UPDATE = (
    "The D8 sheet is still with the night shift. My next update will be Tuesday at noon."
)
FOLLOWUP_REGION = 'section[aria-labelledby$="-sent"]'
BANK_POSTING = "BANK-R71-0801"


def source_identity():
    scopes = (
        "src/fyralis",
        "plugins/web/client/src",
        "scripts",
        "migrations",
        "tests/fixtures/staff_taught_workflows",
        "tests/support/staff_workflow_host.py",
        "tests/support/shaurya_followup_morning.py",
        "tests/support/packaged_pilot/browser/browser.mjs",
        "tests/support/test_shaurya_followup_morning_browser.py",
    )
    head = check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    paths = check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", *scopes],
        cwd=ROOT,
    ).split(b"\0")
    digest = sha256()
    for path in sorted(set(paths) - {b""}):
        file = ROOT / os.fsdecode(path)
        contents = sha256(file.read_bytes()).digest() if file.is_file() else b""
        digest.update(path + b"\0" + contents)
    return {"git_head": head, "sha256": digest.hexdigest()}


def journey(browser, host, signed, clock):
    ceo, sales, stores = (Session(host, role) for role in ROLES)
    phases = {}
    attention_ready = {
        "do": "signed-response",
        "method": "GET",
        "path": ATTENTION,
        "timeout": 60000,
    }

    def phase(name, *steps, role=OPERATOR, posts=(), **options):
        started = monotonic()
        result = browser.perform(
            name,
            [*steps, *({"do": "signed-response", "method": "POST", "path": p} for p in posts)],
            role=role,
            release_id=host.release.release_id,
            same_width=True,
            timeout=95,
            **options,
        )
        assert result["session"]["principal"] == role
        assert not result["errors"], result["errors"]
        assert all(row["code"] < 500 for row in result["network"]), result["network"]
        writes = [
            row
            for row in result["network"]
            if row["method"] != "GET" and row["path"] != "/api/session"
        ]
        assert sorted(row["path"] for row in writes) == sorted(posts), writes
        assert all(
            row["method"] == "POST" and row["code"] == 200 and row["responseBoundToRequest"]
            for row in writes
        ), writes
        phases[name] = {
            "role": role,
            "screenshot": "results/" + result["screenshot"],
            "writes": writes,
            "elapsed_seconds": round(monotonic() - started, 3),
        }
        return result

    def issue(kind, key, record_label, owner, due, instruction, entry):
        page = ceo.request("GET", INDEX + "/" + kind)
        (record,) = [row for row in page["domain"]["records"] if row["key"] == key]
        sid, case_id = page["subscription_id"], record["id"]
        assert page["local_date"] == "2026-12-07" and record["native_case_id"] is None
        exact_entry = kind != "collections"
        form = phase(
            "monday-issue-" + kind,
            show("link", entry, exact=exact_entry),
            {**link(entry), "exact": exact_entry},
            {"do": "identity", "params": {"workflow": kind, "case": case_id, "subscription": sid}},
            show("heading", " · ".join(key)),
            click("Request follow-up"),
            {"do": "select", "label": "Owner", "value": {"label": DEMO_STAFF_NAMES[owner]}},
            {
                "do": "type",
                "role": "textbox",
                "name": "Instruction",
                "exact": False,
                "value": instruction,
            },
            {"do": "type", "css": 'input[type="date"]', "value": due},
            click("Send request"),
            contains("Awaiting acceptance"),
            visible_time(due),
            posts=(RECORD,),
        )
        assert_signed_read(form, RECORD)
        context = (
            RECORD + "?" + urlencode({"workflow": kind, "subscription_id": sid, "case_id": case_id})
        )
        issued = ceo.request("GET", context)["follow_up"]
        assert (issued["record_label"], issued["owner_id"], issued["requester_id"]) == (
            record_label,
            owner,
            OPERATOR,
        )
        assert issued["due_date"] == due and issued["status"] == "requested"
        assert datetime.fromisoformat(issued["requested_at"]) == clock.return_value
        return issued, FOLLOWUPS + "/" + quote(issued["id"], safe="")

    def open_inbox(section, session, request, path, *steps, role, login=False):
        (item,) = inbox_item(session, request["id"])
        assert item["unread"]
        result = phase(
            section,
            *([{"do": "login"}, link("Needs my attention")] if login else []),
            {"do": "click", "text": item["title"], "within": ".shaurya-inbox-items"},
            show("heading", request["record_label"]),
            *steps,
            role=role,
            posts=(ATTENTION + "/" + quote(item["item_id"], safe="") + "/read",),
        )
        assert_signed_read(result, path)
        return result

    opening = phase(
        "monday-ceo-brief",
        {"do": "login"},
        show("heading", "Morning brief"),
        show("link", "Open largest reviewed balance:", exact=False),
    )
    assert_signed_read(opening, INDEX)
    reed, reed_path = issue(
        "collections",
        ["Reed", "F-71"],
        REED,
        STAFF,
        "2026-12-09",
        "Speak to Reed about the NPR 275,000 overdue on F-71 and record the call outcome.",
        "Open largest reviewed balance:",
    )
    phase("return-to-monday-brief", link("Morning brief"), show("heading", "Morning brief"))
    rewa, rewa_path = issue(
        "daily",
        ["Rewa", "D8"],
        REWA,
        "stores",
        REWA_DUE,
        "Verify the Rewa D8 physical count. If the count is unavailable, record what is missing.",
        "Open Rewa · D8",
    )
    open_inbox(
        "monday-sales-reads-request",
        sales,
        reed,
        reed_path,
        show("button", "Accept follow-up"),
        role=STAFF,
        login=True,
    )
    clock.return_value += timedelta(minutes=7)
    phase(
        "monday-sales-accepts",
        click("Accept follow-up"),
        contains("Accepted by Rita Shah (Sales)"),
        role=STAFF,
        posts=(reed_path + "/accept",),
    )
    clock.return_value += timedelta(minutes=3)
    phase(
        "monday-sales-posts",
        {"do": "type", "label": "Your update", "value": REED_UPDATE},
        click("Post update"),
        contains(REED_UPDATE),
        role=STAFF,
        posts=(reed_path + "/updates",),
    )
    monday_reed = ceo.request("GET", reed_path)
    (sales_note,) = monday_reed["updates"]
    assert sales_note["author_id"] == STAFF and sales_note["text"] == REED_UPDATE
    assert datetime.fromisoformat(sales_note["posted_at"]) == clock.return_value
    assert ceo.request("GET", rewa_path)["accepted_at"] is None

    clock.return_value = MORNING + timedelta(days=1)
    advance_follow_up_morning(signed, SOURCE)
    collections = INDEX + "/collections"
    query = {"subscription_id": reed["subscription_id"], "case_id": reed["case_id"]}
    current = ceo.request("GET", collections + "?" + urlencode(query))
    assert current["local_date"] == "2026-12-08"
    (bank,) = [
        ref
        for ref in current["selected_record"]["source_refs"]
        if ref["artifact_id"] == "bank-allocations.csv"
    ]
    evidence_prefix = collections + "/cases/"
    evidence_suffix = "/evidence/" + bank["evidence_id"]
    evidence_path = evidence_prefix + reed["case_id"] + evidence_suffix
    evidence_query = urlencode(
        {"subscription_id": query["subscription_id"], "snapshot_id": current["snapshot_id"]}
    )
    evidence_url = evidence_prefix + quote(reed["case_id"], safe="") + evidence_suffix
    original = ceo.request("GET", evidence_url + "?" + evidence_query)
    assert bank["logical_revision"] == 2
    matched_row = "\n".join(
        (
            "account: Reed",
            "bill: F-71",
            f"posting: {BANK_POSTING}",
            "allocated_rupees: 75000",
            "currency: NPR",
        )
    )
    assert matched_row in original["content"]
    sales.request("GET", evidence_url + "?" + evidence_query, status=403)
    sales.request("GET", rewa_path, status=(403, 404))
    sales.request("POST", rewa_path + "/accept", status=(403, 404))

    first_row = FOLLOWUP_REGION + " li:first-child"
    reed_row = FOLLOWUP_REGION + f' li:has-text("{REED}")'
    bank_control = {
        "role": "link",
        "name": f"Open matched bank evidence for {REED}",
        "within": reed_row,
    }
    followup_name = "Follow-ups you requested"
    header_link = {"role": "link", "name": followup_name}
    target_heading = {"role": "heading", "name": followup_name, "within": FOLLOWUP_REGION}
    tuesday_header = phase(
        "tuesday-ceo-phone-header",
        {"do": "size", "width": 390, "height": 844},
        {"do": "login"},
        attention_ready,
        {"do": "visible", **header_link},
        {"do": "in-viewport", **header_link},
        fresh_session=True,
    )
    assert_signed_read(tuesday_header, ATTENTION)
    tuesday = phase(
        "tuesday-ceo-brief",
        {"do": "click", **header_link},
        {"do": "focused", **target_heading},
        {"do": "in-viewport", **target_heading},
        show("region", followup_name),
        show("link", REWA, within=first_row, timeout=10000),
        {"do": "visible", "text": DEMO_STAFF_NAMES["stores"], "within": first_row, "exact": False},
        {"do": "visible", "text": "1 day overdue", "within": first_row, "exact": False},
        {"do": "visible", "text": "Awaiting acceptance", "within": first_row, "exact": False},
        {
            "do": "visible",
            "text": "NPR 75,000 net posted since the request",
            "within": reed_row,
            "exact": False,
        },
        {"do": "visible", "text": "NPR 200,000 still overdue", "within": reed_row, "exact": False},
        {"do": "visible", "text": REED_UPDATE, "within": reed_row},
        visible_time(sales_note["posted_at"], reed_row),
        {"do": "visible", **bank_control},
    )
    opened = phase(
        "tuesday-ceo-one-click-bank-evidence",
        {"do": "click", **bank_control},
        show("dialog", "Original source"),
        {"do": "visible", "css": 'h1:text-is("Morning brief")'},
        {
            "do": "visible",
            "text": " ".join(matched_row.splitlines()),
            "within": 'section[aria-label="Cited rows"]',
            "exact": False,
        },
        {
            "do": "identity",
            "params": {
                "source": bank["evidence_id"],
                "sourceWorkflow": "collections",
                "sourceSubscription": query["subscription_id"],
                "sourceCase": query["case_id"],
                "sourceSnapshot": current["snapshot_id"],
            },
        },
    )
    assert_signed_read(opened, evidence_path)
    assert urlsplit(opened["url"]).path == urlsplit(tuesday["url"]).path
    phase(
        "tuesday-back-to-brief", click("Close source"), show("region", "Follow-ups you requested")
    )

    late = open_inbox(
        "tuesday-stores-sees-missed-date",
        stores,
        rewa,
        rewa_path,
        {"do": "size", "width": 390, "height": 844},
        show("button", "Accept follow-up"),
        contains("Original due date"),
        visible_time(REWA_DUE, "dl"),
        contains(
            "The deadline has passed. Accept the follow-up, "
            "then share when to expect your next update."
        ),
        role="stores",
        login=True,
    )
    assert "Accept to confirm" not in late["body"]
    phase(
        "tuesday-stores-accepts-late",
        click("Accept follow-up"),
        contains("Accepted late by Mina Thapa (Stores)"),
        visible_time(REWA_DUE, "dl"),
        contains("Include when you expect to give your next update."),
        role="stores",
        posts=(rewa_path + "/accept",),
    )
    accepted = ceo.request("GET", rewa_path)
    assert accepted["due_date"] == rewa["due_date"] == REWA_DUE
    assert datetime.fromisoformat(accepted["accepted_at"]) == clock.return_value
    clock.return_value += timedelta(minutes=1)
    phase(
        "tuesday-stores-posts-next-update-timing",
        {"do": "type", "label": "Your update", "value": STORES_UPDATE},
        click("Post update"),
        contains(STORES_UPDATE),
        role="stores",
        posts=(rewa_path + "/updates",),
    )
    recorded = ceo.request("GET", rewa_path)
    (stores_note,) = recorded["updates"]
    assert stores_note["author_id"] == "stores" and stores_note["text"] == STORES_UPDATE
    assert datetime.fromisoformat(stores_note["posted_at"]) == clock.return_value
    assert recorded["due_date"] == rewa["due_date"]
    assert recorded["accepted_at"] == accepted["accepted_at"]

    phase(
        "tuesday-ceo-reopens-brief",
        {"do": "reload"},
        attention_ready,
        {"do": "visible", "text": STORES_UPDATE, "within": FOLLOWUP_REGION},
        {"do": "scroll-into-view", "css": FOLLOWUP_REGION},
    )
    (notice,) = inbox_item(ceo, rewa["id"])
    assert notice["unread"]
    ceo_readback = phase(
        "tuesday-ceo-reads-persisted-stores-update",
        {**link(REWA), "within": FOLLOWUP_REGION},
        show("heading", REWA),
        contains("Accepted late by Mina Thapa (Stores)"),
        contains(STORES_UPDATE),
        visible_time(REWA_DUE, "dl"),
        visible_time(recorded["accepted_at"]),
        visible_time(stores_note["posted_at"]),
        posts=(ATTENTION + "/" + quote(notice["item_id"], safe="") + "/read",),
    )
    assert_signed_read(ceo_readback, rewa_path)
    assert {".js", ".css"} <= {Path(name).suffix for name in opening["assets"]}
    for name, digest in opening["assets"].items():
        assert sha256((ASSETS / name.lstrip("/")).read_bytes()).hexdigest() == digest
    return {
        "compiled_assets": opening["assets"],
        "release": host.release.release_id,
        "reed": {"requested": reed, "monday_update": sales_note},
        "rewa": {"requested": rewa, "tuesday_receipt": recorded},
        "bank_evidence": {
            "posting": BANK_POSTING,
            "snapshot_id": current["snapshot_id"],
            "source_ref": bank,
            "content_sha256": sha256(original["content"].encode()).hexdigest(),
            "browser_clicks_from_brief": 1,
        },
        "provider": "NoModel",
        "phases": phases,
    }


@pytest.mark.skipif(not RECEIPTS, reason="set receipt directory to run signed Chrome")
def test_shaurya_two_morning_followups_across_signed_sessions(postgres_database_url, tmp_path):
    identity = source_identity()
    bound_path = ASSETS / "bound.json"
    bound = json.loads(bound_path.read_text()) if bound_path.is_file() else None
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
        signed, _ = asyncio.run(
            seed(
                pool.connection,
                tmp_path / "fixture",
                fresh=False,
                morning=True,
                clock=SimpleNamespace(now=clock),
                staff_display_names=DEMO_STAFF_NAMES,
            )
        )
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
                result = journey(browser, host, signed, clock)
            finally:
                browser.close()
        finally:
            host.stop()
    assert source_identity() == identity, "Shaurya runtime sources changed during the signed proof"
    if bound:
        assert release.release_id.endswith(bound["source_sha256"][:12])
        for name, digest in result["compiled_assets"].items():
            assert bound["assets"][name.lstrip("/")] == digest
    (receipts / "result.json").write_text(
        json.dumps(
            {
                "source": identity,
                "source_sha256": bound["source_sha256"] if bound else identity["sha256"],
                **result,
            },
            indent=2,
        )
        + "\n"
    )
