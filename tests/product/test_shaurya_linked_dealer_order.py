"""Signed, provider-free proof of the dealer Collections and fulfilment loop."""

import asyncio
import json
import os
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_collections_evidence import STAFF_COLLECTIONS_SOURCE
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.tools import PostgresToolAuthority, canonical_json
from scripts.serve_shaurya_demo import OPERATOR
from tests.product.test_staff_workflow_presets import NoModel
from tests.support.packaged_pilot.browser.browser_probe import PilotBrowser
from tests.support.packaged_pilot.pilot_host import Host
from tests.support.staff_workflow_host import IMPORTER, PREVIEW, mount_staff_workflow_host
from tests.support.test_shaurya_brief_browser import ROOT, show, start_host

OWNER, CEO, LOGISTICS, OUTSIDER = OPERATOR, "ceo-reader", "logistics", "other-reader"
DEALER, OLD_BILL, OTHER_BILL, NEW_BILL = "Bhote Trading", "BT-190A", "BT-190B", "BT-241"
ORDER, LINE, SHIPMENT, RECEIPT = "BT-PO-241", "LINE-3", "BT-TRUCK-241", "BT-GRN-241"
AGING, BANK, PROMISES = "aged-bills.csv", "bank-allocations.csv", "sales-promises.csv"
DEMAND, SIGNED = "demand-book.csv", "signed-acceptances.csv"
GATE, RECEIVING = "gate-loads.csv", "receiver-notes.csv"
SOURCES = {"collections": (AGING, BANK), "orders": (DEMAND, SIGNED), "dispatch": (GATE, RECEIVING)}
FILES = (*[file for pair in SOURCES.values() for file in pair], PROMISES)
STAFF = tuple(sorted({role for kind in SOURCES for role in PRESETS[kind].roles}))
CASES = "/api/work/staff-cases"
COLLECTIONS = CASES + "/workspace/collections"
ATTENTION = "/api/workspace/attention"
FOLLOWUPS = "/api/workspace/follow-ups"


def _time(day, time):
    return f"2026-12-{day:02d}T{time}:00+05:45"


def _mount(connect, directory, clock):
    no_model = NoModel()
    return mount_staff_workflow_host(
        connect,
        directory,
        clock=clock,
        ask_model=no_model,
        work_model=no_model,
        author_model=no_model,
        owner=OWNER,
        company_name="Shaurya Cement (simulated dealer order loop)",
        staff_channel="web",
        staff=(*STAFF, LOGISTICS, CEO, OUTSIDER),
        staff_display_names={LOGISTICS: "Sita Rana"},
        sources=FILES,
        workflow_workspace_readers=(CEO,),
        workflow_evidence_readers=(CEO,),
        staff_workflow_presets={
            kind: StaffPresetInputs.model_validate(
                {
                    "sources": {file: {"resource_id": file, "artifact_id": file} for file in files},
                    "staff": {role: role for role in PRESETS[kind].roles},
                    **(
                        {
                            "collections_cutoff": "17:00:00",
                            "collections_promises": {
                                "resource_id": PROMISES,
                                "artifact_id": PROMISES,
                            },
                        }
                        if kind == "collections"
                        else {}
                    ),
                }
            )
            for kind, files in SOURCES.items()
        },
    )


def _grant_originals(host, connect, files):
    admin, operator, ceo = (host.principals[role] for role in (IMPORTER, OWNER, CEO))
    authority = PostgresToolAuthority(
        connect,
        can_manage=lambda actor, tenant: actor == admin and tenant == admin.tenant_id,
        publication_fence=host.work.authority.publication_fence,
    )
    grant = authority.grant(operator, PREVIEW).model_copy(
        update={
            "grant_id": "linked-dealer-order-ceo-originals",
            "principal_id": ceo.principal_id,
            "resource_ids": frozenset(files),
        }
    )
    authority.put_grant(admin, grant, expected=authority.grant(ceo, PREVIEW))


async def _activate(operator, kind):
    setup_path = f"{CASES}/setup/{kind}"
    setup, _ = await operator("GET", setup_path)
    review, _ = await operator(
        "POST",
        setup_path + "/review",
        {
            "method": setup["method"],
            "request_id": f"linked-dealer-order-{kind}",
            "sources": {item["key"]: item["reference"] for item in setup["sources"]},
        },
    )
    active, _ = await operator("POST", CASES + "/confirm", {"token": review["token"]})
    return active["subscription_id"]


def _invoice(bill, amount, **values):
    return {
        "account": DEALER,
        "bill": bill,
        "overdue_rupees": str(amount),
        "days_late": "24",
        "rep": "sales",
        **values,
    }


def _posting(bill, posting, amount, posted_at):
    return {
        "account": DEALER,
        "bill": bill,
        "posting": posting,
        "allocated_rupees": str(amount),
        "currency": "NPR",
        "posted_at": posted_at,
    }


async def _inspection(operator, logistics, outsider, subscription):
    scope = {"subscription_id": subscription}
    listing, _ = await operator("GET", COLLECTIONS + "?" + urlencode(scope))
    record = next(
        item for item in listing["domain"]["records"] if item["key"] == [DEALER, OLD_BILL]
    )
    selection = {**scope, "workflow": "collections", "case_id": record["id"]}
    context, _ = await operator("GET", FOLLOWUPS + "/record?" + urlencode(selection))
    case, _ = await operator(
        "POST",
        FOLLOWUPS + "/record",
        {
            **selection,
            "snapshot_id": context["snapshot_id"],
            "owner_id": LOGISTICS,
            "due_date": "2026-12-11",
            "command_id": "linked-241-dispute-review",
            "instruction": "Inspect the damaged bags and report findings on the dealer dispute.",
        },
    )
    path = f"{FOLLOWUPS}/{case['id']}"
    await outsider("GET", path, status=(403, 404))
    accepted, _ = await logistics("POST", path + "/accept", {})
    assert accepted["accepted_at"]
    for command, report in (
        ("count", "The initial receiving tally lists 82 damaged bags."),
        ("correct-count", "I checked the tally with Receiving. There were 80 damaged bags."),
    ):
        update, _ = await logistics(
            "POST", path + "/updates", {"command_id": command, "text": report}
        )
    return case["id"], update["latest_update_id"], report


def _browser_proof(signed, directory, receipts):
    assets = Path(os.environ["FYRALIS_SHAURYA_LINKED_ORDER_ASSETS"])
    release = SimpleNamespace(
        release_id=json.loads((assets / "release-id.json").read_text())["release_id"],
    )
    host = Host(directory, release, ROOT, roles=(OWNER,))
    browser = None
    try:
        start_host(host, signed, roles=(OWNER,), assets=assets, baseline=False, follow_ups=True)
        browser = PilotBrowser(
            Path(receipts),
            {
                "origin": host.origin,
                "roles": [OWNER],
                OWNER: {"credential_file": str(host.credentials[OWNER])},
            },
        )
        card = ".linked-dealer-order"
        for width in (1440, 390):
            observed = browser.perform(
                f"brief-{width}",
                [
                    {"do": "size", "width": width},
                    {"do": "login"}
                    if width == 1440
                    else {"do": "open", "url": "/?view=morning-brief"},
                    show("heading", "Collections and dealer orders"),
                    show("heading", f"{DEALER} · Order {ORDER}", within=card),
                    {"do": "visible", "text": "Paid", "within": card},
                    {"do": "visible", "text": RECEIPT, "within": card},
                    {"do": "click", "role": "link", "name": f"Open new invoice {NEW_BILL}"},
                    show("heading", f"{DEALER} · {NEW_BILL}"),
                ],
                role=OWNER,
                release_id=release.release_id,
                same_width=True,
                timeout=80,
            )
            assert observed["session"]["principal"] == OWNER
            assert not observed["errors"]
            assert all(row["code"] < 500 for row in observed["network"])
    finally:
        if browser is not None:
            browser.close()
        host.stop()


async def _journey(connect, directory):
    clock = SimpleNamespace(now=lambda: datetime.fromisoformat(_time(8, "09:00")))
    host = _mount(connect, directory, clock)
    _grant_originals(host, connect, FILES)
    operator = await host.session(OWNER, shaurya_workspace=True, shaurya_follow_up_issuer=True)
    importer = await host.session(IMPORTER)
    ceo = await host.session(CEO, shaurya_workspace=True)
    logistics = await host.session(LOGISTICS, shaurya_workspace=True)
    outsider = await host.session(OUTSIDER, shaurya_workspace=True)
    revisions = {}

    async def publish(file, rows):
        previous = revisions.get(file)
        payload = host.source_payload(file, file, rows, expected_revision=previous)
        result, _ = await importer(
            "POST",
            "/api/artifacts",
            payload.model_dump(mode="json"),
            status=201,
        )
        assert result["artifact"]["logical_revision"] == (previous or 0) + 1
        revisions[file] = result["artifact"]["logical_revision"]

    old = _invoice(OLD_BILL, 2100000, disputed_rupees="300000")
    other = _invoice(OTHER_BILL, 1700000)
    existing_posting = _posting(OTHER_BILL, "BT-BASE", 50000, _time(7, "13:00"))
    before_hold = _posting(OLD_BILL, "BT-PRE-HOLD", 100000, _time(7, "10:00"))

    async def books(day, postings, *new_invoices):
        cutoff = _time(day, "17:00")
        await publish(
            AGING, [dict(row, reporting_cutoff=cutoff) for row in (old, other, *new_invoices)]
        )
        await publish(
            BANK,
            [
                dict(row, reporting_cutoff=cutoff)
                for row in (existing_posting, before_hold, *postings)
            ],
        )

    demand = {
        "dealer": DEALER,
        "request": ORDER,
        "line": LINE,
        "unit": "bags",
        "requested_bags": "600",
        "available_bags": "600",
        "credit_approved_bags": "0",
        "credit_state": "held",
        "credit_hold_bill": OLD_BILL,
        "credit_reason": "Invoice needs an approved payment before review",
        "credit_owner": "finance",
        "credit_due_date": "2026-12-11",
        "credit_decided_at": _time(7, "16:00"),
    }
    unrelated_order = {"dealer": "Gorkha Supply", "request": "GS-18", "line": LINE, "unit": "bags"}
    unrelated_load = {
        "dealer": unrelated_order["dealer"],
        "request": unrelated_order["request"],
        "order_line": LINE,
        "shipment": "GS-TRUCK-18",
        "product_line": "PPC",
        "unit": "bags",
    }
    baseline_deliveries = [
        dict(unrelated_order, receipt="GS-GRN-18", arrived_bags="40", accepted_bags="40")
    ]
    baseline_loads = [dict(unrelated_load, shipped="40")]
    baseline_notes = [dict(unrelated_load, note="GS-GRN-18", unloaded="40", accepted="40")]
    await books(7, [])
    await publish(
        PROMISES,
        [
            {
                "account": DEALER,
                "bill": OLD_BILL,
                "currency": "NPR",
                "amount": "1500000",
                "staff": "sales",
                "due_at": _time(11, "17:00"),
                "reported_at": _time(7, "14:40"),
                "text": "The dealer plans a partial payment while Logistics inspects the damage.",
            }
        ],
    )
    await publish(DEMAND, [demand])
    await publish(SIGNED, baseline_deliveries)
    await publish(GATE, baseline_loads)
    await publish(RECEIVING, baseline_notes)
    subscriptions = {kind: await _activate(operator, kind) for kind in SOURCES}
    host.work.staff_cases.poll(host.principals[OWNER])

    async def state(status, read=None):
        brief, _ = await (read or ceo)("GET", ATTENTION)
        (order,) = brief["dealer_order_journeys"]
        assert order["status"] == status and order["origin_invoice_number"] == OLD_BILL, order
        return order

    followup_id, update_id, report = await _inspection(
        operator,
        logistics,
        outsider,
        subscriptions["collections"],
    )
    opening = await state("on_hold")
    assert opening["origin_invoice_balance"] == "2000000"
    principal = host.principals[CEO]
    ledger = host.runtime.evidence
    host.work.staff_cases.poll(host.principals[OWNER])
    (order_evidence_key,) = ledger.current_document_keys_by_attribute(
        principal.tenant_id,
        STAFF_COLLECTIONS_SOURCE,
        "staff_linked_order",
        canonical_json((DEALER, ORDER, LINE)),
    )
    manifest = ledger.document_manifest(
        principal.tenant_id,
        STAFF_COLLECTIONS_SOURCE,
        order_evidence_key,
        principal,
    )
    assert manifest is not None
    content = " ".join(
        ledger.get(principal.tenant_id, section.evidence_id, principal).candidate.content
        for section in manifest.sections
    )
    assert f"Invoice {OLD_BILL} for {DEALER}" in content
    assert f"Dealer order {ORDER}, line {LINE}" in content
    assert OTHER_BILL not in content
    hidden, _ = await outsider("GET", ATTENTION)
    assert not hidden.get("dealer_order_journeys")

    clock.now = lambda: datetime.fromisoformat(_time(9, "09:00"))
    wrong = _posting(OTHER_BILL, "BT-WRONG-BILL", 1500000, _time(8, "14:00"))
    await books(8, [wrong])
    unchanged = await state("on_hold")
    assert unchanged["origin_invoice_balance"] == opening["origin_invoice_balance"]

    partial = _posting(OLD_BILL, "BT-APPROVED", 1500000, _time(8, "14:15"))
    await books(8, [wrong, partial])
    host.work.staff_cases.poll(host.principals[OWNER])
    review = await state("ready_for_finance")
    assert review["origin_invoice_balance"] == "500000"
    assert review["disputed_balance"] == "300000" and review["undisputed_balance"] == "200000"
    operator_brief, _ = await operator("GET", ATTENTION)
    (update,) = [
        item["follow_up"]["latest_update"]
        for item in operator_brief["items"]
        if item["target"].get("follow_up_id") == followup_id
    ]
    assert (update["id"], update["text"]) == (update_id, report)

    clock.now = lambda: datetime.fromisoformat(_time(9, "10:00"))
    held = dict(
        demand,
        credit_reason="Awaiting inspection confirmation",
        credit_decided_at=_time(9, "09:05"),
    )
    await publish(DEMAND, [held])
    await state("on_hold")
    evidence_requested = dict(
        held,
        credit_state="evidence_requested",
        credit_reason="Finance needs the signed Receiving tally",
        credit_decided_at=_time(9, "09:10"),
    )
    await publish(DEMAND, [evidence_requested])
    await state("evidence_requested")
    old = dict(old, overdue_rupees="1800000", disputed_rupees="0")
    await publish(AGING, [dict(row, reporting_cutoff=_time(8, "17:00")) for row in (old, other)])
    credited = await state("evidence_requested")
    assert credited["origin_invoice_balance"] == "200000"
    assert credited["disputed_balance"] == "0"
    assert credited["origin_invoice_net_posted"] == review["origin_invoice_net_posted"] == "1600000"
    cleared = dict(
        held,
        credit_state="released",
        credit_reason="Finance accepted updated exposure",
        credit_approved_bags="600",
        credit_decided_at=_time(9, "09:20"),
    )
    unauthorized = host.source_payload(
        DEMAND,
        DEMAND,
        [cleared],
        expected_revision=revisions[DEMAND],
    )
    denied, _ = await logistics(
        "POST", "/api/artifacts", unauthorized.model_dump(mode="json"), status=409
    )
    assert denied["error"] == "not_authorized"
    await state("evidence_requested")
    await publish(DEMAND, [cleared])
    await state("released")

    load = {
        "dealer": DEALER,
        "request": ORDER,
        "order_line": LINE,
        "shipment": SHIPMENT,
        "product_line": "PPC",
        "unit": "bags",
    }
    await publish(GATE, [*baseline_loads, dict(load, shipped="600")])
    acceptance = {
        "dealer": DEALER,
        "request": ORDER,
        "line": LINE,
        "unit": "bags",
        "receipt": RECEIPT,
        "arrived_bags": "600",
        "accepted_bags": "600",
    }
    await publish(SIGNED, [*baseline_deliveries, acceptance])
    await state("released")
    await publish(
        RECEIVING, [*baseline_notes, dict(load, note=RECEIPT, unloaded="600", accepted="600")]
    )
    delivered = await state("delivery_signed")
    assert delivered["signed_delivery_reference"] == RECEIPT

    issued = _invoice(NEW_BILL, 1200000, request=ORDER, order_line=LINE)
    clock.now = lambda: datetime.fromisoformat(_time(10, "09:00"))
    await books(9, [wrong, partial], issued)
    invoiced = await state("invoiced")
    assert invoiced["issued_invoice_number"] == NEW_BILL
    assert invoiced["issued_invoice_amount"] == "1200000"
    assert invoiced["issued_invoice_balance"] is None
    settled = _posting(NEW_BILL, "BT-NEW-SALE", 1200000, _time(10, "14:00"))
    clock.now = lambda: datetime.fromisoformat(_time(11, "09:00"))
    await books(10, [wrong, partial, settled], issued)
    collected = await state("collected")
    assert collected["origin_invoice_balance"] == "200000"
    assert collected["issued_invoice_balance"] == "0" and collected["evidence_ids"]
    host.work.staff_cases.poll(host.principals[OWNER])
    selection = collected["issued_invoice_record"]
    detail, _ = await ceo("GET", COLLECTIONS + "?" + urlencode(selection))
    record = detail["selected_record"]
    assert record["key"] == [DEALER, NEW_BILL]
    bank = next(ref for ref in record["source_refs"] if ref["artifact_id"] == BANK)
    case_id = selection["case_id"]
    original_url = f"{COLLECTIONS}/cases/{case_id}/evidence/{bank['evidence_id']}?" + urlencode(
        {
            "subscription_id": selection["subscription_id"],
            "snapshot_id": detail["snapshot_id"],
        }
    )
    original, _ = await ceo("GET", original_url)
    assert settled["posting"] in original["content"]
    assert wrong["posting"] not in original["content"]

    _grant_originals(host, connect, set(FILES) - {RECEIVING})
    withheld_delivery = await state("released")
    assert withheld_delivery["signed_delivery_reference"] is None
    assert withheld_delivery["issued_invoice_number"] is None
    assert set(withheld_delivery["evidence_ids"]) < set(collected["evidence_ids"])
    _grant_originals(host, connect, set(FILES) - {BANK})
    withdrawn, _ = await ceo("GET", ATTENTION)
    assert not withdrawn.get("dealer_order_journeys")
    await ceo("GET", original_url, status=(403, 404))
    _grant_originals(host, connect, FILES)
    cold_ceo = await host.session(CEO, shaurya_workspace=True)
    assert await state("collected", read=cold_ceo) == collected
    if receipts := os.environ.get("FYRALIS_SHAURYA_LINKED_ORDER_RECEIPTS"):
        await asyncio.to_thread(_browser_proof, host, directory, receipts)


def test_signed_dealer_order_from_overdue_invoice_to_collection(postgres_database_url, tmp_path):
    with ConnectionPool(
        postgres_database_url,
        min_size=2,
        max_size=8,
        reset=reset_pool_connection,
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(_journey(pool.connection, tmp_path))
