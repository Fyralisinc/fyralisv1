"""Small native-state C18 witnesses; normalization broker remains an explicit adapter."""

import json
from datetime import timedelta

import pytest

from fyralis.app.erp_synthetic_ingestion_capability import erp_synthetic_evidence_registration_v1
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors.erp_synthetic.normalization import normalize_erp_synthetic_raw_page_v1
from fyralis.connectors.erp_synthetic.operability import (
    CaptureExpectationV1,
    ErpOperationalObserverV1,
    reconcile_v1,
    resource_health_v1,
)
from fyralis.connectors.erp_synthetic.scheduling import ErpSchedulingPolicyV1
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    InMemoryNormalizationBroker,
    RawDeliveryV1,
    deliver_raw_message_v1,
    deserialize_normalization_dlq_v1,
    redrive_raw_message_v1,
)
from tests.connectors.test_erp_scheduling_postgres import budget_setup as budget_setup
from tests.support.erp_synthetic import NOW, QueueConsumer


def expectation(result):
    return CaptureExpectationV1(
        capture_id=result.attempt.capture_id,
        digest=result.attempt.page_digest,
        length=result.receipt.object_receipt.content_length,
    )


def test_native_health_fault_stale_correction_and_reconciliation(budget_setup, connection_factory):
    executor, _resource, service, clock = budget_setup
    observer = ErpOperationalObserverV1()
    health = resource_health_v1(
        connection_factory, executor.installation, now=NOW + timedelta(seconds=7)
    )
    parties = next(h for h in health if h.resource_kind == "parties")
    assert parties.eligible_work_age_seconds == 7 and parties.cursor_progress_age_seconds is None
    service.fault = "rate_limit"
    policy = ErpSchedulingPolicyV1()
    step = policy.step(executor)
    observer.failure(step.condition)
    health = resource_health_v1(connection_factory, executor.installation, now=clock[0])
    parties = next(h for h in health if h.resource_kind == "parties")
    assert parties.rate_delay_seconds == parties.eligibility_delay_seconds == 1
    assert parties.eligible_work_age_seconds is None
    reads = service.reads
    assert policy.step(executor).status == "deferred" and service.reads == reads
    clock[0] += timedelta(seconds=1)
    leases = []
    executor.on_lease = leases.append
    service.fault = None
    captured = policy.step(executor).captured
    assert captured is not None
    parties = next(
        h
        for h in resource_health_v1(
            connection_factory, executor.installation, now=clock[0] + timedelta(seconds=9)
        )
        if h.resource_kind == "parties"
    )
    assert parties.cursor_progress_age_seconds == 9 and parties.rate_delay_seconds == 0
    with (
        pytest.raises(AcquisitionStateConflict) as rejected,
        executor.state.guard_leased_io(executor.installation, leases[0], clock=lambda: clock[0]),
    ):
        pytest.fail("completed/released lease must not reenter provider I/O")
    observer.rejected_lease("parties", "live", rejected.value)
    expected = (expectation(captured),)
    mismatch = reconcile_v1(
        connection_factory,
        executor.installation,
        (expected[0].model_copy(update={"digest": "f" * 64}),),
        expected_snapshot_revisions=1,
    )
    assert (
        mismatch.condition == "reconcile_required"
        and mismatch.changed_captures == 1
        and mismatch.snapshot_revision_delta == -1
    )
    corrected = reconcile_v1(
        connection_factory, executor.installation, expected, expected_snapshot_revisions=0
    )
    assert corrected.condition == "healthy" and corrected.changed_captures == 0
    assert [(m.resource_kind, m.lane, m.event, m.count) for m in observer.snapshot()] == [
        ("parties", "live", "failure", 1),
        ("parties", "live", "stale_rejected", 1),
    ]


def test_confirmed_trace_dlq_redrive_and_privacy(budget_setup, connection_factory, caplog):
    executor, _resource, _service, _clock = budget_setup
    leases = []
    executor.on_lease = leases.append
    executor.resolve_credential = lambda: "fabricated-synthetic_company_a"
    result = executor.process_one()
    delivery = RawDeliveryV1(
        stream_name=result.receipt.stream_name,
        partition=result.receipt.broker_receipt.partition,
        offset=result.receipt.broker_receipt.offset,
        message=executor.broker.messages[0],
    )
    broker = InMemoryNormalizationBroker()
    offsets = QueueConsumer([])
    # Deliberately broken adapter: existing normalization owner parks it, retaining exact raw bytes.
    parked = deliver_raw_message_v1(
        delivery, objects=executor.objects, broker=broker, offsets=offsets, normalizer=lambda *_: ()
    )
    observer = ErpOperationalObserverV1()
    observer.normalization("parties", "live", parked)
    prior = deserialize_normalization_dlq_v1(broker.messages[0].payload)
    redrive = redrive_raw_message_v1(
        delivery,
        prior=prior,
        expected_attempt_generation=1,
        operator_id="fabricated-operator",
        operator_reason="explicitly correct adapter registration",
        max_attempt_generations=3,
        objects=executor.objects,
        broker=broker,
        normalizer=normalize_erp_synthetic_raw_page_v1,
    )
    observer.redrive("parties", "live", redrive)
    assert redrive.outcome == "resolved" and redrive.audit_publish_receipt.kind.value == "control"
    assert len(offsets.commits) == 1
    publication = redrive.delivery_receipt.publish_receipts[0]
    output = next(m for m in broker.messages if m.kind.value == "normalized_envelope")
    consumer = QueueConsumer(
        [
            RawDeliveryV1(
                stream_name=publication.stream_name,
                partition=publication.partition,
                offset=publication.offset,
                message=output.payload,
            )
        ]
    )
    worker = EvidenceCoordinatorWorker(
        consumer,
        StaticEvidenceCapabilityRegistry(
            (
                erp_synthetic_evidence_registration_v1(
                    connection_factory,
                    (executor.installation,),
                    authority_connect=connection_factory,
                    clock=lambda: NOW,
                ),
            )
        ),
        PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        "erp-operability",
    )
    worker.run_bounded(max_messages=1)
    durable = tuple(consumer.commits)
    with pytest.raises(ValueError, match="missing"):
        observer.confirmed_outcomes(
            connection_factory, executor.installation, result, redrive.delivery_receipt, ()
        )
    trace = observer.confirmed_trace(
        connection_factory,
        executor.installation,
        result,
        leases[0],
        redrive.delivery_receipt,
        durable,
    )
    assert trace.normalization is not None and len(trace.durable_receipts) == 1
    health = reconcile_v1(
        connection_factory,
        executor.installation,
        (expectation(result),),
        expected_snapshot_revisions=1,
    )
    assert health.condition == "healthy"
    assert [(m.resource_kind, m.lane, m.event, m.count) for m in observer.snapshot()] == [
        ("parties", "live", "captured", 1),
        ("parties", "live", "dlq", 1),
        ("parties", "live", "redrive_resolved", 1),
    ]
    compact = json.dumps(
        {
            "trace": trace.model_dump(mode="json"),
            "metrics": [m.model_dump(mode="json") for m in observer.snapshot()],
            "reconciliation": health.model_dump(mode="json"),
        }
    )
    for poison in (
        "Fabricated Party",
        leases[0].lease_token.get_secret_value(),
        "secret://fabricated",
        "fabricated-synthetic_company_a",
    ):
        assert poison not in compact and poison not in caplog.text
    assert len(observer.snapshot()) <= 48
