"""Fabricated SAP-shaped records through authenticated read, replay and raw normalization."""

from __future__ import annotations

import hashlib
import json
import ssl
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from fyralis.connectors.runtime import deserialize_raw_capture_message
from fyralis.connectors.sap_b1 import service_layer as sl
from fyralis.connectors.sap_b1.attachments import attachment_content_url, read_attachment_content
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG, resource_record_key
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.sap_b1 import adapt_sap_b1_snapshot_v1
from fyralis.ingestion.types import AdaptedEvidenceCommandV1
from tests.connectors.test_sap_b1_normalization import authority_and_descriptor, setup
from tests.connectors.test_sap_b1_service_layer import Response, config

COLLECTIONS = [name for name, spec in RESOURCE_CATALOG.items() if spec.service_layer_collection]


def record(resource: str, index: int = 1) -> dict[str, Any]:
    spec = RESOURCE_CATALOG[resource]
    rich: dict[str, Any] = {
        "U_extended": {"nested": [None, "retained"]},
        "@odata.etag": 'W/"opaque"',
    }
    if resource == "Items":
        rich.update(
            ItemName="Part",
            ItemWarehouseInfoCollection=[{"WarehouseCode": "01", "InStock": 42}],
            ItemPrices=[{"PriceList": 1, "Price": 12.25, "Currency": "NPR"}],
        )
    elif resource == "BusinessPartners":
        rich.update(
            CurrentAccountBalance=150.25,
            OpenDeliveryNotesBalance=20,
            ContactEmployees=[{"Name": "Owner", "E_Mail": "invented@example.test"}],
            BPAddresses=[{"AddressName": "Main", "AddressType": "bo_BillTo", "City": "Kathmandu"}],
        )
    elif resource == "IncomingPayments":
        # Retain PR29's invoice-application-only payment scope.
        rich = {
            "@odata.etag": 'W/"opaque"',
            "DocNum": 1,
            "CardCode": "fixture-customer",
            "DocDate": "2026-12-10",
            "DocCurrency": "NPR",
            "Cancelled": "tNO",
            "PaymentInvoices": [{"DocEntry": 8, "SumApplied": 20.25, "InvoiceType": "it_Invoice"}],
        }
    elif resource == "VendorPayments":
        rich.update(
            PaymentInvoices=[{"DocEntry": 8, "SumApplied": 20.25, "InvoiceType": "it_Invoice"}],
            PaymentAccounts=[{"AccountCode": "1000", "SumPaid": 20.25}],
        )
    elif resource == "Attachments2":
        rich.update(
            Attachments2_Lines=[
                {"FileName": "invoice", "FileExtension": "pdf", "SourcePath": "/ignored"}
            ]
        )
    elif resource == "JournalEntries":
        rich.update(JournalEntryLines=[{"AccountCode": "1000", "Debit": 20.25, "Credit": 0}])
    elif resource == "BankStatements":
        rich.update(BankStatementRows=[{"ExternalCode": "entry", "CreditAmount": 20.25}])
    elif resource == "InventoryCountings":
        rich.update(
            InventoryCountingLines=[
                {"LineNumber": 0, "ItemCode": "part", "WarehouseCode": "01", "CountedQuantity": 4}
            ]
        )
    elif resource == "ProductTrees":
        rich.update(ProductTreeLines=[{"ItemCode": "part", "Quantity": 2}])
    elif resource == "ProductionOrders":
        rich.update(ProductionOrderLines=[{"ItemNo": "part", "PlannedQuantity": 2}])
    elif resource == "PickLists":
        rich.update(PickListsLines=[{"OrderEntry": 9, "OrderRowID": 0, "ReleasedQuantity": 2}])
    elif resource == "SpecialPrices":
        rich.update(
            SpecialPricesDataAreas=[
                {
                    "DateFrom": "2026-01-01",
                    "SpecialPricesQuantityAreas": [{"Quantity": 2, "SpecialPrice": 1.25}],
                }
            ]
        )
    elif spec.key_fields == ("DocEntry",):
        rich.update(
            DocTotal=42.25,
            DocumentStatus="bost_Open",
            Cancelled="tNO",
            DocumentLines=[
                {
                    "LineNum": 0,
                    "ItemCode": "part",
                    "Quantity": 2,
                    "WarehouseCode": "01",
                    "BaseEntry": 8,
                    "BaseLine": 0,
                    "BaseType": 17,
                    "BatchNumbers": [{"BatchNumber": "lot", "Quantity": 1}],
                    "SerialNumbers": [{"InternalSerialNumber": "serial", "Quantity": 1}],
                    "DocumentLinesBinAllocations": [{"BinAbsEntry": 2, "Quantity": 2}],
                }
            ],
        )
    return {
        **{
            key: f"key-{index}" if kind is str else index
            for key, kind in zip(spec.key_fields, spec.key_types, strict=True)
        },
        **rich,
    }


def install_transport(
    monkeypatch: pytest.MonkeyPatch,
    content: bytes,
    *,
    status: int = 200,
    headers: list[tuple[str, str]] | None = None,
) -> list[str]:
    paths: list[str] = []

    class Connection:
        sock = None

        def __init__(self, *args: Any, **kwargs: Any):
            pass

        def request(self, method: str, path: str, **kwargs: Any) -> None:
            paths.append(path)

        def getresponse(self) -> Response:
            r = Response()
            if paths[-1].endswith("/Login"):
                r.content = b"{}"
                r.headers = [
                    ("Content-Type", "application/json"),
                    ("Set-Cookie", "B1SESSION=session"),
                ]
            elif paths[-1].endswith("/Logout"):
                r.content, r.status = b"", 204
            else:
                r.content, r.status = content, status
                r.headers = (
                    headers if headers is not None else [("Content-Type", "application/json")]
                )
            return r

        def close(self) -> None:
            pass

    monkeypatch.setattr(sl.http.client, "HTTPSConnection", Connection)
    return paths


@pytest.mark.parametrize("resource", COLLECTIONS)
def test_every_collection_authenticated_read_exact_replay_and_normalization(
    monkeypatch: pytest.MonkeyPatch, resource: str
) -> None:
    original = record(resource)
    raw = json.dumps({"value": [original]}).encode()
    paths = install_transport(monkeypatch, raw)
    page = sl.read_page(
        config(resource=resource),
        "",
        lambda _: SapB1CredentialsV1("SIM_A", "u", "p"),
        ssl.create_default_context(),
    )
    assert page.records == (original,)
    assert page.raw_response == raw and page.physical_contacts == 3
    assert parse_qs(urlsplit(paths[1]).query)["$orderby"] == [RESOURCE_CATALOG[resource].order_by]
    assert sl.decode_page(config(resource=resource), raw).raw_digest == page.raw_digest
    _, delivery, _, _, normalizer = setup(
        resource, raw, service_root="https://sap.test/proxy/b1s/v2"
    )
    message = deserialize_raw_capture_message(delivery.message)
    outputs = normalizer(message, raw, delivery)
    assert normalizer(message, raw, delivery) == outputs
    envelope = deserialize_normalized_envelope(outputs[0].payload)
    assert json.loads(envelope.payload.content) == original
    assert resource in envelope.payload.source_item_key
    assert envelope.raw_lineage.raw_content_digest == hashlib.sha256(raw).hexdigest()
    authority, descriptor = authority_and_descriptor(envelope)
    authority = authority.model_copy(update={"allowed_resources": (resource,)})
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=descriptor),
        AdaptedEvidenceCommandV1,
    )


def test_composite_identity_and_tuple_ordering() -> None:
    a = {"CardCode": "a/b", "ItemCode": "x,y"}
    b = {"CardCode": "a", "ItemCode": "b/x,y"}
    assert resource_record_key("SpecialPrices", a) != resource_record_key("SpecialPrices", b)
    raw = json.dumps(
        {
            "value": [a, {**a, "ItemCode": "z"}],
            "@odata.nextLink": "SpecialPrices?$orderby=CardCode,ItemCode&$skip=2",
        }
    ).encode()
    assert not sl.decode_page(config(resource="SpecialPrices"), raw).cycle_complete
    for rows in ([a, a], [a, b], [{"CardCode": "a"}]):
        with pytest.raises(SapB1Failure, match="invalid_record_order"):
            sl.decode_page(config(resource="SpecialPrices"), json.dumps({"value": rows}).encode())
    assert resource_record_key("Items", {"ItemCode": "A/1"}) == "A/1"
    assert resource_record_key("Orders", {"DocEntry": 7}) == "7"


def test_singleton_only_reconciliation_is_not_a_fabricated_collection() -> None:
    with pytest.raises(ValueError, match="does not enumerate internal reconciliations"):
        config(resource="InternalReconciliations")
    # The read boundary still rejects a fabricated config that bypassed admission.
    fabricated = config().model_copy(update={"resource": "InternalReconciliations"})
    with pytest.raises(SapB1Failure, match="resource_collection_unsupported"):
        sl.read_page(
            fabricated,
            "",
            lambda _: pytest.fail("no credentials"),
            ssl.create_default_context(),
        )
    assert resource_record_key("InternalReconciliations", {"ReconNum": 1}) == "1"


META = {
    "AbsoluteEntry": 7,
    "Attachments2_Lines": [
        {
            "FileName": "invoice",
            "FileExtension": "pdf",
            "SourcePath": "/etc/passwd",
            "TargetPath": "https://evil.test",
        }
    ],
}


def test_original_attachment_bytes_and_authority(monkeypatch: pytest.MonkeyPatch) -> None:
    content = b"%PDF-1.7\x00original"
    paths = install_transport(monkeypatch, content, headers=[("Content-Type", "application/pdf")])
    checks: list[None] = []
    result = read_attachment_content(
        config(resource="Attachments2"),
        META,
        "invoice.pdf",
        lambda _: SapB1CredentialsV1("SIM_A", "u", "p"),
        ssl.create_default_context(),
        check_authority=lambda: checks.append(None),
    )
    assert (
        result.content == content and result.content_digest == hashlib.sha256(content).hexdigest()
    )
    assert result.physical_contacts == 3 and len(checks) >= 5
    assert paths[1].startswith("/proxy/b1s/v2/Attachments2(7)/$value?")
    assert parse_qs(urlsplit(paths[1]).query) == {"filename": ["'invoice.pdf'"]}
    assert all("passwd" not in p and "evil" not in p for p in paths)


@pytest.mark.parametrize(
    "filename",
    [
        "../invoice.pdf",
        "https://evil.test",
        "/etc/passwd",
        "invoice%2epdf",
        "invoice'.pdf",
        "missing.pdf",
        "invoice.pdf\n",
    ],
)
def test_attachment_reference_denied_before_contact(filename: str) -> None:
    with pytest.raises(SapB1Failure, match="invalid_attachment_reference"):
        attachment_content_url(config(resource="Attachments2"), META, filename)


@pytest.mark.parametrize(
    "status,headers,body,kind",
    [
        (302, [], b"", "redirect_denied"),
        (403, [], b"", "authorization_denied"),
        (200, [("Content-Length", "65537")], b"", "payload_limit"),
        (200, [], b"x" * 65537, "payload_limit"),
        (200, [("Content-Encoding", "gzip")], b"x", "compression_unsupported"),
    ],
)
def test_attachment_transport_bounds(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    headers: list[tuple[str, str]],
    body: bytes,
    kind: str,
) -> None:
    paths = install_transport(monkeypatch, body, status=status, headers=headers)
    with pytest.raises(SapB1Failure, match=kind):
        read_attachment_content(
            config(resource="Attachments2"),
            META,
            "invoice.pdf",
            lambda _: SapB1CredentialsV1("SIM_A", "u", "p"),
            ssl.create_default_context(),
            check_authority=lambda: None,
        )
    assert len(paths) == 3


def test_attachment_revoked_authority_prevents_credentials() -> None:
    def denied() -> None:
        raise PermissionError("revoked")

    with pytest.raises(PermissionError):
        read_attachment_content(
            config(resource="Attachments2"),
            META,
            "invoice.pdf",
            lambda _: pytest.fail("no credential"),
            ssl.create_default_context(),
            check_authority=denied,
        )


def test_attachment_authority_revoked_during_get_does_not_return_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = install_transport(
        monkeypatch, b"protected original", headers=[("Content-Type", "application/pdf")]
    )

    def check() -> None:
        if any("/$value?" in path for path in paths):
            raise PermissionError("revoked during original read")

    with pytest.raises(PermissionError):
        read_attachment_content(
            config(resource="Attachments2"),
            META,
            "invoice.pdf",
            lambda _: SapB1CredentialsV1("SIM_A", "u", "p"),
            ssl.create_default_context(),
            check_authority=check,
        )
    assert len(paths) == 2


def test_default_salesperson_negative_one_is_resource_specific_and_ordered() -> None:
    # SAP SDK SalesPersons~SalesEmployeeCode: default -1 means No Sales Employee.
    raw = json.dumps({"value": [{"SalesEmployeeCode": -1}, {"SalesEmployeeCode": 0}]}).encode()
    assert len(sl.decode_page(config(resource="SalesPersons"), raw).records) == 2
    assert resource_record_key("SalesPersons", {"SalesEmployeeCode": -1}) == "-1"
    for resource, invalid in [
        ("SalesPersons", {"SalesEmployeeCode": -2}),
        ("Orders", {"DocEntry": -1}),
    ]:
        with pytest.raises(SapB1Failure, match="invalid_record_order"):
            sl.decode_page(config(resource=resource), json.dumps({"value": [invalid]}).encode())
