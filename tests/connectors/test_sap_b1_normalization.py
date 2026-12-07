"""SAP-only observation semantics and native normalization outcome boundary."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
    deliver_raw_message_v1,
    deserialize_raw_capture_message,
)
from fyralis.connectors.runtime.types import NormalizationDeliveryReceiptV1
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.types import SapB1ConfigV1
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.api import RejectedNormalizedEnvelopeV1
from fyralis.ingestion.sap_b1 import (
    TrustedSapB1AuthorityV1,
    adapt_sap_b1_snapshot_v1,
    sap_compartments,
    sap_source_prefix,
)
from fyralis.ingestion.types import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    NormalizedEnvelopeV1,
    TrustedSourceAuthorityV1,
)
from tests.support.sap_b1_simulator import COMPANIES, FIXTURE_ROOT

NOW = datetime(2026, 11, 26, 8, 1, 2, 3, tzinfo=UTC)


def setup(
    resource: str = "Items",
    content: bytes | None = None,
    *,
    source_id: str = "sap-fixture-source-a",
    service_root: str = "https://sap.test/proxy/b1s/v1",
) -> tuple[Any, RawDeliveryV1, bytes, SapB1ConfigV1, SapB1RawNormalizerV1]:
    company = COMPANIES[0]
    config = SapB1ConfigV1.model_validate(
        {
            "service_root": service_root,
            "company_db": company,
            "resource": resource,
        }
    )
    raw = (
        content
        if content is not None
        else (FIXTURE_ROOT / f"{company.lower()}-{resource.lower()}-v1-page0.json").read_bytes()
    )
    command = RawCaptureCommandV3(
        tenant_id=TenantId("sap-tenant"),
        source_instance_id=SourceInstanceId(source_id),
        connector_installation_id="sap-install",
        installation_generation=1,
        capture_id="a" * 32,
        captured_at=NOW,
        ingress_kind="sap_b1_poll",
        resource_kind=resource.lower(),
        resource_id=resource,
        stream_name="fyralis.v1.raw.sap_b1",
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    receipt = capture_raw_page_v3(
        command,
        SimpleNamespace(
            installation_generation=1, raw_response=raw, raw_digest=hashlib.sha256(raw).hexdigest()
        ),
        objects=objects,
        broker=broker,
        partition_key="a" * 64,
    )
    delivery = RawDeliveryV1(
        stream_name=command.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[-1],
    )
    normalizer = SapB1RawNormalizerV1({("sap-tenant", source_id): (config,)})
    return objects, delivery, raw, config, normalizer


def authority_and_descriptor(
    envelope: NormalizedEnvelopeV1,
) -> tuple[TrustedSapB1AuthorityV1, SourceDescriptor]:
    assertion = envelope.authority_assertion
    authority = TrustedSapB1AuthorityV1(
        installation=TrustedSourceAuthorityV1(active=True, **assertion.model_dump()),
        authority_digest="a" * 64,
        required_compartments=sap_compartments(str(assertion.source_instance_id)),
        allowed_resources=("Items", "BusinessPartners", "Orders", "Invoices"),
    )
    descriptor = SourceDescriptor(
        tenant_id=assertion.tenant_id,
        source_instance_id=assertion.source_instance_id,
        descriptor_version=1,
        source_type="sap_b1",
        semantic_role="observed snapshots",
        authority_notes="approved SAP company",
        freshness_notes="local observation only",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    return authority, descriptor


@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_exact_credential_free_replay_udf_cancellation_honest_authority(
    resource: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SAP_PASSWORD", raising=False)
    _, delivery, raw, config, normalizer = setup(resource)
    message = deserialize_raw_capture_message(delivery.message)
    first = normalizer(message, raw, delivery)
    assert first == normalizer(message, raw, delivery) and len(first) == 8
    records = json.loads(raw)["value"]
    for record, output in zip(records, first, strict=True):
        envelope = deserialize_normalized_envelope(output.payload)
        assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
        payload = envelope.root.payload
        assert json.loads(payload.content) == record
        assert (
            payload.source_created_at is None
            and payload.source_updated_at is None
            and payload.author_locator is None
        )
        assert payload.predecessor_revision_key is None
        assert payload.source_locator.startswith("sap-b1://")
        assert envelope.authority_assertion.source_type == "sap_b1"
        assert envelope.raw_lineage.raw_content_digest == hashlib.sha256(raw).hexdigest()
        assert envelope.raw_lineage.raw_object_key == message.object_key
        assert (envelope.raw_lineage.partition, envelope.raw_lineage.offset) == (
            delivery.partition,
            delivery.offset,
        )
        assert payload.primary_object_claim.reference_namespace == "sap_b1.resource.identity.v1"
        authority, descriptor = authority_and_descriptor(envelope)
        assert isinstance(
            adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=descriptor),
            AdaptedEvidenceCommandV1,
        )
    assert records[1]["U_Custom"]["label"] == "सामग्री"
    if config.resource in ("Orders", "Invoices"):
        assert records[2]["Canceled"] == "tYES"  # Content only, no lifecycle transition.


class Offsets:
    def __init__(self) -> None:
        self.commits: list[NormalizationDeliveryReceiptV1] = []

    def commit(self, receipt: NormalizationDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


@pytest.mark.parametrize(
    "content,kind",
    [(b'{"value":[]}', "control"), (b'{"value":[}', "dlq"), (b'{"value":[],"value":[]}', "dlq")],
)
def test_native_outcome_boundary_empty_malformed_and_duplicate(content: bytes, kind: str) -> None:
    objects, delivery, _, _, normalizer = setup(content=content)
    broker, offsets = InMemoryNormalizationBroker(), Offsets()
    receipt = deliver_raw_message_v1(
        delivery, objects=objects, broker=broker, offsets=offsets, normalizer=normalizer
    )
    assert len(broker.messages) == 1 and broker.messages[0].kind.value == kind
    assert offsets.commits == [receipt]


@pytest.mark.parametrize(
    "field,value",
    [
        ("kind", "message"),
        ("source_created_at", NOW),
        ("source_updated_at", NOW),
        ("source_locator", "sap-b1://forged"),
        ("revision_key", "forged"),
        ("revision_order", 1),
        ("content", '{"ItemCode":"foreign"}'),
    ],
)
def test_adapter_rejects_fabricated_observation_semantics(field: str, value: Any) -> None:
    _, delivery, raw, _, normalizer = setup()
    envelope = deserialize_normalized_envelope(
        normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)[0].payload
    )
    data = envelope.model_dump(mode="python")
    data["payload"][field] = value
    mutated = NormalizedEnvelopeV1.model_validate(data)
    authority, descriptor = authority_and_descriptor(envelope)
    assert isinstance(
        adapt_sap_b1_snapshot_v1(mutated, authority=authority, active_descriptor=descriptor),
        RejectedNormalizedEnvelopeV1,
    )


def test_normalizer_rejects_unapproved_tenant_config_and_integrity() -> None:
    _, delivery, raw, config, normalizer = setup()
    message = deserialize_raw_capture_message(delivery.message)
    with pytest.raises(ValueError):
        SapB1RawNormalizerV1({("other", str(message.source_instance_id)): (config,)})(
            message, raw, delivery
        )
    with pytest.raises(ValueError):
        normalizer(message, raw + b" ", delivery)
    with pytest.raises(ValueError):
        SapB1RawNormalizerV1({("sap-tenant", str(message.source_instance_id)): (config, config)})(
            message, raw, delivery
        )


def test_adapter_rejects_source_and_active_authority_mutations() -> None:
    _, delivery, raw, _, normalizer = setup()
    envelope = deserialize_normalized_envelope(
        normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)[0].payload
    )
    authority, descriptor = authority_and_descriptor(envelope)
    inactive = authority.model_copy(
        update={"installation": authority.installation.model_copy(update={"active": False})}
    )
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=inactive, active_descriptor=descriptor),
        RejectedNormalizedEnvelopeV1,
    )
    wrong = descriptor.model_copy(update={"source_type": "erp_synthetic"})
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=wrong),
        RejectedNormalizedEnvelopeV1,
    )


@pytest.mark.parametrize("resource", ["Items", "BusinessPartners", "Orders", "Invoices"])
def test_default_protocol_config_constructs_native_installation_and_raw_command(
    resource: str,
) -> None:
    from fyralis.connectors.runtime import AcquisitionInstallationV1
    from fyralis.connectors.sap_b1.acquisition import sap_b1_authority_digest

    config = SapB1ConfigV1.model_validate(
        {
            "service_root": "https://sap.test/b1s/v2",
            "company_db": COMPANIES[0],
            "resource": resource,
        }
    )
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId("sap-tenant"),
        source_instance_id=SourceInstanceId("sap-fixture-source-a"),
        connector_installation_id="sap-install",
        installation_generation=1,
        source_type="sap_b1",
        authority_digest=sap_b1_authority_digest(config),
        credential_reference=config.credential_ref,
        enabled=True,
    )
    command = RawCaptureCommandV3(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=installation.installation_generation,
        capture_id="a" * 32,
        captured_at=NOW,
        ingress_kind="sap_b1_poll",
        resource_kind=config.resource.lower(),
        resource_id=config.resource,
        stream_name="fyralis.v1.raw.sap_b1",
    )
    assert installation.credential_reference == "secret://sap-b1"
    assert command.resource_kind == resource.lower() and command.resource_id == resource


def test_precise_monetary_and_nested_udf_numbers_remain_json_numbers() -> None:
    from decimal import Decimal

    from fyralis.connectors.sap_b1.service_layer import decode_page

    raw = (
        b'{"value":[{"ItemCode":"PRECISE","Price":12345678901234567890.12345678901234567890,'
        b'"U_amounts":[0.000000000000000000000000000001,1.234567890123456789e+100]}]}'
    )
    _, delivery, _, config, normalizer = setup(content=raw)
    page = decode_page(config, raw)
    assert page.records[0]["Price"] == Decimal("12345678901234567890.12345678901234567890")
    output = normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)[0]
    envelope = deserialize_normalized_envelope(output.payload)
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    content = envelope.root.payload.content
    assert content == (
        '{"ItemCode":"PRECISE","Price":12345678901234567890.12345678901234567890,'
        '"U_amounts":[1E-30,1.234567890123456789E+100]}'
    )
    assert (
        json.loads(content, parse_float=Decimal) == json.loads(raw, parse_float=Decimal)["value"][0]
    )
    authority, descriptor = authority_and_descriptor(envelope)
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=descriptor),
        AdaptedEvidenceCommandV1,
    )


def test_independent_precision_fixture_preserves_exact_number_semantics() -> None:
    from decimal import Decimal

    raw = (FIXTURE_ROOT / "precise-numbers.json").read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "89d49b4acc456cab5411a0dcc2f08ba18a0abf1bf2295b00f2f4f48ce027e398"
    )
    _, delivery, _, _, normalizer = setup("Invoices", content=raw)
    output = normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)[0]
    envelope = deserialize_normalized_envelope(output.payload)
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    content = envelope.root.payload.content
    parsed = json.loads(content, parse_float=Decimal)
    assert parsed == json.loads(raw, parse_float=Decimal)["value"][0]
    assert parsed["DocTotal"] == Decimal("12345678901234567890.12345678901234567890")
    assert parsed["U_PreciseAmount"] == Decimal("-0.000000000000000000000000000123456789")
    assert parsed["DocumentLines"][0]["UnitPrice"] == Decimal("0.10000000000000000001")
    assert '"DocTotal":12345678901234567890.12345678901234567890' in content


@pytest.mark.parametrize(
    "sources", [("sap-fixture-source-a", "sap-fixture-source-b"), ("sap_b1:shared", "shared")]
)
def test_same_company_keys_at_distinct_approved_sources_have_no_identity_or_access_alias(
    sources: tuple[str, str],
) -> None:
    envelopes = []
    for index, source in enumerate(sources):
        _, delivery, raw, config, normalizer = setup(
            source_id=source, service_root=f"https://sap.test:{5443 + index}/proxy/b1s/v1"
        )
        envelope = deserialize_normalized_envelope(
            normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)[0].payload
        )
        assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
        payload = envelope.root.payload
        expected = hashlib.sha256(source.encode()).hexdigest()
        assert sap_source_prefix(source) == expected and len(expected) == 64
        assert payload.source_item_key.startswith(expected + "/Items/")
        assert payload.source_locator == "sap-b1://" + payload.source_item_key
        assert payload.primary_object_claim.reference_value == expected + "/Items"
        assert payload.access_assertion.required_compartments == frozenset(
            {"sap_b1.source:" + expected}
        )
        assert config.company_db == COMPANIES[0]
        authority, descriptor = authority_and_descriptor(envelope)
        assert isinstance(
            adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=descriptor),
            AdaptedEvidenceCommandV1,
        )
        envelopes.append(envelope)
    first, second = envelopes
    assert isinstance(first.root, EvidenceSnapshotEnvelopeV1) and isinstance(
        second.root, EvidenceSnapshotEnvelopeV1
    )
    assert json.loads(first.root.payload.content) == json.loads(second.root.payload.content)
    assert first.root.payload.source_item_key != second.root.payload.source_item_key
    assert (
        first.root.payload.primary_object_claim.reference_value
        != second.root.payload.primary_object_claim.reference_value
    )
    assert first.root.payload.access_assertion.required_compartments.isdisjoint(
        second.root.payload.access_assertion.required_compartments
    )
    authority, descriptor = authority_and_descriptor(second)
    for field in ("source_item_key", "source_locator", "primary_object_claim"):
        data = second.model_dump(mode="python")
        data["payload"][field] = first.model_dump(mode="python")["payload"][field]
        forged = NormalizedEnvelopeV1.model_validate(data)
        assert isinstance(
            adapt_sap_b1_snapshot_v1(forged, authority=authority, active_descriptor=descriptor),
            RejectedNormalizedEnvelopeV1,
        )


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alt03_registered_exact_format_cold_replay_and_strict_adapter(method, tmp_path):
    import base64
    import os
    import subprocess
    import sys

    from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER, alternate_ingress
    from fyralis.connectors.sap_b1.extraction import encode_extraction
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR
    from fyralis.ingestion.sap_b1 import TrustedSapB1AlternateAuthorityV1, sap_b1_registered_format
    from tests.connectors.test_sap_b1_alternate_contracts import profile, record

    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    # Reuse original raw V3 custody setup; change only the exact approved ingress.
    _, legacy_delivery, _, legacy_config, _ = setup()
    original = deserialize_raw_capture_message(legacy_delivery.message)
    message = original.model_copy(
        update={
            "ingress_kind": alternate_ingress(config),
            "object_content_digest": page.raw_digest,
            "object_content_length": len(page.raw_response),
        }
    )
    wire = json.dumps(
        message.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    delivery = legacy_delivery.model_copy(update={"message": wire})
    bindings = {("sap-tenant", "sap-fixture-source-a"): (config,)}
    normalizer = SapB1RawNormalizerV1(bindings)
    outputs = normalizer(message, page.raw_response, delivery)
    envelope = deserialize_normalized_envelope(outputs[0].payload)
    base, descriptor = authority_and_descriptor(envelope)
    registered = sap_b1_registered_format(config)
    alternate = TrustedSapB1AlternateAuthorityV1(
        **base.model_dump(exclude={"authority_digest"}),
        authority_digest=registered.authority_digest,
        approved_config=config,
    )
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=alternate, active_descriptor=descriptor),
        AdaptedEvidenceCommandV1,
    )
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=base, active_descriptor=descriptor),
        RejectedNormalizedEnvelopeV1,
    )
    for field, wrong in [
        ("normalizer_version", "unknown-v99"),
        ("parser_version", "sap-b1-page-v1"),
        ("connector_version", "sap-b1-capture-v1"),
    ]:
        forged = envelope.model_copy(
            update={
                "root": envelope.root.model_copy(
                    update={
                        "producer_versions": envelope.producer_versions.model_copy(
                            update={field: wrong}
                        )
                    }
                )
            }
        )
        assert isinstance(
            adapt_sap_b1_snapshot_v1(forged, authority=alternate, active_descriptor=descriptor),
            RejectedNormalizedEnvelopeV1,
        )
    for mutation in [
        {"ingress_kind": "sap_b1_poll"},
        {"object_content_length": 1},
        {"object_content_digest": "f" * 64},
    ]:
        with pytest.raises(ValueError):
            normalizer(message.model_copy(update=mutation), page.raw_response, delivery)
    with pytest.raises(ValueError):
        SapB1RawNormalizerV1({("sap-tenant", "sap-fixture-source-a"): (legacy_config,)})(
            message, page.raw_response, delivery
        )
    bundle = tmp_path / "alternate-cold.json"
    bundle.write_text(
        json.dumps(
            {
                "bindings": [
                    {
                        "tenant_id": "sap-tenant",
                        "source_instance_id": "sap-fixture-source-a",
                        "configs": [config.model_dump(mode="json")],
                    }
                ],
                "deliveries": [
                    {
                        "message": base64.b64encode(wire).decode(),
                        "raw": base64.b64encode(page.raw_response).decode(),
                        "partition": delivery.partition,
                        "offset": delivery.offset,
                    }
                ],
            }
        )
    )
    cold = subprocess.run(
        [sys.executable, "-m", "fyralis.connectors.sap_b1.replay", str(bundle)],
        capture_output=True,
        text=True,
        timeout=20,
        env={"PATH": os.environ["PATH"], "PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stderr
    assert json.loads(cold.stdout) == [hashlib.sha256(o.payload).hexdigest() for o in outputs]


@pytest.mark.parametrize("ingress", ["sap_b1_database_poll", "sap_b1_di_api_poll"])
def test_native_trace_default_scope_refuses_alternate_then_explicit_scope_accepts(ingress):
    from tests.support.sap_b1_trace import NativeSapTrace

    _, delivery, _, _, _ = setup()
    legacy = NativeSapTrace(None, "default-scope")
    assert legacy._raw_metadata(delivery, None)["ingress_kind"] == "sap_b1_poll"
    message = deserialize_raw_capture_message(delivery.message).model_copy(
        update={"ingress_kind": ingress}
    )
    altered = delivery.model_copy(
        update={
            "message": json.dumps(
                message.model_dump(mode="json"),
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
        }
    )
    with pytest.raises(AssertionError):
        legacy._raw_metadata(altered, None)
    exact = NativeSapTrace(None, "explicit-scope", approved_ingresses=frozenset({ingress}))
    assert exact._raw_metadata(altered, None)["ingress_kind"] == ingress
    with pytest.raises(AssertionError):
        exact._raw_metadata(delivery, None)
    with pytest.raises(ValueError):
        NativeSapTrace(None, "unknown-scope", approved_ingresses=frozenset({"unknown"}))


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alternate_exact_resource_refuses_broader_grant_before_observation(method):
    from fyralis.app.sap_b1_authority import observe_sap_b1_authority_v1
    from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER
    from fyralis.ingestion.sap_b1 import (
        TrustedSapB1AlternateAuthorityV1,
        sap_b1_envelope_format_matches,
        sap_b1_registered_format,
    )
    from tests.connectors.test_sap_b1_alternate_contracts import profile

    _, delivery, raw, _, normalizer = setup("Orders")
    envelope = deserialize_normalized_envelope(
        normalizer(deserialize_raw_capture_message(delivery.message), raw, delivery)[0].payload
    )
    base, descriptor = authority_and_descriptor(envelope)
    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    registered = sap_b1_registered_format(config)
    authority = TrustedSapB1AlternateAuthorityV1(
        **base.model_dump(exclude={"authority_digest"}),
        authority_digest=registered.authority_digest,
        approved_config=config,
    )
    assert {"Items", "Orders"} <= set(authority.allowed_resources)
    forged = envelope.model_copy(
        update={
            "root": envelope.root.model_copy(
                update={
                    "raw_lineage": envelope.raw_lineage.model_copy(
                        update={"ingress_kind": registered.ingress_kind}
                    ),
                    "producer_versions": registered.versions,
                }
            )
        }
    )
    assert isinstance(
        adapt_sap_b1_snapshot_v1(forged, authority=authority, active_descriptor=descriptor),
        RejectedNormalizedEnvelopeV1,
    )

    def no_io():
        raise AssertionError("wrong profile cannot issue authority writes")

    with pytest.raises(PermissionError, match="observation authority"):
        observe_sap_b1_authority_v1(no_io, forged, authority)
    assert not sap_b1_envelope_format_matches(SimpleNamespace(root=object()), authority)


def rewrite_alternate_snapshot(envelope, resource, value, *, content=None):
    """Forge self-consistent command metadata so schema tests reach the intended guard."""
    from urllib.parse import quote

    from fyralis.connectors.sap_b1.types import sap_b1_canonical_json
    from fyralis.ingestion.commands import derive_evidence_append_command_assertion_v1
    from fyralis.ingestion.types import TrustedSourceAuthorityV1

    content = sap_b1_canonical_json(value) if content is None else content
    source = sap_source_prefix(str(envelope.authority_assertion.source_instance_id))
    key = value["DocEntry"] if resource == "Orders" else value["ItemCode"]
    item = f"{source}/{resource}/{quote(str(key), safe='')}"
    revision = envelope.raw_lineage.delivery_id + ":" + hashlib.sha256(content.encode()).hexdigest()
    authority = TrustedSourceAuthorityV1(active=True, **envelope.authority_assertion.model_dump())
    command = derive_evidence_append_command_assertion_v1(
        authority, source_item_key=item, revision_key=revision
    )
    payload = envelope.root.payload.model_copy(
        update={
            "content": content,
            "source_item_key": item,
            "source_locator": "sap-b1://" + item,
            "revision_key": revision,
            "attributes": (("sap_b1_resource", resource),),
            "primary_object_claim": envelope.root.payload.primary_object_claim.model_copy(
                update={"reference_value": f"{source}/{resource}"}
            ),
        }
    )
    return envelope.model_copy(
        update={
            "root": envelope.root.model_copy(
                update={
                    "payload": payload,
                    "command_domain": command.basis.domain,
                    "command_id_assertion": command.command_id,
                }
            )
        }
    )


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "extra",
        "valid",
        "date",
        "time",
        "key",
        "name",
        "money_string",
        "money_precision",
        "byte_bound",
        "duplicate",
        "huge_exponent",
    ],
)
def test_alternate_canonical_projection_refuses_before_observer_then_corrected_integer(
    method, case
):
    from decimal import Decimal

    from fyralis.app.sap_b1_authority import observe_sap_b1_authority_v1
    from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER
    from fyralis.connectors.sap_b1.extraction import encode_extraction
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR, sap_b1_canonical_json
    from fyralis.ingestion.sap_b1 import TrustedSapB1AlternateAuthorityV1, sap_b1_registered_format
    from tests.connectors.test_sap_b1_alternate_contracts import profile, record

    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    _, delivery, _, _, _ = setup()
    registered = sap_b1_registered_format(config)
    message = deserialize_raw_capture_message(delivery.message).model_copy(
        update={
            "ingress_kind": registered.ingress_kind,
            "object_content_digest": page.raw_digest,
            "object_content_length": len(page.raw_response),
        }
    )
    outputs = SapB1RawNormalizerV1({("sap-tenant", "sap-fixture-source-a"): (config,)})(
        message, page.raw_response, delivery
    )
    envelope = deserialize_normalized_envelope(outputs[0].payload)
    base, descriptor = authority_and_descriptor(envelope)
    authority = TrustedSapB1AlternateAuthorityV1(
        **base.model_dump(exclude={"authority_digest"}),
        authority_digest=registered.authority_digest,
        approved_config=config,
    )
    value = record()
    if case == "missing":
        del value["ItemName"]
    elif case == "extra":
        value["Unexpected"] = "field"
    elif case == "valid":
        value["Valid"] = "tMAYBE"
    elif case == "date":
        value["UpdateDate"] = "not-a-date"
    elif case == "time":
        value["UpdateTime"] = "25:00:00"
    elif case == "key":
        value["ItemCode"] = "X" * 257
    elif case == "name":
        value["ItemName"] = "X" * 4097
    elif case == "money_string":
        value["AvgPrice"] = "12.34"
    elif case == "money_precision":
        value["AvgPrice"] = Decimal("1" * 39)
    elif case == "byte_bound":
        value["ItemName"] = "X" * 65536
    content = sap_b1_canonical_json(value)
    if case == "duplicate":
        content = content[:-1] + ',"ItemName":null}'
    elif case == "huge_exponent":
        content = content.replace(str(value["AvgPrice"]), "1e999999999999999999999999999999")
    forged = rewrite_alternate_snapshot(envelope, "Items", value, content=content)
    assert isinstance(
        adapt_sap_b1_snapshot_v1(forged, authority=authority, active_descriptor=descriptor),
        RejectedNormalizedEnvelopeV1,
    )

    def no_io():
        raise AssertionError("malformed profile cannot issue authority writes")

    with pytest.raises(PermissionError, match="observation authority"):
        observe_sap_b1_authority_v1(no_io, forged, authority)
    corrected = rewrite_alternate_snapshot(envelope, "Items", record() | {"AvgPrice": Decimal("5")})
    accepted = adapt_sap_b1_snapshot_v1(
        corrected, authority=authority, active_descriptor=descriptor
    )
    assert isinstance(accepted, AdaptedEvidenceCommandV1)
    assert '"AvgPrice":5,' in accepted.candidate.content


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_alternate_observer_identity_matches_decoded_key_before_metadata(method):
    from fyralis.app.sap_b1_authority import observe_sap_b1_authority_v1
    from fyralis.connectors.sap_b1.alternate_types import METHOD_CONFIG_ADAPTER
    from fyralis.connectors.sap_b1.extraction import encode_extraction
    from fyralis.connectors.sap_b1.types import FINAL_CURSOR
    from fyralis.ingestion.sap_b1 import (
        TrustedSapB1AlternateAuthorityV1,
        sap_b1_envelope_format_matches,
        sap_b1_registered_format,
    )
    from tests.connectors.test_sap_b1_alternate_contracts import profile, record

    config = METHOD_CONFIG_ADAPTER.validate_python(profile(method))
    page = encode_extraction(config, (record(),), "", FINAL_CURSOR, True)
    _, delivery, _, _, _ = setup()
    registered = sap_b1_registered_format(config)
    message = deserialize_raw_capture_message(delivery.message).model_copy(
        update={
            "ingress_kind": registered.ingress_kind,
            "object_content_digest": page.raw_digest,
            "object_content_length": len(page.raw_response),
        }
    )
    envelope = deserialize_normalized_envelope(
        SapB1RawNormalizerV1(
            {
                ("sap-tenant", "sap-fixture-source-a"): (config,),
            }
        )(message, page.raw_response, delivery)[0].payload
    )
    base, descriptor = authority_and_descriptor(envelope)
    authority = TrustedSapB1AlternateAuthorityV1(
        **base.model_dump(exclude={"authority_digest"}),
        authority_digest=registered.authority_digest,
        approved_config=config,
    )
    forged = envelope.model_copy(
        update={
            "root": envelope.root.model_copy(
                update={
                    "payload": envelope.root.payload.model_copy(
                        update={
                            "source_item_key": envelope.root.payload.source_item_key + "-mismatch",
                        }
                    ),
                }
            )
        }
    )
    attempts = []

    class MetadataAttempt(Exception):
        pass

    def metadata():
        attempts.append("metadata")
        raise MetadataAttempt()

    assert not sap_b1_envelope_format_matches(forged, authority)
    assert isinstance(
        adapt_sap_b1_snapshot_v1(forged, authority=authority, active_descriptor=descriptor),
        RejectedNormalizedEnvelopeV1,
    )
    with pytest.raises(PermissionError, match="observation authority"):
        observe_sap_b1_authority_v1(metadata, forged, authority)
    assert attempts == []
    assert sap_b1_envelope_format_matches(envelope, authority)
    assert isinstance(
        adapt_sap_b1_snapshot_v1(envelope, authority=authority, active_descriptor=descriptor),
        AdaptedEvidenceCommandV1,
    )
    # Corrected identity reaches the unchanged existing metadata owner.
    with pytest.raises(MetadataAttempt):
        observe_sap_b1_authority_v1(metadata, envelope, authority)
    assert attempts == ["metadata"]
