"""Every expanded family crosses native custody/canonical/grounding/read boundaries.

The fabricated driver pages prove integration only, never SAP/engine/SDK compatibility.
Expected membership is authored from input rows before capture, not read from captures.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message
from fyralis.connectors.sap_b1.coverage import SapB1CoverageControlV1, SapB1CoverageVerifierV1
from fyralis.connectors.sap_b1.extraction_v3 import encode_native_extraction_v3
from fyralis.connectors.sap_b1.mapping_v3 import native_record_key_v3, resource_manifest_v3
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.real_types_v3 import EXPANDED_CONFIG_ADAPTER
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG, resource_record_key
from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.connectors.sap_b1.types import FINAL_CURSOR, SapB1ConfigV1
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.gateway_application import bind_sap_b1_source_executors
from fyralis.ingestion.outcomes import NormalizedDeliveryV1
from tests.connectors.sap_b1_expanded_fixtures import EXPANDED_RESOURCES
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native
from tests.connectors.test_sap_b1_normalization import authority_and_descriptor
from tests.connectors.test_sap_b1_real_contracts import profile
from tests.deployment.test_sap_b1_app_flow_postgres import assert_native_app_controls
from tests.deployment.test_sap_b1_demo import demo

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]


def expanded_profile(method, resource):
    value = profile(method, resource)
    value.update(
        schema_version=f"sap-b1-{'database' if method == 'database' else 'di-api'}-config-v3",
        profile_version="sap-b1-expanded-schema-v3",
        projection_version="sap-b1-expanded-fixed-v3",
        udf_policy="exclude_all_v3",
    )
    value["query_set_version" if method == "database" else "enumeration_version"] = (
        "sap-b1-expanded-select-v3"
    )
    return EXPANDED_CONFIG_ADAPTER.validate_python(value)


def native_record(resource):
    """Explicit nulls preserve the reviewed omission/null distinction on every table."""
    spec = resource_manifest_v3(resource)

    def fields(table):
        row = {
            f["name"]: None if f["nullable"] else ("F" if f["kind"] == "string" else 1)
            for f in table["fields"]
        }
        for name in table["key"]:
            field = next(f for f in table["fields"] if f["name"] == name)
            row[name] = "F" if field["kind"] == "string" else 1
        return row

    row = fields(spec)
    for child in spec["children"]:
        line = fields(child)
        for parent_field, native_field in zip(child["parent_fields"], spec["key"], strict=True):
            line[parent_field] = row[native_field]
        row[child["property"]] = [line]
    return row


def service_record(resource):
    if resource == "IncomingPayments":
        # The collections projection intentionally excludes payment account/UDF payloads.
        return {"DocEntry": 1, "PaymentInvoices": []}
    spec = RESOURCE_CATALOG[resource]
    return {
        **{
            key: "F" if kind is str else 1
            for key, kind in zip(spec.key_fields, spec.key_types, strict=True)
        },
        "U_independent_fixture": {"exact": ["नेपाली", None]},
    }


@pytest.mark.postgres
@pytest.mark.parametrize("method", ["service_layer", "database", "di_api"])
def test_all_families_native_gateway_custody_replay_coverage_canonical_and_original_reads(
    native: Native, method, monkeypatch
):
    from fyralis.app.sap_b1_source_composition import authority_digest

    names = tuple(
        name
        for name, spec in RESOURCE_CATALOG.items()
        if (method == "service_layer" and spec.service_layer_collection)
        or (method != "service_layer" and name in EXPANDED_RESOURCES)
    )
    configs = tuple(
        SapB1ConfigV1(
            service_root="https://fixture.invalid/b1s/v2", company_db="FIXTURE_ALPHA", resource=name
        )
        if method == "service_layer"
        else expanded_profile(method, name)
        for name in names
    )
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": authority_digest(configs[0]),
            "credential_reference": configs[0].credential_ref,
        }
    )
    native.advance_generation()
    # The original Items fixture grant belongs to the old approved schema only.
    resources, executors, controls, pages = [], [], [], []
    for config in configs:
        resource = native.resource.model_copy(update={"resource_id": config.resource + ":live"})
        native.state.register_resource(resource, now=NOW)
        row = (
            service_record(config.resource)
            if method == "service_layer"
            else native_record(config.resource)
        )
        expected_key = (
            resource_record_key(config.resource, row)
            if method == "service_layer"
            else native_record_key_v3(config.resource, row)
        )
        expected_digest = hashlib.sha256(
            json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        page = (
            decode_page(config, json.dumps({"value": [row]}).encode())
            if method == "service_layer"
            else encode_native_extraction_v3(config, (row,), "", FINAL_CURSOR, True)
        )

        def read(cursor, check, *, page=page, name=config.resource):
            check()
            assert cursor == ""
            native.calls.append(name)
            return page

        executor = replace(native.executor(), config=config, alternate_page_reader=read)
        resources.append(resource)
        executors.append(executor)
        pages.append(page)
        controls.append(
            SapB1CoverageControlV1(
                native.installation,
                resource,
                0,
                NOW,
                "fixture:extract" if method == "service_layer" else config.stable_extract_id,
                "fixture:independent"
                if method == "service_layer"
                else config.independent_control_ref,
                ((expected_key, expected_digest),),
            )
        )
    if method == "service_layer":
        from fyralis.connectors.sap_b1 import acquisition

        readers = {
            executor.config.resource: executor.alternate_page_reader for executor in executors
        }
        monkeypatch.setattr(
            acquisition,
            "read_page",
            lambda config, cursor, *args, check_authority, **kwargs: readers[config.resource](
                cursor, check_authority
            ),
        )
    executors = bind_sap_b1_source_executors(tuple(executors))
    for executor, resource, page in zip(executors, resources, pages, strict=True):
        captured = executor.process_one(resource_id=resource.resource_id)
        assert captured is not None and captured.cursor.cycle_complete
        assert (
            executor.decode_retained_page(page.raw_response, cursor_before="").records
            == page.records
        )
    assert native.calls == list(names)
    report = SapB1CoverageVerifierV1(tuple(executors)).verify(tuple(controls))
    assert report.verified_collection_eligible, [
        (r.resource_id, r.reason) for r in report.resources
    ]
    wrong = tuple(replace(control, expected_members=()) for control in controls)
    assert not SapB1CoverageVerifierV1(tuple(executors)).verify(wrong).verified_collection_eligible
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
    for offset, (wire, page) in enumerate(zip(native.broker.messages, pages, strict=True)):
        delivery = RawDeliveryV1(
            stream_name="fyralis.v1.raw.sap_b1", partition=0, offset=offset, message=wire
        )
        message = deserialize_raw_capture_message(wire)
        outputs = normalizer(message, page.raw_response, delivery)
        assert outputs == normalizer(message, page.raw_response, delivery)
        assert len(outputs) == 1
        envelope = deserialize_normalized_envelope(outputs[0].payload)
        authority = registration.authority_loader(envelope.authority_assertion)
        _, descriptor = authority_and_descriptor(envelope)
        EvidenceLedger(native.connect).register_source(descriptor)
        registration.authority_observer(envelope, authority)
        exact = NormalizedDeliveryV1(
            cluster_id="expanded-v3",
            stream_name="fyralis.v1.normalized.sap_b1",
            partition=0,
            offset=offset,
            envelope_bytes=outputs[0].payload,
        )
        accepted = registration.coordinator(exact, authority, descriptor)
        assert accepted.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert registration.coordinator(exact, authority, descriptor) == accepted
    clock = FrozenClock(NOW + timedelta(seconds=1))
    grounded = demo.ground_existing(native.connect, native.installation, clock=clock)
    assert len(grounded["decisions"]) == len(names)
    originals = demo.read_existing_app(native.connect, native.installation, clock=clock)[
        "originals"
    ]
    assert len(originals) == len(names)
    assert_native_app_controls(native.connect, native.installation, clock=clock)
    assert native.calls == list(names)  # replay/read/coverage never reacquire a source page


@pytest.mark.postgres
@pytest.mark.parametrize("method", ["database", "di_api"])
def test_expanded_receipt_persisted_recovery_never_refetches_or_reads_objects(
    native: Native, method
):
    from fyralis.app.sap_b1_source_composition import authority_digest

    config = expanded_profile(method, "IncomingPayments")
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": authority_digest(config),
            "credential_reference": config.credential_ref,
        }
    )
    native.advance_generation()
    resource = native.resource.model_copy(update={"resource_id": "IncomingPayments:live"})
    native.state.register_resource(resource, now=NOW)
    row = native_record(config.resource)
    page = encode_native_extraction_v3(config, (row,), "", FINAL_CURSOR, True)

    def read(cursor, check):
        check()
        native.calls.append("read")
        return page

    def crash(stage):
        if stage == "receipt_persisted":
            raise RuntimeError("retained V3 receipt crash")

    (executor,) = bind_sap_b1_source_executors(
        (replace(native.executor(), config=config, alternate_page_reader=read),)
    )
    with pytest.raises(RuntimeError, match="retained V3 receipt crash"):
        replace(executor, after_stage=crash).process_one(resource_id=resource.resource_id)
    before = (list(native.calls), native.objects.write_count, native.broker.publish_count)

    def forbidden(*args, **kwargs):
        raise AssertionError("receipt recovery cannot refetch credentials/source/objects")

    class NoRead:
        read = forbidden

    recovered = replace(
        executor,
        fresh_page_reader=forbidden,
        alternate_page_reader=forbidden,
        resolve_credential=forbidden,
        reader=NoRead(),
        clock=lambda: NOW + timedelta(seconds=61),
    ).process_one(resource_id=resource.resource_id)
    assert recovered is not None and recovered.cursor.cycle_complete
    assert before == (native.calls, native.objects.write_count, native.broker.publish_count)
