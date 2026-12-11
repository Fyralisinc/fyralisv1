"""Adapter-only proofs: fabricated bytes; no live SAP or credentials."""

from __future__ import annotations

import hashlib
import http.client
import json
import ssl
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from pydantic import ValidationError

from fyralis.connectors.sap_b1 import service_layer as sl
from fyralis.connectors.sap_b1.types import (
    FINAL_CURSOR,
    SapB1BoundsV1,
    SapB1ConfigV1,
    SapB1CredentialsV1,
    SapB1Failure,
)


def config(version: str = "v2", resource: str = "Items") -> SapB1ConfigV1:
    return SapB1ConfigV1.model_validate(
        {
            "service_root": f"https://sap.test/proxy/b1s/{version}",
            "company_db": "SIM_A",
            "resource": resource,
        }
    )


def raw(records: list[dict[str, Any]], **extra: Any) -> bytes:
    return json.dumps({"value": records, **extra}).encode()


@pytest.mark.parametrize(
    ("resource", "record"),
    [
        ("Items", {"ItemCode": "I1"}),
        ("BusinessPartners", {"CardCode": "C1"}),
        ("Orders", {"DocEntry": 1}),
        ("Invoices", {"DocEntry": 1}),
    ],
)
def test_exact_bytes_keys_and_opaque_etag(resource: str, record: dict[str, Any]) -> None:
    source = raw([{**record, "U_custom": {"free": "retained"}, "@odata.etag": 'W/"opaque"'}])
    page = sl.decode_page(config(resource=resource), source)
    assert page.raw_response == source
    assert page.raw_digest == hashlib.sha256(source).hexdigest()
    assert page.records[0]["U_custom"] == {"free": "retained"}
    assert page.records[0]["@odata.etag"] == 'W/"opaque"'
    assert page.cycle_complete and page.cursor_after == FINAL_CURSOR
    assert page.physical_contacts == 0


@pytest.mark.parametrize("version,key", [("v1", "odata.nextLink"), ("v2", "@odata.nextLink")])
def test_version_specific_continuation(version: str, key: str) -> None:
    page = sl.decode_page(
        config(version), raw([{"ItemCode": "I1"}], **{key: "Items?$orderby=ItemCode&$skip=1"})
    )
    assert (
        page.cursor_after == f"https://sap.test/proxy/b1s/{version}/Items?$orderby=ItemCode&$skip=1"
    )
    assert not page.cycle_complete


@pytest.mark.parametrize("version,next_key", [("v1", "odata.nextLink"), ("v2", "@odata.nextLink")])
def test_incoming_payment_pages_request_and_retain_invoice_applications(
    monkeypatch: pytest.MonkeyPatch, version: str, next_key: str
) -> None:
    query = {
        "$orderby": "DocEntry",
        "$select": "DocEntry,DocNum,CardCode,DocDate,DocCurrency,Cancelled,PaymentInvoices",
    }
    payment = {
        "DocEntry": 41,
        "DocNum": 125,
        "CardCode": "C1",
        "DocDate": "2026-04-08",
        "DocCurrency": "NPR",
        "Cancelled": "tNO",
        "PaymentInvoices": [
            {"LineNum": 0, "DocEntry": 15, "InvoiceType": "it_Invoice", "SumApplied": 200.125},
        ],
    }
    next_link = "IncomingPayments?" + urlencode({**query, "$skip": "1"})
    first_raw = raw([payment], **{next_key: next_link})
    second_raw = raw([{**payment, "DocEntry": 42, "PaymentInvoices": []}])
    responses = iter((first_raw, second_raw))
    requests = []

    def request(url: str, method: str, *args: Any, logout: bool = False) -> Any:
        if url.endswith("/Login"):
            return b"{}", [("Set-Cookie", "B1SESSION=opaque")]
        if logout:
            return b"", []
        assert method == "GET"
        requests.append(urlsplit(url))
        return next(responses), []

    monkeypatch.setattr(sl, "_request", request)
    approved = config(version, "IncomingPayments")
    context = ssl.create_default_context()

    def resolver(_: str) -> SapB1CredentialsV1:
        return SapB1CredentialsV1("SIM_A", "u", "p")

    first = sl.read_page(approved, "", resolver, context)
    second = sl.read_page(approved, first.cursor_after, resolver, context)
    assert [target.path for target in requests] == [f"/proxy/b1s/{version}/IncomingPayments"] * 2
    assert [parse_qs(target.query) for target in requests] == [
        {name: [value] for name, value in query.items()},
        {name: [value] for name, value in {**query, "$skip": "1"}.items()},
    ]
    assert sl.decode_page(approved, first_raw).records == first.records
    assert first.raw_response == first_raw and second.raw_response == second_raw
    assert first.records[0]["PaymentInvoices"][0]["SumApplied"] == Decimal("200.125")
    assert second.records[0]["PaymentInvoices"] == []
    assert second.cycle_complete


@pytest.mark.parametrize(
    "payment",
    [
        {"DocEntry": 41},
        {"DocEntry": 41, "PaymentInvoices": [15]},
        {"DocEntry": 41, "PaymentInvoices": [], "PaymentInvoices@odata.nextLink": "next"},
        {"DocEntry": 41, "PaymentInvoices": [], "PaymentCreditCards": []},
    ],
)
def test_incoming_payment_requires_complete_selected_shape(payment: dict[str, Any]) -> None:
    with pytest.raises(SapB1Failure, match="malformed_response"):
        sl.decode_page(config(resource="IncomingPayments"), raw([payment]))


def test_payment_continuation_cannot_drop_projection() -> None:
    def forbidden(_: str) -> SapB1CredentialsV1:
        pytest.fail("credential resolution must not happen")

    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        sl.read_page(
            config(resource="IncomingPayments"),
            "IncomingPayments?$orderby=DocEntry&$skip=1",
            forbidden,
            ssl.create_default_context(),
        )


def test_invoice_aging_fields_survive_exact_replay() -> None:
    source = raw(
        [
            {
                "DocEntry": 15,
                "DocDueDate": "2026-03-08",
                "DocumentStatus": "bost_Open",
                "DocTotal": 1000.125,
                "PaidToDate": 200.125,
            }
        ]
    )
    page = sl.decode_page(config(resource="Invoices"), source)
    assert page.raw_response == source
    assert page.records[0]["DocDueDate"] == "2026-03-08"
    assert page.records[0]["DocumentStatus"] == "bost_Open"
    assert page.records[0]["PaidToDate"] == Decimal("200.125")


@pytest.mark.parametrize(
    "cursor",
    [
        "https://foreign.test/proxy/b1s/v2/Items?$orderby=ItemCode&$skip=1",
        "https://u:p@sap.test/proxy/b1s/v2/Items?$orderby=ItemCode&$skip=1",
        "/b1s/v2/Items?$orderby=ItemCode&$skip=1",
        "../v2/Items?$orderby=ItemCode&$skip=1",
        "%2e%2e/Items?$orderby=ItemCode&$skip=1",
        "Orders?$orderby=DocEntry&$skip=1",
        "Items?$orderby=ItemCode&$skip=1#fragment",
        "Items?$orderby=ItemCode&$skip=1&$skip=2",
        "Items?$orderby=ItemCode&$skip=1&$filter=1",
        "Items?$skip=1",
        "Items?$orderby=ItemCode&$skip=-1",
        "Items?$orderby=ItemCode&$skip=1&$top=0",
        FINAL_CURSOR,
    ],
)
def test_continuation_denied_before_credentials(cursor: str) -> None:
    def forbidden(_: str) -> SapB1CredentialsV1:
        pytest.fail("credential resolution must not happen")

    with pytest.raises(SapB1Failure, match="invalid_continuation"):
        sl.read_page(config(), cursor, forbidden, ssl.create_default_context())


@pytest.mark.parametrize(
    "source,kind",
    [
        (b'{"value":[],"value":[]}', "malformed_response"),
        (b'{"value":[{"ItemCode":"I1","x":NaN}]}', "malformed_response"),
        (b'{"value":[{"ItemCode":"I1","x":Infinity}]}', "malformed_response"),
        (b"\xff", "malformed_response"),
        (b"{}", "malformed_response"),
        (raw([{"ItemCode": "I2"}, {"ItemCode": "I1"}]), "invalid_record_order"),
        (raw([{"ItemCode": "I1"}, {"ItemCode": "I1"}]), "invalid_record_order"),
        (raw([{"ItemCode": str(i)} for i in range(9)]), "record_limit"),
        (raw([], **{"odata.nextLink": "Items?$orderby=ItemCode&$skip=1"}), "malformed_response"),
    ],
)
def test_strict_page_failure(source: bytes, kind: str) -> None:
    with pytest.raises(SapB1Failure) as caught:
        sl.decode_page(config(), source)
    assert caught.value.kind == kind
    assert source.decode("utf-8", errors="replace") not in str(caught.value)


def test_bounds_tls_scope_and_redaction() -> None:
    for kwargs in (
        {"max_records": 9},
        {"max_response_bytes": 65537},
        {"max_pages": 2},
        {"timeout_seconds": 2.01},
        {"max_physical_contacts": 4},
    ):
        with pytest.raises(ValidationError):
            SapB1BoundsV1.model_validate(kwargs)
    with pytest.raises(SapB1Failure, match="payload_limit"):
        sl.decode_page(config(), b" " * 20, SapB1BoundsV1(max_response_bytes=10))
    credential = SapB1CredentialsV1("SIM_A", "secret-user", "secret-password")
    assert "SIM_A" not in repr(credential) and "secret" not in repr(credential)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    with pytest.raises(SapB1Failure, match="tls_verification_required"):
        sl.read_page(config(), "", lambda _: credential, context)
    with pytest.raises(SapB1Failure, match="credential_scope_mismatch"):
        sl.read_page(
            config(),
            "",
            lambda _: SapB1CredentialsV1("OTHER", "u", "p"),
            ssl.create_default_context(),
        )


@pytest.mark.parametrize(
    "root",
    [
        "http://sap.test/b1s/v2",
        "https://sap.test/b1s/v2/",
        "https://u:p@sap.test/b1s/v2",
        "https://sap.test/x/../b1s/v2",
        "https://sap.test/%2e/b1s/v2",
        "https://sap.test/b1s/v2?q=1",
        "https://sap.test/b1s/v2#f",
    ],
)
def test_config_rejects_unsupported_roots(root: str) -> None:
    with pytest.raises(ValidationError):
        SapB1ConfigV1(service_root=root, company_db="SIM_A", resource="Items")


class Response:
    status = 200

    def __init__(self) -> None:
        self.headers: list[tuple[str, str]] = [("Content-Type", "application/json")]

    content = b'{"value":[{"ItemCode":"I1"}]}'

    def getheader(self, name: str, default: str | None = None) -> str | None:
        return next((v for k, v in self.headers if k.lower() == name.lower()), default)

    def getheaders(self) -> list[tuple[str, str]]:
        return self.headers

    def read1(self, limit: int) -> bytes:
        chunk, self.content = self.content[:limit], self.content[limit:]
        return chunk


def test_one_login_one_get_cookie_scope_and_explicit_expiry_correction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests: list[tuple[str, str, bytes | None, dict[str, str]]] = []
    expired = True

    class Connection:
        sock = None

        def __init__(self, *args: Any, **kwargs: Any):
            assert kwargs["context"].verify_mode == ssl.CERT_REQUIRED
            assert kwargs["timeout"] == 2.0

        def request(
            self, method: str, path: str, body: bytes | None, headers: dict[str, str]
        ) -> None:
            requests.append((method, path, body, headers))

        def getresponse(self) -> Response:
            result = Response()
            if requests[-1][1].endswith("/Login"):
                result.content = b'{"SessionId":"opaque"}'
                result.headers = [
                    ("Content-Type", "application/json"),
                    ("Set-Cookie", "B1SESSION=opaque; HttpOnly"),
                    ("Set-Cookie", "ROUTEID=.node1; Path=/b1s"),
                ]
            elif requests[-1][1].endswith("/Logout"):
                result.status = 204
                result.content = b""
            elif expired:
                result.status = 401
            return result

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)

    def resolver(_: str) -> SapB1CredentialsV1:
        return SapB1CredentialsV1("SIM_A", "u", "p")

    with pytest.raises(SapB1Failure, match="session_expired"):
        sl.read_page(config(), "", resolver, ssl.create_default_context())
    assert len(requests) == 3  # Login/read/logout, no hidden refresh.
    expired = False  # Explicit correction supplied by caller/new logical attempt.
    page = sl.read_page(config(), "", resolver, ssl.create_default_context())
    assert len(requests) == 6 and page.physical_contacts == 3
    assert page.login_contacts == page.read_contacts == page.logout_contacts == 1
    assert requests[2][1].endswith("/Logout")
    assert requests[2][3]["Cookie"] == requests[1][3]["Cookie"]
    assert json.loads(requests[0][2] or b"{}")["CompanyDB"] == "SIM_A"
    assert requests[1][3]["Cookie"] == "B1SESSION=opaque; ROUTEID=.node1"
    assert requests[1][3]["Prefer"] == "odata.maxpagesize=8"
    assert "$top" not in requests[1][1]


@pytest.mark.parametrize(
    "status,headers,content,kind,retry",
    [
        (302, [], b"", "redirect_denied", None),
        (403, [], b"", "authorization_denied", None),
        (429, [("Retry-After", "3")], b"", "rate_limited", 3),
        (503, [], b"", "unavailable", None),
        (200, [("Content-Encoding", "gzip")], b"", "compression_unsupported", None),
        (
            200,
            [("Content-Type", "application/json"), ("Content-Length", "65537")],
            b"",
            "payload_limit",
            None,
        ),
    ],
)
def test_transport_faults_no_hidden_retry(
    monkeypatch: pytest.MonkeyPatch,
    status: int,
    headers: list[tuple[str, str]],
    content: bytes,
    kind: str,
    retry: int | None,
) -> None:
    calls: list[str] = []

    class Connection:
        sock = None

        def __init__(self, *args: Any, **kwargs: Any):
            pass

        def request(self, *args: Any, **kwargs: Any) -> None:
            calls.append("request")

        def getresponse(self) -> Response:
            response = Response()
            response.status, response.headers, response.content = status, headers, content
            return response

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    with pytest.raises(SapB1Failure) as caught:
        sl.read_page(
            config(),
            "",
            lambda _: SapB1CredentialsV1("SIM_A", "u", "p"),
            ssl.create_default_context(),
        )
    assert caught.value.kind == kind and caught.value.retry_after_seconds == retry
    assert calls == ["request"]


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_independent_tls_simulator_exact_pages_and_closed_sessions(
    tmp_path: Any, version: str
) -> None:
    import subprocess

    from tests.support.sap_b1_simulator import COMPANIES, SapB1Simulator

    certificate, private_key = tmp_path / "cert.pem", tmp_path / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-keyout",
            str(private_key),
            "-out",
            str(certificate),
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
    )
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(certificate, private_key)
    client = ssl.create_default_context(cafile=str(certificate))
    with SapB1Simulator(server, service_path="/proxy/b1s/" + version) as simulator:
        company = COMPANIES[0]
        credential = simulator.credentials(company)
        approved = SapB1ConfigV1(
            service_root=simulator.service_root, company_db=company, resource="Items"
        )

        def resolve(_: str) -> SapB1CredentialsV1:
            return SapB1CredentialsV1(company, credential["UserName"], credential["Password"])

        cursor = ""
        pages = 0
        count = 0
        while cursor != FINAL_CURSOR:
            page = sl.read_page(approved, cursor, resolve, client)
            assert page.raw_response == simulator.expected_page(company, "Items", skip=count)
            count += len(page.records)
            pages += 1
            cursor = page.cursor_after
            assert page.physical_contacts == 3
            assert simulator.active_sessions == 0
            assert pages <= 4
        assert count == len(simulator.records(company, "Items")) == 32
        assert pages == 4
        assert len(simulator.contacts) == 3 * pages == 12


def test_logout_failure_preserves_exact_page_and_reports_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    class Connection:
        sock = None

        def __init__(self, *args: Any, **kwargs: Any):
            pass

        def request(self, method: str, path: str, **kwargs: Any) -> None:
            calls.append(path.rsplit("/", 1)[-1])

        def getresponse(self) -> Response:
            response = Response()
            if calls[-1] == "Login":
                response.headers += [("Set-Cookie", "B1SESSION=opaque")]
                response.content = b"{}"
            elif calls[-1] == "Logout":
                response.status = 503
                response.content = b""
            return response

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    page = sl.read_page(
        config(), "", lambda _: SapB1CredentialsV1("SIM_A", "u", "p"), ssl.create_default_context()
    )
    assert page.raw_response == b'{"value":[{"ItemCode":"I1"}]}'
    assert page.cycle_complete and page.session_cleanup_required
    assert page.physical_contacts == 3 and page.logout_contacts == 1
    assert len(calls) == 3 and calls[-1] == "Logout"


def test_timeout_has_one_physical_request_and_no_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[str] = []

    class Connection:
        sock = None

        def __init__(self, *args: Any, **kwargs: Any):
            pass

        def request(self, method: str, path: str, **kwargs: Any) -> None:
            requests.append(path)
            raise TimeoutError("sensitive transport detail")

        def close(self) -> None:
            pass

    monkeypatch.setattr(http.client, "HTTPSConnection", Connection)
    with pytest.raises(SapB1Failure) as caught:
        sl.read_page(
            config(),
            "",
            lambda _: SapB1CredentialsV1("SIM_A", "u", "p"),
            ssl.create_default_context(),
        )
    assert caught.value.kind == "timeout"
    assert "sensitive" not in str(caught.value) and len(requests) == 1


def test_insufficient_full_lifecycle_budget_rejects_before_secret() -> None:
    def forbidden(_: str) -> SapB1CredentialsV1:
        pytest.fail("insufficient budget must not resolve secrets")

    with pytest.raises(SapB1Failure, match="contact_budget"):
        sl.read_page(
            config(),
            "",
            forbidden,
            ssl.create_default_context(),
            SapB1BoundsV1(max_physical_contacts=2),
        )


@pytest.mark.parametrize("expiry", ["after_resolver", "after_login", "after_get"])
def test_each_physical_contact_requires_fresh_native_authority_and_counts_attempts(
    monkeypatch: pytest.MonkeyPatch, expiry: str
) -> None:
    from fyralis.connectors.runtime import AcquisitionStateConflict

    contacts: list[str] = []
    expired = False
    inject_expiry = True
    denial = AcquisitionStateConflict("controlled native lease expired")

    def check() -> None:
        if expired:
            raise denial

    def resolve(_: str) -> SapB1CredentialsV1:
        nonlocal expired
        credential = SapB1CredentialsV1("SIM_A", "u", "p")
        if inject_expiry and expiry == "after_resolver":
            expired = True
        return credential

    def request(
        url: str,
        method: str,
        payload: bytes | None,
        headers: dict[str, str],
        connection: Any,
        bounds: SapB1BoundsV1,
        *,
        logout: bool = False,
    ) -> tuple[bytes, list[tuple[str, str]]]:
        nonlocal expired
        operation = "Logout" if logout else "Login" if url.endswith("/Login") else "GET"
        contacts.append(operation)
        if inject_expiry and (
            (expiry == "after_login" and operation == "Login")
            or (expiry == "after_get" and operation == "GET")
        ):
            expired = True
        if operation == "Login":
            return b"{}", [("Set-Cookie", "B1SESSION=opaque")]
        return (b"" if logout else b'{"value":[{"ItemCode":"I1"}]}'), []

    monkeypatch.setattr(sl, "_request", request)
    if expiry == "after_get":
        page = sl.read_page(
            config(), "", resolve, ssl.create_default_context(), check_authority=check
        )
        assert page.raw_response == b'{"value":[{"ItemCode":"I1"}]}'
        assert page.session_cleanup_required
        assert (
            page.physical_contacts,
            page.login_contacts,
            page.read_contacts,
            page.logout_contacts,
        ) == (2, 1, 1, 0)
    else:
        with pytest.raises(AcquisitionStateConflict) as caught:
            sl.read_page(config(), "", resolve, ssl.create_default_context(), check_authority=check)
        assert caught.value is denial  # Native expiry is not masked as credential/provider failure.
    assert (
        contacts
        == {"after_resolver": [], "after_login": ["Login"], "after_get": ["Login", "GET"]}[expiry]
    )
    expired = inject_expiry = False
    corrected = sl.read_page(
        config(), "", resolve, ssl.create_default_context(), check_authority=check
    )
    assert not corrected.session_cleanup_required and corrected.physical_contacts == 3
    assert corrected.logout_contacts == 1 and contacts[-3:] == ["Login", "GET", "Logout"]
