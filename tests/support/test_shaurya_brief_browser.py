"""Opt-in Chrome proof against the signed synthetic host and compiled web assets.

Set FYRALIS_SHAURYA_BRIEF_RECEIPTS to a fresh directory and
FYRALIS_SHAURYA_BRIEF_ASSETS to a compiled build. Set FYRALIS_PLAYWRIGHT and
FYRALIS_CHROMIUM_CHANNEL for the installed Chrome. The PostgreSQL fixture owns
and retires a disposable database. Set FYRALIS_SHAURYA_BRIEF_BASELINE=1 with the
prior compiled assets to reproduce the missing executive home.
"""

import asyncio
import json
import os
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from types import SimpleNamespace
from urllib.parse import unquote, urlencode, urlsplit

import pytest
import uvicorn
from psycopg import sql
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

from fyralis.app.database_scope import reset_pool_connection
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.tools import ArtifactRef, PostgresToolAuthority
from scripts.serve_company_preview import preview_host
from scripts.serve_shaurya_demo import OPERATOR, SOURCE, STAFF, prepare_sales_question, seed
from tests.product.test_staff_workflow_presets import _CASES
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.browser.pilot_journey import click, contains
from tests.support.packaged_pilot.pilot_host import Host, Session
from tests.support.shaurya_brief_decision import issue_dispatch_review
from tests.support.staff_workflow_host import IMPORTER
from tests.support.staff_workflow_qualification_journey import records

ROOT = Path(__file__).resolve().parents[2]
ASSETS = Path(os.environ.get("FYRALIS_SHAURYA_BRIEF_ASSETS", ROOT / "plugins/web/client/dist"))
RECEIPTS = os.environ.get("FYRALIS_SHAURYA_BRIEF_RECEIPTS")
BASELINE = os.environ.get("FYRALIS_SHAURYA_BRIEF_BASELINE") == "1"
ROLES = (OPERATOR, STAFF, IMPORTER)
INDEX = "/api/work/staff-cases/workspace"
COLLECTIONS = INDEX + "/collections"
BRIEF_HEADING = "Morning brief"
INVOICE_CASE = "Cobalt · F-73"
PRIOR_BALANCE = "235,000 NPR"
REVISED_BALANCE = "195,000 NPR"
PRIOR_HEADLINE = "NPR 235,000 is still overdue"
REVISED_HEADLINE = "NPR 195,000 is still overdue"
ALLOCATION_FILE = "bank-allocations.csv"


def start_host(host, signed, *, roles=ROLES, assets=ASSETS, baseline=BASELINE, follow_ups=False):
    profiles = []
    for role in roles:
        secret = SecretStr(host.credentials[role].read_text())
        app = ProductGoalBrowserHttpApp(
            signed.runtime,
            bearer_secret=secret,
            policy=signed.policies[role],
            origin=host.origin,
            secure_cookie=False,
            direct_local_access=True,
            require_session_context=True,
            release_id=host.release.release_id,
            shaurya_workspace=True,
            shaurya_workflow_home=True,
            staff_questions=signed.mailbox if role in signed.mailbox.members else None,
            operation_availability={"ask": False, "goal_create": False},
            **({"shaurya_morning_brief": role == OPERATOR} if not baseline else {}),
            **({"shaurya_follow_up_issuer": role == OPERATOR} if follow_ups else {}),
        )
        profiles.append((secret, app))
    product = profiles[0][1] if baseline else ProductOperatorRouter(tuple(profiles))
    app = preview_host(product, assets, work_writes=True)
    host.server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", log_level="warning", proxy_headers=False)
    )
    host.thread = Thread(target=host.server.run, kwargs={"sockets": [host.sock]})
    host.thread.start()
    deadline = monotonic() + 8
    while not host.server.started and host.thread.is_alive() and monotonic() < deadline:
        sleep(0.02)
    assert host.server.started, "Signed local preview failed to start"


def observed_business_state(connect):
    tables = (
        "semantic_runs.goal_versions",
        "semantic_runs.authority_binding_versions",
        "semantic_runs.decision_versions",
        "tool_execution.staff_case_subscriptions",
        "tool_execution.staff_cases",
        "tool_execution.work",
        "tool_execution.work_events",
        "tool_execution.staff_questions",
        "tool_execution.staff_question_replies",
        "evidence.source_items",
        "product_private.ask_thread_turns",
    )
    with connect() as connection:
        return {
            table: connection.execute(
                sql.SQL(
                    "SELECT count(*), md5(coalesce(string_agg(row, ',' ORDER BY row), '')) "
                    "FROM (SELECT to_jsonb(record)::text AS row FROM {} AS record) entries"
                ).format(sql.Identifier(*table.split(".")))
            ).fetchone()
            for table in tables
        }


def show(role, name, **fields):
    return {"do": "visible", "role": role, "name": name, "timeout": 45000, **fields}


def link(name):
    return {**click(name), "role": "link"}


def press_enter(name):
    return {"do": "press", "role": "button", "name": name, "key": "Enter"}


def assert_signed_read(observed, path, code=200):
    assert any(
        unquote(row["path"]) == path
        and row["method"] == "GET"
        and row["code"] == code
        and row["responseBoundToRequest"]
        for row in observed["network"]
    ), observed["network"]


def journey(browser, host, signed, connect, subscription, question_id, decision, receipts):
    phases = {}
    ceo, staff, importer = (Session(host, role) for role in ROLES)
    attention_path = "/api/workspace/attention"
    (staff_item,) = [
        item
        for item in staff.request("GET", attention_path)["items"]
        if item["target"].get("question_id") == question_id
    ]
    staff_read_path = f"{attention_path}/{staff_item['item_id']}/read"
    observed_staff_receipt = []

    def phase(name, *steps, role=OPERATOR):
        observed = browser.perform(
            name,
            steps,
            role=role,
            release_id=host.release.release_id,
            timeout=98,
            same_width=True,
        )
        assert observed["session"]["principal"] == role
        assert not observed["errors"], observed["errors"]
        assert all(row["code"] < 500 for row in observed["network"]), observed["network"]
        writes = [
            row
            for row in observed["network"]
            if row["method"] != "GET" and row["path"] != "/api/session"
        ]
        for write in writes:
            assert role == STAFF and write["path"] == staff_read_path
            assert write["method"] == "POST" and write["code"] == 200
            assert write["responseBoundToRequest"]
            observed_staff_receipt.append(write)
        phases[name] = {"url": observed["url"], "screenshot": observed["screenshot"]}
        return observed

    indexed = ceo.request("GET", INDEX)["workflows"]
    assert all(row["status"] == "available" and row["subscriptions"] for row in indexed)
    stock = ceo.request("GET", INDEX + "/daily")
    assert stock["coverage"] == "unknown"
    collections = ceo.request("GET", COLLECTIONS)
    (case,) = [item for item in collections["cases"] if item["key"] == ["Cobalt", "F-73"]]
    case_id = case["case_id"]
    assert case["next_actor"] == STAFF
    filters = urlencode({"subscription_id": subscription, "case_id": case_id})
    case_path = COLLECTIONS + "?" + filters
    old_original = next(row for row in case["evidence"] if row["artifact_id"] == "aged-bills.csv")
    evidence_path = COLLECTIONS + f"/cases/{case_id}/evidence/"
    exact_original = evidence_path + old_original["evidence_id"]
    snapshot = ceo.request("GET", case_path)["snapshot_id"]
    evidence_filters = urlencode({"subscription_id": subscription, "snapshot_id": snapshot})
    case_params = {
        "view": "workflow",
        "workflow": "collections",
        "subscription": subscription,
        "case": case_id,
    }
    decision_path = "/api/decisions/" + decision.decision_id
    (basis,) = decision.basis_evidence_ids
    decision_source_path = "/api/evidence/" + basis
    (waiting,) = ceo.request("GET", "/api/waiting-on-you")["items"]
    assert waiting["item_id"] == decision.decision_id
    assert waiting["user_object_id"] == ceo.identity["actor_object_id"]
    assert staff.request("GET", "/api/waiting-on-you")["items"] == []
    staff.request("GET", decision_path, status=403)
    staff.request("GET", decision_source_path, status=403)
    staff.request("GET", case_path, status=403)
    staff.request("GET", exact_original + "?" + evidence_filters, status=403)
    before = observed_business_state(connect)

    entry = phase(
        "ceo-signed-front-door",
        {"do": "login"},
        show("heading", BRIEF_HEADING),
        show("heading", "Meeting agenda"),
        show("heading", "Decisions for you"),
        show("link", f"Open case: {INVOICE_CASE}"),
        contains(PRIOR_HEADLINE),
        contains("NPR 0 posted"),
        show("button", decision.question),
    )
    assert urlsplit(entry["url"]).query == ""
    assert_signed_read(entry, INDEX)
    assert_signed_read(entry, COLLECTIONS)
    assert_signed_read(entry, attention_path)

    phase(
        "ceo-reads-partial-coverage",
        {"do": "click", "text": "Other cases and visibility"},
        contains("Source coverage is incomplete or unknown."),
        contains("Company-wide margin, cash targets and plant plans are unavailable"),
    )
    opened = phase(
        "ceo-reads-addressed-decision",
        {"do": "size", "width": 390, "height": 844},
        press_enter(decision.question),
        contains("Review this morning."),
        contains("Review only. Bring your preferred option to the meeting."),
    )
    assert_signed_read(opened, decision_path)
    original = phase(
        "ceo-reads-addressed-decision-original",
        press_enter("Decision source 1"),
        show("dialog", "Original source"),
        {"do": "click", "text": "Exact original text", "within": ".source-drawer"},
        contains("The meeting chair is asked to choose when Dispatch should review"),
        contains("This choice only sets the local review time."),
    )
    assert_signed_read(original, decision_source_path)
    phase(
        "ceo-closes-original-and-keeps-the-same-decision",
        press_enter("Close source"),
        show("dialog", "Decision workspace"),
        show("heading", decision.question),
        show("button", "Review this morning."),
        {"do": "visible", "css": ".decision-panel .source-open:focus"},
    )
    phase(
        "ceo-uses-browser-back-to-the-same-decision",
        click("Decision source 1"),
        show("dialog", "Original source"),
        {"do": "back"},
        {"do": "absent", "role": "dialog", "name": "Original source"},
        show("dialog", "Decision workspace"),
        show("heading", decision.question),
    )
    phase(
        "ceo-returns-from-decision",
        click("Close decision workspace"),
        show("heading", BRIEF_HEADING),
        {"do": "visible", "css": ".morning-brief-decisions button:focus"},
        {"do": "size", "width": 1440, "height": 900},
    )
    assert ceo.request("GET", decision_path)["status"] == "open"

    opened = phase(
        "ceo-opens-exact-case-and-original",
        link(f"Open case: {INVOICE_CASE}"),
        {"do": "identity", "params": case_params},
        show("heading", INVOICE_CASE),
        contains(PRIOR_BALANCE),
        {"do": "click", "text": "Sources", "within": "#workflow-case-inspector"},
        click("Open aged-bills.csv"),
        show("dialog", "Original source"),
        contains("bill: F-73"),
    )
    assert_signed_read(opened, exact_original)
    assert "bill: F-72" not in opened["body"]
    phase(
        "ceo-returns-from-case",
        click("Close source"),
        link("Back to morning brief"),
        {"do": "identity", "params": {"view": "morning-brief"}},
        show("heading", BRIEF_HEADING),
        show("link", f"Open case: {INVOICE_CASE}"),
    )

    ordinary = phase(
        "ordinary-user-keeps-signed-staff-inbox",
        {"do": "login"},
        show("heading", "Workflows"),
        {"do": "absent", "role": "link", "name": BRIEF_HEADING},
        link("Needs my attention"),
        show("button", "Staff question", exact=False),
        click("Staff question", exact=False),
        show("textbox", "Your reply"),
        {"do": "identity", "params": {"question": question_id}},
        role=STAFF,
    )
    assert decision.question not in ordinary["body"]
    denied = phase(
        "ordinary-user-cannot-open-brief-or-exact-ceo-case",
        {"do": "open", "url": "/?view=morning-brief"},
        contains("Morning brief is unavailable for this account."),
        {"do": "absent", "role": "heading", "name": "Meeting agenda"},
        {"do": "open", "url": "/?" + urlencode(case_params)},
        contains("unavailable"),
        {"do": "absent", "role": "heading", "name": INVOICE_CASE},
        role=STAFF,
    )
    assert PRIOR_BALANCE not in denied["body"]
    assert observed_business_state(connect) == before

    row = deepcopy(_CASES["collections"]["fresh"][ALLOCATION_FILE])
    filename, payment = _CASES["collections"]["revisions"][0]
    assert filename == ALLOCATION_FILE
    row.append(payment)
    correction = signed.source_payload(SOURCE, filename, records(row), expected_revision=1)
    accepted = importer.request(
        "POST",
        "/api/artifacts",
        correction.model_dump(mode="json"),
        status=201,
    )
    revised = ArtifactRef.model_validate(accepted["artifact"])
    assert revised.logical_revision == 2
    assert ceo.request("GET", COLLECTIONS)["coverage"] == "stale"
    after_import = observed_business_state(connect)
    stale = phase(
        "ceo-refresh-with-stale-case",
        click("Refresh brief"),
        {"do": "click", "text": "Other cases and visibility"},
        contains("Stale source snapshot."),
    )
    assert_signed_read(stale, COLLECTIONS)
    assert PRIOR_HEADLINE not in stale["body"]
    assert REVISED_HEADLINE not in stale["body"]
    assert observed_business_state(connect) == after_import

    owner = signed.principals[OPERATOR]
    signed.work.staff_cases.poll(owner)
    current = ceo.request("GET", case_path)
    assert current["coverage"] == "current"
    assert current["selected_case"]["case_id"] == case_id
    (row,) = [item for item in current["domain"]["records"] if item["native_case_id"] == case_id]
    assert {cell["id"]: cell["value"] for cell in row["cells"]}["overdue_balance"] == "195000"
    caught_up = observed_business_state(connect)
    refreshed = phase(
        "ceo-refresh-sees-corrected-balance",
        click("Refresh brief"),
        contains(REVISED_HEADLINE),
        contains("NPR 40,000 posted"),
        show("link", f"Open case: {INVOICE_CASE}"),
    )
    assert_signed_read(refreshed, COLLECTIONS)
    assert refreshed["session"] == entry["session"]
    assert not any(row["path"] == "/api/session" for row in refreshed["network"])
    assert PRIOR_HEADLINE not in refreshed["body"]
    revised_original = phase(
        "ceo-reads-corrected-cited-original",
        link(f"Open case: {INVOICE_CASE}"),
        {"do": "identity", "params": case_params},
        show("heading", INVOICE_CASE),
        contains(REVISED_BALANCE),
        {"do": "click", "text": "Sources", "within": "#workflow-case-inspector"},
        click("Open bank-allocations.csv"),
        show("dialog", "Original source"),
        contains("posting: Z3"),
        contains("allocated_rupees: 40000"),
    )
    assert_signed_read(revised_original, evidence_path + revised.evidence_id)
    phase(
        "ceo-mobile-returns-to-updated-brief",
        click("Close source"),
        {"do": "size", "width": 390, "height": 844},
        link("Back to morning brief"),
        show("heading", BRIEF_HEADING),
        contains(REVISED_HEADLINE),
    )
    assert observed_business_state(connect) == caught_up

    principal = signed.principals[IMPORTER]
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda p, tenant: p == principal and tenant == principal.tenant_id,
        publication_fence=signed.work.authority.publication_fence,
    )
    grant = authority.grant(owner, RECORDS_CHECK)
    narrowed = grant.model_copy(update={"resource_ids": grant.resource_ids - {SOURCE}})
    authority.put_grant(principal, narrowed, expected=grant)
    try:
        revoked = phase(
            "ceo-loses-workflow-authority-during-session",
            click("Refresh brief"),
            contains("No meeting items could be confirmed from the available records."),
            {"do": "click", "text": "Other cases and visibility"},
            contains("Unavailable to this account"),
        )
        assert_signed_read(revoked, INDEX)
        assert REVISED_HEADLINE not in revoked["body"]
        ceo.request("GET", case_path, status=403)
    finally:
        authority.put_grant(principal, grant, expected=narrowed)
    restored = phase(
        "ceo-restores-workflow-visibility-with-refresh",
        click("Refresh brief"),
        contains(REVISED_HEADLINE),
        show("link", f"Open case: {INVOICE_CASE}"),
    )
    assert_signed_read(restored, COLLECTIONS)
    assert observed_business_state(connect) == caught_up
    assets = restored["assets"]
    assert any(path.endswith(".js") for path in assets)
    assert any(path.endswith(".css") for path in assets)
    for path, digest in assets.items():
        assert sha256((ASSETS / path.lstrip("/")).read_bytes()).hexdigest() == digest
    with connect() as connection:
        db_name, db_oid = connection.execute(
            "SELECT datname, oid FROM pg_database WHERE datname = current_database()"
        ).fetchone()

    (receipts / "result.json").write_text(
        json.dumps(
            {
                "release": host.release.release_id,
                "assets": assets,
                "owned_fixture_database": {
                    "name": db_name,
                    "oid": db_oid,
                    "source": "empty template",
                },
                "phases": phases,
                "business_writes_from_browser": [],
                "ordinary_inbox_read_receipts": observed_staff_receipt,
                "business_tables_unchanged_during_browser_phases": list(caught_up),
                "paid_model_calls": 0,
                "case_id": case_id,
                "subscription_id": subscription,
                "decision_id": decision.decision_id,
                "source_correction": {
                    "artifact": filename,
                    "logical_revision": revised.logical_revision,
                    "observed_stale_before_native_poll": True,
                    "overdue_before_npr": 235000,
                    "overdue_after_npr": 195000,
                },
            },
            indent=2,
        )
        + "\n"
    )


@pytest.mark.skipif(not RECEIPTS, reason="opt-in compiled Chrome proof")
def test_shaurya_signed_morning_brief(postgres_database_url, tmp_path):
    assert (ASSETS / "index.html").is_file(), "Build the browser assets first"
    identity = ASSETS / "release-id.json"
    release = SimpleNamespace(
        release_id=json.loads(identity.read_text())["release_id"] if identity.exists() else None
    )
    receipts = Path(RECEIPTS)
    receipts.mkdir(mode=0o700, parents=True, exist_ok=False)
    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        signed, subscription = asyncio.run(
            seed(
                pool.connection,
                tmp_path / "fixture",
                fresh=False,
                morning=not BASELINE,
            )
        )
        if not BASELINE:
            question_id = prepare_sales_question(signed, subscription)
            decision = issue_dispatch_review(signed)
        host = Host(tmp_path, release, ROOT, roles=ROLES)
        try:
            start_host(host, signed)
            browser = PilotBrowser(
                receipts,
                {
                    "origin": host.origin,
                    "roles": list(ROLES),
                    **{role: {"credential_file": str(host.credentials[role])} for role in ROLES},
                },
            )
            try:
                if BASELINE:
                    browser.perform(
                        "ceo-signed-front-door",
                        [{"do": "open", "url": "/"}, show("heading", BRIEF_HEADING, timeout=5000)],
                        role=OPERATOR,
                        release_id=release.release_id,
                    )
                else:
                    journey(
                        browser,
                        host,
                        signed,
                        pool.connection,
                        subscription,
                        question_id,
                        decision,
                        receipts,
                    )
            finally:
                browser.close()
        finally:
            host.stop()
