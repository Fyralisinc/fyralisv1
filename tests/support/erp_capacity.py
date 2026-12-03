"""Exact workload accounting through native ERP normalization and canonical owners."""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from confluent_kafka import KafkaError, KafkaException, TopicPartition

from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.erp_synthetic.operability import (
    CaptureExpectationV1,
    ErpOperationalObserverV1,
    reconcile_v1,
    resource_health_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    InMemoryNormalizationBroker,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deliver_raw_message_v1,
)
from fyralis.connectors.runtime.types import raw_broker_message_bytes_v3
from tests.support.erp_synthetic import (
    ROOT,
    QueueConsumer,
    await_result,
    canonical_digest,
    native_workers,
)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


class CustodyIoObserver:
    """Time the existing object and confirmed-publication owners without changing calls."""

    def __init__(self, objects, publisher):
        self.objects = objects
        self.publisher = publisher
        self.spans = []

    def put_if_absent(self, key, content, content_digest):
        started = time.monotonic()
        result = self.objects.put_if_absent(key, content, content_digest)
        self.spans.append(
            {
                "kind": "native_object_put_head",
                "object_key": key,
                "started_monotonic": started,
                "finished_monotonic": time.monotonic(),
            }
        )
        return result

    def publish_confirmed(self, **arguments):
        started = time.monotonic()
        result = self.publisher.publish_confirmed(**arguments)
        self.spans.append(
            {
                "kind": "native_confirmed_raw_publication",
                "message_key": arguments["message_key"],
                "started_monotonic": started,
                "finished_monotonic": time.monotonic(),
            }
        )
        return result


def retained_captures(connect, installations, profile):
    state = PostgresAcquisitionState(connect)
    manifest = json.loads((ROOT / f"{profile}.manifest.json").read_bytes())
    by_company = {str(item.tenant_id): item for item in installations}
    captures = []
    for entry in manifest["entries"]:
        current = by_company[entry["company_id"]]
        resource_id = (
            f"{entry['resource_kind']}:{entry['lane']}"
            if profile == "capacity"
            else entry["resource_kind"]
        )
        attempt = state.capture_attempt(current, entry["capture_id"])
        resource = state.registered_resource(current, resource_id=resource_id, lane=attempt.lane)
        assert attempt.status == "complete" and attempt.receipt is not None
        assert attempt.page_digest == entry["raw_sha256"]
        captures.append(
            AcquisitionCaptureResultV1(
                attempt=attempt, receipt=attempt.receipt, cursor=state.cursor(current, resource)
            )
        )
    return tuple(captures)


class RecordedConsumer:
    """Observe actual native commits; never replace their matching-receipt checks."""

    def __init__(self, consumer, initial=()):
        self.consumer = consumer
        self.initial = list(initial)
        self.commits = []
        self.last_delivery = None

    def poll(self):
        delivery = self.initial.pop(0) if self.initial else self.consumer.poll()
        if delivery is not None:
            self.last_delivery = delivery
        return delivery

    def retry_uncommitted(self, delivery):
        return self.consumer.retry_uncommitted(delivery)

    def commit(self, receipt):
        self.consumer.commit(receipt)
        self.commits.append(receipt)

    def commit_durable(self, receipt):
        self.consumer.commit_durable(receipt)
        self.commits.append(receipt)


def prime_recorded_consumer(consumer):
    """Join via the native poll owner; preserve the first pending delivery exactly once."""
    started = time.monotonic()
    first = await_result(consumer.poll)
    return RecordedConsumer(consumer, (first,)), time.monotonic() - started


def positions(consumer, topics):
    rows = []
    for topic in topics:
        for partition in range(3):
            position = TopicPartition(topic, partition)
            low, high = consumer._consumer.get_watermark_offsets(position, timeout=5)
            observation_started = time.monotonic()
            coordinator_errors = []
            deadline = observation_started + 5
            for observation_attempt in range(3):
                try:
                    committed = consumer._consumer.committed(
                        [position], timeout=max(0.01, deadline - time.monotonic())
                    )[0].offset
                    break
                except KafkaException as error:
                    code = error.args[0].code()
                    if (
                        code
                        not in {
                            KafkaError.NOT_COORDINATOR,
                            KafkaError.COORDINATOR_NOT_AVAILABLE,
                            KafkaError.COORDINATOR_LOAD_IN_PROGRESS,
                            KafkaError._WAIT_COORD,
                        }
                        or observation_attempt == 2
                        or time.monotonic() >= deadline
                    ):
                        raise
                    coordinator_errors.append(code)
                    time.sleep(min(0.05, max(0, deadline - time.monotonic())))
            assert low == 0
            rows.append(
                {
                    "topic": topic,
                    "partition": partition,
                    "high": high,
                    "committed": committed,
                    "coordinator_observation_retries": len(coordinator_errors),
                    "coordinator_observation_error_codes": coordinator_errors,
                    "coordinator_observation_seconds": time.monotonic() - observation_started,
                }
            )
    return rows


@contextmanager
def canonical_failure_evidence(
    connect, canonical, *, profile, capture_id, raw_partition, raw_offset, raw_delivery_order
):
    """Retain metadata before fixture cleanup; diagnostics must never replace the native error."""
    try:
        yield
    except Exception as error:
        failure = {
            "schema_version": "erp-native-profile-failure-v1",
            "profile": profile,
            "exception_type": type(error).__name__,
            "raw_capture_id": capture_id,
            "raw_partition": raw_partition,
            "raw_offset": raw_offset,
            "raw_delivery_order": raw_delivery_order,
        }
        try:
            from fyralis.ingestion import deserialize_normalized_envelope

            delivery = canonical.last_delivery
            envelope = deserialize_normalized_envelope(delivery.message).root
            payload = envelope.payload
            item = getattr(payload, "source_item_key", None) or getattr(
                payload, "scope_reference_value", None
            )
            authority = envelope.authority_assertion
            failure.update(
                raw_capture_id=envelope.raw_lineage.delivery_id,
                raw_partition=envelope.raw_lineage.partition,
                raw_offset=envelope.raw_lineage.offset,
                record_kind=envelope.record_kind.value,
                item_identity_sha256=hashlib.sha256(item.encode()).hexdigest(),
                proposed_version=getattr(payload, "revision_order", None)
                or getattr(payload, "authority_version", None),
                normalized_topic=delivery.stream_name,
                normalized_partition=delivery.partition,
                normalized_offset=delivery.offset,
                normalized_digest=hashlib.sha256(delivery.message).hexdigest(),
                raw_lineage=envelope.raw_lineage.model_dump(mode="json"),
            )
            with connect() as connection:
                failure["current_item_lifecycle_head"] = connection.execute(
                    "SELECT authority_version,lifecycle_state,payload_digest FROM ingestion.item_lifecycle_heads WHERE tenant_id=%s AND source_instance_id=%s AND source_item_key=%s",
                    (
                        str(authority.tenant_id),
                        str(authority.source_instance_id),
                        item,
                    ),
                ).fetchone()
                failure["current_item_access_head"] = connection.execute(
                    "SELECT authority_version,access_state,payload_digest FROM ingestion.scope_authorization_heads WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind='item' AND reference_namespace='source.item.key' AND reference_value=%s",
                    (
                        str(authority.tenant_id),
                        str(authority.source_instance_id),
                        item,
                    ),
                ).fetchone()
        except Exception as diagnostic_error:
            failure["diagnostic_error_type"] = type(diagnostic_error).__name__
        try:
            path = os.environ.get("FYRALIS_ERP_PROFILE_PROOF_RECEIPT")
            if path:
                with Path(path + ".failure.json").open("x") as stream:
                    json.dump(failure, stream, sort_keys=True, indent=2)
                    stream.write("\n")
        except Exception:
            # Existing evidence is immutable; filesystem failures must not mask the fault.
            pass
        raise


def complete_native_workload(
    connect, installations, captures, objects, publisher, *, profile, group, leases_by_capture=None
):
    manifest_bytes = (ROOT / f"{profile}.manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    expected = manifest["counts"]
    assert len(captures) == expected["raw_pages"]
    expected_raw = sorted(
        (entry["capture_id"], entry["raw_sha256"], entry["raw_length_bytes"])
        for entry in manifest["entries"]
    )
    actual_raw = sorted(
        (
            item.attempt.capture_id,
            item.receipt.page_digest,
            item.receipt.object_receipt.content_length,
        )
        for item in captures
    )
    assert actual_raw == expected_raw
    by_position = {
        (item.receipt.broker_receipt.partition, item.receipt.broker_receipt.offset): item
        for item in captures
    }
    assert len(by_position) == len(captures)
    by_capture = {item.attempt.capture_id: item for item in captures}
    assert len(by_capture) == len(captures)
    affinity_groups = {}
    for entry in manifest["entries"]:
        capture = by_capture[entry["capture_id"]]
        key = (entry["company_id"], entry["resource_kind"], entry["lane"])
        position = capture.receipt.broker_receipt
        previous = affinity_groups.get(key)
        if previous is not None:
            assert position.partition == previous["partition"]
            assert entry["sequence"] > previous["last_manifest_sequence"]
            assert position.offset > previous["last_raw_offset"]
        affinity_groups[key] = {
            "partition": position.partition,
            "pages": 1 if previous is None else previous["pages"] + 1,
            "last_manifest_sequence": entry["sequence"],
            "last_raw_offset": position.offset,
        }
    actual_partitions = sorted({item.receipt.broker_receipt.partition for item in captures})
    # This helper serves only the declared three-partition semantic/capacity profiles.
    assert len(actual_partitions) > 1
    affinity = {
        "observed_raw_partitions": actual_partitions,
        "resource_lane_groups": [
            {"company_id": key[0], "resource_kind": key[1], "lane": key[2], **value}
            for key, value in affinity_groups.items()
        ],
    }
    normalization = []
    outcomes = Counter()
    traces = []
    full_wire = []
    started = time.monotonic()
    observer = ErpOperationalObserverV1()
    by_company = {str(item.tenant_id): item for item in installations}
    with native_workers(connect, installations, objects, publisher, group_prefix=group) as pipeline:
        raw, raw_group_startup_seconds = prime_recorded_consumer(pipeline.raw_consumer)
        pipeline.raw_worker.consumer = raw
        canonical = RecordedConsumer(pipeline.canonical_consumer)
        pipeline.canonical_worker.consumer = canonical
        canonical_group_startup_seconds = 0.0
        canonical_primed = False
        raw_before = positions(pipeline.raw_consumer, ("fyralis.v1.raw.erp_synthetic",))
        assert sum(row["high"] for row in raw_before) == len(captures)
        observed_normalized_lag = 0
        for _index in range(len(captures)):
            raw_receipt = await_result(pipeline.raw_worker.process_one)
            capture = by_position[raw_receipt.raw_partition, raw_receipt.raw_offset]
            assert raw_receipt.raw_message_digest == capture.receipt.raw_message_digest
            normalization.append(raw_receipt)
            publications = raw_receipt.publish_receipts
            assert publications and all(
                item.partition == raw_receipt.raw_partition for item in publications
            ), "ERP normalized/control/DLQ publication escaped raw partition affinity"
            if not canonical_primed and any(item.kind.value != "dlq" for item in publications):
                canonical, canonical_group_startup_seconds = prime_recorded_consumer(
                    pipeline.canonical_consumer
                )
                pipeline.canonical_worker.consumer = canonical
                canonical_primed = True
                observed_normalized_lag = sum(
                    max(0, row["high"] - max(0, row["committed"]))
                    for row in positions(
                        pipeline.canonical_consumer,
                        ("fyralis.v1.normalized.erp_synthetic", "fyralis.v1.control.erp_synthetic"),
                    )
                )
            before = len(canonical.commits)
            for publication in publications:
                if publication.kind.value != "dlq":
                    with canonical_failure_evidence(
                        connect,
                        canonical,
                        profile=profile,
                        capture_id=capture.attempt.capture_id,
                        raw_partition=raw_receipt.raw_partition,
                        raw_offset=raw_receipt.raw_offset,
                        raw_delivery_order=[
                            {
                                "capture_id": by_position[
                                    item.raw_partition, item.raw_offset
                                ].attempt.capture_id,
                                "partition": item.raw_partition,
                                "offset": item.raw_offset,
                            }
                            for item in normalization
                        ],
                    ):
                        outcome = await_result(pipeline.canonical_worker.process_one)
                    outcomes[outcome.outcome] += 1
            delivered = canonical.commits[before:]
            assert {
                (item.stream_name, item.partition, item.offset, item.message_digest)
                for item in delivered
            } == {
                (item.stream_name, item.partition, item.offset, item.message_digest)
                for item in publications
                if item.kind.value != "dlq"
            }
            current = by_company[str(capture.attempt.tenant_id)]
            if leases_by_capture is not None:
                observer.confirmed_trace(
                    connect,
                    current,
                    capture,
                    leases_by_capture[capture.attempt.capture_id],
                    raw_receipt,
                    tuple(delivered),
                )
            else:
                observer.confirmed_outcomes(
                    connect, current, capture, raw_receipt, tuple(delivered)
                )
            # Reproduce full canonical output bytes at the ACTUAL retained raw coordinate.
            raw_delivery = RawDeliveryV1(
                stream_name=capture.receipt.stream_name,
                partition=capture.receipt.broker_receipt.partition,
                offset=capture.receipt.broker_receipt.offset,
                message=raw_broker_message_bytes_v3(capture.receipt),
            )
            replay = InMemoryNormalizationBroker()
            deliver_raw_message_v1(
                raw_delivery,
                objects=objects,
                broker=replay,
                offsets=QueueConsumer([]),
                normalizer=normalize_erp_synthetic_raw_page_v1,
            )
            assert [hashlib.sha256(item.payload).hexdigest() for item in replay.messages] == [
                item.message_digest for item in publications
            ]
            full_wire.extend(
                {
                    "capture_id": capture.attempt.capture_id,
                    "raw_partition": raw_receipt.raw_partition,
                    "raw_offset": raw_receipt.raw_offset,
                    "kind": item.kind.value,
                    "message_key": item.message_key,
                    "digest": item.message_digest,
                }
                for item in publications
            )
            traces.append(
                {
                    "capture_id": capture.attempt.capture_id,
                    "installation_generation": capture.attempt.installation_generation,
                    **(
                        {
                            "lease_fencing_token": leases_by_capture[
                                capture.attempt.capture_id
                            ].fencing_token
                        }
                        if leases_by_capture
                        else {}
                    ),
                    "resource_id": capture.attempt.resource_id,
                    "lane": capture.attempt.lane.value,
                    "object_key": capture.receipt.object_receipt.object_key,
                    "object_digest": capture.receipt.page_digest,
                    "normalization": raw_receipt.model_dump(mode="json"),
                    "durable_receipts": [item.model_dump(mode="json") for item in delivered],
                }
            )
        final_raw = positions(pipeline.raw_consumer, ("fyralis.v1.raw.erp_synthetic",))
        final_canonical = positions(
            pipeline.canonical_consumer,
            ("fyralis.v1.normalized.erp_synthetic", "fyralis.v1.control.erp_synthetic"),
        )
        for row in final_raw + final_canonical:
            assert (
                row["committed"] == row["high"] if row["high"] else row["committed"] in {-1001, 0}
            )
    with connect() as connection:
        snapshot_rows = connection.execute(
            "SELECT tenant_id,source_item_key,revision_key,content FROM evidence.items ORDER BY tenant_id,source_item_key,revision_key"
        ).fetchall()
        assert len(snapshot_rows) == expected["evidence_snapshots"]
        assert connection.execute("SELECT count(*) FROM evidence.source_items").fetchone() == (
            expected["distinct_snapshot_items"],
        )
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE status='complete'"
        ).fetchone() == (expected["raw_pages"],)
        resource_rows = connection.execute(
            "SELECT tenant_id,resource_id,lane,cursor_version,cycle_complete,provider_attempts_for_cursor FROM connector_runtime.ingestion_resources ORDER BY tenant_id,resource_id,lane"
        ).fetchall()
        assert all(row[4] and row[5] == 0 for row in resource_rows)
        if profile == "capacity":
            assert len(resource_rows) == 16 and all(row[3] == 4 for row in resource_rows)
        actual_contents = {
            (tenant, item, revision): json.loads(content)
            for tenant, item, revision, content in snapshot_rows
        }
        expected_contents = {}
        for entry in manifest["entries"]:
            for outcome in entry["expected_outcomes"]:
                if outcome["kind"] == "evidence_snapshot":
                    expected_contents[
                        entry["company_id"], outcome["semantic_item_key"], outcome["revision_key"]
                    ] = {
                        **outcome["expected_resource_fields"],
                        "record_id": outcome["semantic_item_key"].rsplit("/", 1)[1],
                    }
        assert actual_contents == expected_contents
    expected_normalized = (
        expected["evidence_snapshots"]
        + expected.get("access_transitions", 0)
        + expected.get("item_lifecycle_transitions", 0)
    )
    assert (
        sum(len(item.publish_receipts) for item in normalization)
        == expected_normalized + expected["controls"] + expected["dlqs"]
    )
    assert outcomes["EVIDENCE_STORED_PENDING_GROUNDING"] == expected["evidence_snapshots"]
    assert sum(outcomes.values()) == expected_normalized + expected["controls"]
    # The object prefix is bounded to this exact retained workload in a fresh owned backend.
    import boto3

    contents = boto3.client(
        "s3", endpoint_url=os.environ["FYRALIS_ERP_S3_ENDPOINT"]
    ).list_objects_v2(Bucket=os.environ["FYRALIS_ERP_RAW_BUCKET"], Prefix="raw/v3/", MaxKeys=1000)
    assert (
        not contents.get("IsTruncated", False)
        and len(contents.get("Contents", [])) == expected["raw_pages"]
    )
    health = []
    reconciliation = []
    for current in installations:
        health.extend(
            item.model_dump(mode="json")
            for item in resource_health_v1(connect, current, now=datetime.now(UTC))
        )
        entries = [
            entry for entry in manifest["entries"] if entry["company_id"] == str(current.tenant_id)
        ]
        reconciled = reconcile_v1(
            connect,
            current,
            tuple(
                CaptureExpectationV1(
                    capture_id=entry["capture_id"],
                    digest=entry["raw_sha256"],
                    length=entry["raw_length_bytes"],
                )
                for entry in entries
            ),
            expected_snapshot_revisions=sum(
                outcome["kind"] == "evidence_snapshot"
                for entry in entries
                for outcome in entry["expected_outcomes"]
            ),
        )
        assert reconciled.condition == "healthy"
        reconciliation.append(reconciled.model_dump(mode="json"))
    return {
        "profile": profile,
        "transport_affinity": affinity,
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "raw_pages": len(captures),
        "raw_objects": len(contents.get("Contents", [])),
        "raw_input_digest": digest(actual_raw),
        "canonical_material_digest": canonical_digest(connect),
        "snapshot_revisions": len(snapshot_rows),
        "durable_outcomes": dict(outcomes),
        "normalized_outputs": expected_normalized,
        "controls": expected["controls"],
        "dlqs": expected["dlqs"],
        "normalization_and_canonical_seconds": time.monotonic() - started,
        "native_consumer_startup_seconds": {
            "raw": raw_group_startup_seconds,
            "canonical": canonical_group_startup_seconds,
        },
        "native_first_deliveries_retained_uncommitted": True,
        "final_positions": final_raw + final_canonical,
        "full_lineage_wire": sorted(
            full_wire, key=lambda row: (row["capture_id"], row["message_key"])
        ),
        "traces": traces,
        "observed_raw_lag_before_drain": sum(
            max(0, row["high"] - max(0, row["committed"])) for row in raw_before
        ),
        "observed_normalized_pending_outputs": observed_normalized_lag,
        "reconciliation_drift": {
            "raw_pages": len(actual_raw) - len(expected_raw),
            "snapshot_revisions": len(snapshot_rows) - expected["evidence_snapshots"],
            "raw_objects": len(contents.get("Contents", [])) - expected["raw_pages"],
        },
        "models_called": 0,
        "operational_counters": [item.model_dump(mode="json") for item in observer.snapshot()],
        "resource_health": health,
        "reconciliation_observations": reconciliation,
    }
