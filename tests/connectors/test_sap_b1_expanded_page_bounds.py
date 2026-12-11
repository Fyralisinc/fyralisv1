"""Expanded pages crossing the historical64KiB ceiling survive actual wire owners."""

from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deserialize_raw_capture_message,
)
from fyralis.connectors.sap_b1.database_v3 import read_database_page_v3
from fyralis.connectors.sap_b1.di_api_v3 import read_di_api_page_v3
from fyralis.connectors.sap_b1.extraction_v3 import decode_native_extraction_v3
from fyralis.connectors.sap_b1.mapping_v3 import fixed_query_v3, native_key_values_v3
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.types import SapB1CredentialsV1, SapB1Failure
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.sap_b1 import sap_b1_registered_format_v3
from tests.connectors.sap_b1_expanded_fixtures import expanded_config
from tests.connectors.test_sap_b1_expanded_database import ExpandedFixtureSession, credentials
from tests.connectors.test_sap_b1_expanded_di import setup_v3

pytest_plugins = ["tests.connectors.test_sap_b1_expanded_di"]


def enlarge_invoice(record):
    base = record["DocumentLines"][0]
    record["DocumentLines"] = [
        {**base, "LineNum": n, "Dscription": "नेपाली " * 20} for n in range(16)
    ]
    return record


class LargeInvoiceSession(ExpandedFixtureSession):
    def __init__(self, config, credential):
        super().__init__(config, credential)
        self.record = enlarge_invoice(self.record)

    def select(self, sql, parameters):
        child = self.spec["children"][0]
        if (sql, parameters) == fixed_query_v3(
            self.config.resource,
            self.config.engine,
            self.config.schema_name,
            child_property=child["property"],
            child_keys=(native_key_values_v3(self.config.resource, self.record),),
        ):
            return tuple(
                tuple(
                    date.fromisoformat(row[f["name"]])
                    if f["kind"] == "date" and row[f["name"]] is not None
                    else row[f["name"]]
                    for f in child["fields"]
                )
                for row in self.record["DocumentLines"]
            )
        return super().select(sql, parameters)


def assert_raw_normalizes(config, page):
    assert 65536 < len(page.raw_response) <= 1048576
    broker = InMemoryRawBroker()
    command = RawCaptureCommandV3(
        tenant_id=TenantId("byte-tenant"),
        source_instance_id=SourceInstanceId("byte-source"),
        connector_installation_id="byte-install",
        installation_generation=3,
        capture_id="b" * 32,
        captured_at=datetime(2026, 12, 10, tzinfo=UTC),
        ingress_kind=sap_b1_registered_format_v3(config).ingress_kind,
        resource_kind="invoices",
        resource_id="Invoices",
        stream_name="fyralis.v1.raw.sap_b1",
    )
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=3, raw_response=page.raw_response, raw_digest=page.raw_digest
        ),
        objects=InMemoryRawObjectStore(),
        broker=broker,
        partition_key="c" * 64,
    )
    delivery = RawDeliveryV1(
        stream_name=command.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[-1],
    )
    outputs = SapB1RawNormalizerV1({("byte-tenant", "byte-source"): (config,)})(
        deserialize_raw_capture_message(delivery.message), page.raw_response, delivery
    )
    envelope = deserialize_normalized_envelope(outputs[0].payload)
    assert len(outputs) == 1 and "नेपाली" in envelope.root.payload.content
    assert len(page.records[0]["DocumentLines"]) == 16
    with pytest.raises(SapB1Failure):
        decode_native_extraction_v3(
            config, page.raw_response + b" " * (1048577 - len(page.raw_response))
        )


def test_database_expanded_supervisor_raw_and_normalizer_byte_bound():
    config = expanded_config(resource="Invoices")
    page = read_database_page_v3(
        config, "", credentials, check_authority=lambda: None, driver_factory=LargeInvoiceSession
    )
    assert_raw_normalizes(config, page)


def test_compiled_expanded_helper_raw_and_normalizer_byte_bound(tmp_path, executable_v3):
    import json

    config, command, record, payload = setup_v3(tmp_path, executable_v3, "Invoices")
    enlarge_invoice(record)
    from fyralis.connectors.sap_b1.mapping_v3 import resource_manifest_v3

    child = resource_manifest_v3("Invoices")["children"][0]
    payload["children"]["DocumentLines"] = [
        [
            part
            for f in child["fields"]
            for part in (
                str(row[f["name"]]) if row[f["name"]] is not None else None,
                "1" if row[f["name"]] is None else "0",
            )
        ]
        for row in record["DocumentLines"]
    ]
    (tmp_path / "Invoices.json").write_text(json.dumps(payload))
    page = read_di_api_page_v3(
        config,
        "",
        lambda _: SapB1CredentialsV1(
            company_db=config.company_db, user_name="fixture", password="fixture"
        ),
        check_authority=lambda: None,
        helper_command=command,
    )
    assert_raw_normalizes(config, page)
