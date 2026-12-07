"""Independent native receipt recovery controls; fabricated bytes and no live I/O."""

import hashlib
import uuid
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.connectors.sap_b1 import acquisition
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1, sap_b1_authority_digest
from fyralis.connectors.sap_b1.service_layer import decode_page
from fyralis.connectors.sap_b1.types import SapB1ConfigV1, SapB1CredentialsV1
from fyralis.foundation import SourceInstanceId, TenantId

pytestmark = pytest.mark.postgres
NOW = datetime(2026, 12, 5, 3, tzinfo=UTC)
# Independent control: no fixture producer or implementation serializer supplies these bytes.
RAW = b'{"value":[{"ItemCode":"QA-RECEIPT-ONLY","ItemName":"Independent control","UpdateDate":"2026-12-05"}]}'


@pytest.mark.parametrize("cleanup_required", [False, True])
def test_confirmed_receipt_recovery_needs_no_object_and_retains_pause_correction(
    connection_factory, monkeypatch, cleanup_required
):
    config = SapB1ConfigV1(
        service_root="https://qa.invalid/reverse/b1s/v2", company_db="QA_COMPANY", resource="Items"
    )
    installation = AcquisitionInstallationV1(
        tenant_id=TenantId("tester1-receipt-tenant"),
        source_instance_id=SourceInstanceId("tester1-receipt-source"),
        connector_installation_id="tester1-" + uuid.uuid4().hex,
        installation_generation=1,
        source_type="sap_b1",
        authority_digest=sap_b1_authority_digest(config),
        credential_reference=config.credential_ref,
        enabled=True,
    )
    resource = AcquisitionResourceV1(
        tenant_id=installation.tenant_id,
        source_instance_id=installation.source_instance_id,
        connector_installation_id=installation.connector_installation_id,
        installation_generation=1,
        resource_id="Items:live",
        lane=AcquisitionLaneV1.LIVE,
    )
    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(installation, now=NOW)
    state.register_resource(resource, now=NOW)
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    contacts = []

    def resolve(reference):
        assert reference == config.credential_ref
        contacts.append("credential")
        return SapB1CredentialsV1("QA_COMPANY", "fabricated-reader", "fabricated-only")

    def read(approved, cursor, resolver, context, bounds, *, check_authority):
        assert approved == config and cursor == ""
        check_authority()
        resolver(approved.credential_ref)
        check_authority()
        contacts.append("provider")
        return replace(
            decode_page(approved, RAW, bounds), session_cleanup_required=cleanup_required
        )

    def stop(stage):
        if stage == "receipt_persisted":
            raise RuntimeError("tester1 interrupted after receipt before cursor")

    monkeypatch.setattr(acquisition, "read_page", read)
    executor = SapB1CloudExecutorV1(
        state=state,
        installation=installation,
        config=config,
        resolve_credential=resolve,
        objects=objects,
        reader=objects,
        broker=broker,
        clock=lambda: NOW,
        after_stage=stop,
    )
    with pytest.raises(RuntimeError, match="after receipt before cursor"):
        executor.process_one(resource_id="Items:live")
    assert state.cursor(installation, resource).cursor_version == 0
    with connection_factory() as connection:
        capture_id, status, slot = connection.execute(
            "SELECT a.capture_id,a.status,r.provider_attempts_for_cursor "
            "FROM connector_runtime.raw_capture_attempts a "
            "JOIN connector_runtime.ingestion_resources r USING "
            "(tenant_id,source_instance_id,connector_installation_id,installation_generation,resource_id,lane) "
            "WHERE a.connector_installation_id=%s",
            (installation.connector_installation_id,),
        ).fetchone()
    assert status != "complete" and slot == 1
    persisted = state.capture_attempt(installation, capture_id)
    assert persisted.receipt is not None
    assert persisted.receipt.object_receipt.content_digest == hashlib.sha256(RAW).hexdigest()
    assert persisted.receipt.object_receipt.content_length == len(RAW)
    assert objects.write_count == broker.publish_count == 1
    assert contacts == ["credential", "provider"]

    def forbidden(*args, **kwargs):
        raise AssertionError("confirmed receipt recovery touched external I/O")

    class InaccessibleReader:
        read = staticmethod(forbidden)

    monkeypatch.setattr(acquisition, "read_page", forbidden)
    monkeypatch.setattr(objects, "put_if_absent", forbidden)
    monkeypatch.setattr(broker, "publish_confirmed", forbidden)
    cold = replace(
        executor,
        state=PostgresAcquisitionState(connection_factory),
        resolve_credential=forbidden,
        reader=InaccessibleReader(),
        after_stage=lambda _: None,
    )
    # A durable receipt cannot bypass current native installation authority.
    state.set_paused(
        installation, paused=True, operator_id="tester1", reason="reported access loss", now=NOW
    )
    with pytest.raises(AcquisitionStateConflict):
        cold.process_one(resource_id="Items:live")
    assert state.cursor(installation, resource).cursor_version == 0
    state.set_paused(
        installation,
        paused=False,
        operator_id="tester1",
        reason="explicit access correction",
        now=NOW,
    )
    result = cold.process_one(resource_id="Items:live")
    assert result is not None and result.attempt.status == "complete"
    assert result.attempt.capture_id == capture_id and result.receipt == persisted.receipt
    assert result.cursor.cursor_version == 1 and result.cursor.cycle_complete
    assert objects.write_count == broker.publish_count == 1
    assert contacts == ["credential", "provider"]
    with connection_factory() as connection:
        slot, paused = connection.execute(
            "SELECT r.provider_attempts_for_cursor,i.paused "
            "FROM connector_runtime.ingestion_resources r "
            "JOIN connector_runtime.ingestion_installations i USING "
            "(tenant_id,source_instance_id,connector_installation_id) "
            "WHERE r.connector_installation_id=%s",
            (installation.connector_installation_id,),
        ).fetchone()
    assert slot == 0 and paused == cleanup_required
    if cleanup_required:
        with pytest.raises(AcquisitionStateConflict):
            cold.process_one(resource_id="Items:live")
        state.set_paused(
            installation,
            paused=False,
            operator_id="tester1",
            reason="external session cleaned",
            now=NOW,
        )
    assert cold.process_one(resource_id="Items:live") is None
    assert state.capture_attempt(installation, capture_id).receipt == persisted.receipt
