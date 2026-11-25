"""Shared fabricated ERP qualification inputs and native adapter configuration."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from fyralis.connectors.erp_synthetic.acquisition import erp_resource_partition_key_v1
from fyralis.connectors.erp_synthetic.synthetic import SyntheticCorpus
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    RawCaptureCommandV3,
    RawDeliveryV1,
    S3RawObjectStoreConfig,
    capture_raw_page_v3,
)
from fyralis.foundation import SourceInstanceId, TenantId

ROOT = Path(__file__).parents[1] / "connectors/fixtures/erp_synthetic/v1"
NOW = datetime(2026, 11, 25, 1, tzinfo=UTC)


def installation(company="synthetic_company_a"):
    return AcquisitionInstallationV1(
        tenant_id=TenantId(company),
        source_instance_id=SourceInstanceId(f"erp_synthetic:{company}"),
        connector_installation_id=f"fabricated-installation-{company}",
        installation_generation=1,
        source_type="erp_synthetic",
        authority_digest=hashlib.sha256(f"approved:{company}:v1".encode()).hexdigest(),
        credential_reference=f"secret://fabricated/{company}",
        enabled=True,
    )


def register(
    connect,
    companies=("synthetic_company_a", "synthetic_company_b"),
    *,
    profile="semantic",
    now=NOW,
):
    if profile not in {"semantic", "capacity"}:
        raise ValueError("unknown retained synthetic workload")
    state = PostgresAcquisitionState(connect)
    installations = tuple(installation(company) for company in companies)
    for current in installations:
        state.register_installation(current, now=now)
        for resource in ("parties", "products", "invoices", "inventory_movements"):
            for lane in (
                (AcquisitionLaneV1.LIVE, AcquisitionLaneV1.BACKFILL)
                if profile == "capacity"
                else (AcquisitionLaneV1.LIVE,)
            ):
                state.register_resource(
                    AcquisitionResourceV1(
                        tenant_id=current.tenant_id,
                        source_instance_id=current.source_instance_id,
                        connector_installation_id=current.connector_installation_id,
                        installation_generation=1,
                        resource_id=f"{resource}:{lane.value}"
                        if profile == "capacity"
                        else resource,
                        lane=lane,
                        range_start=datetime(2026, 1, 1, tzinfo=UTC)
                        if lane == AcquisitionLaneV1.BACKFILL
                        else None,
                        range_end=datetime(2026, 11, 25, tzinfo=UTC)
                        if lane == AcquisitionLaneV1.BACKFILL
                        else None,
                    ),
                    now=now,
                )
    return installations


def captured_inputs():
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    values = []
    for entry in corpus.entries:
        current = installation(entry["company_id"])
        raw = (ROOT / entry["path"]).read_bytes()
        command = RawCaptureCommandV3(
            tenant_id=current.tenant_id,
            source_instance_id=current.source_instance_id,
            connector_installation_id=current.connector_installation_id,
            installation_generation=1,
            capture_id=entry["capture_id"],
            captured_at=NOW,
            ingress_kind="erp_synthetic_poll",
            resource_kind=entry["resource_kind"],
            resource_id=entry["resource_kind"],
            stream_name="fyralis.v1.raw.erp_synthetic",
        )
        receipt = capture_raw_page_v3(
            command,
            SimpleNamespace(
                installation_generation=1, raw_response=raw, raw_digest=entry["raw_sha256"]
            ),
            objects=objects,
            broker=broker,
            partition_key=erp_resource_partition_key_v1(
                command, lane=AcquisitionLaneV1(entry["lane"])
            ),
        )
        values.append(
            (
                entry,
                RawDeliveryV1(
                    stream_name=command.stream_name,
                    partition=receipt.broker_receipt.partition,
                    offset=receipt.broker_receipt.offset,
                    message=broker.messages[-1],
                ),
            )
        )
    return objects, values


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


def kafka_config():
    return KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="erp-phase2",
        security_protocol="SSL",
        ssl_ca_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CA_LOCATION"],
        ssl_certificate_location=os.environ["FYRALIS_ERP_KAFKA_SSL_CERTIFICATE_LOCATION"],
        ssl_key_location=os.environ["FYRALIS_ERP_KAFKA_SSL_KEY_LOCATION"],
        poll_timeout_seconds=0.1,
    )


def s3_config():
    return S3RawObjectStoreConfig(
        bucket=os.environ["FYRALIS_ERP_RAW_BUCKET"],
        endpoint_url=os.environ["FYRALIS_ERP_S3_ENDPOINT"],
        region="us-east-1",
        retention_class="erp-synthetic",
        max_object_bytes=65536,
        server_side_encryption="aws:kms",
        kms_key_id=os.environ["FYRALIS_ERP_S3_KMS_KEY_ID"],
    )


def canonical_rows(connect):
    """Exact stable canonical content/state fields; exclude generated storage IDs/times."""
    with connect() as connection:
        snapshots = connection.execute(
            "SELECT tenant_id,source_instance_id,source_descriptor_version,source_item_key,revision_key,predecessor_revision_key,revision_order,evidence_kind,content,source_created_at::text,source_updated_at::text,author_locator,source_locator,access_compartments,attributes,stable_payload_digest,historical_no_semantic_route FROM evidence.items ORDER BY tenant_id,source_instance_id,source_item_key,revision_key"
        ).fetchall()
        access = connection.execute(
            "SELECT tenant_id,source_instance_id,scope_kind,reference_namespace,reference_value,authority_version,access_state,required_compartments FROM ingestion.scope_authorization_heads ORDER BY tenant_id,source_instance_id,scope_kind,reference_namespace,reference_value"
        ).fetchall()
        lifecycle = connection.execute(
            "SELECT tenant_id,source_instance_id,source_item_key,authority_version,lifecycle_state,destination_reference_namespace,destination_reference_value FROM ingestion.item_lifecycle_heads ORDER BY tenant_id,source_instance_id,source_item_key"
        ).fetchall()
        primary = connection.execute(
            "SELECT tenant_id,source_instance_id,reference_namespace,reference_value,authority_version,lifecycle_state FROM ingestion.primary_lifecycle_heads ORDER BY tenant_id,source_instance_id,reference_namespace,reference_value"
        ).fetchall()
        installations = connection.execute(
            "SELECT tenant_id,source_instance_id,connector_installation_id,installation_generation,authority_version,active FROM ingestion.installation_authorization_heads ORDER BY tenant_id,source_instance_id"
        ).fetchall()
    return {
        "snapshots": snapshots,
        "access": access,
        "lifecycle": lifecycle,
        "primary": primary,
        "installations": installations,
    }


def canonical_digest(connect):
    return hashlib.sha256(
        json.dumps(
            canonical_rows(connect), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def await_result(operation, *, timeout_seconds=45):
    import time

    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        value = operation()
        if value is not None:
            return value
    raise AssertionError("bounded synthetic pipeline delivery wait exceeded")


def native_workers(connect, installations, objects, publisher, *, group_prefix, clock=lambda: NOW):
    """Context manager over actual shared raw and canonical workers, models disabled."""
    from contextlib import ExitStack, contextmanager
    from types import SimpleNamespace

    from fyralis.app.erp_synthetic_ingestion_capability import (
        erp_synthetic_broker_for_delivery_v1,
        erp_synthetic_evidence_registration_v1,
        erp_synthetic_raw_registration_v1,
    )
    from fyralis.app.evidence_coordinator import (
        EvidenceCoordinatorWorker,
        PostgresPipelineDeliveryStore,
        StaticEvidenceCapabilityRegistry,
    )
    from fyralis.app.raw_normalizer import RawNormalizerWorker, StaticRawNormalizerRegistry
    from fyralis.connectors.runtime import KafkaManualConsumer, KafkaNormalizationBroker

    @contextmanager
    def opened():
        with ExitStack() as stack:
            configuration = kafka_config()
            raw = KafkaManualConsumer(
                configuration,
                topics=("fyralis.v1.raw.erp_synthetic",),
                group_id=group_prefix + "-raw",
            )
            stack.callback(raw.close)
            canonical = KafkaManualConsumer(
                configuration,
                topics=("fyralis.v1.normalized.erp_synthetic", "fyralis.v1.control.erp_synthetic"),
                group_id=group_prefix + "-canonical",
                accepted_stages=("normalized", "control"),
            )
            stack.callback(canonical.close)
            raw_worker = RawNormalizerWorker(
                raw,
                objects,
                KafkaNormalizationBroker(publisher),
                StaticRawNormalizerRegistry((erp_synthetic_raw_registration_v1(),)),
                broker_for_delivery=lambda delivery: erp_synthetic_broker_for_delivery_v1(
                    publisher, delivery, topic_partitions=configuration.topic_partitions
                ),
            )
            canonical_worker = EvidenceCoordinatorWorker(
                canonical,
                StaticEvidenceCapabilityRegistry(
                    (
                        erp_synthetic_evidence_registration_v1(
                            connect, installations, authority_connect=connect, clock=clock
                        ),
                    )
                ),
                PostgresPipelineDeliveryStore(connect, clock=clock),
                "erp-native-phase2",
            )
            yield SimpleNamespace(
                raw_worker=raw_worker,
                canonical_worker=canonical_worker,
                raw_consumer=raw,
                canonical_consumer=canonical,
            )

    return opened()
