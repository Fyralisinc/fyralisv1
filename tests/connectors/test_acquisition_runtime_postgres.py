from __future__ import annotations

import hashlib
import json
import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from psycopg import Connection
from pydantic import ValidationError

from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    AcquisitionStateConflict,
    AcquisitionWindowUnavailable,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    KafkaConfirmedPublisher,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    RawCaptureCommandV1,
    RawCaptureCommandV3,
    RawCustodyReceiptV3,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
    capture_and_advance_raw_page_v1,
    capture_and_advance_raw_page_v3,
    provision_ingestion_topics_v1,
)
from fyralis.foundation import SourceInstanceId, TenantId
from scripts.migrate import apply_migrations

NOW = datetime(2026, 9, 27, 9, 0, tzinfo=UTC)


@dataclass
class Page:
    installation_generation: int
    raw_response: bytes
    raw_digest: str


@pytest.fixture(scope="module")
def c4_connection_factory() -> Iterator[Callable[[], Connection[tuple[object, ...]]]]:
    url = os.environ.get("FYRALIS_C4_DATABASE_URL")
    if url is None:
        pytest.skip("set FYRALIS_C4_DATABASE_URL for durable acquisition integration")
    with psycopg.connect(url) as connection:
        apply_migrations(connection)

    def connect() -> Connection[tuple[object, ...]]:
        return psycopg.connect(url)

    yield connect


def installation(*, tenant_id: str | None = None, generation: int = 1) -> AcquisitionInstallationV1:
    return AcquisitionInstallationV1(
        tenant_id=TenantId(tenant_id or f"tenant-c4-{uuid.uuid4().hex}"),
        source_instance_id=SourceInstanceId("jira:synthetic"),
        connector_installation_id="installation-synthetic",
        installation_generation=generation,
        source_type="jira",
        authority_digest="a" * 64,
        credential_reference="secret://fyralis/jira-synthetic/api-token",
        enabled=True,
        max_concurrent_leases=2,
    )


def resource(
    value: AcquisitionInstallationV1,
    *,
    resource_id: str = "project-10001",
    lane: AcquisitionLaneV1 = AcquisitionLaneV1.LIVE,
) -> AcquisitionResourceV1:
    values: dict[str, object] = {
        "tenant_id": value.tenant_id,
        "source_instance_id": value.source_instance_id,
        "connector_installation_id": value.connector_installation_id,
        "installation_generation": value.installation_generation,
        "resource_id": resource_id,
        "lane": lane,
        "enabled": True,
    }
    if lane == AcquisitionLaneV1.BACKFILL:
        values.update(
            {
                "range_start": datetime(2025, 1, 1, tzinfo=UTC),
                "range_end": datetime(2026, 1, 1, tzinfo=UTC),
            }
        )
    return AcquisitionResourceV1.model_validate(values, strict=True)


def page(generation: int = 1, content: bytes = b'{"issues":[]}') -> Page:
    return Page(
        installation_generation=generation,
        raw_response=content,
        raw_digest=hashlib.sha256(content).hexdigest(),
    )


def command(value: AcquisitionInstallationV1, capture_id: str = "1" * 32) -> RawCaptureCommandV1:
    return RawCaptureCommandV1(
        tenant_id=value.tenant_id,
        source_instance_id=value.source_instance_id,
        connector_installation_id=value.connector_installation_id,
        installation_generation=value.installation_generation,
        capture_id=capture_id,
        ingress_kind="jira_poll",
        stream_name="fyralis.v1.raw.jira",
    )


def test_installation_and_resource_contracts_are_strict_and_secret_free() -> None:
    value = installation(tenant_id="tenant-c4-contract")
    assert "provider-token" not in repr(value)
    assert set(value.model_dump()) == {
        "tenant_id",
        "source_instance_id",
        "connector_installation_id",
        "installation_generation",
        "source_type",
        "authority_digest",
        "credential_reference",
        "enabled",
        "max_concurrent_leases",
    }
    with pytest.raises(ValidationError):
        AcquisitionInstallationV1.model_validate(
            {**value.model_dump(mode="python"), "provider_secret": "forbidden"}, strict=True
        )
    with pytest.raises(ValidationError, match="backfill"):
        AcquisitionResourceV1.model_validate(
            {
                **resource(value).model_dump(mode="python"),
                "lane": AcquisitionLaneV1.BACKFILL,
            },
            strict=True,
        )
    with pytest.raises(ValidationError, match="live"):
        AcquisitionResourceV1.model_validate(
            {
                **resource(value).model_dump(mode="python"),
                "range_start": datetime(2025, 1, 1, tzinfo=UTC),
                "range_end": datetime(2026, 1, 1, tzinfo=UTC),
            },
            strict=True,
        )


def test_registration_generation_priority_concurrency_pause_and_rate_limit(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    current = installation()
    state.register_installation(current, now=NOW)
    state.register_resource(resource(current, lane=AcquisitionLaneV1.BACKFILL), now=NOW)
    state.register_resource(resource(current, resource_id="project-live"), now=NOW)

    stored_backfill = state.registered_resource(
        current,
        resource_id="project-10001",
        lane=AcquisitionLaneV1.BACKFILL,
    )
    assert stored_backfill == resource(current, lane=AcquisitionLaneV1.BACKFILL)
    assert (
        state.registered_resource(
            current,
            resource_id="missing",
            lane=AcquisitionLaneV1.LIVE,
        )
        is None
    )

    first = state.acquire_next_lease(
        current, owner_id="poller-a", now=NOW, ttl=timedelta(seconds=30)
    )
    second = state.acquire_next_lease(
        current, owner_id="poller-b", now=NOW, ttl=timedelta(seconds=30)
    )
    assert first.lane == AcquisitionLaneV1.LIVE
    assert second.lane == AcquisitionLaneV1.BACKFILL
    with pytest.raises(AcquisitionStateConflict, match="concurrency"):
        state.acquire_next_lease(current, owner_id="poller-c", now=NOW, ttl=timedelta(seconds=30))

    state.set_paused(current, paused=True, operator_id="operator-a", reason="maintenance", now=NOW)
    with pytest.raises(AcquisitionStateConflict, match="paused"):
        state.assert_lease(current, first, now=NOW)
    state.set_paused(
        current,
        paused=False,
        operator_id="operator-a",
        reason="maintenance complete",
        now=NOW + timedelta(seconds=1),
    )
    state.set_rate_limited_until(current, until=NOW + timedelta(minutes=1), now=NOW)
    with pytest.raises(AcquisitionStateConflict, match="rate limited"):
        state.acquire_next_lease(current, owner_id="poller-c", now=NOW, ttl=timedelta(seconds=30))

    changed = current.model_copy(update={"authority_digest": "b" * 64})
    with pytest.raises(AcquisitionStateConflict, match="without a new generation"):
        state.register_installation(changed, now=NOW)
    with pytest.raises(AcquisitionStateConflict, match="backward"):
        state.register_installation(
            current.model_copy(update={"installation_generation": 0}), now=NOW
        )

    rotated = current.model_copy(
        update={"installation_generation": 2, "authority_digest": "b" * 64}
    )
    state.register_installation(rotated, now=NOW + timedelta(minutes=2))
    with pytest.raises(AcquisitionStateConflict, match="generation"):
        state.assert_lease(current, first, now=NOW + timedelta(seconds=2))


def test_raw_custody_resume_is_cursor_last_and_does_not_repeat_after_durable_receipt(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    current = installation()
    selected = resource(current)
    state.register_installation(current, now=NOW)
    state.register_resource(selected, now=NOW)
    lease = state.acquire_next_lease(
        current, owner_id="poller-a", now=NOW, ttl=timedelta(minutes=1)
    )
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()
    captured = page()

    def fail_after_custody(stage: str) -> None:
        if stage == "custody_confirmed":
            raise RuntimeError("injected after Kafka acknowledgement")

    with pytest.raises(RuntimeError, match="Kafka acknowledgement"):
        capture_and_advance_raw_page_v1(
            state,
            current,
            lease,
            command(current),
            captured,
            cursor_after="page-2",
            cycle_complete=False,
            next_eligible_at=NOW,
            objects=objects,
            broker=broker,
            now=NOW,
            after_stage=fail_after_custody,
        )
    assert state.cursor(current, selected).cursor_value is None
    assert state.capture_attempt(current, command(current).capture_id).status == "prepared"
    assert objects.write_count == broker.publish_count == 1

    def fail_after_receipt(stage: str) -> None:
        if stage == "receipt_persisted":
            raise RuntimeError("injected before cursor CAS")

    with pytest.raises(RuntimeError, match="cursor CAS"):
        capture_and_advance_raw_page_v1(
            state,
            current,
            lease,
            command(current),
            captured,
            cursor_after="page-2",
            cycle_complete=False,
            next_eligible_at=NOW,
            objects=objects,
            broker=broker,
            now=NOW,
            after_stage=fail_after_receipt,
        )
    assert state.cursor(current, selected).cursor_value is None
    attempt = state.capture_attempt(current, command(current).capture_id)
    assert attempt.status == "custody_recorded"
    assert attempt.receipt is not None
    assert objects.write_count == broker.publish_count == 1

    result = capture_and_advance_raw_page_v1(
        state,
        current,
        lease,
        command(current),
        captured,
        cursor_after="page-2",
        cycle_complete=False,
        next_eligible_at=NOW,
        objects=objects,
        broker=broker,
        now=NOW,
    )
    assert result.cursor.cursor_value == "page-2"
    assert result.receipt == attempt.receipt
    assert state.capture_attempt(current, command(current).capture_id).status == "complete"
    assert objects.write_count == broker.publish_count == 1


def test_exact_resource_leasing_and_idempotent_wakeup(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    current = installation()
    alpha = resource(current, resource_id="mailbox/alpha")
    beta = resource(current, resource_id="mailbox/beta")
    state.register_installation(current, now=NOW)
    state.register_resource(alpha, now=NOW)
    state.register_resource(beta, now=NOW)

    leased = state.acquire_next_lease(
        current,
        owner_id="mailbox-beta-worker",
        now=NOW,
        ttl=timedelta(seconds=30),
        resource_id=beta.resource_id,
    )
    assert leased.resource_id == beta.resource_id
    state.defer_leased_resource(
        current,
        leased,
        next_eligible_at=NOW + timedelta(hours=1),
        now=NOW,
    )
    state.release_lease(current, leased, now=NOW)

    assert state.wake_resource(current, beta, now=NOW + timedelta(minutes=1)) is True
    assert state.wake_resource(current, beta, now=NOW + timedelta(minutes=1)) is False
    awakened = state.acquire_next_lease(
        current,
        owner_id="mailbox-beta-worker",
        now=NOW + timedelta(minutes=1),
        ttl=timedelta(seconds=30),
        resource_id=beta.resource_id,
    )
    assert awakened.resource_id == beta.resource_id


def test_latest_completed_family_is_bounded_by_two_newest_durable_fences(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    current = AcquisitionInstallationV1(
        tenant_id=TenantId(f"tenant-notion-family-{uuid.uuid4().hex}"),
        source_instance_id=SourceInstanceId("notion:synthetic"),
        connector_installation_id="notion-installation-synthetic",
        installation_generation=1,
        source_type="notion",
        authority_digest="a" * 64,
        credential_reference="secret://fyralis/notion-synthetic/token",
        enabled=True,
    )
    metadata = resource(current, resource_id="page/page-root/metadata")
    child = resource(current, resource_id="page/page-root/depth/1/block/page-root")
    unrelated = resource(current, resource_id="page/page-other/metadata")
    state.register_installation(current, now=NOW)
    for item in (metadata, child, unrelated):
        state.register_resource(item, now=NOW)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    def capture(
        target: AcquisitionResourceV1,
        *,
        capture_id: str,
        resource_kind: str,
        at: datetime,
    ) -> None:
        lease = state.acquire_next_lease(
            current,
            owner_id=f"owner-{capture_id}",
            now=at,
            ttl=timedelta(minutes=1),
            resource_id=target.resource_id,
        )
        raw = json.dumps({"capture_id": capture_id}, sort_keys=True).encode()
        capture_and_advance_raw_page_v3(
            state,
            current,
            lease,
            RawCaptureCommandV3(
                tenant_id=current.tenant_id,
                source_instance_id=current.source_instance_id,
                connector_installation_id=current.connector_installation_id,
                installation_generation=current.installation_generation,
                capture_id=capture_id,
                captured_at=at,
                ingress_kind="notion_poll",
                resource_kind=resource_kind,
                resource_id=target.resource_id,
                stream_name="fyralis.v1.raw.notion",
            ),
            page(content=raw),
            cursor_after=None,
            cycle_complete=True,
            next_eligible_at=at + timedelta(microseconds=1),
            objects=objects,
            broker=broker,
            now=at,
        )
        state.release_lease(current, lease, now=at)

    capture(
        metadata,
        capture_id="0" * 32,
        resource_kind="notion_page_metadata",
        at=NOW,
    )
    with pytest.raises(AcquisitionWindowUnavailable, match="two completed V3 fences"):
        state.completed_attempts_between_latest_fences(
            current,
            resource_id_prefix="page/page-root/",
            fence_resource_id="page/page-root/metadata",
        )
    capture(
        unrelated,
        capture_id="1" * 32,
        resource_kind="notion_page_metadata",
        at=NOW + timedelta(microseconds=1),
    )
    capture(
        metadata,
        capture_id="2" * 32,
        resource_kind="notion_page_metadata",
        at=NOW + timedelta(microseconds=2),
    )
    capture(
        child,
        capture_id="3" * 32,
        resource_kind="notion_block_children",
        at=NOW + timedelta(microseconds=3),
    )
    capture(
        metadata,
        capture_id="4" * 32,
        resource_kind="notion_page_metadata",
        at=NOW + timedelta(microseconds=4),
    )

    attempts = state.completed_attempts_between_latest_fences(
        current,
        resource_id_prefix="page/page-root/",
        fence_resource_id="page/page-root/metadata",
    )

    assert tuple(item.resource_id for item in attempts) == (
        "page/page-root/metadata",
        "page/page-root/depth/1/block/page-root",
        "page/page-root/metadata",
    )
    assert tuple(
        item.receipt.broker_receipt.offset
        for item in attempts
        if isinstance(item.receipt, RawCustodyReceiptV3)
    ) == (2, 3, 4)


def test_completed_family_before_latest_cycle_start_excludes_the_new_cycle(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    current = AcquisitionInstallationV1(
        tenant_id=TenantId(f"tenant-notion-data-source-{uuid.uuid4().hex}"),
        source_instance_id=SourceInstanceId("notion:synthetic"),
        connector_installation_id="notion-installation-synthetic",
        installation_generation=1,
        source_type="notion",
        authority_digest="a" * 64,
        credential_reference="secret://fyralis/notion-synthetic/token",
        enabled=True,
    )
    query = resource(current, resource_id="data_source/data-source-atlas/query")
    child = resource(
        current,
        resource_id="data_source/data-source-atlas/page/row-one/metadata",
    )
    unrelated = resource(current, resource_id="data_source/data-source-other/query")
    state.register_installation(current, now=NOW)
    for item in (query, child, unrelated):
        state.register_resource(item, now=NOW)
    objects = InMemoryRawObjectStore()
    broker = InMemoryRawBroker()

    def capture(
        target: AcquisitionResourceV1,
        *,
        capture_id: str,
        resource_kind: str,
        at: datetime,
        cursor_after: str | None = None,
        cycle_complete: bool = True,
    ) -> None:
        lease = state.acquire_next_lease(
            current,
            owner_id=f"owner-{capture_id}",
            now=at,
            ttl=timedelta(minutes=1),
            resource_id=target.resource_id,
        )
        raw = json.dumps({"capture_id": capture_id}, sort_keys=True).encode()
        capture_and_advance_raw_page_v3(
            state,
            current,
            lease,
            RawCaptureCommandV3(
                tenant_id=current.tenant_id,
                source_instance_id=current.source_instance_id,
                connector_installation_id=current.connector_installation_id,
                installation_generation=current.installation_generation,
                capture_id=capture_id,
                captured_at=at,
                ingress_kind="notion_poll",
                resource_kind=resource_kind,
                resource_id=target.resource_id,
                stream_name="fyralis.v1.raw.notion",
            ),
            page(content=raw),
            cursor_after=cursor_after,
            cycle_complete=cycle_complete,
            next_eligible_at=at + timedelta(microseconds=1),
            objects=objects,
            broker=broker,
            now=at,
        )
        state.release_lease(current, lease, now=at)

    capture(
        query,
        capture_id="5" * 32,
        resource_kind="notion_data_source_query",
        at=NOW,
        cursor_after="query-next",
        cycle_complete=False,
    )
    with pytest.raises(AcquisitionWindowUnavailable, match="two V3 cycle starts"):
        state.completed_attempts_before_latest_cycle_start(
            current,
            resource_id_prefix="data_source/data-source-atlas/",
            cycle_resource_id="data_source/data-source-atlas/query",
        )
    capture(
        query,
        capture_id="6" * 32,
        resource_kind="notion_data_source_query",
        at=NOW + timedelta(microseconds=1),
    )
    capture(
        child,
        capture_id="7" * 32,
        resource_kind="notion_data_source_page_metadata",
        at=NOW + timedelta(microseconds=2),
    )
    capture(
        unrelated,
        capture_id="8" * 32,
        resource_kind="notion_data_source_query",
        at=NOW + timedelta(microseconds=3),
    )
    capture(
        query,
        capture_id="9" * 32,
        resource_kind="notion_data_source_query",
        at=NOW + timedelta(microseconds=4),
        cursor_after="new-query-next",
        cycle_complete=False,
    )
    capture(
        child,
        capture_id="a" * 32,
        resource_kind="notion_data_source_page_metadata",
        at=NOW + timedelta(microseconds=5),
    )

    attempts = state.completed_attempts_before_latest_cycle_start(
        current,
        resource_id_prefix="data_source/data-source-atlas/",
        cycle_resource_id="data_source/data-source-atlas/query",
    )

    assert tuple(item.capture_id for item in attempts) == ("5" * 32, "6" * 32, "7" * 32)
    assert tuple(
        item.receipt.broker_receipt.offset
        for item in attempts
        if isinstance(item.receipt, RawCustodyReceiptV3)
    ) == (0, 1, 2)


def test_lease_loss_generation_rotation_and_capture_collision_fail_closed(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    current = installation()
    selected = resource(current)
    state.register_installation(current, now=NOW)
    state.register_resource(selected, now=NOW)
    old = state.acquire_next_lease(
        current, owner_id="poller-old", now=NOW, ttl=timedelta(seconds=1)
    )
    replacement = state.acquire_next_lease(
        current,
        owner_id="poller-new",
        now=NOW + timedelta(seconds=2),
        ttl=timedelta(minutes=1),
    )
    with pytest.raises(AcquisitionStateConflict, match="lease"):
        capture_and_advance_raw_page_v1(
            state,
            current,
            old,
            command(current),
            page(),
            cursor_after="page-2",
            cycle_complete=False,
            next_eligible_at=NOW,
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            now=NOW + timedelta(seconds=2),
        )

    state.prepare_capture(
        current,
        replacement,
        selected,
        command(current),
        page_digest=page().raw_digest,
        cursor_after="page-2",
        cycle_complete=False,
        next_eligible_at=NOW,
        now=NOW + timedelta(seconds=2),
    )
    changed_page = page(content=b'{"issues":[{"id":"changed"}]}')
    with pytest.raises(AcquisitionStateConflict, match="capture identity"):
        state.prepare_capture(
            current,
            replacement,
            selected,
            command(current),
            page_digest=changed_page.raw_digest,
            cursor_after="page-2",
            cycle_complete=False,
            next_eligible_at=NOW,
            now=NOW + timedelta(seconds=2),
        )

    rotated = current.model_copy(update={"installation_generation": 2})
    state.register_installation(rotated, now=NOW + timedelta(seconds=3))
    with pytest.raises(AcquisitionStateConflict, match="generation"):
        state.assert_lease(current, replacement, now=NOW + timedelta(seconds=3))


def test_cursor_reset_requires_pause_exact_version_and_records_operator(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    current = installation()
    selected = resource(current)
    state.register_installation(current, now=NOW)
    state.register_resource(selected, now=NOW)
    before = state.cursor(current, selected)
    with pytest.raises(AcquisitionStateConflict, match="paused"):
        state.reset_cursor(
            current,
            selected,
            expected_cursor_version=before.cursor_version,
            cursor_value="operator-reset",
            operator_id="operator-a",
            reason="provider cursor invalidated",
            now=NOW,
        )
    state.set_paused(current, paused=True, operator_id="operator-a", reason="reset", now=NOW)
    after = state.reset_cursor(
        current,
        selected,
        expected_cursor_version=before.cursor_version,
        cursor_value="operator-reset",
        operator_id="operator-a",
        reason="provider cursor invalidated",
        now=NOW,
    )
    assert after.cursor_value == "operator-reset"
    assert after.cursor_version == before.cursor_version + 1
    with pytest.raises(AcquisitionStateConflict, match="version"):
        state.reset_cursor(
            current,
            selected,
            expected_cursor_version=before.cursor_version,
            cursor_value=None,
            operator_id="operator-b",
            reason="stale reset",
            now=NOW,
        )
    assert state.operator_events(current)[-1].operator_id == "operator-a"


def test_installation_cannot_read_or_assert_another_tenants_resource(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(c4_connection_factory)
    tenant_a = installation()
    tenant_b = installation()
    resource_a = resource(tenant_a)
    resource_b = resource(tenant_b)
    state.register_installation(tenant_a, now=NOW)
    state.register_installation(tenant_b, now=NOW)
    state.register_resource(resource_a, now=NOW)
    state.register_resource(resource_b, now=NOW)
    lease_b = state.acquire_next_lease(
        tenant_b, owner_id="poller-b", now=NOW, ttl=timedelta(minutes=1)
    )

    with pytest.raises(AcquisitionStateConflict, match="authority"):
        state.cursor(tenant_a, resource_b)
    with pytest.raises(AcquisitionStateConflict, match="authority"):
        state.assert_lease(tenant_a, lease_b, now=NOW)

    with c4_connection_factory() as connection:
        stored = connection.execute(
            """
            SELECT lease_token_digest
            FROM connector_runtime.ingestion_resources
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s AND installation_generation = %s
              AND resource_id = %s AND lane = %s
            """,
            (
                lease_b.tenant_id,
                lease_b.source_instance_id,
                lease_b.connector_installation_id,
                lease_b.installation_generation,
                lease_b.resource_id,
                lease_b.lane.value,
            ),
        ).fetchone()
    assert stored is not None
    assert stored[0] != lease_b.lease_token.get_secret_value()
    assert stored[0] == hashlib.sha256(lease_b.lease_token.get_secret_value().encode()).hexdigest()


@pytest.mark.skipif(
    not all(
        os.environ.get(name)
        for name in (
            "FYRALIS_C4_DATABASE_URL",
            "FYRALIS_C4_S3_ENDPOINT",
            "FYRALIS_C4_KAFKA_BOOTSTRAP_SERVERS",
        )
    ),
    reason="set the C4 database, S3, and Kafka endpoints for disposable composition",
)
def test_disposable_postgres_s3_kafka_cursor_last_composition(
    c4_connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    kafka_configuration = KafkaRuntimeConfig(
        bootstrap_servers=os.environ["FYRALIS_C4_KAFKA_BOOTSTRAP_SERVERS"],
        client_id="fyralis-c4-composition",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        publish_timeout_seconds=10,
        flush_timeout_seconds=10,
        poll_timeout_seconds=5,
        admin_timeout_seconds=10,
    )
    provision_ingestion_topics_v1(kafka_configuration)
    store = S3RawObjectStore(
        S3RawObjectStoreConfig(
            bucket="fyralis-c4-raw",
            endpoint_url=os.environ["FYRALIS_C4_S3_ENDPOINT"],
            allow_insecure_http=True,
            region="us-east-1",
            retention_class="raw-30d",
            max_object_bytes=1024,
        )
    )
    publisher = KafkaConfirmedPublisher(kafka_configuration)
    state = PostgresAcquisitionState(c4_connection_factory)
    current = installation()
    selected = resource(current)
    state.register_installation(current, now=NOW)
    state.register_resource(selected, now=NOW)
    lease = state.acquire_next_lease(
        current, owner_id="poller-composition", now=NOW, ttl=timedelta(minutes=1)
    )
    capture = command(current, capture_id=uuid.uuid4().hex)
    captured = page(content=b'{"issues":[{"id":"synthetic-c4"}]}')
    try:
        result = capture_and_advance_raw_page_v1(
            state,
            current,
            lease,
            capture,
            captured,
            cursor_after="provider-page-2",
            cycle_complete=False,
            next_eligible_at=NOW,
            objects=store,
            broker=publisher,
            now=NOW,
        )
        assert result.cursor.cursor_value == "provider-page-2"
        assert (
            store.read_verified(
                result.receipt.object_receipt.object_key,
                expected_digest=captured.raw_digest,
                expected_length=len(captured.raw_response),
            )
            == captured.raw_response
        )

        restarted = PostgresAcquisitionState(c4_connection_factory)
        replay = capture_and_advance_raw_page_v1(
            restarted,
            current,
            lease,
            capture,
            captured,
            cursor_after="provider-page-2",
            cycle_complete=False,
            next_eligible_at=NOW,
            objects=store,
            broker=publisher,
            now=NOW,
        )
        assert replay == result
    finally:
        publisher.close()
        store.close()


def test_disabled_resource_fences_existing_lease_io_and_receipt_handoff_then_restores(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
) -> None:
    state = PostgresAcquisitionState(connection_factory)
    current = installation()
    selected = resource(current)
    state.register_installation(current, now=NOW)
    state.register_resource(selected, now=NOW)
    lease = state.acquire_next_lease(
        current, owner_id="withdrawal-proof", now=NOW, ttl=timedelta(minutes=1)
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

    def stop(stage: str) -> None:
        if stage == "receipt_persisted":
            raise RuntimeError("injected cursor gap")

    with pytest.raises(RuntimeError, match="cursor gap"):
        capture_and_advance_raw_page_v1(
            state,
            current,
            lease,
            command(current),
            page(),
            cursor_after="page-2",
            cycle_complete=False,
            next_eligible_at=NOW,
            objects=objects,
            broker=broker,
            now=NOW,
            after_stage=stop,
        )
    recorded = state.capture_attempt(current, command(current).capture_id)
    assert recorded.receipt is not None
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.ingestion_resources SET enabled=false WHERE tenant_id=%s",
            (current.tenant_id,),
        )
    with pytest.raises(AcquisitionStateConflict):
        state.assert_lease(current, lease, now=NOW)
    with (
        pytest.raises(AcquisitionStateConflict),
        state.guard_leased_io(current, lease, clock=lambda: NOW),
    ):
        pytest.fail("disabled resource must not enter guarded I/O")
    with pytest.raises(AcquisitionStateConflict):
        state.advance_cursor(current, lease, command(current).capture_id, now=NOW)
    assert state.cursor(current, selected).cursor_version == 0
    # Explicit fixture correction preserves original receipt and unexpired lease identity.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE connector_runtime.ingestion_resources SET enabled=true WHERE tenant_id=%s",
            (current.tenant_id,),
        )
    state.assert_lease(current, lease, now=NOW)
    with state.guard_leased_io(current, lease, clock=lambda: NOW) as check:
        check()
    result = state.advance_cursor(current, lease, command(current).capture_id, now=NOW)
    assert result.cursor.cursor_version == 1 and result.receipt == recorded.receipt
    assert objects.write_count == broker.publish_count == 1
