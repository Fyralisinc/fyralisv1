"""Fabricated expanded native records; never SAP/SDK qualification evidence."""

from decimal import Decimal

from fyralis.connectors.sap_b1.mapping_v3 import resource_manifest_v3
from fyralis.connectors.sap_b1.real_types_v3 import EXPANDED_CONFIG_ADAPTER
from tests.connectors.test_sap_b1_real_contracts import profile

# Freeze the donor V3 profile's 34 cases independently of the combined transport catalog.
# InventoryPostings belongs to the retained workflow V1 profile, not native V3.
EXPANDED_RESOURCES = (
    "Items",
    "BusinessPartners",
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
    "InternalReconciliations",
    "PickLists",
    "Warehouses",
    "InventoryCountings",
    "ProductionOrders",
    "ProductTrees",
    "Resources",
    "JournalEntries",
    "ChartOfAccounts",
    "BankStatements",
    "SalesOpportunities",
    "PriceLists",
    "SpecialPrices",
    "EmployeesInfo",
    "SalesPersons",
    "Activities",
    "ServiceCalls",
    "Attachments2",
)


def expanded_profile(method="database", resource="Items", engine="sqlserver"):
    value = profile(method, resource)
    value.update(
        schema_version="sap-b1-"
        + ("database" if method == "database" else "di-api")
        + "-config-v3",
        profile_version="sap-b1-expanded-schema-v3",
        projection_version="sap-b1-expanded-fixed-v3",
        udf_policy="exclude_all_v3",
    )
    value["query_set_version" if method == "database" else "enumeration_version"] = (
        "sap-b1-expanded-select-v3"
    )
    if engine == "hana":
        if method == "database":
            value.update(
                engine="hana",
                database="TENANT",
                schema_name="FIXTURE_ALPHA",
                port=30013,
                driver_profile={"name": "hdbcli", "version": "2.24", "artifact_sha256": "c" * 64},
            )
        else:
            value["server"] = {
                "db_server_type": "dst_HANADB",
                "host": "sap.fixture.test",
                "system_port": 30013,
                "tenant_database": "TENANT",
            }
    return value


def expanded_config(method="database", resource="Items", engine="sqlserver"):
    return EXPANDED_CONFIG_ADAPTER.validate_python(expanded_profile(method, resource, engine))


def minimal_native_record_v3(resource, key=None, *, with_children=False):
    spec = resource_manifest_v3(resource)

    def scalar(f):
        return {"integer": 1, "string": "F", "decimal": Decimal("12.340000"), "date": "2026-12-10"}[
            f["kind"]
        ]

    record = {f["name"]: None if f["nullable"] else scalar(f) for f in spec["fields"]}
    keys = (
        key
        if type(key) in (tuple, list)
        else (key,)
        if key is not None
        else tuple(record[k] for k in spec["key"])
    )
    record.update(zip(spec["key"], keys, strict=True))
    for c in spec["children"]:
        lines = []
        if with_children:
            row = {f["name"]: None if f["nullable"] else scalar(f) for f in c["fields"]}
            row.update(zip(c["parent_fields"], keys, strict=True))
            lines.append(row)
        record[c["property"]] = lines
    return record


def selected_metadata_v3(resource, engine="sqlserver"):
    spec = resource_manifest_v3(resource)
    return tuple(
        (
            t["table"],
            f["name"],
            f["engine_types"][engine][0],
            f.get("length", 0),
            f.get("precision", 0),
            f.get("scale", 0),
            f["nullable"],
            True,
            False,
        )
        for t in [spec, *spec["children"]]
        for f in t["fields"]
    )
