"""Fabricated SAP inputs through existing native workers; no live provider calls."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.app.raw_normalizer import RawNormalizerWorker, StaticRawNormalizerRegistry
from fyralis.app.sap_b1_ingestion_capability import (
    sap_b1_evidence_registration_v1,
    sap_b1_raw_registration_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawDeliveryV1,
    capture_raw_page_v3,
)
from fyralis.connectors.sap_b1.acquisition import sap_b1_authority_digest
from fyralis.connectors.sap_b1.types import SapB1ConfigV1
from fyralis.foundation import SourceInstanceId, TenantId
from tests.support.sap_b1_simulator import COMPANIES, fixture_records

NOW = datetime(2026, 11, 26, 1, tzinfo=UTC)
TENANT = "sap-fixture-tenant"
SOURCE_ID = "sap-fixture-source-a"
SECOND_SOURCE_ID = "sap-fixture-source-b"
RESOURCES = ("Items", "BusinessPartners")


class QueueConsumer:
    def __init__(self, deliveries):
        self.deliveries = list(deliveries)
        self.commits = []

    def poll(self):
        return self.deliveries.pop(0) if self.deliveries else None

    def commit(self, receipt):
        self.commits.append(receipt)

    def commit_durable(self, receipt):
        self.commits.append(receipt)


def config(resource="Items"):
    return SapB1ConfigV1(
        service_root="https://fabricated.invalid/proxy/b1s/v1",
        company_db=COMPANIES[0],
        resource=resource,
    )


def installation(
    *, source_id=SOURCE_ID, tenant=TENANT, installation_id="fabricated-sap-installation"
):
    approved = config()
    current = AcquisitionInstallationV1(
        tenant_id=TenantId(tenant),
        source_instance_id=SourceInstanceId(source_id),
        connector_installation_id=installation_id,
        installation_generation=1,
        source_type="sap_b1",
        authority_digest=sap_b1_authority_digest(approved),
        credential_reference=approved.credential_ref,
        enabled=True,
    )
    return current


def register(connect, *, current=None):
    current = installation() if current is None else current
    state = PostgresAcquisitionState(connect)
    state.register_installation(current, now=NOW)
    for resource in RESOURCES:
        state.register_resource(
            AcquisitionResourceV1(
                tenant_id=current.tenant_id,
                source_instance_id=current.source_instance_id,
                connector_installation_id=current.connector_installation_id,
                installation_generation=1,
                resource_id=resource,
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=NOW,
        )
    return (current,)


def capture_command(current, resource):
    return RawCaptureCommandV3(
        tenant_id=current.tenant_id,
        source_instance_id=current.source_instance_id,
        connector_installation_id=current.connector_installation_id,
        installation_generation=1,
        capture_id=hashlib.sha256(
            ("sap-native:" + str(current.source_instance_id) + ":" + resource).encode()
        ).hexdigest()[:32],
        captured_at=NOW,
        ingress_kind="sap_b1_poll",
        resource_kind=resource.lower(),
        resource_id=resource,
        stream_name="fyralis.v1.raw.sap_b1",
    )


def prepare_canonical_fixture(connect, *, resources=("Items",), current=None):
    """Native custody/normalization/canonical owners, with in-memory transports only."""
    installations = register(connect, current=current)
    current = installations[0]
    objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    raw_deliveries = []
    for resource in resources:
        # Independent fabricated protocol input, deliberately one source record.
        raw = json.dumps(
            {"value": [fixture_records(COMPANIES[0], resource)[0]]},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode()
        command = capture_command(current, resource)
        receipt = capture_raw_page_v3(
            command,
            SimpleNamespace(
                installation_generation=1,
                raw_response=raw,
                raw_digest=hashlib.sha256(raw).hexdigest(),
            ),
            objects=objects,
            broker=raw_broker,
        )
        raw_deliveries.append(
            RawDeliveryV1(
                stream_name=command.stream_name,
                partition=receipt.broker_receipt.partition,
                offset=receipt.broker_receipt.offset,
                message=raw_broker.messages[-1],
            )
        )
    normalized = InMemoryNormalizationBroker()
    raw_consumer = QueueConsumer(raw_deliveries)
    bindings = {
        (str(current.tenant_id), str(current.source_instance_id)): tuple(
            config(r) for r in resources
        )
    }
    raw_worker = RawNormalizerWorker(
        raw_consumer,
        objects,
        normalized,
        StaticRawNormalizerRegistry((sap_b1_raw_registration_v1(bindings),)),
    )
    raw_receipts = raw_worker.run_bounded(max_messages=len(raw_deliveries))
    assert len(raw_receipts) == len(resources) == len(raw_consumer.commits)
    assert len(normalized.messages) == len(resources)
    assert all(message.kind.value != "dlq" for message in normalized.messages)
    consumer = QueueConsumer(
        [
            RawDeliveryV1(
                stream_name=message.stream_name, partition=0, offset=i, message=message.payload
            )
            for i, message in enumerate(normalized.messages)
        ]
    )
    worker = EvidenceCoordinatorWorker(
        consumer,
        StaticEvidenceCapabilityRegistry(
            (
                sap_b1_evidence_registration_v1(
                    connect, installations, authority_connect=connect, clock=lambda: NOW
                ),
            )
        ),
        PostgresPipelineDeliveryStore(connect, clock=lambda: NOW),
        "sap-native-pg-fixture",
    )
    return installations, worker, consumer


def canonical_fixture(connect, *, resources=("Items",), current=None):
    installations, worker, consumer = prepare_canonical_fixture(
        connect, resources=resources, current=current
    )
    outcomes = worker.run_bounded(max_messages=len(resources))
    assert [outcome.outcome for outcome in outcomes] == ["EVIDENCE_STORED_PENDING_GROUNDING"] * len(
        resources
    )
    assert len(consumer.commits) == len(resources)
    return installations, outcomes, consumer
