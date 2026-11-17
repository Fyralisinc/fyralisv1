from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from fyralis.app.commands import RuntimeRole
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateDeliveryStatusV1,
    NotionAggregateWorker,
    NotionInstallationUnavailable,
    PostgresNotionAcquisitionInstallationLoader,
    compose_notion_aggregate_role_process,
)
from fyralis.connectors.notion.inventory import NotionCaptureWindowChanged
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionWindowUnavailable,
    DurableDeliveryReceiptV1,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.ingestion import AuthorityAssertionV1

NOW = datetime(2026, 11, 3, 14, 0, tzinfo=UTC)


class _Consumer:
    def __init__(self, delivery: RawDeliveryV1, *, fail_commit: bool = False) -> None:
        self.delivery: RawDeliveryV1 | None = delivery
        self.commits: list[DurableDeliveryReceiptV1] = []
        self.fail_commit = fail_commit

    def poll(self) -> RawDeliveryV1 | None:
        delivery, self.delivery = self.delivery, None
        return delivery

    def commit_durable(self, receipt: DurableDeliveryReceiptV1) -> None:
        if self.fail_commit:
            raise RuntimeError("synthetic durable acknowledgement failed")
        self.commits.append(receipt)


class _Capability:
    def __init__(
        self, *, failure: Exception | None = None, data_source_projection_count: int = 2
    ) -> None:
        self.calls: list[tuple[str, str, AuthorityAssertionV1]] = []
        self.failure = failure
        self.data_source_projection_count = data_source_projection_count

    def project_page(self, *, installation, assertion, page_id):
        self.calls.append(("page", page_id, assertion))
        if self.failure is not None:
            raise self.failure
        return SimpleNamespace(document=SimpleNamespace(evidence_id="ev-page"))

    def project_data_source(self, *, installation, assertion, data_source_id):
        self.calls.append(("data_source", data_source_id, assertion))
        if self.failure is not None:
            raise self.failure
        return tuple(
            SimpleNamespace(document=SimpleNamespace(evidence_id=f"ev-row-{index}"))
            for index in range(self.data_source_projection_count)
        )


def _installation(assertion: AuthorityAssertionV1) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=assertion.tenant_id,
        source_instance_id=assertion.source_instance_id,
        connector_installation_id=assertion.connector_installation_id,
        installation_generation=assertion.installation_generation,
        source_type="notion",
        authority_digest="a" * 64,
        credential_reference="secret://synthetic/notion/token",
        enabled=True,
    )


def _delivery(*, resource_kind: str, resource_id: str, offset: int = 4) -> RawDeliveryV1:
    message = RawCaptureMessageV3(
        schema_version="raw-capture-message-v3",
        tenant_id="tenant-notion-worker",
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=2,
        capture_id=hashlib.sha256(f"{resource_id}:{offset}".encode()).hexdigest()[:32],
        captured_at=NOW,
        ingress_kind="notion_poll",
        resource_kind=resource_kind,
        resource_id=resource_id,
        stream_name="fyralis.v1.raw.notion",
        object_key="raw/v3/" + "b" * 64,
        object_content_digest="b" * 64,
        object_content_length=123,
    )
    wire = json.dumps(
        message.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return RawDeliveryV1(
        stream_name="fyralis.v1.raw.notion",
        partition=0,
        offset=offset,
        message=wire,
    )


def _worker(
    delivery: RawDeliveryV1,
    capability: _Capability,
    *,
    fail_commit: bool = False,
) -> tuple[NotionAggregateWorker, _Consumer]:
    consumer = _Consumer(delivery, fail_commit=fail_commit)
    worker = NotionAggregateWorker(
        consumer=consumer,
        installation_loader=_installation,
        capability=capability,
    )
    return worker, consumer


def test_worker_ignores_non_aggregate_resource_without_loading_authority() -> None:
    delivery = _delivery(
        resource_kind="notion_block_children",
        resource_id="page/page-root/depth/1/block/page-root",
    )
    capability = _Capability()
    loads: list[AuthorityAssertionV1] = []
    consumer = _Consumer(delivery)
    worker = NotionAggregateWorker(
        consumer=consumer,
        installation_loader=lambda assertion: loads.append(assertion) or _installation(assertion),
        capability=capability,
    )

    outcome = worker.process_one()

    assert outcome is not None
    assert outcome.status is NotionAggregateDeliveryStatusV1.IGNORED
    assert outcome.projection_count == 0
    assert loads == []
    assert capability.calls == []
    assert [receipt.outcome for receipt in consumer.commits] == ["NO_ROUTE_COMPLETE"]


def test_worker_acknowledges_opening_fence_as_not_ready_only() -> None:
    failure = AcquisitionWindowUnavailable("family lacks a closing fence")
    worker, consumer = _worker(
        _delivery(resource_kind="notion_page_metadata", resource_id="page/page-root/metadata"),
        _Capability(failure=failure),
    )

    outcome = worker.process_one()

    assert outcome is not None
    assert outcome.status is NotionAggregateDeliveryStatusV1.NOT_READY
    assert outcome.projection_count == 0
    assert [receipt.outcome for receipt in consumer.commits] == ["NO_ROUTE_COMPLETE"]


@pytest.mark.parametrize(
    ("resource_kind", "resource_id", "expected_kind", "expected_id", "expected_count"),
    (
        ("notion_page_metadata", "page/page-root/metadata", "page", "page-root", 1),
        (
            "notion_data_source_query",
            "data_source/data-source-root/query",
            "data_source",
            "data-source-root",
            2,
        ),
    ),
)
def test_worker_projects_exact_aggregate_then_acknowledges_durable_evidence(
    resource_kind: str,
    resource_id: str,
    expected_kind: str,
    expected_id: str,
    expected_count: int,
) -> None:
    capability = _Capability()
    worker, consumer = _worker(
        _delivery(resource_kind=resource_kind, resource_id=resource_id), capability
    )

    outcome = worker.process_one()

    assert outcome is not None
    assert outcome.status is NotionAggregateDeliveryStatusV1.PROJECTED
    assert outcome.projection_count == expected_count
    assert [(kind, resource_id) for kind, resource_id, _assertion in capability.calls] == [
        (expected_kind, expected_id)
    ]
    assertion = capability.calls[0][2]
    assert assertion.source_type == "notion"
    assert assertion.installation_generation == 2
    assert [receipt.outcome for receipt in consumer.commits] == [
        "EVIDENCE_STORED_PENDING_GROUNDING"
    ]


def test_worker_does_not_acknowledge_projection_or_authority_failure() -> None:
    worker, consumer = _worker(
        _delivery(resource_kind="notion_page_metadata", resource_id="page/page-root/metadata"),
        _Capability(failure=ValueError("authority changed")),
    )

    with pytest.raises(ValueError, match="authority changed"):
        worker.process_one()

    assert consumer.commits == []


def test_empty_closed_data_source_cycle_is_durable_without_claiming_stored_evidence() -> None:
    worker, consumer = _worker(
        _delivery(
            resource_kind="notion_data_source_query",
            resource_id="data_source/data-source-root/query",
        ),
        _Capability(data_source_projection_count=0),
    )

    outcome = worker.process_one()

    assert outcome is not None
    assert outcome.status is NotionAggregateDeliveryStatusV1.PROJECTED
    assert outcome.projection_count == 0
    assert [receipt.outcome for receipt in consumer.commits] == ["NO_ROUTE_COMPLETE"]


def test_worker_replay_after_ack_failure_reprojects_idempotently() -> None:
    delivery = _delivery(
        resource_kind="notion_page_metadata", resource_id="page/page-root/metadata"
    )
    capability = _Capability()
    first, failed_consumer = _worker(delivery, capability, fail_commit=True)

    with pytest.raises(RuntimeError, match="acknowledgement failed"):
        first.process_one()

    assert failed_consumer.commits == []
    assert len(capability.calls) == 1

    replay, successful_consumer = _worker(delivery, capability)
    outcome = replay.process_one()

    assert outcome is not None
    assert outcome.status is NotionAggregateDeliveryStatusV1.PROJECTED
    assert len(capability.calls) == 2
    assert len(successful_consumer.commits) == 1


def test_worker_rejects_malformed_or_old_raw_contract_without_acknowledgement() -> None:
    malformed = RawDeliveryV1(
        stream_name="fyralis.v1.raw.notion",
        partition=0,
        offset=8,
        message=b'{"schema_version":"raw-capture-message-v2"}',
    )
    worker, consumer = _worker(malformed, _Capability())

    with pytest.raises(ValueError):
        worker.process_one()

    assert consumer.commits == []


@pytest.mark.parametrize(
    ("resource_kind", "resource_id"),
    (
        ("notion_page_metadata", "page/page-root/wrong"),
        ("notion_data_source_query", "data_source/data-source-root/wrong"),
    ),
)
def test_worker_rejects_malformed_aggregate_identity_without_acknowledgement(
    resource_kind: str,
    resource_id: str,
) -> None:
    worker, consumer = _worker(
        _delivery(resource_kind=resource_kind, resource_id=resource_id), _Capability()
    )

    with pytest.raises(ValueError, match="resource identity"):
        worker.process_one()

    assert consumer.commits == []


def test_postgres_loader_reconstructs_only_the_exact_active_notion_installation(
    connection_factory,
) -> None:
    assertion = AuthorityAssertionV1(
        tenant_id="tenant-notion-worker",
        source_instance_id="notion:synthetic",
        connector_installation_id="notion-installation-synthetic",
        installation_generation=2,
        source_type="notion",
    )
    expected = _installation(assertion)
    from fyralis.connectors.runtime import PostgresAcquisitionState

    state = PostgresAcquisitionState(connection_factory)
    state.register_installation(expected, now=NOW)
    loader = PostgresNotionAcquisitionInstallationLoader(connection_factory)

    assert loader(assertion) == expected

    with connection_factory() as connection:
        connection.execute(
            """
            UPDATE connector_runtime.ingestion_installations SET paused = true
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s
            """,
            (
                assertion.tenant_id,
                assertion.source_instance_id,
                assertion.connector_installation_id,
            ),
        )

    with pytest.raises(NotionInstallationUnavailable, match="inactive"):
        loader(assertion)


def test_composed_worker_uses_evidence_coordinator_lifecycle_and_closes() -> None:
    delivery = _delivery(
        resource_kind="notion_block_children",
        resource_id="page/page-root/depth/1/block/page-root",
    )
    consumer = _Consumer(delivery)
    closed: list[bool] = []
    process = compose_notion_aggregate_role_process(
        {
            "FYRALIS_ROLE": RuntimeRole.EVIDENCE_COORDINATOR.value,
            "FYRALIS_RELEASE_VERSION": "0.1.0",
            "FYRALIS_ROLE_ENABLED": "true",
            "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
        },
        consumer=consumer,
        installation_loader=_installation,
        capability=_Capability(),
        shutdown_requested=lambda: bool(consumer.commits),
        idle_wait=lambda: None,
        readiness=lambda: True,
        close=lambda: closed.append(True),
    )

    process.run()

    assert len(consumer.commits) == 1
    assert closed == [True]


@pytest.mark.parametrize(
    "kind,resource",
    (
        ("notion_page_metadata", "page/page-root/metadata"),
        ("notion_data_source_query", "data_source/data-source-root/query"),
    ),
)
def test_changed_capture_window_acknowledges_not_ready_then_stable_trigger_projects(kind, resource):
    delivery = _delivery(resource_kind=kind, resource_id=resource)
    capability = _Capability(failure=NotionCaptureWindowChanged("provider revision changed"))
    worker, consumer = _worker(delivery, capability)
    outcome = worker.process_one()
    assert outcome.status is NotionAggregateDeliveryStatusV1.NOT_READY
    assert outcome.projection_count == 0
    assert [receipt.outcome for receipt in consumer.commits] == ["NO_ROUTE_COMPLETE"]
    capability.failure = None
    restarted, consumer = _worker(delivery, capability)
    outcome = restarted.process_one()
    assert outcome.status is NotionAggregateDeliveryStatusV1.PROJECTED
    assert outcome.projection_count > 0
    assert [receipt.outcome for receipt in consumer.commits] == [
        "EVIDENCE_STORED_PENDING_GROUNDING"
    ]
