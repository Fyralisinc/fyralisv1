"""Actual loopback TLS negatives and explicit correction; no production network."""

import ssl

import pytest

from fyralis.connectors.sap_b1.service_layer import read_page
from fyralis.connectors.sap_b1.types import SapB1ConfigV1, SapB1CredentialsV1, SapB1Failure
from tests.connectors import test_sap_b1_simulator as simulator_tests
from tests.support import sap_b1_simulator
from tests.support.sap_b1_simulator import SapB1Simulator

tls_contexts = simulator_tests.tls_contexts

CONTROL = {"ItemCode": "QA-TLS-CONTROL", "ItemName": "Independent TLS correction"}


def approved(service):
    return SapB1ConfigV1(
        service_root=service.service_root, company_db="FIXTURE_ALPHA", resource="Items"
    )


def credential(reference):
    value = SapB1Simulator.credentials("FIXTURE_ALPHA")
    return SapB1CredentialsV1(value["CompanyDB"], value["UserName"], value["Password"])


def assert_corrected(service, config, client):
    before = service.contact_count
    page = read_page(config, "", credential, client)
    # Exact independently specified record and literal wire; no expected_page oracle.
    assert page.records == (CONTROL,)
    assert page.raw_response == (
        b'{"value":[{"ItemCode":"QA-TLS-CONTROL","ItemName":"Independent TLS correction"}]}'
    )
    assert page.cycle_complete and page.physical_contacts == 3
    assert page.login_contacts == page.read_contacts == page.logout_contacts == 1
    assert service.contact_count - before == 3 and service.active_sessions == 0
    assert [row["operation"] for row in service.contacts[-3:]] == ["Login", "Items", "Logout"]


@pytest.mark.parametrize("fault", ["untrusted_ca", "hostname"])
def test_actual_tls_rejects_wrong_trust_then_explicit_approved_correction(tls_contexts, fault):
    server, client = tls_contexts
    with SapB1Simulator(server, service_path="/qa/reverse/b1s/v2") as service:
        service.replace_records("FIXTURE_ALPHA", "Items", [CONTROL])
        config = approved(service)
        if fault == "untrusted_ca":
            rejected_config, rejected_context = config, ssl.create_default_context()
        else:
            # Existing independent certificate permits IP127.0.0.1, not DNS localhost.
            rejected_config = config.model_copy(
                update={"service_root": config.service_root.replace("127.0.0.1", "localhost")}
            )
            rejected_context = client
        with pytest.raises(SapB1Failure) as failed:
            read_page(rejected_config, "", credential, rejected_context)
        assert failed.value.kind == "transport_failure"
        assert service.contact_count == 0 and service.active_sessions == 0
        assert_corrected(service, config, client)


def test_actual_tls_wrong_reverse_prefix_then_explicit_endpoint_correction(tls_contexts):
    server, client = tls_contexts
    with SapB1Simulator(server, service_path="/qa/reverse/b1s/v1") as service:
        service.replace_records("FIXTURE_ALPHA", "Items", [CONTROL])
        config = approved(service)
        wrong = SapB1ConfigV1(
            service_root=config.service_root.replace("/qa/reverse/", "/incorrect/"),
            company_db="FIXTURE_ALPHA",
            resource="Items",
        )
        with pytest.raises(SapB1Failure) as failed:
            read_page(wrong, "", credential, client)
        assert failed.value.kind == "request_denied"
        assert service.contact_count == 1 and service.active_sessions == 0
        assert service.contacts[0]["operation"] == "unsupported"
        assert_corrected(service, config, client)


def test_actual_tls_html_page_then_explicit_upstream_correction(tls_contexts, monkeypatch):
    server, client = tls_contexts
    with SapB1Simulator(server, service_path="/qa/reverse/b1s/v2") as service:
        service.replace_records("FIXTURE_ALPHA", "Items", [CONTROL])
        config = approved(service)
        original = sap_b1_simulator.encode_page
        # Inject only the independent upstream response producer. Production HTTP/TLS,
        # login, cookie handling, GET, decoder and Logout all execute normally.
        monkeypatch.setattr(
            sap_b1_simulator,
            "encode_page",
            lambda *args, **kwargs: b"<!DOCTYPE html><html><body>Gateway login</body></html>",
        )
        with pytest.raises(SapB1Failure) as failed:
            read_page(config, "", credential, client)
        assert failed.value.kind == "malformed_response"
        assert service.contact_count == 3 and service.active_sessions == 0
        assert [row["operation"] for row in service.contacts] == ["Login", "Items", "Logout"]
        monkeypatch.setattr(sap_b1_simulator, "encode_page", original)
        assert_corrected(service, config, client)
