import hashlib
import json
from collections import Counter

import pytest

from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    NormalizationDeliveryError,
    RawDeliveryV1,
    deliver_raw_message_v1,
    deserialize_raw_capture_message,
)
from fyralis.ingestion import deserialize_normalized_envelope
from tests.support.erp_synthetic import QueueConsumer, captured_inputs


def test_complete_semantic_corpus_is_strict_deterministic_and_credential_free(monkeypatch):
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
    objects, inputs = captured_inputs()
    counts = Counter()
    for entry, delivery in inputs:
        baseline = []
        for _ in range(2):
            broker, consumer = InMemoryNormalizationBroker(), QueueConsumer([])
            result = deliver_raw_message_v1(
                delivery,
                objects=objects,
                broker=broker,
                offsets=consumer,
                normalizer=normalize_erp_synthetic_raw_page_v1,
            )
            assert len(result.publish_receipts) == 1 and len(consumer.commits) == 1
            output = broker.messages[0]
            baseline.append((output, result))
        assert baseline[0] == baseline[1]
        output = baseline[0][0]
        expected = entry["expected_outcomes"][0]
        if expected["kind"] == "dlq":
            assert output.kind.value == "dlq"
            assert json.loads(output.payload)["reason"] == expected["reason"]
        elif expected["kind"] == "control":
            assert (
                output.kind.value == "control"
                and json.loads(output.payload)["reason"] == "empty_page"
            )
        else:
            envelope = deserialize_normalized_envelope(output.payload)
            assert envelope.record_kind.value == expected["kind"]
            raw = deserialize_raw_capture_message(delivery.message)
            assert envelope.raw_lineage.raw_content_digest == entry["raw_sha256"]
            assert envelope.raw_lineage.raw_object_key == raw.object_key
            assert (
                envelope.raw_lineage.offset == delivery.offset
                and envelope.raw_lineage.partition == delivery.partition
            )
            assert envelope.producer_versions.model_dump() == {
                "connector_version": "erp-synthetic-capture-v1",
                "parser_version": "erp-synthetic-page-v1",
                "normalizer_version": "erp-synthetic-normalizer-v1",
            }
            assert envelope.normalized_at == raw.captured_at
            payload = envelope.root.payload
            if expected["kind"] == "evidence_snapshot":
                assert payload.source_item_key == expected["semantic_item_key"]
                assert payload.revision_key == expected["revision_key"]
                content = json.loads(payload.content)
                assert {k: v for k, v in content.items() if k != "record_id"} == expected[
                    "expected_resource_fields"
                ]
            elif expected["kind"] == "access_transition":
                assert payload.scope_reference_value == expected["semantic_item_key"]
                assert payload.access_state == expected["access_state"]
            else:
                assert payload.source_item_key == expected["semantic_item_key"]
                assert payload.transition_kind == expected["transition_kind"]
        counts[expected["kind"]] += 1
    assert counts == {
        "evidence_snapshot": 18,
        "access_transition": 2,
        "item_lifecycle_transition": 4,
        "control": 2,
        "dlq": 2,
    }


def test_publication_failure_never_commits_and_explicit_retry_completes():
    objects, inputs = captured_inputs()
    _, delivery = inputs[0]
    consumer = QueueConsumer([])
    broker = InMemoryNormalizationBroker(fail_publishes=True)
    with pytest.raises(NormalizationDeliveryError):
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=broker,
            offsets=consumer,
            normalizer=normalize_erp_synthetic_raw_page_v1,
        )
    assert not consumer.commits
    broker.fail_publishes = False
    assert (
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=broker,
            offsets=consumer,
            normalizer=normalize_erp_synthetic_raw_page_v1,
        ).outcome
        == "normalized"
    )
    assert len(consumer.commits) == 1


@pytest.mark.parametrize(
    "mutation", ["foreign_company", "extra_field", "duplicate_key", "wrong_record_shape"]
)
def test_invalid_source_records_reach_dlq_without_snapshot(mutation):
    objects, inputs = captured_inputs()
    _, delivery = next((e, d) for e, d in inputs if e["resource_kind"] == "parties")
    raw_message = deserialize_raw_capture_message(delivery.message)
    original = objects.read(raw_message.object_key)
    value = json.loads(original)
    if mutation == "foreign_company":
        value["company_id"] = "synthetic_company_b"
    elif mutation == "extra_field":
        value["records"][0]["unexpected"] = True
    elif mutation == "wrong_record_shape":
        value["records"][0]["party_name"] = 7
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    if mutation == "duplicate_key":
        raw = raw.replace(b"{", b'{"company_id":"synthetic_company_a",', 1)
    objects._objects[raw_message.object_key] = raw
    message = raw_message.model_copy(
        update={
            "object_content_digest": hashlib.sha256(raw).hexdigest(),
            "object_content_length": len(raw),
        }
    )
    delivery = RawDeliveryV1(
        stream_name=delivery.stream_name,
        partition=delivery.partition,
        offset=delivery.offset,
        message=json.dumps(
            message.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode(),
    )
    broker, consumer = InMemoryNormalizationBroker(), QueueConsumer([])
    result = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=consumer,
        normalizer=normalize_erp_synthetic_raw_page_v1,
    )
    assert result.outcome == "dlq" and len(broker.messages) == 1 and len(consumer.commits) == 1


def test_fresh_process_replay_without_provider_credentials_is_byte_identical():
    import os
    import subprocess
    import sys

    script = """
import hashlib,json,socket
from tests.support.erp_synthetic import captured_inputs,QueueConsumer
from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.runtime import InMemoryNormalizationBroker,deliver_raw_message_v1
socket.create_connection=lambda *a,**k: (_ for _ in ()).throw(AssertionError("replay cannot use network"))
objects,inputs=captured_inputs();values=[]
for entry,delivery in inputs:
 broker=InMemoryNormalizationBroker()
 deliver_raw_message_v1(delivery,objects=objects,broker=broker,offsets=QueueConsumer([]),normalizer=normalize_erp_synthetic_raw_page_v1)
 values.extend((o.stream_name,o.kind.value,o.message_key,hashlib.sha256(o.payload).hexdigest()) for o in broker.messages)
print(json.dumps(values,separators=(",",":")))
"""
    results = []
    for seed in ("1", "99"):
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("AWS_", "FYRALIS_ERP_"))
        }
        environment["PYTHONHASHSEED"] = seed
        result = subprocess.run(
            [sys.executable, "-c", script],
            env=environment,
            capture_output=True,
            text=True,
            check=True,
            timeout=20,
        )
        results.append(result.stdout)
    assert results[0] == results[1]
    assert len(json.loads(results[0])) == 28


def test_resource_affinity_is_stable_across_captures_and_scoped_without_identity_changes():
    from fyralis.connectors.erp_synthetic.acquisition import erp_resource_partition_key_v1
    from fyralis.connectors.runtime import AcquisitionLaneV1, RawCaptureCommandV3
    from fyralis.connectors.runtime.types import raw_capture_identity_digest_v3

    _, inputs = captured_inputs()
    groups = {}
    identities = set()
    partitions = set()
    for entry, delivery in inputs:
        raw = deserialize_raw_capture_message(delivery.message)
        command = RawCaptureCommandV3.model_validate(
            raw.model_dump(include=set(RawCaptureCommandV3.model_fields))
        )
        affinity = erp_resource_partition_key_v1(command, lane=AcquisitionLaneV1.LIVE)
        group = (entry["company_id"], entry["resource_kind"])
        assert groups.setdefault(group, affinity) == affinity
        partitions.add(int(affinity, 16) % 3)
        identities.add(raw_capture_identity_digest_v3(command))
    assert len(identities) == 28 and len(partitions) > 1
    base = affinity
    for field, value in [
        ("tenant_id", "distinct-tenant"),
        ("source_instance_id", "erp_synthetic:other"),
        ("connector_installation_id", "different-installation"),
        ("installation_generation", 2),
        ("resource_kind", "other_resource"),
        ("resource_id", "other_resource:live"),
    ]:
        changed = command.model_copy(update={field: value})
        assert erp_resource_partition_key_v1(changed, lane=AcquisitionLaneV1.LIVE) != base
    assert erp_resource_partition_key_v1(command, lane=AcquisitionLaneV1.BACKFILL) != base


def test_delivery_bound_broker_preserves_all_corpus_wires_keys_and_partitions():
    from fyralis.app.erp_synthetic_ingestion_capability import (
        erp_synthetic_broker_for_delivery_v1,
        erp_synthetic_raw_registration_v1,
    )
    from fyralis.app.raw_normalizer import RawNormalizerWorker, StaticRawNormalizerRegistry
    from fyralis.connectors.runtime import KafkaConfirmedPublisher
    from tests.connectors.test_kafka_runtime import FakeProducer, _config

    objects, inputs = captured_inputs()
    client = FakeProducer()
    publisher = KafkaConfirmedPublisher(_config(), producer=client)
    kinds = set()
    for index, (_, original) in enumerate(inputs):
        delivery = original.model_copy(update={"partition": index % 3})
        baseline = InMemoryNormalizationBroker()
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=baseline,
            offsets=QueueConsumer([]),
            normalizer=normalize_erp_synthetic_raw_page_v1,
        )
        consumer = QueueConsumer([delivery])
        worker = RawNormalizerWorker(
            consumer,
            objects,
            InMemoryNormalizationBroker(fail_publishes=True),
            StaticRawNormalizerRegistry((erp_synthetic_raw_registration_v1(),)),
            broker_for_delivery=lambda current: erp_synthetic_broker_for_delivery_v1(
                publisher, current, topic_partitions=3
            ),
        )
        receipt = worker.process_one()
        assert receipt is not None and len(consumer.commits) == 1
        expected = baseline.messages[0]
        request = client.requests[-1]
        assert request["key"] == expected.message_key.encode("ascii")
        assert request["value"] == expected.payload and request["topic"] == expected.stream_name
        assert request["partition"] == receipt.publish_receipts[0].partition == delivery.partition
        kinds.add(expected.kind.value)
    assert kinds == {"normalized_envelope", "control", "dlq"}


def test_bound_publication_failure_does_not_commit_and_explicit_retry_preserves_identity():
    from fyralis.app.erp_synthetic_ingestion_capability import erp_synthetic_broker_for_delivery_v1
    from fyralis.connectors.runtime import KafkaConfirmedPublisher
    from tests.connectors.test_kafka_runtime import FakeProducer, _config

    objects, inputs = captured_inputs()
    delivery = inputs[0][1].model_copy(update={"partition": 2})
    client = FakeProducer()
    client.failure = RuntimeError("private-publication-sentinel")
    publisher = KafkaConfirmedPublisher(_config(), producer=client)
    broker = erp_synthetic_broker_for_delivery_v1(publisher, delivery, topic_partitions=3)
    offsets = QueueConsumer([])
    with pytest.raises(NormalizationDeliveryError):
        deliver_raw_message_v1(
            delivery,
            objects=objects,
            broker=broker,
            offsets=offsets,
            normalizer=normalize_erp_synthetic_raw_page_v1,
        )
    assert not offsets.commits
    rejected = client.requests[-1]
    client.failure = None
    result = deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=normalize_erp_synthetic_raw_page_v1,
    )
    assert result.publish_receipts[0].partition == 2 and len(offsets.commits) == 1
    assert client.requests[-1]["key"] == rejected["key"]
    assert client.requests[-1]["value"] == rejected["value"]


def test_explicit_redrive_binds_dlq_normalized_and_audit_without_raw_recommit():
    from fyralis.app.erp_synthetic_ingestion_capability import erp_synthetic_broker_for_delivery_v1
    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        deserialize_normalization_dlq_v1,
        redrive_raw_message_v1,
    )
    from tests.connectors.test_kafka_runtime import FakeProducer, _config

    objects, inputs = captured_inputs()
    delivery = inputs[0][1].model_copy(update={"partition": 2})
    client = FakeProducer()
    publisher = KafkaConfirmedPublisher(_config(), producer=client)
    broker = erp_synthetic_broker_for_delivery_v1(publisher, delivery, topic_partitions=3)
    offsets = QueueConsumer([])
    deliver_raw_message_v1(
        delivery,
        objects=objects,
        broker=broker,
        offsets=offsets,
        normalizer=lambda *_: (),
    )
    prior = deserialize_normalization_dlq_v1(client.requests[-1]["value"])
    result = redrive_raw_message_v1(
        delivery,
        prior=prior,
        expected_attempt_generation=1,
        operator_id="fabricated-operator",
        operator_reason="correct adapter registration",
        max_attempt_generations=3,
        objects=objects,
        broker=broker,
        normalizer=normalize_erp_synthetic_raw_page_v1,
    )
    assert result.outcome == "resolved" and len(offsets.commits) == 1
    assert len(client.requests) == 3
    assert {request["partition"] for request in client.requests} == {2}
    assert len({request["key"] for request in client.requests}) == 3
    raw = deserialize_raw_capture_message(delivery.message)
    baseline = normalize_erp_synthetic_raw_page_v1(raw, objects.read(raw.object_key), delivery)[0]
    assert client.requests[1]["value"] == baseline.payload
    assert client.requests[1]["key"] == baseline.message_key.encode("ascii")
    assert (
        json.loads(client.requests[2]["value"])["schema_version"]
        == "normalization-redrive-audit-v1"
    )


@pytest.mark.parametrize(
    "stream,partition,count",
    [
        ("fyralis.v1.raw.jira", 0, 3),
        ("fyralis.v1.raw.erp_synthetic", 3, 3),
        ("fyralis.v1.raw.erp_synthetic", 0, 0),
    ],
)
def test_delivery_broker_rejects_foreign_topic_or_out_of_range_partition(stream, partition, count):
    from fyralis.app.erp_synthetic_ingestion_capability import erp_synthetic_broker_for_delivery_v1
    from fyralis.connectors.runtime import KafkaConfirmedPublisher
    from tests.connectors.test_kafka_runtime import FakeProducer, _config

    _, inputs = captured_inputs()
    delivery = inputs[0][1].model_copy(update={"stream_name": stream, "partition": partition})
    producer = FakeProducer()
    with pytest.raises(ValueError, match="partition scope"):
        erp_synthetic_broker_for_delivery_v1(
            KafkaConfirmedPublisher(_config(), producer=producer),
            delivery,
            topic_partitions=count,
        )
    assert not producer.requests
