"""SAP normalized authority and identity contracts; no provider decoding or SDKs."""

import hashlib
from typing import Final, Literal, Protocol

from pydantic import Field, model_validator

from fyralis.evidence import SourceDescriptor
from fyralis.foundation import Contract
from fyralis.ingestion.api import RejectedNormalizedEnvelopeV1
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    NormalizedEnvelopeV1,
    TrustedSourceAuthorityV1,
)

SapB1Resource = Literal[
    "Items",
    "BusinessPartners",
    "Orders",
    "Invoices",
    "IncomingPayments",
    "CreditNotes",
    "InternalReconciliations",
    "DeliveryNotes",
    "Returns",
    "PickLists",
    "PurchaseOrders",
    "PurchaseDeliveryNotes",
    "PurchaseInvoices",
    "VendorPayments",
    "Warehouses",
    "StockTransfers",
    "InventoryGenEntries",
    "InventoryGenExits",
    "InventoryCountings",
    "InventoryPostings",
    "ProductionOrders",
    "ProductTrees",
    "Resources",
    "JournalEntries",
    "ChartOfAccounts",
    "BankStatements",
    "Quotations",
    "SalesOpportunities",
    "PriceLists",
    "SpecialPrices",
    "EmployeesInfo",
    "SalesPersons",
    "Activities",
    "ServiceCalls",
    "Attachments2",
]
SAP_GROUNDING_POLICY: Final = "sap-b1-resource-v1"
SAP_NORMALIZER_VERSION: Final = "sap-b1-observation-normalizer-v1"
SAP_REFERENCE_NAMESPACE: Final = "sap_b1.resource.identity.v1"
SAP_RELATIONSHIP: Final = "record_belongs_to_sap_b1_resource"


def sap_source_prefix(source: str) -> str:
    """Opaque approved source identity; never derive identity from a CompanyDB name."""
    return hashlib.sha256(source.encode()).hexdigest()


def sap_compartments(source: str) -> frozenset[str]:
    return frozenset({"sap_b1.source:" + sap_source_prefix(source)})


class TrustedSapB1AuthorityV1(Contract):
    installation: TrustedSourceAuthorityV1
    authority_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    required_compartments: frozenset[str] = Field(min_length=1)
    allowed_resources: tuple[SapB1Resource, ...]

    @model_validator(mode="after")
    def bound(self) -> "TrustedSapB1AuthorityV1":
        if (
            self.installation.source_type != "sap_b1"
            or not self.allowed_resources
            or len(set(self.allowed_resources)) != len(self.allowed_resources)
            or self.required_compartments
            != sap_compartments(str(self.installation.source_instance_id))
        ):
            raise ValueError("SAP trusted authority binding differs")
        return self


class SapB1SnapshotAdapterV1(Protocol):
    """Provider-owned validation supplied by the SAP application composition."""

    def __call__(
        self,
        envelope: NormalizedEnvelopeV1,
        *,
        authority: TrustedSapB1AuthorityV1,
        active_descriptor: SourceDescriptor,
    ) -> AdaptedEvidenceCommandV1 | RejectedNormalizedEnvelopeV1: ...
