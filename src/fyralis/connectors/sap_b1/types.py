"""Closed SAP Service Layer snapshot contracts, qualified only with a simulator."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from fyralis.foundation import Contract

SapB1Resource = Literal[
    "Items",
    "BusinessPartners",
    "Orders",
    "Invoices",
    "IncomingPayments",
    "DeliveryNotes",
    "CreditNotes",
    "InternalReconciliations",
    "ProductionOrders",
    "InventoryGenEntries",
    "StockTransfers",
    "Warehouses",
    "InventoryCountings",
    "InventoryPostings",
    "PurchaseOrders",
    "PurchaseDeliveryNotes",
    "PurchaseInvoices",
    "InventoryGenExits",
]
FINAL_CURSOR = "sap-b1:cycle-complete:v1"
RESOURCE_KEYS: dict[SapB1Resource, str] = {
    "Items": "ItemCode",
    "BusinessPartners": "CardCode",
    "Orders": "DocEntry",
    "Invoices": "DocEntry",
    "IncomingPayments": "DocEntry",
    "DeliveryNotes": "DocEntry",
    "CreditNotes": "DocEntry",
    "InternalReconciliations": "ReconNum",
    "ProductionOrders": "AbsoluteEntry",
    "InventoryGenEntries": "DocEntry",
    "StockTransfers": "DocEntry",
    "Warehouses": "WarehouseCode",
    "InventoryCountings": "DocumentEntry",
    "InventoryPostings": "DocumentEntry",
    "PurchaseOrders": "DocEntry",
    "PurchaseDeliveryNotes": "DocEntry",
    "PurchaseInvoices": "DocEntry",
    "InventoryGenExits": "DocEntry",
}
STRING_RESOURCE_KEYS = frozenset({"ItemCode", "CardCode", "WarehouseCode"})


class SapB1Failure(Exception):
    """Content-free condition; explicit retry/correction belongs to native acquisition."""

    def __init__(self, kind: str, retry_after_seconds: int | None = None):
        self.kind = kind
        self.retry_after_seconds = retry_after_seconds
        super().__init__(f"sap_b1 {kind}")


class SapB1BoundsV1(Contract):
    max_records: int = Field(default=8, ge=1, le=8)
    max_response_bytes: int = Field(default=65536, ge=1, le=65536)
    max_pages: Literal[1] = 1
    timeout_seconds: float = Field(default=2.0, gt=0, le=2)
    max_physical_contacts: int = Field(default=3, ge=1, le=3)


class SapB1ConfigV1(Contract):
    service_root: str = Field(min_length=1, max_length=2048)
    company_db: str = Field(min_length=1, max_length=256)
    resource: SapB1Resource
    credential_ref: str = Field(default="secret://sap-b1", pattern=r"^secret://[^\s]{1,500}$")
    database_engine: Literal["hana", "sql"] = "hana"

    @model_validator(mode="after")
    def approved_root(self) -> SapB1ConfigV1:
        if self.resource == "InternalReconciliations":
            raise ValueError("SAP Service Layer does not enumerate internal reconciliations")
        root = urlsplit(self.service_root)
        try:
            port = root.port
        except ValueError:
            raise ValueError("invalid service root") from None
        if (
            root.scheme != "https"
            or not root.hostname
            or root.username is not None
            or root.password is not None
            or root.query
            or root.fragment
            or "#" in self.service_root
            or not root.path.endswith(("/b1s/v1", "/b1s/v2"))
            or any(p in (".", "..", "") for p in root.path.split("/")[1:])
            or "%" in root.path
            or "\\" in self.service_root
            or any(ord(c) <= 32 or ord(c) == 127 for c in self.service_root)
            or port == 0
        ):
            raise ValueError("invalid service root")
        return self


@dataclass(frozen=True)
class SapB1CredentialsV1:
    company_db: str = field(repr=False)
    user_name: str = field(repr=False)
    password: str = field(repr=False)


@dataclass(frozen=True)
class SapB1PageV1:
    raw_response: bytes = field(repr=False)
    raw_digest: str
    records: tuple[dict[str, Any], ...] = field(repr=False)
    cursor_after: str
    cycle_complete: bool
    physical_contacts: int = 0
    login_contacts: int = 0
    read_contacts: int = 0
    logout_contacts: int = 0
    session_cleanup_required: bool = False


def sap_b1_canonical_json(value: object) -> str:
    """Deterministic JSON preserving source decimal values as numeric tokens."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("nonfinite SAP number")
        return str(value)
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("SAP JSON object keys must be strings")
        return (
            "{"
            + ",".join(
                json.dumps(key, ensure_ascii=False) + ":" + sap_b1_canonical_json(value[key])
                for key in sorted(value)
            )
            + "}"
        )
    if isinstance(value, (list, tuple)):
        return "[" + ",".join(sap_b1_canonical_json(item) for item in value) + "]"
    if value is None or isinstance(value, (str, bool, int, float)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    raise ValueError("unsupported SAP JSON value")
