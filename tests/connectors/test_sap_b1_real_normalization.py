"""Exact four-resource V2 bindings through existing raw and canonical boundaries."""

import hashlib
from datetime import UTC, datetime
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
from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.extraction_v2 import encode_native_extraction_v2
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER, sap_b1_real_authority_digest
from fyralis.connectors.sap_b1.types import FINAL_CURSOR
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.api import RejectedNormalizedEnvelopeV1
from fyralis.ingestion.sap_b1 import (
    TrustedSapB1RealAuthorityV2,
    adapt_sap_b1_snapshot_v1,
    sap_b1_envelope_format_matches,
    sap_b1_registered_format_v2,
)
from fyralis.ingestion.types import AdaptedEvidenceCommandV1, NormalizedEnvelopeV1
from tests.connectors.test_sap_b1_alternate_contracts import profile as old_profile
from tests.connectors.test_sap_b1_normalization import authority_and_descriptor
from tests.connectors.test_sap_b1_real_contracts import profile
from tests.connectors.test_sap_b1_real_extraction import records

RESOURCES = ("Items", "BusinessPartners", "Orders", "Invoices")


def native_envelope(method, resource):
    configs = tuple(REAL_CONFIG_ADAPTER.validate_python(profile(method, r)) for r in RESOURCES)
    config = next(c for c in configs if c.resource == resource)
    page = encode_native_extraction_v2(config, records(resource), "", FINAL_CURSOR, True)
    command = RawCaptureCommandV3(
        tenant_id=TenantId("real-tenant"),
        source_instance_id=SourceInstanceId("real-source"),
        connector_installation_id="real-install",
        installation_generation=2,
        capture_id="c" * 32,
        captured_at=datetime(2026, 12, 6, tzinfo=UTC),
        ingress_kind=sap_b1_registered_format_v2(config).ingress_kind,
        resource_kind=resource.lower(),
        resource_id=resource,
        stream_name="fyralis.v1.raw.sap_b1",
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=2,
            raw_response=page.raw_response,
            raw_digest=hashlib.sha256(page.raw_response).hexdigest(),
        ),
        objects=objects,
        broker=broker,
        partition_key="c" * 64,
    )
    delivery = RawDeliveryV1(
        stream_name=command.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[-1],
    )
    normalizer = SapB1RawNormalizerV1({("real-tenant", "real-source"): configs})
    message = deserialize_raw_capture_message(delivery.message)
    first = normalizer(message, page.raw_response, delivery)
    assert first == normalizer(message, page.raw_response, delivery)
    return configs, deserialize_normalized_envelope(first[0].payload)


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize("resource", RESOURCES)
def test_real_raw_canonical_exact_resource_projection_and_identity(method, resource):
    configs, envelope = native_envelope(method, resource)
    base, descriptor = authority_and_descriptor(envelope)
    authority = TrustedSapB1RealAuthorityV2(
        **base.model_dump(exclude={"authority_digest"}),
        authority_digest=sap_b1_real_authority_digest(configs[0]),
        approved_configs=configs,
    )
    assert sap_b1_envelope_format_matches(envelope, authority)
    accepted = adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=descriptor)
    assert isinstance(accepted, AdaptedEvidenceCommandV1)
    assert accepted.candidate.content == envelope.root.payload.content
    mutations = (
        {"content": "{}"},
        {"source_item_key": envelope.root.payload.source_item_key + "-wrong"},
        {"attributes": (("sap_b1_resource", "Foreign"),)},
    )
    for update in mutations:
        bad = NormalizedEnvelopeV1(
            envelope.root.model_copy(
                update={"payload": envelope.root.payload.model_copy(update=update)}
            )
        )
        assert not sap_b1_envelope_format_matches(bad, authority)
        assert isinstance(
            adapt_sap_b1_snapshot_v1(bad, authority=authority, active_descriptor=descriptor),
            RejectedNormalizedEnvelopeV1,
        )
    for root_update in (
        {
            "producer_versions": envelope.producer_versions.model_copy(
                update={"parser_version": "sap-b1-typed-extraction-v1"}
            )
        },
        {"raw_lineage": envelope.raw_lineage.model_copy(update={"ingress_kind": "sap_b1_poll"})},
    ):
        bad = NormalizedEnvelopeV1(envelope.root.model_copy(update=root_update))
        assert not sap_b1_envelope_format_matches(bad, authority)
        assert isinstance(
            adapt_sap_b1_snapshot_v1(bad, authority=authority, active_descriptor=descriptor),
            RejectedNormalizedEnvelopeV1,
        )
    # Current resource withdrawal fences this member without dropping other approved profiles.
    withdrawn = authority.model_copy(
        update={"allowed_resources": tuple(r for r in RESOURCES if r != resource)}
    )
    assert not sap_b1_envelope_format_matches(envelope, withdrawn)
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=withdrawn, active_descriptor=descriptor),
        RejectedNormalizedEnvelopeV1,
    )
    assert sap_b1_envelope_format_matches(envelope, authority)
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=descriptor),
        AdaptedEvidenceCommandV1,
    )


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_real_config_set_closed_to_generation_schema_and_unique_resources(method):
    configs, envelope = native_envelope(method, "Items")
    old = METHOD_CONFIG_ADAPTER.validate_python(old_profile())
    for wrong in (
        (configs[0], old),
        (configs[0], configs[0]),
        (configs[0], configs[1].model_copy(update={"stable_extract_id": "another-extract"})),
    ):
        with pytest.raises(ValueError):
            SapB1RawNormalizerV1({("real-tenant", "real-source"): wrong})
    base, _ = authority_and_descriptor(envelope)
    with pytest.raises(ValueError):
        TrustedSapB1RealAuthorityV2(
            **base.model_dump(exclude={"authority_digest"}),
            authority_digest=sap_b1_real_authority_digest(configs[0]),
            approved_configs=(configs[0],),
        )
