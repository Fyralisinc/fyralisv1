"""Native SAP resource identity, independently of extraction transport.

Keys and collection support follow the SAP 10.0 Service Layer API Reference:
https://help.sap.com/doc/056f69366b5345a386bb8149f1700c19/10.0/en-US/Service%20Layer%20API%20Reference.html
InternalReconciliations exposes a keyed GET, but no ordered collection GET.
Catalog membership alone never enables a database or DI adapter.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, cast


@dataclass(frozen=True)
class ResourceSpec:
    key_fields: tuple[str, ...]
    key_types: tuple[type, ...]
    service_layer_collection: bool = True

    @property
    def order_by(self) -> str:
        return ",".join(self.key_fields)


def _key(field: str, kind: type = int, *, collection: bool = True) -> ResourceSpec:
    return ResourceSpec((field,), (kind,), collection)


RESOURCE_CATALOG = {
    "Items": _key("ItemCode", str),
    "BusinessPartners": _key("CardCode", str),
    **{
        name: _key("DocEntry")
        for name in (
            "Orders",
            "Invoices",
            "IncomingPayments",
            "CreditNotes",
            "DeliveryNotes",
            "Returns",
            "PurchaseOrders",
            "PurchaseDeliveryNotes",
            "PurchaseInvoices",
            "VendorPayments",
            "StockTransfers",
            "InventoryGenEntries",
            "InventoryGenExits",
            "Quotations",
        )
    },
    "InternalReconciliations": _key("ReconNum", collection=False),
    "PickLists": _key("Absoluteentry"),
    "Warehouses": _key("WarehouseCode", str),
    "InventoryCountings": _key("DocumentEntry"),
    "InventoryPostings": _key("DocumentEntry"),
    "ProductionOrders": _key("AbsoluteEntry"),
    "ProductTrees": _key("TreeCode", str),
    "Resources": _key("Code", str),
    "JournalEntries": _key("JdtNum"),
    "ChartOfAccounts": _key("Code", str),
    "BankStatements": _key("InternalNumber"),
    "SalesOpportunities": _key("SequentialNo"),
    "PriceLists": _key("PriceListNo"),
    "SpecialPrices": ResourceSpec(("CardCode", "ItemCode"), (str, str)),
    "EmployeesInfo": _key("EmployeeID"),
    "SalesPersons": _key("SalesEmployeeCode"),
    "Activities": _key("ActivityCode"),
    "ServiceCalls": _key("ServiceCallID"),
    "Attachments2": _key("AbsoluteEntry"),
}
# Preserve old scalar entries; expose composite identity honestly to inventory consumers.
RESOURCE_KEYS = {
    name: spec.key_fields[0] if len(spec.key_fields) == 1 else spec.key_fields
    for name, spec in RESOURCE_CATALOG.items()
}


def resource_spec(resource: str) -> ResourceSpec:
    try:
        return RESOURCE_CATALOG[resource]
    except KeyError:
        raise ValueError("unsupported SAP resource") from None


def resource_key_values(resource: str, record: Mapping[str, Any]) -> tuple[str | int, ...]:
    spec = resource_spec(resource)
    values = tuple(record.get(field) for field in spec.key_fields)
    # SAP SalesPersons.SalesEmployeeCode reserves -1 for No Sales Employee.
    if any(
        type(value) is not kind
        or (kind is str and not value)
        or (kind is int and cast(int, value) < (-1 if resource == "SalesPersons" else 0))
        for value, kind in zip(values, spec.key_types, strict=True)
    ):
        raise ValueError("SAP record key missing or unsupported")
    return cast(tuple[str | int, ...], values)


def resource_record_key(resource: str, record: Mapping[str, Any]) -> str:
    values = resource_key_values(resource, record)
    return (
        str(values[0])
        if len(values) == 1
        else json.dumps(values, ensure_ascii=False, separators=(",", ":"))
    )


resource_native_key = resource_record_key
