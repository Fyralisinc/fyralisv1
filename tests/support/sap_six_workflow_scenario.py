"""Reproducible SAP-shaped cement-company snapshot and reviewed workflow exports.

The six independent business oracles remain in the existing corpus. Supplementary
bank, carrier, count and utility feeds are explicitly not additional SAP resources.
This fixture does not implement a production canonical-Evidence/export bridge.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

CORPUS = Path(__file__).parents[1] / "fixtures/staff_taught_workflows/six_cases.json"
AS_OF = date(2026, 12, 7)


def rows(table):
    header, *values = table
    return [dict(zip(header, value, strict=True)) for value in values]


def scenario():
    cases = {case["id"]: case for case in json.loads(CORPUS.read_bytes())}
    partners = set()
    invoices, orders = [], []
    links = []

    def document(entry, number, partner, amount, quantity, *, item="CEMENT-PPC-50"):
        partners.add(partner)
        return {
            "DocEntry": entry,
            "DocNum": number,
            "CardCode": partner,
            "DocDate": AS_OF.isoformat(),
            "DocDueDate": AS_OF.isoformat(),
            "DocCurrency": "NPR",
            "DocTotal": str(amount),
            "VatSum": "0",
            "DocumentStatus": "bost_Open",
            "Cancelled": "tNO",
            "DocumentLines": [
                {
                    "LineNum": 0,
                    "ItemCode": item,
                    "Quantity": str(quantity),
                    "UnitPrice": str(amount / quantity),
                    "LineTotal": str(amount),
                }
            ],
        }

    for index, row in enumerate(rows(cases["collections"]["fresh"]["aged-bills.csv"]), 1):
        amount = Decimal(row["overdue_rupees"])
        invoice = document(index, 7000 + index, row["account"], amount, Decimal(1))
        invoice.update(
            PaidToDate="0",
            DocDate=(AS_OF - timedelta(days=60)).isoformat(),
            DocDueDate=(AS_OF - timedelta(days=int(row["days_late"]))).isoformat(),
        )
        invoices.append(invoice)
        links.append(
            {
                "file": "aged-bills.csv",
                "row": index + 1,
                "resource": "Invoices",
                "DocEntry": index,
                "business_key": [row["account"], row["bill"]],
            }
        )

    for index, row in enumerate(rows(cases["orders"]["fresh"]["demand-book.csv"]), 1):
        quantity = Decimal(row["requested_bags"])
        order = document(index, 6000 + index, row["dealer"], quantity * 800, quantity)
        # Credit/availability are reviewed operational inputs, not undocumented SAP fields.
        orders.append(order)
        links.append(
            {
                "file": "demand-book.csv",
                "row": index + 1,
                "resource": "Orders",
                "DocEntry": index,
                "business_key": [row["dealer"], row["request"], row["line"]],
            }
        )

    for index, row in enumerate(rows(cases["lost_sales"]["fresh"]["outlet-months.csv"]), 101):
        quantity = Decimal(row["tonnes"])
        invoice = document(
            index, 7000 + index, row["outlet"], quantity * 16000, quantity, item="CEMENT-BULK-T"
        )
        month = int(row["period"])
        invoice.update(
            DocDate=date(2026, month, 15).isoformat(),
            DocDueDate=date(2026, month, 28).isoformat(),
            PaidToDate=invoice["DocTotal"],
            DocumentStatus="bost_Close",
        )
        invoices.append(invoice)
        links.append(
            {
                "file": "outlet-months.csv",
                "row": index - 99,
                "resource": "Invoices",
                "DocEntry": index,
                "business_key": [row["outlet"], row["territory"], row["period"]],
            }
        )

    sap = {
        "Items": [
            {
                "ItemCode": "CEMENT-PPC-50",
                "ItemName": "Synthetic PPC cement 50 kg",
                "SalesUnit": "bags",
                "ItemType": "itItems",
                "Valid": "tYES",
            },
            {
                "ItemCode": "CEMENT-BULK-T",
                "ItemName": "Synthetic bulk cement",
                "SalesUnit": "tonnes",
                "ItemType": "itItems",
                "Valid": "tYES",
            },
        ],
        "BusinessPartners": [
            {
                "CardCode": name,
                "CardName": "Synthetic " + name,
                "CardType": "cCustomer",
                "Currency": "NPR",
                "CreditLimit": "1000000",
            }
            for name in sorted(partners)
        ],
        "Orders": orders,
        "Invoices": invoices,
    }
    for resource, key in (
        ("Items", "ItemCode"),
        ("BusinessPartners", "CardCode"),
        ("Orders", "DocEntry"),
        ("Invoices", "DocEntry"),
    ):
        sap[resource].sort(key=lambda record: record[key])
    return {
        "company": "Synthetic Saurya Cement & Distribution",
        "as_of": AS_OF.isoformat(),
        "sap": sap,
        "cases": cases,
        "export_links": links,
        "supplementary_feeds": [
            name
            for case in cases.values()
            for name in case["fresh"]
            if name not in {"aged-bills.csv", "outlet-months.csv"}
        ],
        "boundary": "Reviewed export fixtures; no automatic SAP-to-preset bridge or SAP writes",
    }


def write_scenario(directory: Path):
    directory.mkdir(parents=True, exist_ok=False)
    data = scenario()
    (directory / "sap.json").write_text(json.dumps(data["sap"], indent=2) + "\n")
    hashes = {}
    for case in data["cases"].values():
        for name, table in case["fresh"].items():
            buffer = io.StringIO(newline="")
            csv.writer(buffer).writerows(table)
            raw = buffer.getvalue().encode()
            (directory / name).write_bytes(raw)
            hashes[name] = hashlib.sha256(raw).hexdigest()
    manifest = {k: v for k, v in data.items() if k not in {"sap", "cases"}}
    manifest.update(
        corpus_sha256=hashlib.sha256(CORPUS.read_bytes()).hexdigest(),
        exports_sha256=hashes,
        expected={k: v["expected"] for k, v in data["cases"].items()},
    )
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def capture_sap_scenario(connect, monkeypatch, *, tenant=None):
    """Native four-resource mock capture, reused by tests and the interactive lab."""
    from urllib.parse import parse_qs, urlencode, urlsplit

    from fyralis.connectors.sap_b1.types import RESOURCE_KEYS, sap_b1_canonical_json
    from tests.e2e import test_gateway_core_journey as native
    from tests.e2e.test_sap_b1_ceo_company import CompanySource

    if tenant is not None:
        factory = native.installation
        monkeypatch.setattr(
            native, "installation", lambda **kw: factory(**{**kw, "tenant": tenant})
        )
    company = CompanySource(connect, monkeypatch)
    company.records = scenario()["sap"]
    # Emit real SAP JSON number tokens, retaining Decimal precision in the fixture.
    for records in company.records.values():
        for record in records:
            for field in ("DocTotal", "PaidToDate", "VatSum", "CreditLimit"):
                if field in record:
                    record[field] = Decimal(record[field])
            for line in record.get("DocumentLines", []):
                for field in ("Quantity", "UnitPrice", "LineTotal"):
                    if field in line:
                        line[field] = Decimal(line[field])

    def paged_fixture(selected, cursor, credential, ssl_context, bounds, *, check_authority):
        credential(selected.credential_ref)
        for phase in ("login", "read", "logout"):
            check_authority()
            company.contacts.append((selected.resource, phase))
        start = int(parse_qs(urlsplit(cursor).query).get("$skip", ["0"])[0])
        records = company.records[selected.resource]
        packet = {"value": records[start : start + bounds.max_records]}
        if start + bounds.max_records < len(records):
            packet["odata.nextLink"] = (
                selected.resource
                + "?"
                + urlencode(
                    {
                        "$orderby": RESOURCE_KEYS[selected.resource],
                        "$skip": start + bounds.max_records,
                    }
                )
            )
        return native.decode_page(
            selected,
            sap_b1_canonical_json(packet).encode(),
            bounds,
            physical_contacts=3,
            login_contacts=1,
            read_contacts=1,
            logout_contacts=1,
        )

    monkeypatch.setattr(native.acquisition, "read_page", paged_fixture)
    company.capture()
    company.capture("Invoices")
    company.capture("Invoices")
    return company
