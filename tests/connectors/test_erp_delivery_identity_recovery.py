"""Controlled delivery identity rejection and native custody/canonical recovery."""

from __future__ import annotations

import hashlib
import json
import os
import ssl
from pathlib import Path

import pytest

from fyralis.connectors.erp_synthetic import (
    ErpCloudExecutorV1,
    SyntheticCorpus,
    SyntheticErpService,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    KafkaAdapterError,
    KafkaConfirmedPublisher,
    PostgresAcquisitionState,
    S3RawObjectStore,
    provision_ingestion_topics_v1,
    raw_object_key_v3,
)
from tests.support.erp_synthetic import (
    NOW,
    ROOT,
    await_result,
    canonical_rows,
    kafka_config,
    native_workers,
    register,
    s3_config,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("FYRALIS_ERP_KAFKA_BOOTSTRAP_SERVERS"),
    reason="owned encrypted native ERP infrastructure required",
)


class WrongKeyDelivery:
    """Alter callback identity only, after the real broker accepted original bytes."""

    def __init__(self, message):
        self.message = message

    def key(self):
        return b"0" * 64

    def __getattr__(self, name):
        return getattr(self.message, name)


class ControlledDeliveryFault:
    def __init__(self, producer):
        self.producer = producer
        self.enabled = True
        self.actual_deliveries = []

    def produce(self, **arguments):
        delivered = arguments["on_delivery"]

        def callback(error, message):
            if error is None and message.topic() == "fyralis.v1.raw.erp_synthetic":
                self.actual_deliveries.append(
                    {
                        "stream_name": message.topic(),
                        "partition": message.partition(),
                        "offset": message.offset(),
                        "message_key": message.key().decode("ascii"),
                        "message_digest": hashlib.sha256(arguments["value"]).hexdigest(),
                    }
                )
            delivered(error, WrongKeyDelivery(message) if self.enabled else message)

        self.producer.produce(**{**arguments, "on_delivery": callback})

    def __getattr__(self, name):
        return getattr(self.producer, name)


def test_native_delivery_identity_rejection_then_object_recovery_and_canonical_convergence(
    connection_factory, tmp_path
):
    config = kafka_config()
    provision_ingestion_topics_v1(config)
    installations = register(connection_factory, companies=("synthetic_company_a",))
    current = installations[0]
    state = PostgresAcquisitionState(connection_factory)
    corpus = SyntheticCorpus(ROOT / "semantic.manifest.json")
    before = corpus.initial_cursor("synthetic_company_a", "parties", "live")
    entry = corpus.entry("synthetic_company_a", "parties", "live", before)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(
        os.environ["FYRALIS_ERP_TLS_SERVER_CERTIFICATE"], os.environ["FYRALIS_ERP_TLS_SERVER_KEY"]
    )
    proof = {"schema_version": "erp-delivery-identity-recovery-v1", "status": "open"}
    try:
        with (
            S3RawObjectStore(s3_config()) as objects,
            SyntheticErpService(corpus, ssl_context=context) as service,
        ):
            publisher = KafkaConfirmedPublisher(config)
            fault = ControlledDeliveryFault(publisher._producer)
            publisher._producer = fault
            try:
                publisher.check_ready(topics=("fyralis.v1.raw.erp_synthetic",))
                objects.check_ready()
                executor = ErpCloudExecutorV1(
                    state,
                    current,
                    "synthetic_company_a",
                    "parties",
                    service.endpoint,
                    corpus,
                    lambda: "fabricated-synthetic_company_a",
                    objects,
                    objects,
                    publisher,
                    lambda: NOW,
                    provider_ssl_context=ssl.create_default_context(
                        cafile=os.environ["FYRALIS_ERP_TLS_CA"]
                    ),
                )
                with pytest.raises(
                    KafkaAdapterError, match="metadata does not match the request"
                ) as rejected:
                    executor.process_one()
                assert "key_matches=False" in str(rejected.value)
                resource = state.registered_resource(
                    current, resource_id="parties", lane=AcquisitionLaneV1.LIVE
                )
                attempt = state.capture_attempt(current, entry["capture_id"])
                assert attempt.status == "prepared" and attempt.receipt is None
                assert state.cursor(current, resource).cursor_version == 0
                command = state.capture_command(current, entry["capture_id"])
                key = raw_object_key_v3(command)
                raw = objects.read_verified(
                    key,
                    expected_digest=entry["raw_sha256"],
                    expected_length=len((ROOT / entry["path"]).read_bytes()),
                )
                head_before = objects._client.head_object(Bucket=s3_config().bucket, Key=key)
                assert len(fault.actual_deliveries) == 1 and service.reads == 1
                proof.update(
                    rejection=str(rejected.value),
                    rejected_cursor_version=0,
                    prepared_without_custody_ack=True,
                )
                # Explicit correction changes only the callback fault. Original executor,
                # capture command, object, provider and native owners remain unchanged.
                fault.enabled = False
                recovered = executor.process_one()
                assert recovered is not None and recovered.cursor.cursor_version == 1
                assert service.reads == 1 and len(fault.actual_deliveries) == 2
                assert objects.read(key) == raw
                head_after = objects._client.head_object(Bucket=s3_config().bucket, Key=key)
                assert head_before["VersionId"] == head_after["VersionId"]
                assert head_before["ETag"] == head_after["ETag"]
                assert state.capture_command(current, entry["capture_id"]) == command
                assert (
                    recovered.receipt.broker_receipt.offset == fault.actual_deliveries[1]["offset"]
                )
                proof.update(
                    capture_id=command.capture_id,
                    object_key=key,
                    object_sha256=hashlib.sha256(raw).hexdigest(),
                    object_length=len(raw),
                    object_version_unchanged=True,
                    encryption=head_after["ServerSideEncryption"],
                    provider_reads=service.reads,
                    recovered_cursor_version=recovered.cursor.cursor_version,
                    raw_publications=fault.actual_deliveries,
                )
                normalized = []
                durable = []
                with native_workers(
                    connection_factory,
                    installations,
                    objects,
                    publisher,
                    group_prefix="erp-delivery-identity-recovery",
                ) as pipeline:
                    for _ in range(2):
                        normalized.append(await_result(pipeline.raw_worker.process_one))
                        durable.append(await_result(pipeline.canonical_worker.process_one))
                rows = canonical_rows(connection_factory)
                assert len(rows["snapshots"]) == 1
                assert len({row[3] for row in rows["snapshots"]}) == 1
                assert len(normalized) == len(durable) == 2
                assert all(len(item.publish_receipts) == 1 for item in normalized)
                assert {item.raw_message_digest for item in normalized} == {
                    item["message_digest"] for item in fault.actual_deliveries
                }
                proof.update(
                    status="passed",
                    capture_id=command.capture_id,
                    object_key=key,
                    object_sha256=hashlib.sha256(raw).hexdigest(),
                    object_length=len(raw),
                    object_version_unchanged=True,
                    encryption=head_after["ServerSideEncryption"],
                    provider_reads=service.reads,
                    recovered_cursor_version=recovered.cursor.cursor_version,
                    raw_publications=fault.actual_deliveries,
                    normalized_receipts=[item.model_dump(mode="json") for item in normalized],
                    durable_receipts=[item.model_dump(mode="json") for item in durable],
                    canonical_snapshot_items=1,
                    canonical_snapshot_revisions=1,
                )
            finally:
                publisher.close()
    finally:
        path = Path(
            os.environ.get(
                "FYRALIS_ERP_DELIVERY_IDENTITY_PROOF_RECEIPT",
                str(tmp_path / "identity-recovery.json"),
            )
        )
        path.write_text(json.dumps(proof, sort_keys=True, indent=2) + "\n")
