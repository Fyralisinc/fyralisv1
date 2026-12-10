"""Independent SAP SDK key witnesses; fixtures must not invent their own identity law.

References: SAP SDK 10.0 Database Tables Reference, per-table source_url in
expanded_schema_v3.json, PRIMARY index rows (retrieved 2026-12-10).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from fyralis.connectors.sap_b1.mapping_v3 import resource_manifest_v3, validate_native_record_v3
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from tests.connectors.sap_b1_expanded_fixtures import minimal_native_record_v3

_KEY_ORACLE = json.loads(
    (Path(__file__).parent / "fixtures/sap_b1/expanded_sdk_primary_keys.json").read_text()
)["tables"]


@pytest.mark.parametrize("resource", RESOURCE_CATALOG)
def test_native_keys_follow_independently_retrieved_sdk_primary_indexes(resource: str) -> None:
    spec = resource_manifest_v3(resource)
    for table in [spec, *spec["children"]]:
        expected = _KEY_ORACLE[table["table"]]
        assert table["key"] == expected["primary_key"]
        assert table["source_url"] == expected["source_url"]
        assert all(
            not next(f for f in table["fields"] if f["name"] == k)["nullable"] for k in table["key"]
        )


@pytest.mark.parametrize(
    "property,distinct_key",
    [
        ("DocumentAdditionalExpenses", "LineNum"),
        ("DocumentReferences", "RefType"),
        ("SerialBatchAllocations", "SnBIndex"),
        ("BinAllocations", "BinAllocSe"),
    ],
)
def test_distinct_native_child_rows_are_not_collapsed_by_invented_keys(
    property: str, distinct_key: str
) -> None:
    record = minimal_native_record_v3("Invoices", with_children=True)
    for child in resource_manifest_v3("Invoices")["children"]:
        for row in record[child["property"]]:
            for field in child["fields"]:
                if field["kind"] == "string" and isinstance(row[field["name"]], str):
                    row[field["name"]] = row[field["name"]][: field["length"]]
    first = record[property][0]
    second = copy.deepcopy(first)
    value = first[distinct_key]
    second[distinct_key] = value + 1 if type(value) is int else ("Y" if value != "Y" else "Z")
    record[property] = [first, second]
    assert len(validate_native_record_v3("Invoices", record)[property]) == 2


_DOCUMENT_FAMILIES = (
    "Orders",
    "Invoices",
    "CreditNotes",
    "DeliveryNotes",
    "Returns",
    "PurchaseOrders",
    "PurchaseDeliveryNotes",
    "PurchaseInvoices",
    "StockTransfers",
    "InventoryGenEntries",
    "InventoryGenExits",
    "Quotations",
)

# Independent semantic acceptance checklist: a large projection count does not
# prove these specifically requested business facts survived selection.
_REQUIRED_FIELDS = {
    ("Items", None): {
        "ItemCode",
        "ItemName",
        "ItmsGrpCod",
        "OnHand",
        "IsCommited",
        "OnOrder",
        "DfltWH",
        "CardCode",
        "BuyUnitMsr",
        "NumInBuy",
        "SalUnitMsr",
        "NumInSale",
        "InvntryUom",
        "UgpEntry",
        "IUoMEntry",
        "PUoMEntry",
        "SUoMEntry",
        "ManBtchNum",
        "ManSerNum",
        "AtcEntry",
    },
    ("Items", "ItemWarehouseInfoCollection"): {
        "ItemCode",
        "WhsCode",
        "OnHand",
        "IsCommited",
        "OnOrder",
        "MinStock",
        "MaxStock",
        "AvgPrice",
    },
    ("Items", "ItemPrices"): {"ItemCode", "PriceList", "Price", "Currency", "UomEntry"},
    ("Items", "ItemPreferredVendors"): {"ItemCode", "VendorCode"},
    ("BusinessPartners", None): {
        "CardCode",
        "CardName",
        "CardType",
        "GroupCode",
        "Territory",
        "Currency",
        "Balance",
        "BalanceFC",
        "BalanceSys",
        "DNotesBal",
        "OrdersBal",
        "GroupNum",
        "CreditLine",
        "DebtLine",
        "ListNum",
        "SlpCode",
        "validFor",
        "frozenFor",
        "AtcEntry",
    },
    ("BusinessPartners", "BPAddresses"): {
        "CardCode",
        "Address",
        "AdresType",
        "Street",
        "City",
        "Country",
    },
    ("BusinessPartners", "ContactEmployees"): {"CardCode", "CntctCode", "Name", "E_MailL"},
    ("InternalReconciliations", None): {"ReconNum", "ReconDate", "ReconCurr", "Canceled"},
    ("InternalReconciliations", "InternalReconciliationRows"): {
        "ReconNum",
        "LineSeq",
        "TransId",
        "TransRowId",
        "SrcObjTyp",
        "SrcObjAbs",
        "ReconSum",
        "ReconSumFC",
        "ReconSumSC",
        "IsCredit",
    },
}
for _resource in _DOCUMENT_FAMILIES:
    _REQUIRED_FIELDS[(_resource, None)] = {
        "DocEntry",
        "DocNum",
        "CardCode",
        "DocDate",
        "DocDueDate",
        "DocCur",
        "DocRate",
        "DocTotal",
        "DocTotalFC",
        "DocTotalSy",
        "PaidToDate",
        "PaidFC",
        "PaidSys",
        "CANCELED",
        "DocStatus",
        "Series",
        "SlpCode",
        "BPLId",
        "TotalExpns",
        "TotalExpFC",
        "TotalExpSC",
        "VatSum",
        "VatSumFC",
        "VatSumSy",
        "AtcEntry",
    }
    _REQUIRED_FIELDS[(_resource, "DocumentLines")] = {
        "DocEntry",
        "LineNum",
        "ItemCode",
        "Quantity",
        "OpenQty",
        "Price",
        "Currency",
        "DiscPrcnt",
        "WhsCode",
        "BaseType",
        "BaseEntry",
        "BaseLine",
        "TargetType",
        "TrgetEntry",
        "LineStatus",
        "VatGroup",
        "VatPrcnt",
        "VatSum",
        "UomEntry",
        "OcrCode",
        "OcrCode2",
        "OcrCode3",
        "OcrCode4",
        "OcrCode5",
    }
for _resource in ("IncomingPayments", "VendorPayments"):
    _REQUIRED_FIELDS[(_resource, None)] = {
        "DocEntry",
        "CardCode",
        "Canceled",
        "DocDate",
        "DocCurr",
        "DocTotal",
        "DocTotalFC",
        "DocTotalSy",
        "CashSum",
        "TrsfrSum",
        "CheckSum",
        "CreditSum",
        "OpenBal",
        "OpenBalFc",
        "OpenBalSc",
        "PayNoDoc",
        "NoDocSum",
        "NoDocSumFC",
        "NoDocSumSy",
        "AtcEntry",
    }
    _REQUIRED_FIELDS[(_resource, "PaymentInvoices")] = {
        "DocNum",
        "InvoiceId",
        "DocEntry",
        "InvType",
        "DocLine",
        "SumApplied",
        "AppliedFC",
        "AppliedSys",
        "InstId",
    }


@pytest.mark.parametrize("resource,property", _REQUIRED_FIELDS)
def test_requested_native_business_facts_are_selected(resource, property):
    spec = resource_manifest_v3(resource)
    if property is not None:
        spec = next(child for child in spec["children"] if child["property"] == property)
    fields = {field["name"]: field for field in spec["fields"]}
    assert _REQUIRED_FIELDS[(resource, property)] <= fields.keys()
    assert not (_REQUIRED_FIELDS[(resource, property)] & set(spec["omitted_standard_fields"]))


@pytest.mark.parametrize(
    "resource,names,kind",
    [
        ("Items", ("PUoMEntry", "SUoMEntry", "IUoMEntry", "UgpEntry"), "integer"),
        ("BusinessPartners", ("Territory",), "integer"),
        *((r, ("TotalExpns", "TotalExpFC", "TotalExpSC"), "decimal") for r in _DOCUMENT_FAMILIES),
        *(
            (r, ("OpenBal", "OpenBalFc", "OpenBalSc", "NoDocSumSy"), "decimal")
            for r in ("IncomingPayments", "VendorPayments")
        ),
    ],
)
def test_required_units_territory_freight_and_outstanding_use_sap_native_types(
    resource, names, kind
):
    fields = {f["name"]: f for f in resource_manifest_v3(resource)["fields"]}
    for name in names:
        assert fields[name]["kind"] == kind
        if kind == "decimal":
            assert (fields[name]["precision"], fields[name]["scale"]) == (19, 6)
