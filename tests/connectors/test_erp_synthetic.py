from pathlib import Path

import pytest

from fyralis.connectors.erp_synthetic import (
    ErpBoundsV1,
    ErpProviderFailure,
    SyntheticCorpus,
    SyntheticErpService,
    read_page,
)

ROOT = Path(__file__).parent / "fixtures/erp_synthetic/v1"


def request(service, *, bounds=None, credential="fabricated-synthetic_company_a", cursor=None):
    return read_page(
        endpoint=service.endpoint,
        company_id="synthetic_company_a",
        resource_kind="invoices",
        lane="live",
        cursor_before=cursor
        or service.corpus.initial_cursor("synthetic_company_a", "invoices", "live"),
        installation_generation=1,
        resolve_credential=lambda: credential,
        bounds=bounds or ErpBoundsV1(),
    )


def test_bounds_and_typed_failures():
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    with SyntheticErpService(corpus) as service:
        page = request(service)
        assert (
            page.raw_response
            == (ROOT / "semantic/synthetic_company_a/invoices-000.json").read_bytes()
        )
        for fault, expected in [("oversize", "payload_limit"), ("malformed", "malformed_response")]:
            service.fault = fault
            with pytest.raises(ErpProviderFailure, match=expected):
                request(service)
        service.fault = None
        for raw in [b'{"company_id":"a","company_id":"b"}', b"\xff", b'{"x":NaN}']:
            service.response_override = raw
            with pytest.raises(ErpProviderFailure, match="malformed_response"):
                request(service)
        service.response_override = None
        with pytest.raises(ErpProviderFailure, match="scope_or_cursor_mismatch"):
            request(service, cursor="foreign-cursor")
        with pytest.raises(ErpProviderFailure, match="credential_expired"):
            request(service, credential="fabricated-synthetic_company_b")
        # Business-field corruption survives exact custody for downstream DLQ.
        entry = next(
            e
            for e in corpus.entries
            if e["company_id"] == "synthetic_company_a" and e["sequence"] == 4
        )
        malformed = request(service, cursor=entry["cursor_before"])
        assert isinstance(malformed.envelope.records[0]["total_minor_units"], str)
    capacity = SyntheticCorpus(ROOT / "capacity.manifest.json")
    with SyntheticErpService(capacity) as service, pytest.raises(ErpProviderFailure):
        request(service, bounds=ErpBoundsV1(max_records=1))


@pytest.mark.parametrize(
    "fault,kind",
    [
        ("rate_limit", "rate_limit"),
        ("credential_expired", "credential_expired"),
        ("terminal_denial", "terminal_denial"),
        ("outage", "outage"),
        ("timeout", "timeout"),
        ("malformed", "malformed_response"),
    ],
)
def test_failure_correction_and_bounded_retry(fault, kind):
    with SyntheticErpService(SyntheticCorpus(ROOT / "semantic.manifest.json")) as service:
        service.fault = fault
        with pytest.raises(ErpProviderFailure) as caught:
            request(service, bounds=ErpBoundsV1(timeout_seconds=0.03))
        assert caught.value.kind == kind
        assert service.reads == 1  # Adapter never loops or sleeps on provider errors.
        assert "Fabricated" not in str(caught.value)
        service.fault = None
        assert request(service).envelope.cursor_after.endswith(":001")
        assert service.reads == 2


def test_malformed_error_traceback_is_content_free():
    import traceback

    with SyntheticErpService(SyntheticCorpus(ROOT / "semantic.manifest.json")) as service:
        service.response_override = b'{"fixture_version":"SENTINEL_PRIVATE_BUSINESS_VALUE"}'
        with pytest.raises(ErpProviderFailure) as caught:
            request(service)
        trace = "".join(traceback.format_exception(caught.value))
        assert "SENTINEL_PRIVATE_BUSINESS_VALUE" not in trace
        assert "ValidationError" not in trace


def test_retained_capacity_barrier_proves_four_requests_two_per_company():
    from concurrent.futures import ThreadPoolExecutor

    corpus = SyntheticCorpus(ROOT / "capacity.manifest.json")
    with SyntheticErpService(corpus, initial_concurrency=4) as service:

        def capture(company):
            return read_page(
                endpoint=service.endpoint,
                company_id=company,
                resource_kind="parties",
                lane="live",
                cursor_before=corpus.initial_cursor(company, "parties", "live"),
                installation_generation=1,
                resolve_credential=lambda: f"fabricated-{company}",
                bounds=ErpBoundsV1(),
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            pages = list(
                pool.map(
                    capture,
                    [
                        "synthetic_company_a",
                        "synthetic_company_a",
                        "synthetic_company_b",
                        "synthetic_company_b",
                    ],
                )
            )
        assert all(len(page.envelope.records) == 8 for page in pages)
        health = service.health()
        assert health["provider_reads"] == 4 and health["max_active_global"] == 4
        assert health["max_active_per_company"] == {
            "synthetic_company_a": 2,
            "synthetic_company_b": 2,
        }
