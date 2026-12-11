import csv
import io
from datetime import datetime
from hashlib import sha256

from fyralis.app.staff_workflow_records import DomainCell, DomainRecord, DomainSource
from fyralis.foundation import PrincipalContext
from fyralis.product.dealer_order_journeys import dealer_order_journeys, has_dealer_order_candidates
from fyralis.tools import ArtifactRef

CEO = PrincipalContext(tenant_id="shaurya", principal_id="ceo", policy_version=1)
DEALER = "Blue Ridge"
ORDER = (DEALER, "SO-6", "2")
HOLD_AT = "2026-12-07T10:00:00+05:45"
CUTOFF = "2026-12-08T17:00:00+05:45"


class Originals:
    def __init__(self):
        self.heads = {}
        self.denied = set()

    def add(self, name, rows):
        names = list(dict.fromkeys(key for row in rows for key in row))
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=names or ["empty"])
        writer.writeheader()
        writer.writerows(rows)
        content = output.getvalue().encode()
        ref = ArtifactRef(
            resource_id=name,
            artifact_id=name,
            logical_revision=1,
            sha256=sha256(content).hexdigest(),
            media_type="text/csv",
            byte_count=len(content),
            evidence_id="evidence-" + name,
            payload_digest=sha256(content).hexdigest(),
        )
        self.heads[name] = ref, content
        return DomainSource(
            resource_id=name,
            artifact_id=name,
            logical_revision=1,
            evidence_id=ref.evidence_id,
            row_numbers=tuple(range(2, 2 + len(rows))),
        )

    def head(self, principal, resource_id, artifact_id):
        assert principal == CEO
        if resource_id in self.denied:
            raise PermissionError
        return self.heads[resource_id][0]

    def is_current(self, principal, ref):
        return self.head(principal, ref.resource_id, ref.artifact_id) == ref

    def read(self, principal, ref):
        assert self.is_current(principal, ref)
        return self.heads[ref.resource_id][1]


def _record(name, key, status, sources, **cells):
    return DomainRecord(
        id=name,
        key=key,
        label=name,
        case_ids=(name,),
        native_case_id=None,
        source_record_id="source-row:" + name,
        in_current_cohort=True,
        status=status,
        source_refs=sources,
        work_ids=(),
        reports=(),
        cells=tuple(DomainCell(id=key, label=key, value=value) for key, value in cells.items()),
    )


def _invoice(originals, number, balance, net, *payments, origin=False, **metadata):
    account = {"account": DEALER, "bill": number, "reporting_cutoff": CUTOFF}
    age = originals.add("age-" + number, [account | metadata])
    bank = originals.add(
        "bank-" + number,
        [
            account
            | {
                "currency": "NPR",
                "posting": f"P-{i}",
                "allocated_rupees": amount,
                "posted_at": time,
            }
            for i, (amount, time) in enumerate(payments)
        ],
    )
    return _record(
        number,
        (DEALER, number),
        "unknown" if balance is None else "settled" if balance == "0" else "outstanding",
        (age, bank),
        overdue_balance=balance,
        net_posted=net,
        aged_amount="2000000" if origin else "250000",
    )


def _order(originals, state, *, receipt="", decided_at=HOLD_AT):
    order = dict(zip(("dealer", "request", "line"), ORDER, strict=True))
    demand = originals.add(
        "demand",
        [
            order
            | {
                "credit_hold_bill": "BL-1",
                "credit_state": state,
                "credit_decided_at": decided_at,
                "credit_reason": "Prior invoice overdue",
                "credit_owner": "Nirmala Karki",
                "credit_due_date": "2026-12-09",
            }
        ],
    )
    signed = originals.add(
        "signed",
        [order | {"receipt": receipt, "accepted_bags": "100", "unit": "bags"}] if receipt else [],
    )
    return _record(
        "order",
        ORDER,
        "fulfilled"
        if receipt
        else "awaiting_acceptance"
        if state == "released"
        else "awaiting_clearance",
        (demand, signed),
        requested="100",
        cleared="100" if state == "released" else "0",
        accepted="100" if receipt else None,
    )


def _shipment(originals, *, receipt="POD-6", dealer=DEALER):
    key = ("TRUCK-4", "5")
    shipment = dict(zip(("shipment", "product_line"), key, strict=True))
    gate = originals.add(
        "gate",
        [shipment | {"dealer": dealer, "request": "SO-6", "order_line": "2"}],
    )
    receiver = originals.add(
        "receive",
        [shipment | {"note": receipt, "accepted": "100", "unit": "bags"}],
    )
    return _record("dispatch", key, "reconciled", (gate, receiver), accepted="100")


def _journey(originals, invoices, order, shipments=()):
    return dealer_order_journeys(
        originals,
        CEO,
        collections=invoices,
        orders=(order,),
        dispatch=shipments,
        subscription_ids={
            record.id: "sub-" + record.id for record in (*invoices, order, *shipments)
        },
    )["BL-1"][0]


def test_exact_current_allocations_after_hold_trigger_finance_review():
    originals = Originals()
    held = _order(originals, "held")
    no_posting = _invoice(originals, "BL-1", None, None, origin=True)
    uncertain = _journey(originals, (no_posting,), held)
    assert uncertain.status == "on_hold" and uncertain.origin_invoice_balance is None
    old = _invoice(
        originals,
        "BL-1",
        "1500000",
        "500000",
        ("500000", "2026-12-07T09:00:00+05:45"),
        origin=True,
        disputed_rupees="300000",
    )
    other = _invoice(
        originals,
        "BL-2",
        "0",
        "250000",
        ("250000", "2026-12-08T10:00:00+05:45"),
    )
    assert _journey(originals, (old, other), held).status == "on_hold"

    partial = _invoice(
        originals,
        "BL-1",
        "500000",
        "1500000",
        ("1500000", "2026-12-08T10:00:00+05:45"),
        origin=True,
        disputed_rupees="300000",
    )
    ready = _journey(originals, (partial, other), held)
    assert ready.status == "ready_for_finance"
    assert ready.origin_invoice_balance == "500000"
    assert ready.disputed_balance == "300000" and ready.undisputed_balance == "200000"

    reversed_payment = _invoice(
        originals,
        "BL-1",
        "1500000",
        "500000",
        ("500000", "2026-12-07T09:00:00+05:45"),
        ("1500000", "2026-12-08T10:00:00+05:45"),
        ("-1500000", "2026-12-08T12:00:00+05:45"),
        origin=True,
    )
    assert _journey(originals, (reversed_payment, other), held).status == "on_hold"

    partial = _invoice(
        originals,
        "BL-1",
        "500000",
        "1500000",
        ("1500000", "2026-12-08T10:00:00+05:45"),
        origin=True,
    )
    reviewed = _order(originals, "held", decided_at="2026-12-08T13:00:00+05:45")
    assert not has_dealer_order_candidates(
        originals,
        CEO,
        (reviewed,),
        as_of=datetime.fromisoformat(HOLD_AT),
    )
    assert _journey(originals, (partial, other), reviewed).status == "on_hold"
    evidence_requested = _order(originals, "evidence_requested")
    assert _journey(originals, (partial, other), evidence_requested).status == "evidence_requested"
    originals.denied.add("bank-BL-1")
    assert not dealer_order_journeys(
        originals,
        CEO,
        collections=(partial,),
        orders=(evidence_requested,),
        dispatch=(),
    )


def test_paid_follow_on_invoice_requires_exact_signed_delivery_and_link():
    originals = Originals()
    old = _invoice(originals, "BL-1", "500000", "1500000", origin=True)
    paid = _invoice(
        originals,
        "BL-2",
        "0",
        "250000",
        ("250000", "2026-12-08T10:00:00+05:45"),
        request="SO-6",
        order_line="2",
    )
    dispatched = _order(originals, "released", receipt="POD-6")
    bad_bridge = _shipment(originals, dealer="Different dealer")
    assert _journey(originals, (old, paid), dispatched, (bad_bridge,)).status == "released"
    bad_receipt = _shipment(originals, receipt="DIFFERENT-POD")
    assert _journey(originals, (old, paid), dispatched, (bad_receipt,)).status == "released"

    signed = _shipment(originals)
    delivered = _journey(originals, (old,), dispatched, (signed,))
    assert delivered.status == "delivery_signed" and delivered.signed_delivery_reference == "POD-6"
    unposted = _invoice(
        originals,
        "BL-3",
        None,
        None,
        request="SO-6",
        order_line="2",
    )
    issued = _journey(originals, (old, unposted), dispatched, (signed,))
    assert issued.status == "invoiced" and issued.issued_invoice_amount == "250000"
    assert issued.issued_invoice_balance is None
    collected = _journey(originals, (old, paid), dispatched, (signed,))
    assert collected.status == "collected" and collected.issued_invoice_balance == "0"
    assert collected.issued_invoice_record.case_id == "BL-2"
    assert set(collected.evidence_ids) >= {"evidence-receive", "evidence-bank-BL-2"}
    originals.denied.add("receive")
    authorized = _journey(originals, (old, paid), dispatched, (signed,))
    assert authorized.status == "released" and authorized.signed_delivery_reference is None
    assert authorized.issued_invoice_number is None
    assert "evidence-receive" not in authorized.evidence_ids
