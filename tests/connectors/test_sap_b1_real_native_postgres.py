"""V2 native dispatch/recovery; fabricated pages, not DB engine or COM qualification."""

import copy
import hashlib
import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.sap_b1_authority import observe_sap_b1_authority_v1
from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.connectors.sap_b1.coverage import SapB1CoverageControlV1, SapB1CoverageVerifierV1
from fyralis.connectors.sap_b1.extraction_v2 import encode_native_extraction_v2
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.real_types import REAL_CONFIG_ADAPTER, sap_b1_real_authority_digest
from fyralis.connectors.sap_b1.types import FINAL_CURSOR
from fyralis.evidence import EvidenceLedger
from fyralis.ingestion import deserialize_normalized_envelope, serialize_normalized_envelope_v1
from fyralis.ingestion.outcomes import NormalizedDeliveryV1
from fyralis.ingestion.types import NormalizedEnvelopeV1
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native
from tests.connectors.test_sap_b1_normalization import authority_and_descriptor
from tests.connectors.test_sap_b1_real_contracts import profile
from tests.connectors.test_sap_b1_real_extraction import records

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]
pytestmark = pytest.mark.postgres
RESOURCES = ("Items", "BusinessPartners", "Orders", "Invoices")
# Independently retained controls: stdlib JSON token preservation + hashlib, no production encoder.
MEMBERS = {
    "Items": (
        ("Ā", "dbe351e294329701429c1c0f4515921a7896eac140a7671e1937517deefe2549"),
        ("A", "f448358bd117e99d89de8461cdbb0175be048104db54d8ff05a48407380f7e4d"),
    ),
    "BusinessPartners": (
        ("C-001", "83b200e19e3c9f1575a9584ba3d8414946dfcdc06fd9e5919f269623e41e970d"),
        ("V-001", "6836e814d53d50146501e87431e4157abf29721d295efd8f5f04e4ddd82bb437"),
    ),
    "Orders": (("7", "9036b3b764a044e526ae8c03d5295fdc669a47a53083d1c51dfcf2d8b248a244"),),
    "Invoices": (("9", "f101215ba88b0e84ddb1e04a512058a00e42508dc583173961528249cfeefc05"),),
}


@pytest.fixture(autouse=True)
def native_database_identity(connection_factory):
    with connection_factory() as connection:
        name, oid = connection.execute(
            "SELECT datname,oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    print("REAL_NATIVE_DATABASE " + json.dumps({"name": name, "oid": oid}))


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_v2_four_resources_native_custody_canonical_coverage_and_receipt_recovery(
    native: Native, method
):
    configs = tuple(REAL_CONFIG_ADAPTER.validate_python(profile(method, r)) for r in RESOURCES)
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": sap_b1_real_authority_digest(configs[0]),
            "credential_reference": configs[0].credential_ref,
        }
    )
    native.advance_generation()
    resources, executors, controls, pages = [], [], [], []

    def forbidden(*_):
        raise AssertionError("retained receipt cannot read credentials, source, or objects")

    class NoRead:
        read = forbidden

    def crash(stage):
        if stage == "receipt_persisted":
            raise RuntimeError("V2 receipt boundary crash")

    for config in configs:
        resource = native.resource.model_copy(update={"resource_id": config.resource + ":live"})
        native.state.register_resource(resource, now=NOW)
        rows = copy.deepcopy(records(config.resource))
        if config.resource == "Items":
            # SQL binary NVARCHAR order deliberately differs from Python Unicode order.
            rows[0]["ItemCode"], rows[1]["ItemCode"] = "Ā", "A"
        page = encode_native_extraction_v2(config, rows, "", FINAL_CURSOR, True)

        def read(before, check, *, config=config, page=page):
            check()
            assert before == ""
            native.calls.append(config.resource)
            return page

        executor = replace(
            native.executor(),
            config=config,
            resolve_credential=forbidden,
            alternate_page_reader=read,
        )
        with pytest.raises(AcquisitionStateConflict):
            replace(
                executor,
                installation=executor.installation.model_copy(
                    update={"authority_digest": "f" * 64}
                ),
            ).process_one(resource_id=resource.resource_id)
        assert native.state.cursor(native.installation, resource).cursor_version == 0
        if config.resource == "Orders":
            with pytest.raises(RuntimeError, match="V2 receipt boundary crash"):
                replace(executor, after_stage=crash).process_one(resource_id=resource.resource_id)
            before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
            capture = replace(
                executor,
                alternate_page_reader=forbidden,
                reader=NoRead(),
                clock=lambda: NOW + timedelta(seconds=61),
            ).process_one(resource_id=resource.resource_id)
            assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
        else:
            capture = executor.process_one(resource_id=resource.resource_id)
        assert capture.cursor.cursor_version == 1 and capture.cursor.cycle_complete
        assert native.objects.read(capture.receipt.object_receipt.object_key) == page.raw_response
        assert capture.attempt.page_digest == hashlib.sha256(page.raw_response).hexdigest()
        assert native.state.cursor(native.installation, resource) == capture.cursor
        resources.append(resource)
        executors.append(executor)
        pages.append(page)
        controls.append(
            SapB1CoverageControlV1(
                native.installation,
                resource,
                0,
                NOW,
                config.stable_extract_id,
                config.independent_control_ref,
                MEMBERS[config.resource],
            )
        )
    assert native.calls == list(RESOURCES)
    assert native.objects.write_count == native.broker.publish_count == 4
    verifier = SapB1CoverageVerifierV1(tuple(executors))
    wrong = tuple(replace(c, expected_members=()) for c in controls)
    assert verifier.verify(wrong).state == "unreconciled"
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)
    verified = verifier.verify(tuple(controls))
    assert verified.verified_collection_eligible
    assert sum(r.member_count for r in verified.resources) == 6
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): configs
    }
    registration = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings=bindings,
    )
    normalizer = SapB1RawNormalizerV1(bindings)
    offset = 0
    envelopes = []
    for wire, page in zip(native.broker.messages, pages, strict=True):
        delivery = RawDeliveryV1(
            stream_name="fyralis.v1.raw.sap_b1", partition=0, offset=offset, message=wire
        )
        outputs = normalizer(deserialize_raw_capture_message(wire), page.raw_response, delivery)
        for output in outputs:
            envelope = deserialize_normalized_envelope(output.payload)
            envelopes.append(envelope)
            authority = registration.authority_loader(envelope.authority_assertion)
            _, descriptor = authority_and_descriptor(envelope)
            EvidenceLedger(native.connect).register_source(descriptor)
            bad = NormalizedEnvelopeV1(
                envelope.root.model_copy(
                    update={"payload": envelope.root.payload.model_copy(update={"content": "{}"})}
                )
            )
            with pytest.raises(PermissionError):
                observe_sap_b1_authority_v1(forbidden, bad, authority)
            with native.connect() as connection:
                evidence_before = connection.execute(
                    "SELECT count(*) FROM evidence.items"
                ).fetchone()
            denied = registration.coordinator(
                NormalizedDeliveryV1(
                    cluster_id="real-v2",
                    stream_name="fyralis.v1.normalized.sap_b1",
                    partition=0,
                    offset=offset,
                    envelope_bytes=serialize_normalized_envelope_v1(bad),
                ),
                authority,
                descriptor,
            )
            assert denied.outcome == "QUARANTINED"
            with native.connect() as connection:
                assert (
                    connection.execute("SELECT count(*) FROM evidence.items").fetchone()
                    == evidence_before
                )
            offset += 1
            registration.authority_observer(envelope, authority)
            exact = NormalizedDeliveryV1(
                cluster_id="real-v2",
                stream_name="fyralis.v1.normalized.sap_b1",
                partition=0,
                offset=offset,
                envelope_bytes=output.payload,
            )
            accepted = registration.coordinator(exact, authority, descriptor)
            assert accepted.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
            assert registration.coordinator(exact, authority, descriptor) == accepted
            offset += 1
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (6,)
        rows = connection.execute(
            "SELECT validated_authority FROM ingestion.normalized_delivery_receipts WHERE evidence_id IS NOT NULL"
        ).fetchall()
        assert len(rows) == 6
        expected_receipt_authority = {
            **envelopes[0].authority_assertion.model_dump(mode="json"),
            "authority_digest": native.installation.authority_digest,
        }
        assert all(r[0] == expected_receipt_authority for r in rows)
    restricted = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings={
            (str(native.installation.tenant_id), str(native.installation.source_instance_id)): (
                configs[0],
            )
        },
    )
    item_authority = restricted.authority_loader(envelopes[0].authority_assertion)
    assert item_authority.allowed_resources == ("Items",)
    partner = next(
        e
        for e in envelopes
        if dict(e.root.payload.attributes)["sap_b1_resource"] == "BusinessPartners"
    )
    with pytest.raises(PermissionError):
        observe_sap_b1_authority_v1(forbidden, partner, item_authority)
    _, descriptor = authority_and_descriptor(partner)
    denied = restricted.coordinator(
        NormalizedDeliveryV1(
            cluster_id="real-v2-restricted",
            stream_name="fyralis.v1.normalized.sap_b1",
            partition=0,
            offset=0,
            envelope_bytes=serialize_normalized_envelope_v1(partner),
        ),
        item_authority,
        descriptor,
    )
    assert denied.outcome == "QUARANTINED"
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (6,)
    # Native predecessor authority is fenced by an explicit successor generation.
    native.advance_generation()
    before = list(native.calls)
    with pytest.raises(AcquisitionStateConflict):
        executors[0].process_one(resource_id=resources[0].resource_id)
    assert native.calls == before
