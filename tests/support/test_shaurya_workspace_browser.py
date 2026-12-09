"""Opt-in compiled Chrome journey on today's signed synthetic native host.

Build plugins/web/client/dist with npm run build, set FYRALIS_PLAYWRIGHT and FYRALIS_CHROMIUM_CHANNEL
for the installed Chrome, and set FYRALIS_SHAURYA_BROWSER_RECEIPTS to a fresh directory.
Set FYRALIS_SHAURYA_BROWSER_RUNTIME to a sealed package root and import from it to
verify the installed source and assets together. The pytest PostgreSQL fixture
owns and retires the empty synthetic database.
"""

import json
import os
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from types import SimpleNamespace
from urllib.parse import unquote, urlencode

import pytest
import uvicorn
from psycopg_pool import ConnectionPool
from pydantic import SecretStr

import fyralis
from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations.local_formats import CSV, write_table
from fyralis.foundation import FrozenClock
from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from fyralis.tools import ArtifactRef
from scripts.serve_company_preview import preview_host
from tests.product.test_staff_workflow_presets import _CASES, NoModel
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.browser.pilot_journey import click, contains
from tests.support.packaged_pilot.pilot_host import Host, Session
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records

ROOT = Path(__file__).resolve().parents[2]
RECEIPTS = os.environ.get("FYRALIS_SHAURYA_BROWSER_RECEIPTS")
ASSETS = Path(os.environ.get("FYRALIS_SHAURYA_BROWSER_ASSETS", ROOT / "plugins/web/client/dist"))
RUNTIME = os.environ.get("FYRALIS_SHAURYA_BROWSER_RUNTIME")
SOURCE = "company-records"
FINANCE = "finance-operator"
LEGACY = "legacy-reader"
ROLES = (FINANCE, "sales", "finance", IMPORTER, LEGACY)
CASE_PATH = "/api/work/staff-cases"
COLLECTIONS_PATH = CASE_PATH + "/workspace/collections"
QUESTIONS = "/api/work/web-staff-questions"
ALLOCATIONS = "bank-allocations.csv"
COLLECTIONS_TITLE = "Payment collections"
CASE_QUESTION = "What remains on this invoice and promise?"
ASK_FOLLOW_UP = "Who reported the promise?"


class ScopedAsk(NoModel):
    """Script the semantic response while letting the native host bind every read."""

    def __init__(self):
        self.turns = []

    def interpret_ask_turn(self, *, message, context):
        selected = context["selected_data"]
        assert selected["domain"] == "collections"
        case = selected["facts"]["case"]
        assert case["key"] == ["Cobalt", "F-73"]
        assert case["evidence"] and case["work_links"]
        (record,) = selected["facts"]["records"]
        assert record["label"] == "Cobalt / F-73" and record["source_refs"]
        values = {cell["id"]: cell["value"] for cell in record["cells"]}
        self.turns.append({"message": message, "values": values, "case_id": case["case_id"]})
        assert (values["overdue_balance"], values["remaining_promise"]) == ("210000", "40000")
        if message == ASK_FOLLOW_UP:
            assert CASE_QUESTION in context["conversation"]
            (report,) = case["reports"]
            assert report["recipient"] == "sales"
            return {"route": "data", "reply": "Sales reported the promise."}
        assert message == CASE_QUESTION
        return {
            "route": "data",
            "reply": (
                "Cobalt F-73 has NPR 210,000 outstanding "
                "and NPR 40,000 left on its reviewed promise."
            ),
        }


def collections_cells(rows, case_id):
    (record,) = [row for row in rows if row["native_case_id"] == case_id]
    return {cell["id"]: cell["value"] for cell in record["cells"]}


def open_path(url):
    return {"do": "open", "url": url}


def click_link(name):
    return {**click(name), "role": "link"}


def role_visible(role, name, **options):
    return {"do": "visible", "role": role, "name": name, "timeout": 45000, **options}


def workspace_url(*, subscription=None, case=None, setup=False):
    selected = {"view": "workflow", "workflow": "collections"}
    if subscription:
        selected["subscription"] = subscription
    if case:
        selected["case"] = case
    if setup:
        selected["setup"] = "1"
    return "/?" + urlencode(selected)


def text_input(name, value, **options):
    return {"do": "type", "role": "textbox", "name": name, "value": value, **options}


def open_original(button):
    return (
        click(button),
        role_visible("dialog", "Original source"),
        role_visible("heading", "fresh-aged-bills.csv", within=".source-drawer"),
        contains("bill: F-73"),
    )


def check_original(result, case_id, source_id):
    expected = COLLECTIONS_PATH + "/cases/" + case_id + "/evidence/" + source_id
    assert any(
        unquote(row["path"]) == expected and row["code"] == 200 and row["responseBoundToRequest"]
        for row in result["network"]
    ), result["network"]
    assert "Row 2" in result["body"] and "bill: F-72" not in result["body"]


def start_browser_host(host, signed, preset):
    profiles = []
    for role in ROLES:
        secret = SecretStr(host.credentials[role].read_text())
        profile = ProductGoalBrowserHttpApp(
            signed.runtime,
            bearer_secret=secret,
            policy=signed.policies[role],
            origin=host.origin,
            secure_cookie=False,
            require_session_context=True,
            release_id=host.release.release_id,
            shaurya_workspace=role != LEGACY,
            operation_availability={"ask": role == FINANCE},
            staff_questions=signed.mailbox if role in signed.mailbox.members else None,
            importer_setups={"collections": preset.sources} if role == IMPORTER else None,
        )
        profiles.append((secret, profile))
    runtime_root = Path(RUNTIME).resolve() if RUNTIME else None
    if runtime_root:
        assert Path(fyralis.__file__).resolve() == runtime_root / "src/fyralis/__init__.py"
        assert (
            Path(preview_host.__code__.co_filename).resolve()
            == runtime_root / "scripts/serve_company_preview.py"
        )
    app = preview_host(
        ProductOperatorRouter(tuple(profiles)),
        ASSETS,
        work_writes=True,
        release_manifest=runtime_root / "release.json" if runtime_root else None,
        runtime_root=runtime_root,
    )
    host.server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", log_level="warning", proxy_headers=False)
    )
    host.thread = Thread(target=host.server.run, kwargs={"sockets": [host.sock]})
    host.thread.start()
    deadline = monotonic() + 8
    while not host.server.started and host.thread.is_alive() and monotonic() < deadline:
        sleep(0.02)
    assert host.server.started, "Signed local preview failed to start"


def post_export(signed, importer, name, table, previous=None):
    payload = signed.source_payload(SOURCE, "fresh-" + name, records(table), previous)
    accepted = importer.request(
        "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
    )
    return ArtifactRef.model_validate(accepted["artifact"])


def exact_case(finance, case_id, subscription):
    return finance.request(
        "GET",
        COLLECTIONS_PATH + "?" + urlencode({"case_id": case_id, "subscription_id": subscription}),
    )


def case_work_until(signed, work_id, status):
    owner = signed.principals[FINANCE]
    for _ in range(32):
        frame = signed.work.work.tick(owner, work_id)
        assert not frame.model_calls
        if frame.status == status:
            return frame
        assert frame.status in {"queued", "running"}, (frame.status, frame.messages)
    pytest.fail(f"Native Work did not reach {status}")


def journey(browser, host, signed, native, ask, receipts):
    phases = {}

    def phase(name, *steps, role=FINANCE, **checks):
        result = browser.perform(
            name, steps, role=role, release_id=host.release.release_id, timeout=130, **checks
        )
        assert result["session"]["principal"] == role, result
        assert not result["errors"], result["errors"]
        assert all(item["code"] < 500 for item in result["network"]), result["network"]
        phases[name] = {"url": result["url"], "screenshot": result["screenshot"]}
        return result

    finance, importer, sales, other = [
        Session(host, role) for role in (FINANCE, IMPORTER, "sales", "finance")
    ]
    data = deepcopy(native["fresh"])
    bad_allocations = deepcopy(data[ALLOCATIONS])
    bad_allocations[0][1] = "wrong_invoice"
    post_export(signed, importer, "aged-bills.csv", data["aged-bills.csv"])
    post_export(signed, importer, ALLOCATIONS, bad_allocations)
    corrected = receipts / "correct-allocations.csv"
    corrected.write_bytes(write_table(records(data[ALLOCATIONS]), CSV))

    phase(
        "finance-entry",
        {"do": "login"},
        role_visible("textbox", "Ask Fyralis"),
        role_visible("link", COLLECTIONS_TITLE, within=".shaurya-workflow-directory"),
        same_width=True,
    )
    phase(
        "collections-route",
        {**click_link(COLLECTIONS_TITLE), "within": ".shaurya-workflow-directory"},
        click("Review setup"),
        contains("Correction needed"),
        contains("Ask a source importer"),
    )
    initially = finance.request("GET", CASE_PATH)
    assert initially["subscription_ids"] == []
    assert sales.request("GET", QUESTIONS)["questions"] == []

    phase(
        "importer-corrects-mapping",
        {"do": "login"},
        open_path(workspace_url(setup=True)),
        {
            **click("Correct export"),
            "within": ".preset-setup-export:has-text('Posted bank allocations')",
        },
        {"do": "file", "name": "CSV export", "path": str(corrected)},
        click("Import corrected export"),
        contains("Imported Posted bank allocations, revision 2"),
        {"do": "absent", "name": "Activate follow-up"},
        role=IMPORTER,
    )
    phase(
        "finance-reviews-corrected-source",
        click("Refresh accepted exports"),
        contains("Recipients in Fyralis"),
        contains("Employee sales"),
        click("Review follow-up"),
        contains("Approve these source revisions"),
    )
    assert finance.request("GET", CASE_PATH)["subscription_ids"] == []
    assert sales.request("GET", QUESTIONS)["questions"] == []

    phase(
        "finance-activates-explicitly",
        click("Activate follow-up"),
        role_visible("heading", COLLECTIONS_TITLE),
    )
    (subscription,) = finance.request("GET", CASE_PATH)["subscription_ids"]
    native_path = CASE_PATH + "/" + subscription
    signed.work.staff_cases.poll(signed.principals[FINANCE])
    (case,) = finance.request("GET", native_path)["cases"]
    assert case["key"] == native["expected"]["key"] and case["value"] == "235000"
    case_id = case["case_id"]
    (work_id,) = case["work_ids"]
    waiting = case_work_until(signed, work_id, "waiting")
    case_url = workspace_url(subscription=subscription, case=case_id)
    case_title = " · ".join(case["key"])
    phase(
        "finance-opens-case",
        {"do": "identity", "params": {"subscription": subscription}},
        click("Refresh"),
        role_visible("link", case_title),
        click_link(case_title),
        {"do": "identity", "params": {"case": case_id, "subscription": subscription}},
        role_visible("heading", case_title),
        contains("235,000 NPR"),
        contains("No payment promise recorded"),
        role_visible("button", "Staff questions and replies"),
    )
    selected = exact_case(finance, case_id, subscription)["selected_case"]
    assert selected["next_actor"] == "sales" and selected["evidence"]

    (opening_source,) = [source for source in selected["evidence"] if source["revision"] == 1]
    source_id = opening_source["evidence_id"]
    source = phase(
        "finance-opens-source",
        {"do": "click", "text": "Sources", "within": "#workflow-case-inspector"},
        *open_original("Open fresh-aged-bills.csv"),
    )
    check_original(source, case_id, source_id)
    work_view = phase(
        "finance-opens-native-work",
        open_path(case_url),
        role_visible("button", "Open work"),
        {"do": "record-work-read", "id": work_id},
        click("Open work"),
        {"do": "identity", "params": {"work": work_id}},
        role_visible("region", "Selected work"),
        {"do": "visible", "text": "Waiting for an update", "within": ".work-selected-detail"},
    )
    expected_work = {
        "command_id": work_id,
        "outcome": waiting.request.outcome,
        "status": "waiting",
    }
    assert any(
        unquote(item["path"]) in {"/api/work", "/api/work/" + work_id}
        and item["code"] == 200
        and item.get("responseBoundToRequest")
        and item["receipt"] == expected_work
        for item in work_view["wires"]
    ), work_view["wires"]

    (question,) = sales.request("GET", QUESTIONS)["questions"]
    question_id = question["question_id"]
    question_path = QUESTIONS + "/" + question_id
    assert other.request("GET", QUESTIONS)["questions"] == []
    other.request("GET", question_path, status=403)
    starter = "Our contractor is late. Cobalt promises to pay NPR 65,000 on December 9."
    phase(
        "sales-opens-addressed-question",
        {"do": "login"},
        click_link("Needs my attention"),
        role_visible("button", "Staff question", exact=False),
        click("Staff question", exact=False),
        {"do": "identity", "params": {"question": question_id}},
        {"do": "reload"},
        role_visible("textbox", "Your reply"),
        role="sales",
    )
    assert sales.request("GET", question_path)["question"]["replies"] == []
    response = phase(
        "sales-submits-signed-reply",
        text_input("Your reply", starter),
        click("Send reply"),
        contains("Reply received."),
        role="sales",
    )
    assert any(
        item["method"] == "POST"
        and item["path"] == question_path
        and item["code"] == 200
        and item["responseBoundToRequest"]
        for item in response["network"]
    )
    (reply,) = sales.request("GET", question_path)["question"]["replies"]
    assert reply["text"] == starter
    assert finance.request("GET", "/api/work/" + work_id)["work"]["status"] == "waiting"

    phase(
        "finance-reviews-reported-promise",
        open_path(case_url),
        role_visible("heading", case_title),
        click("Staff questions and replies"),
        {
            "do": "visible",
            "css": "#workflow-case-inspector input[type=datetime-local]",
            "timeout": 45000,
        },
        {
            "do": "type",
            "css": "#workflow-case-inspector input[type=datetime-local]",
            "value": "2026-12-09T01:00",
        },
        text_input("Reported amount (optional)", "65000"),
        click("Record this reply"),
        {"do": "click", "text": "Staff reports", "within": "#workflow-case-inspector"},
        contains(starter),
    )
    reviewed = finance.request("GET", native_path)["cases"][0]
    assert reviewed["case_id"] == case_id and reviewed["progress"]["promised"] == "65000"
    assert signed.work.staff_question_intake.poll(signed.principals[FINANCE], work_id)
    case_work_until(signed, work_id, "completed")

    movements = []
    for revision, ((filename, movement), balance, promise) in enumerate(
        zip(native["revisions"], ("195000", "210000"), ("25000", "40000"), strict=True), 3
    ):
        data[filename].append(movement)
        changed = post_export(signed, importer, filename, data[filename], revision - 1)
        assert changed.logical_revision == revision
        signed.work.staff_cases.poll(signed.principals[FINANCE])
        scoped = exact_case(finance, case_id, subscription)
        assert scoped["selected_case"]["case_id"] == case_id
        values = collections_cells(scoped["domain"]["records"], case_id)
        assert (values["overdue_balance"], values["remaining_promise"]) == (balance, promise)
        phase(
            "finance-partial-payment" if revision == 3 else "finance-reversal",
            {"do": "reload"},
            role_visible("heading", case_title),
            contains(f"{int(balance):,} NPR"),
            contains(f"{int(promise):,} NPR"),
        )
        movements.append(
            {
                "revision": revision,
                "balance_npr": balance,
                "promise_npr": promise,
                "snapshot": scoped["snapshot_id"],
                "evidence": scoped["selected_case"]["evidence"],
            }
        )

    answer = phase(
        "finance-asks-with-case-context",
        click("Ask about this case"),
        text_input("Ask Fyralis", CASE_QUESTION),
        click("Send to Fyralis"),
        {"do": "answer", "message": CASE_QUESTION},
        contains("NPR 40,000 left"),
    )
    (submitted,) = [
        wire for wire in answer["wires"] if wire["path"] == "/api/ask" and wire["method"] == "POST"
    ]
    scope = {
        "subscription_id": subscription,
        "snapshot_id": movements[-1]["snapshot"],
        "case_id": case_id,
    }
    assert submitted["input"]["workspace_scope"] == scope
    thread = submitted["input"]["thread_id"]
    cited = phase(
        "finance-opens-cited-ask-original",
        *open_original("Open original source · Revision 1 · Rows 2"),
    )
    check_original(cited, case_id, source_id)
    phase(
        "finance-reopens-and-follows-up-in-ask",
        click("Close source"),
        {"do": "identity", "params": {"thread": thread}},
        {"do": "reload"},
        {**contains("NPR 40,000 left"), "timeout": 45000},
        text_input("Ask Fyralis", ASK_FOLLOW_UP),
        click("Send to Fyralis"),
        {"do": "answer", "message": ASK_FOLLOW_UP},
        contains("Sales reported the promise."),
    )
    saved = finance.request("GET", "/api/ask/threads/" + thread)
    assert saved["workspace_scope"] == scope
    assert [turn["message"] for turn in ask.turns] == [CASE_QUESTION, ASK_FOLLOW_UP]

    phase(
        "sales-cannot-open-finance-case",
        open_path(case_url),
        contains("unavailable"),
        {"do": "absent", "role": "heading", "name": case_title},
        role="sales",
    )
    mobile = phase(
        "finance-mobile-reloads-exact-case",
        {"do": "size", "width": 320, "height": 710},
        open_path(case_url),
        role_visible("heading", case_title),
        {"do": "shaurya-header-layout"},
        {"do": "size", "width": 390, "height": 844},
        {"do": "reload"},
        {"do": "identity", "params": {"case": case_id, "subscription": subscription}},
        {"do": "shaurya-header-layout"},
        contains("210,000 NPR"),
        contains("40,000 NPR"),
        same_width=True,
    )
    phase(
        "legacy-home",
        {"do": "login"},
        contains("Home"),
        {"do": "absent", "role": "link", "name": COLLECTIONS_TITLE},
        role=LEGACY,
    )

    (receipts / "result.json").write_text(
        json.dumps(
            {
                "release": host.release.release_id,
                "assets": mobile["assets"],
                "phases": phases,
                "case_id": case_id,
                "work_id": work_id,
                "question_id": question_id,
                "subscription_id": subscription,
                "movements": movements,
                "scripted_ask": ask.turns,
                "paid_model_calls": 0,
            },
            indent=2,
        )
        + "\n"
    )


@pytest.mark.skipif(not RECEIPTS, reason="opt-in compiled browser proof")
def test_shaurya_signed_browser_journey(postgres_database_url, tmp_path):
    assert (ASSETS / "index.html").is_file(), "Build the actual browser assets first"
    identity = ASSETS / "release-id.json"
    release = SimpleNamespace(
        release_id=json.loads(identity.read_text())["release_id"] if identity.exists() else None
    )
    receipts = Path(RECEIPTS)
    receipts.mkdir(mode=0o700, parents=True, exist_ok=False)
    native = _CASES["collections"]
    clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
    provider = NoModel()
    contextual_ask = ScopedAsk()
    preset = StaffPresetInputs.model_validate(
        {
            "sources": {
                filename: {"resource_id": SOURCE, "artifact_id": "fresh-" + filename}
                for filename in native["fresh"]
            },
            "staff": {role: role for role in native["business_checks"]["required_roles"]},
        }
    )
    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        signed = mount_staff_workflow_host(
            pool.connection,
            tmp_path / "native",
            clock=clock,
            ask_model=contextual_ask,
            work_model=provider,
            author_model=provider,
            sources=(SOURCE,),
            staff=(*native["staff"], LEGACY),
            owner=FINANCE,
            company_name="Shaurya Cement · Synthetic fixture",
            staff_channel="web",
            staff_workflow_presets={"collections": preset},
        )
        host = Host(tmp_path, release, ROOT, roles=ROLES)
        try:
            start_browser_host(host, signed, preset)
            browser = PilotBrowser(
                receipts,
                {
                    "origin": host.origin,
                    "roles": [FINANCE, "sales", LEGACY, IMPORTER],
                    **{
                        role: {"credential_file": str(host.credentials[role])}
                        for role in (FINANCE, "sales", LEGACY, IMPORTER)
                    },
                },
            )
            try:
                journey(browser, host, signed, native, contextual_ask, receipts)
            finally:
                browser.close()
        finally:
            host.stop()
