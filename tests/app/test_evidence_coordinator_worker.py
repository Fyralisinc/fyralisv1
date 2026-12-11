from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import psycopg
import pytest

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.connectors import (
    DurableDeliveryReceiptV1,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    NormalizationRedriveAuditV1,
    RawDeliveryV1,
    ingestion_topic_v1,
)
from fyralis.connectors.ashby.native import AshbyJobControlV1
from fyralis.connectors.runtime import (
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaRuntimeConfig,
    provision_ingestion_topics_v1,
    serialize_normalization_redrive_audit_v1,
)
from fyralis.connectors.telegram.transport import TelegramNativeControlV1
from fyralis.evidence import EvidenceLedger, SourceDescriptor
from fyralis.foundation import EvidenceId, FrozenClock
from fyralis.ingestion import (
    AccessScopeKindV1,
    AccessStateV1,
    AccessTransitionEnvelopeV1,
    AccessTransitionPayloadV1,
    AuthorityTransitionCompleteV1,
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    QuarantinedIngestionDeliveryV1,
    TrustedJiraAuthorityV1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)
from fyralis.ingestion.types import AuthorityAssertionV1
from tests.connectors.test_jira_normalization_delivery import _authority
from tests.ingestion.test_coordinator_postgres import _descriptor

ROOT = Path(__file__).parents[2]
NORMALIZED = (
    (
        ROOT
        / "tests"
        / "connectors"
        / "fixtures"
        / "jira"
        / "acquisition_v1"
        / "expected_normalized_page_1.json"
    )
    .read_bytes()
    .rstrip(b"\n")
)
NOW = datetime(2026, 9, 30, 12, 0, tzinfo=UTC)


class FakeConsumer:
    def __init__(self, deliveries: list[RawDeliveryV1]) -> None:
        self.deliveries = deliveries
        self.commits: list[DurableDeliveryReceiptV1] = []

    def poll(self) -> RawDeliveryV1 | None:
        return self.deliveries.pop(0) if self.deliveries else None

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


class FakeNonEvidenceStore:
    def complete_control(
        self, delivery: RawDeliveryV1, *, cluster_id: str, schema_version: str
    ) -> object:
        del delivery, cluster_id
        return type(
            "ControlOutcome",
            (),
            {"outcome": "CONTROL_COMPLETE", "schema_version": schema_version},
        )()

    def quarantine(self, *_args: object, **_kwargs: object) -> object:
        return type("QuarantineOutcome", (), {"outcome": "QUARANTINED"})()


def _delivery(
    payload: bytes = NORMALIZED,
    *,
    stage: str = "normalized",
    offset: int = 7,
) -> RawDeliveryV1:
    return RawDeliveryV1(
        stream_name=ingestion_topic_v1(stage, "jira"),
        partition=1,
        offset=offset,
        message=payload,
    )


def test_registry_reloads_authority_and_commits_only_durable_outcome() -> None:
    delivery = _delivery()
    consumer = FakeConsumer([delivery])
    loads: list[AuthorityAssertionV1] = []
    coordinates: list[tuple[TrustedJiraAuthorityV1, SourceDescriptor]] = []

    def load_authority(assertion: AuthorityAssertionV1) -> TrustedJiraAuthorityV1:
        loads.append(assertion)
        return _authority()

    def coordinate(
        _delivery_value: object,
        authority: object,
        descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        coordinates.append((cast(TrustedJiraAuthorityV1, authority), descriptor))
        return EvidenceStoredPendingGroundingV1(
            outcome="EVIDENCE_STORED_PENDING_GROUNDING",
            tenant_id=_authority().installation.tenant_id,
            command_id="evappend_v1_" + "a" * 64,
            evidence_id=EvidenceId("ev_01J00000000000000000000000"),
            candidate_digest="b" * 64,
            append_disposition="inserted_initial",
            semantic_route="assimilate",
            route_event_id="route-1",
            route_readiness_policy="source_ingestion_v1",
            grounding_work_id="ground-1",
            readiness_state="PENDING_GROUNDING",
            normalized_wire_digest=hashlib.sha256(NORMALIZED).hexdigest(),
            committed_at=NOW,
        )

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=load_authority,
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=coordinate,
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, object()),
        cluster_id="cluster-a",
    )

    outcome = worker.process_one()

    assert outcome is not None
    assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert len(loads) == len(coordinates) == 1
    assert loads[0] == deserialize_normalized_envelope(NORMALIZED).authority_assertion
    assert consumer.commits == [
        DurableDeliveryReceiptV1(
            stream_name=delivery.stream_name,
            partition=delivery.partition,
            offset=delivery.offset,
            message_digest=hashlib.sha256(delivery.message).hexdigest(),
            outcome="EVIDENCE_STORED_PENDING_GROUNDING",
        )
    ]


def test_worker_does_not_commit_when_authority_reload_fails() -> None:
    consumer = FakeConsumer([_delivery()])

    def unavailable(_assertion: AuthorityAssertionV1) -> TrustedJiraAuthorityV1:
        raise RuntimeError("authority store unavailable")

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=unavailable,
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("coordinator must not run"),
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, object()),
        cluster_id="cluster-a",
    )

    with pytest.raises(RuntimeError, match="authority store unavailable"):
        worker.process_one()

    assert consumer.commits == []


@pytest.mark.parametrize(
    "mutation",
    [{}, {"canonical_eligible": True}, {"payload_digest": "invalid"}, {"repository_id": 0}],
)
def test_github_webhook_control_is_audit_only_and_strictly_validated(mutation) -> None:  # type: ignore[no-untyped-def]
    import json

    from fyralis.connectors.github.webhooks import GitHubWebhookControlV1

    control = GitHubWebhookControlV1(
        capture_id="a" * 32,
        delivery_id="delivery-github",
        event_name="issues",
        repository_id=501,
        payload_digest="b" * 64,
    )
    payload = control.model_dump()
    payload.update(mutation)
    delivery = RawDeliveryV1(
        stream_name=ingestion_topic_v1("control", "github"),
        partition=0,
        offset=7,
        message=json.dumps(payload).encode(),
    )
    consumer = FakeConsumer([delivery])
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=StaticEvidenceCapabilityRegistry(
            (
                EvidenceCapabilityRegistrationV1(
                    source="github",
                    accepted_normalizer_version="github-normalizer-v1",
                    authority_loader=lambda _: pytest.fail(
                        "control cannot load Evidence authority"
                    ),
                    descriptor_loader=lambda _: pytest.fail(
                        "control cannot load source descriptor"
                    ),
                    coordinator=lambda *_: pytest.fail("control cannot write Evidence"),
                ),
            )
        ),
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="github-controls",
    )
    outcome = worker.process_one()
    expected = "QUARANTINED" if mutation else "CONTROL_COMPLETE"
    assert outcome.outcome == expected
    assert consumer.commits[0].outcome == expected


def test_bounded_source_control_does_not_require_an_evidence_registration() -> None:
    control = AshbyJobControlV1(
        authority_digest="a" * 64,
        capture_id="capture-a",
        raw_digest="b" * 64,
        job_id="00000000-0000-0000-0000-000000000000",
        revision=NOW,
        status="Open",
        disposition="custodied_job_metadata",
    )
    delivery = RawDeliveryV1(
        stream_name=ingestion_topic_v1("control", "ashby"),
        partition=0,
        offset=0,
        message=control.model_dump_json().encode(),
    )
    consumer = FakeConsumer([delivery])
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("coordinator must not run"),
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="cluster-a",
    )

    outcome = worker.process_one()

    assert outcome is not None and outcome.outcome == "CONTROL_COMPLETE"
    assert consumer.commits[0].outcome == "CONTROL_COMPLETE"


@pytest.mark.parametrize(
    "source",
    ["ashby", "fireflies", "telegram"],
)
def test_shared_redrive_audit_is_valid_on_strict_source_control_topics(source: str) -> None:
    payload = serialize_normalization_redrive_audit_v1(
        NormalizationRedriveAuditV1(
            raw_stream_name=ingestion_topic_v1("raw", source),
            raw_partition=0,
            raw_offset=4,
            raw_message_digest="a" * 64,
            prior_attempt_generation=1,
            attempt_generation=2,
            operator_id="provider-free-qualification",
            operator_reason="prove shared redrive routing",
            outcome="parked",
            delivery_receipt_digest="b" * 64,
        )
    )
    consumer = FakeConsumer(
        [
            RawDeliveryV1(
                stream_name=ingestion_topic_v1("control", source),
                partition=0,
                offset=3,
                message=payload,
            )
        ]
    )
    handled: list[bytes] = []
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=StaticEvidenceCapabilityRegistry(
            (
                EvidenceCapabilityRegistrationV1(
                    source="jira",
                    accepted_normalizer_version="jira-normalizer-v1",
                    authority_loader=lambda _assertion: _authority(),
                    descriptor_loader=lambda _authority_value: _descriptor(),
                    coordinator=lambda *_args: (_ for _ in ()).throw(
                        AssertionError("control cannot invoke Evidence")
                    ),
                ),
            )
        ),
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="mixed-source-redrive",
        control_handlers={source: handled.append},
    )

    outcome = worker.process_one()

    assert outcome is not None and outcome.outcome == "CONTROL_COMPLETE"
    assert consumer.commits[0].outcome == "CONTROL_COMPLETE"
    assert handled == []


def test_telegram_json_control_preserves_tuple_contract_at_transport_boundary() -> None:
    control = TelegramNativeControlV1(
        authority_digest="a" * 64,
        raw_digest="b" * 64,
    )
    consumer = FakeConsumer(
        [
            RawDeliveryV1(
                stream_name=ingestion_topic_v1("control", "telegram"),
                partition=0,
                offset=0,
                message=control.model_dump_json().encode(),
            )
        ]
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=StaticEvidenceCapabilityRegistry(
            (
                EvidenceCapabilityRegistrationV1(
                    source="jira",
                    accepted_normalizer_version="jira-normalizer-v1",
                    authority_loader=lambda _assertion: _authority(),
                    descriptor_loader=lambda _authority_value: _descriptor(),
                    coordinator=lambda *_args: pytest.fail("control must not coordinate"),
                ),
            )
        ),
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="telegram-control-json",
    )

    outcome = worker.process_one()

    assert outcome is not None and outcome.outcome == "CONTROL_COMPLETE"
    assert consumer.commits[0].outcome == "CONTROL_COMPLETE"


def test_quarantined_snapshot_does_not_change_current_authority() -> None:
    delivery = _delivery()
    consumer = FakeConsumer([delivery])
    observations: list[object] = []

    def quarantine(*_args: object) -> IngestionDeliveryOutcomeV1:
        return QuarantinedIngestionDeliveryV1(
            outcome="QUARANTINED",
            tenant_id=_authority().installation.tenant_id,
            normalized_wire_digest=hashlib.sha256(delivery.message).hexdigest(),
            reason="same_revision_different_content",
            committed_at=NOW,
        )

    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=StaticEvidenceCapabilityRegistry(
            (
                EvidenceCapabilityRegistrationV1(
                    source="jira",
                    accepted_normalizer_version="jira-normalizer-v1",
                    authority_loader=lambda _assertion: _authority(),
                    descriptor_loader=lambda _authority_value: _descriptor(),
                    coordinator=quarantine,
                    authority_observer=lambda envelope, authority: observations.append(
                        (envelope, authority)
                    ),
                ),
            )
        ),
        non_evidence_store=cast(PostgresPipelineDeliveryStore, object()),
        cluster_id="cluster-a",
    )

    outcome = worker.process_one()

    assert outcome is not None and outcome.outcome == "QUARANTINED"
    assert observations == []
    assert consumer.commits[0].outcome == "QUARANTINED"


def test_authority_transition_uses_source_projector_and_durable_receipt(
    connection_factory,
) -> None:
    snapshot = deserialize_normalized_envelope(NORMALIZED)
    transition = serialize_normalized_envelope_v1(
        type(snapshot)(
            AccessTransitionEnvelopeV1(
                **snapshot.root.model_dump(
                    mode="python",
                    exclude={"record_kind", "payload", "command_domain", "command_id_assertion"},
                ),
                record_kind="access_transition",
                command_domain="fyralis.evidence.authorization.v1",
                command_id_assertion="evauth_v1_" + "2" * 64,
                payload=AccessTransitionPayloadV1(
                    scope_kind=AccessScopeKindV1.PROJECT,
                    scope_reference_namespace="jira.project.id",
                    scope_reference_value="10001",
                    authority_version=2,
                    access_state=AccessStateV1.REVOKED,
                    access_digest="b" * 64,
                ),
            )
        )
    )
    consumer = FakeConsumer([_delivery(transition, offset=12)])
    observations: list[object] = []
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("Evidence coordinator must not run"),
                authority_observer=lambda envelope, authority: observations.append(
                    (envelope, authority)
                ),
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="cluster-a",
    )

    outcome = worker.process_one()

    assert isinstance(outcome, AuthorityTransitionCompleteV1)
    assert outcome.outcome == "AUTHORITY_TRANSITION_COMPLETE"
    assert len(observations) == 1
    assert consumer.commits[0].outcome == "AUTHORITY_TRANSITION_COMPLETE"


def test_control_and_malformed_normalized_are_durable_without_evidence(
    postgres_database_url: str, connection_factory
) -> None:
    control = (
        b'{"capture_id":"abc","reason":"empty_description","revision_key":"r1",'
        b'"schema_version":"jira-normalization-control-v1","source_item_key":"10001"}'
    )
    no_change = (
        b'{"capture_id":"abc","reason":"no_change","resource_id":"installation/a",'
        b'"revision_key":"r2","schema_version":"jira-resource-normalization-control-v1",'
        b'"source_item_key":"installation/a"}'
    )
    consumer = FakeConsumer(
        [
            _delivery(control, stage="control", offset=8),
            _delivery(no_change, stage="control", offset=9),
            _delivery(b"not-json", offset=10),
        ]
    )
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("coordinator must not run"),
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="cluster-a",
    )

    control_outcome = worker.process_one()
    no_change_outcome = worker.process_one()
    malformed_outcome = worker.process_one()

    assert control_outcome is not None and control_outcome.outcome == "CONTROL_COMPLETE"
    assert no_change_outcome is not None and no_change_outcome.outcome == "CONTROL_COMPLETE"
    assert malformed_outcome is not None and malformed_outcome.outcome == "QUARANTINED"
    assert malformed_outcome.reason == "invalid_normalized_envelope"
    assert [receipt.outcome for receipt in consumer.commits] == [
        "CONTROL_COMPLETE",
        "CONTROL_COMPLETE",
        "QUARANTINED",
    ]
    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            """
            SELECT stage, outcome, reason FROM ingestion.pipeline_delivery_receipts
            ORDER BY offset_id
            """
        ).fetchall()
        evidence_count = connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0]
    assert rows == [
        ("control", "CONTROL_COMPLETE", None),
        ("control", "CONTROL_COMPLETE", None),
        ("normalized", "QUARANTINED", "invalid_normalized_envelope"),
    ]
    assert evidence_count == 0


def test_non_evidence_delivery_position_conflict_fails_closed(connection_factory) -> None:
    store = PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW)
    delivery = _delivery(b"not-json", offset=11)
    store.quarantine(delivery, cluster_id="cluster-a", reason="invalid_normalized_envelope")

    with pytest.raises(ValueError, match="different payload or outcome"):
        store.quarantine(
            delivery.model_copy(update={"message": b"different"}),
            cluster_id="cluster-a",
            reason="invalid_normalized_envelope",
        )


def test_explicit_recovery_namespace_preserves_history_and_current_authority(
    postgres_database_url: str, connection_factory
) -> None:
    """An operator-selected namespace is isolation, never an authority override."""
    historical = (
        b'{"capture_id":"old","reason":"no_change","resource_id":"installation/a",'
        b'"revision_key":"r0","schema_version":"jira-resource-normalization-control-v1",'
        b'"source_item_key":"installation/a"}'
    )
    current = historical.replace(b'"old"', b'"new"').replace(b'"r0"', b'"r1"')
    corrected = current.replace(b'"new"', b'"corrected"').replace(b'"r1"', b'"r2"')
    store = PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW)
    store.complete_control(
        _delivery(historical, stage="control", offset=0),
        cluster_id="retained-history",
        schema_version="jira-resource-normalization-control-v1",
    )
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: pytest.fail("control is not Evidence"),
                descriptor_loader=lambda _authority_value: pytest.fail("no descriptor write"),
                coordinator=lambda *_args: pytest.fail("no canonical publication"),
            ),
        )
    )
    authorized = False
    checked: list[bytes] = []

    def authorize(payload: bytes) -> None:
        checked.append(payload)
        if not authorized:
            raise PermissionError("current source authority denied")

    def process(payload: bytes, offset: int, namespace: str):
        consumer = FakeConsumer([_delivery(payload, stage="control", offset=offset)])
        worker = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=registry,
            non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
            cluster_id=namespace,
            control_handlers={"jira": authorize},
        )
        return worker, consumer

    # The original mistaken scope fails closed without acknowledging the changed bytes.
    worker, consumer = process(current, 0, "retained-history")
    with pytest.raises(ValueError, match="different payload or outcome"):
        worker.process_one()
    assert consumer.commits == []

    # A new namespace still checks current authority and durably quarantines denial.
    worker, consumer = process(current, 0, "reviewed-recovery")
    denied = worker.process_one()
    assert denied is not None and denied.outcome == "QUARANTINED"
    assert denied.reason == "source_control_authority_denied"
    assert [r.outcome for r in consumer.commits] == ["QUARANTINED"]

    # Explicit correction arrives as a new record; the denied receipt is never rewritten.
    authorized = True
    for _ in range(2):
        worker, consumer = process(corrected, 1, "reviewed-recovery")
        accepted = worker.process_one()
        assert accepted is not None and accepted.outcome == "CONTROL_COMPLETE"
        assert accepted.committed_at == NOW
        assert consumer.commits == [
            DurableDeliveryReceiptV1(
                stream_name=ingestion_topic_v1("control", "jira"),
                partition=1,
                offset=1,
                message_digest=hashlib.sha256(corrected).hexdigest(),
                outcome="CONTROL_COMPLETE",
            )
        ]
    assert checked == [current, current, corrected, corrected]

    worker, consumer = process(current, 1, "reviewed-recovery")
    with pytest.raises(ValueError, match="different payload or outcome"):
        worker.process_one()
    assert consumer.commits == []
    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            "SELECT cluster_id, offset_id, payload_digest, outcome, reason, committed_at "
            "FROM ingestion.pipeline_delivery_receipts ORDER BY cluster_id, offset_id"
        ).fetchall()
    assert rows == [
        (
            "retained-history",
            0,
            hashlib.sha256(historical).hexdigest(),
            "CONTROL_COMPLETE",
            None,
            NOW,
        ),
        (
            "reviewed-recovery",
            0,
            hashlib.sha256(current).hexdigest(),
            "QUARANTINED",
            "source_control_authority_denied",
            NOW,
        ),
        (
            "reviewed-recovery",
            1,
            hashlib.sha256(corrected).hexdigest(),
            "CONTROL_COMPLETE",
            None,
            NOW,
        ),
    ]


@pytest.mark.skipif(
    os.environ.get("FYRALIS_KAFKA_INTEGRATION") != "1",
    reason="set FYRALIS_KAFKA_INTEGRATION=1 with the disposable local broker",
)
def test_real_kafka_offset_follows_durable_evidence_custody(connection_factory) -> None:
    configuration = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="fyralis-c6-integration",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=1,
    )
    provision_ingestion_topics_v1(configuration)
    publisher = KafkaConfirmedPublisher(configuration)
    consumer = KafkaManualConsumer(
        configuration,
        topics=(ingestion_topic_v1("normalized", "jira"),),
        group_id=f"fyralis-c6-{uuid.uuid4().hex}",
        accepted_stages=("normalized", "control"),
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)

    def coordinate(
        delivery: object,
        authority: object,
        descriptor: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        return coordinator.coordinate_jira_v1(
            cast("NormalizedDeliveryV1", delivery),
            authority=cast(TrustedJiraAuthorityV1, authority),
            active_descriptor=descriptor,
        )

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=coordinate,
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
        cluster_id="c6-disposable-kafka",
    )
    try:
        published = publisher.publish_output_confirmed(
            NormalizationOutputV1(
                stream_name=ingestion_topic_v1("normalized", "jira"),
                kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
                message_key="a" * 64,
                payload=NORMALIZED,
            )
        )
        result = None
        for _attempt in range(10):
            result = worker.process_one()
            if result is not None:
                break
        assert result is not None
        assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert consumer.metrics().commits == 1
        assert published.message_digest == hashlib.sha256(NORMALIZED).hexdigest()
    finally:
        consumer.close()
        publisher.close()


def test_github_empty_page_control_completes_without_evidence_registration() -> None:
    payload = json.dumps(
        {
            "capture_id": "a" * 32,
            "reason": "empty_provider_page",
            "resource_id": "repository/501/work_items/none",
            "schema_version": "github-resource-normalization-control-v1",
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    delivery = RawDeliveryV1(
        stream_name=ingestion_topic_v1("control", "github"),
        partition=0,
        offset=1,
        message=payload,
    )
    consumer = FakeConsumer([delivery])
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("coordinator must not run"),
            ),
        )
    )
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="cluster-a",
    )

    outcome = worker.process_one()

    assert outcome is not None and outcome.outcome == "CONTROL_COMPLETE"
    assert outcome.schema_version == "github-resource-normalization-control-v1"
    assert consumer.commits[0].outcome == "CONTROL_COMPLETE"

    malformed = json.loads(payload)
    malformed["unexpected"] = True
    rejected_consumer = FakeConsumer(
        [delivery.model_copy(update={"message": json.dumps(malformed).encode()})]
    )
    rejected = EvidenceCoordinatorWorker(
        consumer=rejected_consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="cluster-a",
    ).process_one()
    assert rejected is not None and rejected.outcome == "QUARANTINED"


@pytest.mark.parametrize(
    "reason",
    (
        "file_read_scope_unavailable",
        "attachment_only_message",
        "media_captured_pending_interpretation",
        "media_file_lifecycle_captured",
        "empty_file",
        "empty_message",
        "empty_page",
        "file_too_large_for_text",
        "unsupported_binary_file",
        "unsupported_message",
    ),
)
def test_slack_resource_control_completes_and_rejects_unknown_reasons(reason: str) -> None:
    value = {
        "capture_id": "b" * 32,
        "reason": reason,
        "resource_id": "channel/C1/message/1.0/file/F1",
        "schema_version": "slack-resource-normalization-control-v1",
        "source_item_key": "channel/C1/message/1.0/file/F1",
    }
    delivery = RawDeliveryV1(
        stream_name=ingestion_topic_v1("control", "slack"),
        partition=0,
        offset=2,
        message=json.dumps(value, sort_keys=True, separators=(",", ":")).encode(),
    )
    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=lambda _assertion: _authority(),
                descriptor_loader=lambda _authority_value: _descriptor(),
                coordinator=lambda *_args: pytest.fail("coordinator must not run"),
            ),
        )
    )
    consumer = FakeConsumer([delivery])
    outcome = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="cluster-a",
    ).process_one()
    assert outcome is not None and outcome.outcome == "CONTROL_COMPLETE"
    assert outcome.schema_version == "slack-resource-normalization-control-v1"

    value["reason"] = "unknown"
    rejected_consumer = FakeConsumer(
        [delivery.model_copy(update={"message": json.dumps(value).encode()})]
    )
    rejected = EvidenceCoordinatorWorker(
        consumer=rejected_consumer,
        registry=registry,
        non_evidence_store=cast(PostgresPipelineDeliveryStore, FakeNonEvidenceStore()),
        cluster_id="cluster-a",
    ).process_one()
    assert rejected is not None and rejected.outcome == "QUARANTINED"


def test_superseded_authority_denial_is_durable_and_idempotent_after_worker_restart(
    connection_factory,
):
    def superseded(_assertion):
        raise PermissionError("native authority generation was superseded")

    registry = StaticEvidenceCapabilityRegistry(
        (
            EvidenceCapabilityRegistrationV1(
                source="jira",
                accepted_normalizer_version="jira-normalizer-v1",
                authority_loader=superseded,
                descriptor_loader=lambda *_: pytest.fail("denied record cannot load descriptor"),
                coordinator=lambda *_: pytest.fail("denied record cannot publish Evidence"),
            ),
        )
    )
    for _ in range(2):
        consumer = FakeConsumer([_delivery()])
        worker = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=registry,
            non_evidence_store=PostgresPipelineDeliveryStore(connection_factory, clock=lambda: NOW),
            cluster_id="superseded-restart-proof",
        )
        outcome = worker.process_one()
        assert outcome.reason == "source_authority_denied"
        assert len(consumer.commits) == 1 and consumer.commits[0].outcome == "QUARANTINED"
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM ingestion.pipeline_delivery_receipts WHERE cluster_id=%s",
            ("superseded-restart-proof",),
        ).fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)


@pytest.mark.parametrize(
    "registered", [None, frozenset({"jira-normalizer-v1", "jira-normalizer-v2"})]
)
def test_explicit_normalizer_versions_keep_unknown_rejection_before_authority(registered):
    loads = []
    registration = EvidenceCapabilityRegistrationV1(
        source="jira",
        accepted_normalizer_version="jira-normalizer-v1",
        accepted_normalizer_versions=registered,
        authority_loader=lambda assertion: loads.append(assertion),
        descriptor_loader=lambda authority: _descriptor(),
        coordinator=lambda *args: None,
    )

    class Store(FakeNonEvidenceStore):
        def quarantine(self, *args, **kwargs):
            assert kwargs["reason"] == "normalizer_version_mismatch"
            return super().quarantine(*args, **kwargs)

    value = json.loads(NORMALIZED)
    value["producer_versions"]["normalizer_version"] = "unknown-v99"
    consumer = FakeConsumer([_delivery(json.dumps(value).encode())])
    worker = EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=StaticEvidenceCapabilityRegistry((registration,)),
        non_evidence_store=Store(),
        cluster_id="fixture",
    )
    assert worker.process_one().outcome == "QUARANTINED"
    assert loads == [] and len(consumer.commits) == 1
