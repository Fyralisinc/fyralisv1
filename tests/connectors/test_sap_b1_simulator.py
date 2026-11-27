"""Independent protocol-contract tests: no production client/normalizer imports."""

from __future__ import annotations

import hashlib
import http.client
import json
import ssl
import subprocess
from urllib.parse import urlencode, urlsplit

import pytest

from tests.support.sap_b1_simulator import (
    COMPANIES,
    FIXTURE_ROOT,
    RESOURCE_KEYS,
    SapB1Simulator,
    fixture_records,
)


@pytest.fixture
def tls_contexts(tmp_path):
    cert = tmp_path / "certificate.pem"
    key = tmp_path / "private-key.pem"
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
            str(key),
            "-out",
            str(cert),
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
        ],
        check=True,
        capture_output=True,
    )
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(cert, key)
    client = ssl.create_default_context(cafile=str(cert))
    return server, client


def contact(service, client, method, path, *, body=None, cookie=None, prefer="odata.maxpagesize=8"):
    parsed = urlsplit(service.service_root)
    connection = http.client.HTTPSConnection(
        parsed.hostname, parsed.port, context=client, timeout=1
    )
    headers = {"Content-Type": "application/json", "Prefer": prefer}
    if cookie:
        headers["Cookie"] = cookie
    connection.request(method, parsed.path + "/" + path, body=body, headers=headers)
    response = connection.getresponse()
    result = response.status, response.read(), response.getheaders()
    connection.close()
    return result


def login(service, client, company=COMPANIES[0]):
    status, _, headers = contact(
        service, client, "POST", "Login", body=json.dumps(service.credentials(company)).encode()
    )
    assert status == 200
    return "; ".join(value.split(";")[0] for key, value in headers if key.lower() == "set-cookie")


def test_independent_fixture_byte_digests_and_supported_resources():
    manifest = json.loads((FIXTURE_ROOT / "manifest.json").read_bytes())
    assert (
        hashlib.sha256((FIXTURE_ROOT / "records.json").read_bytes()).hexdigest()
        == manifest["records_sha256"]
    )
    for name, expected in manifest["default_pages"].items():
        raw = (FIXTURE_ROOT / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected["sha256"]
        assert len(raw) == expected["length"]
        assert len(json.loads(raw)["value"]) == expected["record_count"]
        assert expected["record_count"] == (0 if name.endswith("page4.json") else 8)
    for company in COMPANIES:
        for resource in RESOURCE_KEYS:
            rows = fixture_records(company, resource)
            assert len(rows) == 32
            assert rows[1]["UpdateDate"] == "2026-11-26"
            assert rows[1]["U_Custom"]["label"] == "सामग्री"
            if resource in ("Orders", "Invoices"):
                assert rows[2]["Canceled"] == "tYES"


def complete_page(service, client, path, company=COMPANIES[0]):
    """Independent native HTTP boundary: login/read/logout on one TLS socket."""
    parsed = urlsplit(service.service_root)
    connection = http.client.HTTPSConnection(
        parsed.hostname, parsed.port, context=client, timeout=1
    )
    connection.request(
        "POST",
        parsed.path + "/Login",
        body=json.dumps(service.credentials(company)).encode(),
        headers={"Content-Type": "application/json"},
    )
    response = connection.getresponse()
    assert response.status == 200
    cookie = "; ".join(
        value.split(";")[0] for key, value in response.getheaders() if key.lower() == "set-cookie"
    )
    response.read()
    sock = connection.sock
    assert service.active_sessions == 1
    try:
        connection.request(
            "GET",
            parsed.path + "/" + path,
            headers={"Cookie": cookie, "Prefer": "odata.maxpagesize=8"},
        )
        response = connection.getresponse()
        assert response.status == 200
        raw = response.read()
        assert connection.sock is sock
    finally:
        connection.request("POST", parsed.path + "/Logout", headers={"Cookie": cookie})
        response = connection.getresponse()
        assert response.status == 204
        assert response.read() == b""
        assert connection.sock is sock
        connection.close()
    assert service.active_sessions == 0
    return raw


@pytest.mark.parametrize("version", ["v1", "v2"])
@pytest.mark.parametrize("route_cookie", [False, True])
def test_https_session_companies_four_resources_paging_exact_bytes(
    tls_contexts, version, route_cookie
):
    server, client = tls_contexts
    with SapB1Simulator(
        server, service_path="/proxy/b1s/" + version, route_cookie=route_cookie
    ) as service:
        for company in COMPANIES:
            for resource, key in RESOURCE_KEYS.items():
                path = resource + "?" + urlencode({"$orderby": key})
                assert "$top" not in path
                annotation = "@odata.nextLink" if version == "v2" else "odata.nextLink"
                combined = []
                before = len(service.contacts)
                for page in range(4):
                    raw = complete_page(service, client, path, company)
                    assert raw == service.expected_page(company, resource, skip=page * 8)
                    filename = f"{company.lower()}-{resource.lower()}-{version}-page{page}.json"
                    assert raw == (FIXTURE_ROOT / filename).read_bytes()
                    value = json.loads(raw)
                    assert len(value["value"]) == 8
                    combined.extend(value["value"])
                    if page < 3:
                        path = value[annotation]
                        assert "$top" not in path
                    else:
                        assert annotation not in value
                assert combined == fixture_records(company, resource)
                assert len(combined) == 32
                assert len(service.contacts) - before == 12
                assert [c["operation"] for c in service.contacts[before:]] == [
                    "Login",
                    resource,
                    "Logout",
                ] * 4
        assert len(service.contacts) == 96
        assert all(
            set(item) == {"ordinal", "method", "operation", "status"} for item in service.contacts
        )
        assert "fabricated-session" not in repr(service.contacts)


@pytest.mark.parametrize(
    "path,prefer",
    [
        ("Items?$orderby=ItemCode", "odata.maxpagesize=0"),
        ("Items?$orderby=ItemCode", "odata.maxpagesize=9"),
        ("Items?$orderby=ItemCode", ""),
        ("Items?$orderby=CardCode", "odata.maxpagesize=8"),
        ("Items?$orderby=ItemCode&$skip=-1", "odata.maxpagesize=8"),
        ("Items?$orderby=ItemCode&$skip=1&$skip=2", "odata.maxpagesize=8"),
        ("Items?$orderby=ItemCode&$top=9", "odata.maxpagesize=8"),
        ("Items?$orderby=ItemCode&$filter=1", "odata.maxpagesize=8"),
    ],
)
def test_strict_rejection_of_unbounded_or_changed_queries(tls_contexts, path, prefer):
    server, client = tls_contexts
    with SapB1Simulator(server) as service:
        cookie = login(service, client)
        assert contact(service, client, "GET", path, cookie=cookie, prefer=prefer)[0] == 400


def test_login_scope_cookie_and_write_rejection(tls_contexts):
    server, client = tls_contexts
    with SapB1Simulator(server) as service:
        assert contact(service, client, "GET", "Items?$orderby=ItemCode")[0] == 401
        credentials = service.credentials()
        credentials["CompanyDB"] = "FOREIGN"
        assert (
            contact(service, client, "POST", "Login", body=json.dumps(credentials).encode())[0]
            == 401
        )
        credentials = service.credentials()
        credentials["unexpected"] = "no"
        assert (
            contact(service, client, "POST", "Login", body=json.dumps(credentials).encode())[0]
            == 401
        )
        cookie = login(service, client)
        assert (
            contact(service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie.split(";")[0])[
                0
            ]
            == 401
        )
        for method in ("POST", "PATCH", "PUT", "DELETE"):
            assert contact(service, client, method, "Orders", cookie=cookie)[0] == 405
        assert contact(service, client, "GET", "SQLQueries", cookie=cookie)[0] == 404
        assert contact(service, client, "POST", "Logout", cookie=cookie)[0] == 204
        assert contact(service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie)[0] == 401


@pytest.mark.parametrize(
    "fault,status",
    [
        ("expired", 401),
        ("denied", 403),
        ("rate_limit", 429),
        ("outage", 503),
        ("malformed", 200),
        ("oversize", 200),
        ("schema", 200),
        ("foreign_nextlink", 200),
        ("duplicate_json", 200),
        ("nonfinite", 200),
        ("compressed", 200),
        ("redirect", 302),
    ],
)
def test_fault_has_explicit_correction_and_exact_contact_count(tls_contexts, fault, status):
    server, client = tls_contexts
    with SapB1Simulator(server, fault=fault) as service:
        cookie = login(service, client)
        observed, raw, headers = contact(
            service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie
        )
        assert observed == status
        if fault == "rate_limit":
            assert ("Retry-After", "3") in headers
        if fault == "oversize":
            assert len(raw) == 65537
        service.fault = None
        cookie = login(service, client)
        assert contact(service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie)[
            1
        ] == service.expected_page(COMPANIES[0], "Items")
        assert len(service.contacts) == 4


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_mutable_skip_paging_does_not_claim_complete_snapshot(tls_contexts, version):
    server, client = tls_contexts
    annotation = "@odata.nextLink" if version == "v2" else "odata.nextLink"
    with SapB1Simulator(server, service_path="/proxy/b1s/" + version) as service:
        path = "Items?$orderby=ItemCode"
        combined = []
        for page in range(4):
            value = json.loads(complete_page(service, client, path))
            combined.extend(value["value"])
            service.fault = "mutable_paging"
            if page < 3:
                path = value[annotation]
            else:
                assert annotation not in value
        keys = [row["ItemCode"] for row in combined]
        assert len(keys) == 31
        assert "A-009" not in keys
        assert set(keys) != {row["ItemCode"] for row in service.records(COMPANIES[0], "Items")}
        assert service.active_sessions == 0
        assert len(service.contacts) == 12


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_top_eight_is_only_a_subset_and_empty_page_is_not_a_collection_proof(tls_contexts, version):
    server, client = tls_contexts
    annotation = "@odata.nextLink" if version == "v2" else "odata.nextLink"
    with SapB1Simulator(server, service_path="/proxy/b1s/" + version) as service:
        raw = complete_page(service, client, "Items?$orderby=ItemCode&$top=8")
        value = json.loads(raw)
        assert len(value["value"]) == 8
        assert annotation not in value
        assert value["value"] != fixture_records(COMPANIES[0], "Items")
        empty = complete_page(service, client, "Items?$orderby=ItemCode&$skip=32")
        assert empty == (FIXTURE_ROOT / f"fixture_alpha-items-{version}-page4.json").read_bytes()
        assert json.loads(empty) == {"value": []}
        assert annotation not in json.loads(empty)
        assert len(service.records(COMPANIES[0], "Items")) == 32
        assert len(service.contacts) == 6


def test_login_read_logout_reuses_one_tls_connection_and_revokes_session(tls_contexts):
    server, client = tls_contexts
    with SapB1Simulator(server) as service:
        assert complete_page(service, client, "Items?$orderby=ItemCode") == service.expected_page(
            COMPANIES[0], "Items"
        )
        assert service.active_sessions == 0
        assert [r["operation"] for r in service.contacts] == ["Login", "Items", "Logout"]


@pytest.mark.parametrize("max_contacts", [None, 4])
def test_contact_history_bound_preserves_total_and_monotonic_ordinals(tls_contexts, max_contacts):
    server, client = tls_contexts
    options = {} if max_contacts is None else {"max_contacts": max_contacts}
    with SapB1Simulator(server, **options) as service:
        for _ in range(3):
            assert complete_page(
                service, client, "Items?$orderby=ItemCode"
            ) == service.expected_page(COMPANIES[0], "Items")
        assert service.contact_count == 9 and service.active_sessions == 0
        assert type(service.contacts) is list
        expected = [
            {
                "ordinal": index + 1,
                "method": ("POST", "GET", "POST")[index % 3],
                "operation": ("Login", "Items", "Logout")[index % 3],
                "status": (200, 200, 204)[index % 3],
            }
            for index in range(9)
        ]
        assert service.contacts == (expected if max_contacts is None else expected[-4:])


def test_finite_session_limit_requires_cleanup_then_allows_explicit_correction(tls_contexts):
    server, client = tls_contexts
    with SapB1Simulator(server, session_limit=1) as service:
        cookie = login(service, client)
        assert service.active_sessions == 1
        assert (
            contact(
                service, client, "POST", "Login", body=json.dumps(service.credentials()).encode()
            )[0]
            == 503
        )
        assert service.active_sessions == 1
        assert contact(service, client, "POST", "Logout", cookie=cookie)[0] == 204
        assert service.active_sessions == 0
        complete_page(service, client, "Items?$orderby=ItemCode")
        assert service.active_sessions == 0
        assert contact(service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie)[0] == 401


def test_timeout_is_finite_and_does_not_retry(tls_contexts):
    server, client = tls_contexts
    with SapB1Simulator(server, fault="timeout", timeout_seconds=0.1) as service:
        cookie = login(service, client)
        parsed = urlsplit(service.service_root)
        connection = http.client.HTTPSConnection(
            parsed.hostname, parsed.port, context=client, timeout=0.02
        )
        connection.request(
            "GET",
            parsed.path + "/Items?$orderby=ItemCode",
            headers={"Cookie": cookie, "Prefer": "odata.maxpagesize=8"},
        )
        with pytest.raises(TimeoutError):
            connection.getresponse()
        connection.close()
        service.fault = None
        cookie = login(service, client)
        assert contact(service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie)[0] == 200


def test_independent_precision_vector_preserves_exact_source_numeric_semantics():
    from decimal import Decimal

    manifest = json.loads((FIXTURE_ROOT / "manifest.json").read_bytes())["precision_vector"]
    raw = (FIXTURE_ROOT / manifest["path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == manifest["sha256"]
    assert len(raw) == manifest["length"]
    record = json.loads(raw, parse_float=Decimal)["value"][0]
    expected = manifest["expected_numeric_semantics"]
    assert type(record["DocEntry"]) is int
    assert str(record["DocEntry"]) == expected["DocEntry"]
    assert type(record["U_PreciseInteger"]) is int
    assert str(record["U_PreciseInteger"]) == expected["U_PreciseInteger"]
    for name in ("DocTotal", "U_PreciseAmount"):
        assert type(record[name]) is Decimal
        assert record[name] == Decimal(expected[name])
        assert expected[name].encode() in raw
    price = record["DocumentLines"][0]["UnitPrice"]
    assert type(price) is Decimal
    assert price == Decimal(expected["DocumentLines[0].UnitPrice"])
    assert expected["DocumentLines[0].UnitPrice"].encode() in raw
    # Demonstrate that binary-float parsing would change this fabricated source value.
    assert Decimal(str(json.loads(raw)["value"][0]["DocTotal"])) != record["DocTotal"]


@pytest.mark.parametrize("version", ["v1", "v2"])
@pytest.mark.parametrize("route_cookie", [False, True])
def test_logout_failure_preserves_exact_get_page_and_explicit_cleanup_is_bounded(
    tls_contexts, version, route_cookie
):
    server, client = tls_contexts
    with SapB1Simulator(
        server,
        service_path="/proxy/b1s/" + version,
        route_cookie=route_cookie,
        fault="logout_failure",
        session_limit=1,
    ) as service:
        cookie = login(service, client)
        status, page, _ = contact(service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie)
        assert status == 200
        expected = (FIXTURE_ROOT / f"fixture_alpha-items-{version}-page0.json").read_bytes()
        assert page == expected == service.expected_page(COMPANIES[0], "Items")
        assert hashlib.sha256(page).hexdigest() == service.expected_digest(COMPANIES[0], "Items")
        status, body, _ = contact(service, client, "POST", "Logout", cookie=cookie)
        assert status == 503 and body == b""
        assert service.active_sessions == 1
        assert len(service.contacts) == 3
        # New work cannot accumulate another session while cleanup remains required.
        assert (
            contact(
                service, client, "POST", "Login", body=json.dumps(service.credentials()).encode()
            )[0]
            == 503
        )
        assert service.active_sessions == 1
        service.fault = None
        assert contact(service, client, "POST", "Logout", cookie=cookie)[:2] == (204, b"")
        assert service.active_sessions == 0
        assert complete_page(service, client, "Items?$orderby=ItemCode") == expected
        assert service.active_sessions == 0
        assert len(service.contacts) == 8
        assert [entry["status"] for entry in service.contacts] == [
            200,
            200,
            503,
            503,
            204,
            200,
            200,
            204,
        ]
        assert all(
            set(entry) == {"ordinal", "method", "operation", "status"} for entry in service.contacts
        )
        assert cookie not in repr(service.contacts)
        assert "fabricated-only-" not in repr(service.contacts)


@pytest.mark.parametrize(
    "get_fault,status", [("expired", 401), ("denied", 403), ("rate_limit", 429), ("outage", 503)]
)
def test_logout_failure_is_independent_from_original_get_failure(tls_contexts, get_fault, status):
    server, client = tls_contexts
    with SapB1Simulator(server, fault=get_fault, logout_failure=True, session_limit=1) as service:
        cookie = login(service, client)
        actual, body, headers = contact(
            service, client, "GET", "Items?$orderby=ItemCode", cookie=cookie
        )
        assert actual == status and body == b""
        if get_fault == "rate_limit":
            assert ("Retry-After", "3") in headers
        assert contact(service, client, "POST", "Logout", cookie=cookie)[:2] == (503, b"")
        assert service.active_sessions == 1
        assert [entry["status"] for entry in service.contacts] == [200, status, 503]
        service.fault = None
        service.logout_failure = False
        assert contact(service, client, "POST", "Logout", cookie=cookie)[:2] == (204, b"")
        assert service.active_sessions == 0
        assert complete_page(service, client, "Items?$orderby=ItemCode") == service.expected_page(
            COMPANIES[0], "Items"
        )
        assert len(service.contacts) == 7
        assert service.active_sessions == 0
