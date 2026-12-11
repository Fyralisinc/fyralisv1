"""Signed, provider-free order, delivery dispute, and partial-payment rehearsal.

Set FYRALIS_SHAURYA_DAMAGED_BAG_RECEIPTS to a fresh directory and use the existing
signed pilot browser's Chrome, Playwright, and compiled asset settings.
"""

import json
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, urlencode

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.tools import PostgresToolAuthority
from scripts.serve_shaurya_demo import OPERATOR
from tests.product.test_staff_workflow_presets import NoModel
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.pilot_host import Host, Session
from tests.support.staff_workflow_host import IMPORTER, PREVIEW, mount_staff_workflow_host
from tests.support.test_shaurya_brief_browser import INDEX, ROOT, show, start_host

DEALER, BILL, ORDER, SHIPMENT, RECEIPT = (
    "Himalayan Suppliers",
    "HS-104",
    "HS-PO-104",
    "HS-TRUCK-104",
    "HS-GRN-104",
)
LINE = "2"
LOGISTICS = "logistics"
OWNER_LABEL = "Sita Rana (Logistics)"
ROLES = (OPERATOR, IMPORTER, LOGISTICS, "sales", "finance", "dispatch", "receiving")
AGING, BANK, PROMISES = "aged-bills.csv", "bank-allocations.csv", "sales-promises.csv"
OPENING, PARTIAL = "2026-12-07T17:00:00+05:45", "2026-12-08T17:00:00+05:45"
DUE = "2026-12-11T17:00:00+05:45"
CASE_ROOT = "/api/work/staff-cases"
ATTENTION = "/api/workspace/attention"
FOLLOW_UP = "/api/workspace/follow-ups"
DISPUTE = f"Investigate 100 damaged bags on shipment {SHIPMENT}, line {LINE}, receipt {RECEIPT}."
REPORT = (
    "The receiving note records 100 damaged bags. "
    "Logistics is checking the damage and no credit note has been issued."
)
RECEIPTS = os.environ.get("FYRALIS_SHAURYA_DAMAGED_BAG_RECEIPTS")
ASSETS = Path(os.environ.get("FYRALIS_SHAURYA_FOLLOWUP_ASSETS", ROOT / "plugins/web/client/dist"))
FILES = {
    "collections": (AGING, BANK),
    "orders": ("demand-book.csv", "signed-acceptances.csv"),
    "dispatch": ("gate-loads.csv", "receiver-notes.csv"),
}


def _setup(connect, directory, clock):
    model = NoModel()
    presets = {
        kind: StaffPresetInputs.model_validate(
            {
                "sources": {file: {"resource_id": file, "artifact_id": file} for file in files},
                "staff": {role: role for role in PRESETS[kind].roles},
                **(
                    {
                        "collections_cutoff": "17:00:00",
                        "collections_promises": {"resource_id": PROMISES, "artifact_id": PROMISES},
                    }
                    if kind == "collections"
                    else {}
                ),
            }
        )
        for kind, files in FILES.items()
    }
    return mount_staff_workflow_host(
        connect,
        directory,
        clock=clock,
        ask_model=model,
        work_model=model,
        author_model=model,
        sources=(*(file for files in FILES.values() for file in files), PROMISES),
        staff=tuple(role for role in ROLES if role not in (OPERATOR, IMPORTER)),
        owner=OPERATOR,
        company_name="Shaurya Cement (simulated damaged-bag case)",
        staff_channel="web",
        staff_display_names={LOGISTICS: OWNER_LABEL},
        staff_workflow_presets=presets,
    )


def _upload(signed, importer, file, rows, *, previous=None):
    payload = signed.source_payload(file, file, rows, expected_revision=previous)
    result = importer.request("POST", "/api/artifacts", payload.model_dump(mode="json"), status=201)
    assert result["artifact"]["logical_revision"] == (previous or 0) + 1
    return result["artifact"]


def _finance_exports(signed, importer, cutoff, *, partial=False):
    invoice = {
        "account": DEALER,
        "bill": BILL,
        "overdue_rupees": "5000000",
        "days_late": "24",
        "rep": "sales",
        "request": ORDER,
        "shipment": SHIPMENT,
        "product_line": LINE,
        "reporting_cutoff": cutoff,
    }
    allocation = {"account": DEALER, "bill": BILL, "currency": "NPR", "reporting_cutoff": cutoff}
    rows = [
        allocation
        | {
            "posting": "HS-BASE-5L",
            "allocated_rupees": "500000",
            "posted_at": "2026-12-07T14:00:00+05:45",
        }
    ]
    if partial:
        rows.append(
            allocation
            | {
                "posting": "HS-PARTIAL-20L",
                "allocated_rupees": "2000000",
                "posted_at": "2026-12-08T15:00:00+05:45",
            }
        )
    previous = 1 if partial else None
    _upload(signed, importer, AGING, [invoice], previous=previous)
    _upload(signed, importer, BANK, rows, previous=previous)


def _activate(ceo, kind):
    path = f"{CASE_ROOT}/setup/{kind}"
    setup = ceo.request("GET", path)
    approved = ceo.request(
        "POST",
        path + "/review",
        {
            "request_id": f"damaged-bags-{kind}",
            "method": setup["method"],
            "sources": {item["key"]: item["reference"] for item in setup["sources"]},
        },
    )
    return ceo.request("POST", CASE_ROOT + "/confirm", {"token": approved["token"]})[
        "subscription_id"
    ]


def _original(ceo, detail, filename):
    (source,) = [
        ref for ref in detail["selected_record"]["source_refs"] if ref["artifact_id"] == filename
    ]
    case = quote(detail["selected_record"]["id"], safe="")
    filters = urlencode(
        {"subscription_id": detail["subscription_id"], "snapshot_id": detail["snapshot_id"]}
    )
    return ceo.request(
        "GET",
        f"{INDEX}/{detail['kind']}/cases/{case}/evidence/{source['evidence_id']}?{filters}",
    )["content"]


def _case(ceo, kind, subscription, key):
    url = f"{INDEX}/{kind}"
    scope = {"subscription_id": subscription}
    (record,) = [
        r
        for r in ceo.request("GET", f"{url}?{urlencode(scope)}")["domain"]["records"]
        if r["key"] == key
    ]
    return ceo.request("GET", f"{url}?{urlencode(scope | {'case_id': record['id']})}")


def _journey(connect, clock, signed, host):
    ceo, importer, logistics, sales = (
        Session(host, role) for role in (OPERATOR, IMPORTER, LOGISTICS, "sales")
    )
    _finance_exports(signed, importer, OPENING)
    order = {"dealer": DEALER, "request": ORDER, "line": LINE, "unit": "bags"}
    shipment = {"shipment": SHIPMENT, "product_line": LINE, "unit": "bags"}
    _upload(
        signed,
        importer,
        "demand-book.csv",
        [
            order
            | {"requested_bags": "800", "available_bags": "800", "credit_approved_bags": "800"},
        ],
    )
    _upload(
        signed,
        importer,
        "signed-acceptances.csv",
        [
            order | {"receipt": RECEIPT, "arrived_bags": "800", "accepted_bags": "700"},
        ],
    )
    _upload(
        signed,
        importer,
        "gate-loads.csv",
        [
            shipment | {"carrier": "Kite", "shipped": "800", "request": ORDER},
        ],
    )
    _upload(
        signed,
        importer,
        "receiver-notes.csv",
        [
            shipment
            | {"note": RECEIPT, "unloaded": "800", "accepted": "700", "damaged_bags": "100"},
        ],
    )
    _upload(
        signed,
        importer,
        PROMISES,
        [
            {
                "account": DEALER,
                "bill": BILL,
                "currency": "NPR",
                "staff": "sales",
                "amount": "3000000",
                "due_at": DUE,
                "reported_at": "2026-12-08T08:40:00+05:45",
                "text": (
                    "Himalayan Suppliers promised NPR 30 lakh on Friday "
                    "while Logistics reviews the damage."
                ),
            }
        ],
    )
    collections, orders, dispatch = (_activate(ceo, kind) for kind in FILES)
    operator = signed.principals[OPERATOR]
    signed.work.staff_cases.poll(operator)
    invoice = _case(ceo, "collections", collections, [DEALER, BILL])
    demand = _case(ceo, "orders", orders, [DEALER, ORDER, LINE])
    delivery = _case(ceo, "dispatch", dispatch, [SHIPMENT, LINE])
    assert ORDER in _original(ceo, invoice, AGING) and SHIPMENT in _original(ceo, invoice, AGING)
    assert RECEIPT in _original(ceo, demand, "signed-acceptances.csv")
    receipt = _original(ceo, delivery, "receiver-notes.csv")
    assert RECEIPT in receipt and "damaged_bags: 100" in receipt
    initial_case = invoice["selected_record"]["native_case_id"]
    assert initial_case
    ceo.request(
        "POST",
        f"{CASE_ROOT}/{collections}/{initial_case}/promise-review",
        {"logical_revision": 1, "row_number": 2},
    )

    selection = {
        "workflow": "collections",
        "subscription_id": collections,
        "case_id": invoice["selected_record"]["id"],
    }
    context = ceo.request("GET", f"{FOLLOW_UP}/record?{urlencode(selection)}")
    request = selection | {
        "snapshot_id": context["snapshot_id"],
        "command_id": "damaged-bags-hs-104",
        "owner_id": LOGISTICS,
        "due_date": "2026-12-11",
        "instruction": DISPUTE,
    }
    follow_up = ceo.request("POST", FOLLOW_UP + "/record", request)
    action = f"{FOLLOW_UP}/{follow_up['id']}"
    received = logistics.request("GET", action)
    assert received["instruction"] == DISPUTE and received["owner_id"] == LOGISTICS
    sales.request("GET", action, status=(403, 404))
    logistics.request("POST", action + "/accept", {})
    updated = logistics.request(
        "POST", action + "/updates", {"command_id": "initial-damage-review", "text": REPORT}
    )

    clock.now = lambda: datetime.fromisoformat("2026-12-09T08:55:00+05:45")
    _finance_exports(signed, importer, PARTIAL, partial=True)
    signed.work.staff_cases.poll(operator)
    fresh_ceo = Session(host, OPERATOR)
    after = _case(fresh_ceo, "collections", collections, [DEALER, BILL])
    record = after["selected_record"]
    assert record["native_case_id"] == initial_case
    cells = {cell["id"]: cell["value"] for cell in record["cells"]}
    assert (cells["overdue_balance"], cells["remaining_promise"]) == ("2500000", "1000000")

    def attention():
        (item,) = [
            item
            for item in fresh_ceo.request("GET", ATTENTION)["items"]
            if item["target"].get("follow_up_id") == follow_up["id"]
        ]
        return item

    item = attention()
    assert item["state"] == "follow_up_updated" and item["follow_up"]["owner_label"] == OWNER_LABEL
    assert item["follow_up"]["latest_update"]["id"] == updated["latest_update_id"]
    finance = item["follow_up"]["finance"]
    assert (finance["net_posted_since_request"], finance["overdue_balance"]) == (
        "2000000",
        "2500000",
    )
    assert finance.get("remaining_promise") == "1000000", finance

    source_admin = signed.principals[IMPORTER]
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda p, tenant: p == source_admin and tenant == source_admin.tenant_id,
        publication_fence=signed.work.authority.publication_fence,
    )
    grant = authority.grant(operator, PREVIEW)
    reduced = grant.model_copy(update={"resource_ids": grant.resource_ids - {PROMISES}})
    authority.put_grant(source_admin, reduced, expected=grant)
    assert attention()["follow_up"]["finance"].get("remaining_promise") is None
    authority.put_grant(source_admin, grant, expected=reduced)
    assert attention()["follow_up"]["finance"]["remaining_promise"] == "1000000"
    return {
        "invoice": BILL,
        "shipment": SHIPMENT,
        "request": ORDER,
        "dispute_owner": OWNER_LABEL,
        "promise_npr": "3000000",
        "new_allocation_npr": finance["net_posted_since_request"],
        "promise_remaining_npr": finance["remaining_promise"],
        "invoice_overdue_npr": finance["overdue_balance"],
        "follow_up_id": follow_up["id"],
        "dispute_status": item["state"],
        "model_calls": 0,
    }


@pytest.mark.skipif(not RECEIPTS, reason="set receipt directory to run signed Chrome")
def test_damaged_bag_dispute_and_partial_payment_in_next_ceo_brief(postgres_database_url, tmp_path):
    release = SimpleNamespace(
        release_id=json.loads((ASSETS / "release-id.json").read_text())["release_id"],
    )
    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
    ) as pool:
        clock = SimpleNamespace(now=lambda: datetime.fromisoformat("2026-12-08T08:55:00+05:45"))
        signed = _setup(pool.connection, tmp_path / "fixture", clock)
        host = Host(tmp_path, release, ROOT, roles=ROLES)
        browser = None
        try:
            start_host(host, signed, roles=ROLES, assets=ASSETS, baseline=False, follow_ups=True)
            result = _journey(pool.connection, clock, signed, host)
            browser = PilotBrowser(
                Path(RECEIPTS),
                {
                    "origin": host.origin,
                    "roles": [OPERATOR],
                    OPERATOR: {"credential_file": str(host.credentials[OPERATOR])},
                },
            )
            row = 'section[aria-labelledby$="-sent"] li'
            observed = browser.perform(
                "next-ceo-brief",
                [
                    {"do": "login"},
                    show("heading", "Morning brief"),
                    show("link", f"{DEALER} / {BILL}", within=row),
                    *(
                        {
                            "do": "visible",
                            "text": text,
                            "within": row,
                            "exact": text != "NPR 2,500,000 still overdue",
                            "timeout": 45000,
                        }
                        for text in (
                            OWNER_LABEL,
                            "NPR 1,000,000 remaining on the reviewed promise",
                            "NPR 2,500,000 still overdue",
                            REPORT,
                        )
                    ),
                    {
                        "do": "click",
                        "role": "link",
                        "name": f"Open matched bank evidence for {DEALER} / {BILL}",
                    },
                    show("dialog", "Original source"),
                    {"do": "contains", "value": "HS-PARTIAL-20L"},
                ],
                role=OPERATOR,
                release_id=release.release_id,
                timeout=100,
            )
            assert not observed["errors"]
            (Path(RECEIPTS) / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        finally:
            if browser is not None:
                browser.close()
            host.stop()
