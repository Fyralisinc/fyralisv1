"""Exact four-resource V2 bindings through existing raw and canonical boundaries."""

import base64
import hashlib
import json
import os
import subprocess
import sys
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


def native_envelope(method, resource, *, bundle_path=None):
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
    if bundle_path is not None:
        bundle_path.write_text(
            json.dumps(
                {
                    "bindings": [
                        {
                            "tenant_id": "real-tenant",
                            "source_instance_id": "real-source",
                            "configs": [c.model_dump(mode="json") for c in configs],
                        }
                    ],
                    "deliveries": [
                        {
                            "message": base64.b64encode(delivery.message).decode(),
                            "raw": base64.b64encode(page.raw_response).decode(),
                            "partition": delivery.partition,
                            "offset": delivery.offset,
                        }
                    ],
                }
            )
        )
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


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize("resource", RESOURCES)
def test_real_cold_replay_uses_exact_versioned_codec_without_clients(method, resource, tmp_path):
    from fyralis.connectors.sap_b1.replay import replay_bundle

    path = tmp_path / "real-native.json"
    native_envelope(method, resource, bundle_path=path)
    expected = replay_bundle(path)
    cold = subprocess.run(
        [sys.executable, "-m", "fyralis.connectors.sap_b1.replay", str(path)],
        capture_output=True,
        text=True,
        timeout=20,
        env={"PATH": os.environ["PATH"], "PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
    assert json.loads(cold.stdout) == expected
    assert len(expected) == len(records(resource))


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_real_native_factory_intersects_grants_and_rechecks_exact_installation(method, monkeypatch):
    from fyralis.app import sap_b1_authority as owner
    from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
    from fyralis.connectors.runtime import AcquisitionInstallationV1
    from fyralis.ingestion.sap_b1 import SAP_NORMALIZER_VERSION

    configs, envelope = native_envelope(method, "Items")
    base, _ = authority_and_descriptor(envelope)
    base = base.model_copy(update={"authority_digest": sap_b1_real_authority_digest(configs[0])})
    calls = []

    def connect():
        raise AssertionError("component proof must not open metadata")

    def fresh(connect, expected):
        calls.append(expected)
        return base

    monkeypatch.setattr(owner, "current_sap_b1_authority_v1", fresh)
    installation = AcquisitionInstallationV1(
        **envelope.authority_assertion.model_dump(),
        authority_digest=base.authority_digest,
        credential_reference=configs[0].credential_ref,
        enabled=True,
    )
    registration = sap_b1_evidence_registration_v1(
        connect,
        (installation,),
        authority_connect=connect,
        clock=lambda: datetime(2026, 12, 6, tzinfo=UTC),
        bindings={("real-tenant", "real-source"): (configs[0],)},
    )
    assert registration.accepted_normalizer_versions == frozenset(
        {
            SAP_NORMALIZER_VERSION,
            sap_b1_registered_format_v2(configs[0]).versions.normalizer_version,
        }
    )
    trusted = registration.authority_loader(envelope.authority_assertion)
    assert isinstance(trusted, TrustedSapB1RealAuthorityV2)
    assert trusted.allowed_resources == ("Items",) and trusted.approved_configs == (configs[0],)
    assert calls == [installation]
    # Other approvals survive a single resource withdrawal using the same fresh owner.
    base = base.model_copy(update={"allowed_resources": ("BusinessPartners", "Orders", "Invoices")})
    trusted = owner.current_sap_b1_real_authority_v2(connect, installation, configs)
    assert (
        trusted.allowed_resources == base.allowed_resources and trusted.approved_configs == configs
    )
    for update in ({"authority_digest": "e" * 64}, {"credential_reference": "secret://wrong"}):
        before = len(calls)
        with pytest.raises(PermissionError):
            owner.current_sap_b1_real_authority_v2(
                connect, installation.model_copy(update=update), configs
            )
        assert len(calls) == before
