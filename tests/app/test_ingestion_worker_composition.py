from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    TrustedAuthorityV1,
)
from fyralis.app.ingestion_composition import (
    IngestionSourceCapabilityV1,
    StaticIngestionCapabilitiesV1,
    compose_evidence_coordinator_role_process,
    compose_raw_normalizer_role_process,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1
from fyralis.connectors.runtime import (
    DurableDeliveryReceiptV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV1,
    RawDeliveryV1,
    capture_raw_page_v1,
    ingestion_topic_v1,
)
from fyralis.evidence import SourceDescriptor
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId, TenantId
from fyralis.ingestion import (
    AuthorityAssertionV1,
    EvidenceStoredPendingGroundingV1,
    IngestionDeliveryOutcomeV1,
    NormalizedDeliveryV1,
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
)

ROOT = Path(__file__).parents[2]
NORMALIZED_JIRA = (
    (ROOT / "tests/connectors/fixtures/jira/acquisition_v1/expected_normalized_page_1.json")
    .read_bytes()
    .rstrip(b"\n")
)
NOW = datetime(2026, 11, 3, 12, 0, tzinfo=UTC)


def _authority() -> TrustedJiraAuthorityV1:
    tenant_id = TenantId("tenant-synthetic")
    return TrustedJiraAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant_id,
            source_instance_id=SourceInstanceId("jira:synthetic"),
            connector_installation_id="installation-synthetic",
            installation_generation=7,
            source_type="jira",
        ),
        allowed_project_ids=frozenset({"10001"}),
        accepted_project_access=(
            TrustedJiraProjectAccessV1(
                project_id="10001",
                access=AccessLabel(
                    tenant_id=tenant_id,
                    required_compartments=frozenset({"jira.project:10001"}),
                ),
            ),
        ),
        native_signal_type=None,
    )


def _descriptor() -> SourceDescriptor:
    descriptor = SourceDescriptor.model_validate_json(
        (ROOT / "tests/ingestion/fixtures/jira/adapter_v1/source_descriptor.json").read_bytes(),
        strict=True,
    )
    return descriptor.model_copy(
        update={
            "tenant_id": TenantId("tenant-synthetic"),
            "source_instance_id": SourceInstanceId("jira:synthetic"),
        }
    )


def _environment(role: str, *, database_connections: int) -> dict[str, str]:
    return {
        "FYRALIS_ROLE": role,
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": str(database_connections),
    }


def _raw_registration(source: str) -> RawNormalizerRegistrationV1:
    payload = b'{"schema_version":"test-control-v1"}'
    return RawNormalizerRegistrationV1(
        source=source,
        ingress_kinds=frozenset({f"{source}_fixture"}),
        normalizer=lambda _message, _page, _delivery: (
            NormalizationOutputV1(
                stream_name="ignored.by.registry",
                kind=NormalizationOutputKindV1.CONTROL,
                message_key=hashlib.sha256(source.encode()).hexdigest(),
                payload=payload,
            ),
        ),
    )


def _unreachable_evidence_registration(source: str) -> EvidenceCapabilityRegistrationV1:
    def load(_assertion: AuthorityAssertionV1) -> TrustedAuthorityV1:
        raise AssertionError("unselected Evidence capability ran")

    def descriptor(_authority_value: TrustedAuthorityV1) -> SourceDescriptor:
        raise AssertionError("unselected Evidence descriptor ran")

    def coordinate(
        _delivery: NormalizedDeliveryV1,
        _authority_value: TrustedAuthorityV1,
        _descriptor_value: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
        raise AssertionError("unselected Evidence coordinator ran")

    return EvidenceCapabilityRegistrationV1(
        source=source,
        accepted_normalizer_version=f"{source}-normalizer-v1",
        authority_loader=load,
        descriptor_loader=descriptor,
        coordinator=coordinate,
    )


def _capability(
    source: str,
    *,
    evidence: EvidenceCapabilityRegistrationV1 | None = None,
) -> IngestionSourceCapabilityV1:
    return IngestionSourceCapabilityV1(
        source=source,
        raw_normalizer=_raw_registration(source),
        evidence_capability=evidence or _unreachable_evidence_registration(source),
    )


class _RawConsumer:
    def __init__(self, deliveries: list[RawDeliveryV1]) -> None:
        self.deliveries = deliveries
        self.commits: list[object] = []

    def poll(self) -> RawDeliveryV1 | None:
        return self.deliveries.pop(0) if self.deliveries else None

    def commit(self, receipt: object) -> None:
        self.commits.append(receipt)


class _EvidenceConsumer:
    def __init__(self, deliveries: list[RawDeliveryV1]) -> None:
        self.deliveries = deliveries
        self.commits: list[DurableDeliveryReceiptV1] = []

    def poll(self) -> RawDeliveryV1 | None:
        return self.deliveries.pop(0) if self.deliveries else None

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        self.commits.append(receipt)


def _raw_delivery(
    source: str,
    objects: InMemoryRawObjectStore,
    broker: InMemoryRawBroker,
    *,
    capture_suffix: str,
) -> RawDeliveryV1:
    content = f'{{"source":"{source}"}}'.encode()
    receipt = capture_raw_page_v1(
        RawCaptureCommandV1(
            tenant_id=TenantId("tenant-a"),
            source_instance_id=SourceInstanceId(f"{source}:a"),
            connector_installation_id=f"{source}-installation",
            installation_generation=1,
            capture_id=(capture_suffix * 32)[:32],
            ingress_kind=f"{source}_fixture",
            stream_name=ingestion_topic_v1("raw", source),
        ),
        SimpleNamespace(
            installation_generation=1,
            raw_response=content,
            raw_digest=hashlib.sha256(content).hexdigest(),
        ),
        objects=objects,
        broker=broker,
    )
    return RawDeliveryV1(
        stream_name=receipt.broker_receipt.stream_name,
        partition=receipt.broker_receipt.partition,
        offset=receipt.broker_receipt.offset,
        message=broker.messages[receipt.broker_receipt.offset],
    )


def test_raw_role_factory_executes_two_admitted_sources_through_one_registry() -> None:
    objects = InMemoryRawObjectStore()
    raw_broker = InMemoryRawBroker()
    consumer = _RawConsumer(
        [
            _raw_delivery("jira", objects, raw_broker, capture_suffix="1"),
            _raw_delivery("grafana", objects, raw_broker, capture_suffix="2"),
        ]
    )
    normalized_broker = InMemoryNormalizationBroker()
    shutdown = False
    closes = 0

    def idle_wait() -> None:
        nonlocal shutdown
        shutdown = True

    def close() -> None:
        nonlocal closes
        closes += 1

    process = compose_raw_normalizer_role_process(
        _environment("raw-normalizer", database_connections=1),
        capabilities=StaticIngestionCapabilitiesV1((_capability("jira"), _capability("grafana"))),
        consumer=consumer,
        objects=objects,
        broker=normalized_broker,
        shutdown_requested=lambda: shutdown,
        idle_wait=idle_wait,
        readiness=lambda: True,
        close=close,
    )

    process.run()

    assert [message.stream_name for message in normalized_broker.messages] == [
        ingestion_topic_v1("control", "jira"),
        ingestion_topic_v1("control", "grafana"),
    ]
    assert len(consumer.commits) == 2
    assert closes == 1


def test_evidence_role_factory_uses_admitted_capability_and_commits_its_outcome() -> None:
    delivery = RawDeliveryV1(
        stream_name=ingestion_topic_v1("normalized", "jira"),
        partition=0,
        offset=3,
        message=NORMALIZED_JIRA,
    )
    consumer = _EvidenceConsumer([delivery])
    shutdown = False

    def coordinate(
        _delivery_value: NormalizedDeliveryV1,
        _authority_value: TrustedAuthorityV1,
        _descriptor_value: SourceDescriptor,
    ) -> IngestionDeliveryOutcomeV1:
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
            normalized_wire_digest=hashlib.sha256(NORMALIZED_JIRA).hexdigest(),
            committed_at=NOW,
        )

    jira_evidence = EvidenceCapabilityRegistrationV1(
        source="jira",
        accepted_normalizer_version="jira-normalizer-v1",
        authority_loader=lambda _assertion: _authority(),
        descriptor_loader=lambda _authority_value: _descriptor(),
        coordinator=coordinate,
    )

    def idle_wait() -> None:
        nonlocal shutdown
        shutdown = True

    def no_database() -> Any:
        raise AssertionError("Evidence snapshot path must not use the non-Evidence receipt store")

    process = compose_evidence_coordinator_role_process(
        _environment("evidence-coordinator", database_connections=1),
        capabilities=StaticIngestionCapabilitiesV1(
            (_capability("jira", evidence=jira_evidence), _capability("grafana"))
        ),
        consumer=consumer,
        connect=cast(Any, no_database),
        clock=lambda: NOW,
        cluster_id="provider-free-composition",
        shutdown_requested=lambda: shutdown,
        idle_wait=idle_wait,
        readiness=lambda: True,
    )

    process.run()

    assert len(consumer.commits) == 1
    assert consumer.commits[0].outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
