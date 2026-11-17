from __future__ import annotations

from dataclasses import replace

import pytest

from fyralis.app.grounding import GroundingWorkLease
from fyralis.app.hr_source_authority import hr_primary_registration_v1
from fyralis.objects import ObjectKind


@pytest.mark.parametrize(
    "source,namespace,relationship",
    [
        ("ashby", "ashby.job.id", "document_is_ashby_job_record"),
        ("hibob", "hibob.employee.id", "document_is_hibob_employee_profile"),
    ],
)
def test_exact_hr_primary_registration(source, namespace, relationship):
    lease = GroundingWorkLease(
        tenant_id="tenant-hr",
        grounding_work_id="work-1",
        evidence_id="e-1",
        attempt_number=1,
        worker_id="worker",
        source_instance_id=f"{source}:company",
        source_grounding_policy_version="v1",
        primary_object_claim=dict(
            claim_kind="source_grounded_primary_object",
            relationship=relationship,
            object_kind="document",
            reference_namespace=namespace,
            reference_value="record-101",
        ),
        captured_primary_reference="record-101",
        arrival_access_assertion={},
        content="profile",
        author_locator=None,
    )
    request = hr_primary_registration_v1(lease)
    assert request.kind is ObjectKind.DOCUMENT
    assert request.source_reference.namespace == namespace
    assert request.source_reference.value == "record-101"
    assert request.tenant_id == "tenant-hr"
    assert request.source_reference.source_instance_id == f"{source}:company"
    assert hr_primary_registration_v1(replace(lease, content="changed")) == request
    with pytest.raises(ValueError, match="primary"):
        hr_primary_registration_v1(replace(lease, captured_primary_reference="another"))


def _native_snapshot(source, generation=1, version=2):
    from fyralis.connectors.runtime import (
        InMemoryRawBroker,
        InMemoryRawObjectStore,
        RawDeliveryV1,
        capture_raw_page_v3,
        deserialize_raw_capture_message_v3,
    )
    from fyralis.ingestion import deserialize_normalized_envelope

    if source == "ashby":
        from tests.connectors.test_ashby_native import (
            NOW,
            RAW,
            VERSIONS,
            AshbyRawNormalizerV1,
            authority,
            capture_command,
            decode_jobs_page,
            position,
        )

        installation = authority(enabled=True).model_copy(
            update={"installation_generation": generation}
        )
        page = decode_jobs_page(installation, position(), RAW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        capture_raw_page_v3(
            capture_command(installation, page, captured_at=NOW),
            page,
            objects=objects,
            broker=broker,
        )
        message = deserialize_raw_capture_message_v3(broker.messages[0])
        delivery = RawDeliveryV1(
            stream_name=message.stream_name, partition=0, offset=0, message=broker.messages[0]
        )
        normalizer = AshbyRawNormalizerV1(
            installation,
            position(),
            producer_versions=VERSIONS.model_copy(
                update={"normalizer_version": f"{source}-envelope-v{version}"}
            ),
        )
    else:
        from tests.connectors.test_hibob_native import (
            VERSIONS,
            HiBobRawNormalizerV1,
            Run,
            authority,
        )

        installation = authority(enabled=True).model_copy(
            update={"installation_generation": generation}
        )
        run = Run(installation)
        run.step()
        checkpoint = run.checkpoints.current
        run.step()
        objects, broker = run.objects, run.broker
        message = deserialize_raw_capture_message_v3(broker.messages[1])
        delivery = RawDeliveryV1(
            stream_name=message.stream_name, partition=0, offset=1, message=broker.messages[1]
        )
        normalizer = HiBobRawNormalizerV1(
            installation,
            checkpoint,
            producer_versions=VERSIONS.model_copy(
                update={"normalizer_version": f"{source}-envelope-v{version}"}
            ),
        )
    result = normalizer(message, objects.read(message.object_key), delivery)
    return installation, deserialize_normalized_envelope(result[0].payload)


@pytest.mark.parametrize("source", ["ashby", "hibob"])
def test_actual_native_snapshot_semantic_gate_and_explicit_correction(source):
    from fyralis.app.hr_source_authority import validate_hr_snapshot_v1
    from fyralis.ingestion import NormalizedEnvelopeV1

    installation, envelope = _native_snapshot(source)
    expected = envelope.root.payload.source_item_key
    assert validate_hr_snapshot_v1(installation, envelope) == expected
    for change in (
        {"source_locator": f"{source}:employee:foreign"},
        {"source_item_key": "foreign"},
        {
            "access_assertion": envelope.root.payload.access_assertion.model_copy(
                update={"required_compartments": frozenset({"foreign"})}
            )
        },
        {
            "attributes": tuple(
                (k, "foreign" if k.endswith("_authority_digest") else v)
                for k, v in envelope.root.payload.attributes
            )
        },
    ):
        mistaken = NormalizedEnvelopeV1(
            envelope.root.model_copy(
                update={"payload": envelope.root.payload.model_copy(update=change)}
            )
        )
        with pytest.raises(PermissionError, match="HR snapshot"):
            validate_hr_snapshot_v1(installation, mistaken)
        assert validate_hr_snapshot_v1(installation, envelope) == expected
    for change in ({"installation_generation": 2}, {"enabled": False}):
        with pytest.raises(PermissionError):
            validate_hr_snapshot_v1(installation.model_copy(update=change), envelope)


def test_hibob_cold_recovery_rejects_foreign_binding_then_accepts_explicit_correction():
    from pydantic import SecretStr

    from fyralis.app.source_connection_lifecycle import SourceSecretReferenceV1
    from fyralis.app.source_onboarding_hibob import HiBobMachineCredentialOperationsV1
    from fyralis.connectors.hibob.native import hibob_reviewed_scope_ids_v1
    from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
    from tests.connectors.test_hibob_native import authority

    selected = authority()
    holder = [selected]
    objects = InMemoryRawObjectStore()
    operations = HiBobMachineCredentialOperationsV1(
        tenant_id=selected.tenant_id,
        source_instance_id=selected.source_instance_id,
        connector_installation_id=selected.connector_installation_id,
        installation_generation=selected.installation_generation,
        native_credential_reference=selected.credential_reference,
        required_compartments=selected.required_compartments,
        resolve_secret=lambda _: SecretStr("not-used"),
        write_disabled=lambda _: None,
        write_enabled=lambda _: None,
        load_disabled=lambda: holder[0],
        objects=objects,
        reader=objects,
        broker=InMemoryRawBroker(),
        run_id="test-cold",
        operator_id="operator",
    )
    values = dict(
        company_id=str(selected.company_id),
        service_user_id=selected.service_user_id,
        company_audience_confirmed="yes",
    )
    args = (
        SourceSecretReferenceV1(secret_id="secret://test"),
        values,
        f"company:{selected.company_id}:service-user:{selected.service_user_id}",
        hibob_reviewed_scope_ids_v1(selected),
        None,
    )
    for change in (
        {"tenant_id": "foreign"},
        {"installation_generation": 9},
        {"credential_reference": "secret-ref:foreign"},
        {"required_compartments": frozenset({"foreign"})},
        {"enabled": True},
    ):
        holder[0] = selected.model_copy(update=change)
        with pytest.raises(ValueError, match="HiBob reviewed disabled"):
            operations.recover(*args)
    holder[0] = selected
    operations.recover(*args)
    with pytest.raises(ValueError, match="HiBob reviewed disabled"):
        operations.recover(args[0], {**values, "company_id": "999"}, *args[2:])


@pytest.mark.parametrize("source", ["ashby", "hibob"])
def test_identical_provider_revision_survives_reviewed_successor(source):
    from fyralis.app.hr_source_authority import _trusted
    from fyralis.ingestion import adapt_bounded_source_snapshot_v1
    from tests.evidence.conftest import source_descriptor

    first_authority, first = _native_snapshot(source, generation=1)
    second_authority, second = _native_snapshot(source, generation=2)
    descriptor = source_descriptor(first_authority.tenant_id, first_authority.source_instance_id)
    descriptor = descriptor.model_copy(
        update={
            "source_type": source,
            "revision_capability": first.root.payload.revision_capability,
        }
    )
    first_adapted = adapt_bounded_source_snapshot_v1(
        first, authority=_trusted(first_authority), active_descriptor=descriptor
    )
    second_adapted = adapt_bounded_source_snapshot_v1(
        second, authority=_trusted(second_authority), active_descriptor=descriptor
    )
    assert first_adapted.candidate.content == second_adapted.candidate.content
    assert first_adapted.candidate.revision_key == second_adapted.candidate.revision_key
    assert first_adapted.candidate_digest == second_adapted.candidate_digest


@pytest.mark.parametrize("source", ["ashby", "hibob"])
def test_historical_v1_retains_its_validated_authority_attribute(source):
    from fyralis.app.hr_source_authority import _trusted
    from fyralis.ingestion import adapt_bounded_source_snapshot_v1
    from tests.evidence.conftest import source_descriptor

    installation, envelope = _native_snapshot(source, version=1)
    descriptor = source_descriptor(
        installation.tenant_id, installation.source_instance_id
    ).model_copy(
        update={
            "source_type": source,
            "revision_capability": envelope.root.payload.revision_capability,
        }
    )
    adapted = adapt_bounded_source_snapshot_v1(
        envelope, authority=_trusted(installation), active_descriptor=descriptor
    )
    assert (
        dict(adapted.candidate.attributes)[f"{source}_authority_digest"]
        == _trusted(installation).authority_digest
    )
