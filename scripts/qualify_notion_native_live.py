"""Content-safe native Notion live qualification through durable canonical Evidence.

This runner intentionally performs no model or Think work. It discovers every page and data
source visible to the supplied integration token, persists exact provider bytes to the configured
S3-compatible store, confirms raw Kafka delivery, and uses the existing Notion aggregate worker
to write canonical document Evidence to PostgreSQL.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
from confluent_kafka import Consumer
from psycopg import Connection
from pydantic import SecretStr

from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateDeliveryStatusV1,
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.app.notion_installation_authority import (
    PostgresNotionInstallationAuthorityStore,
    notion_authority_digest_v1,
)
from fyralis.app.notion_single_operator_authorization import (
    NotionSingleOperatorAuthorizationV1,
    PostgresNotionSingleOperatorAuthorizationStore,
    notion_resource_compartment_v1,
)
from fyralis.connectors import (
    AcquisitionResourceV1,
    KafkaConfirmedPublisher,
    KafkaManualConsumer,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    S3RawObjectStore,
    S3RawObjectStoreConfig,
)
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.notion import (
    NotionDataSourceAuthorityV1,
    NotionDataSourceResourceClientV1,
    NotionDiscoveryClientV1,
    NotionDiscoveryConfigV1,
    NotionGovernedAcquisitionWorker,
    NotionInstallationAuthorityV1,
    NotionProviderFreeAcquisitionConfigV1,
    NotionProviderFreeDataSourceConfigV1,
    NotionResourceClientV1,
    NotionResourceInaccessible,
    NotionRuntimeCredentialV1,
    NotionTrustedDataSourceV1,
    NotionTrustedPageV1,
    notion_acquisition_installation_v1,
    notion_data_source_acquisition_installation_v1,
    notion_selected_data_source_resources_v1,
    notion_selected_page_resources_v1,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)

NOTION_VERSION = "2025-09-03"
RAW_TOPIC = "fyralis.v1.raw.notion"


class _QualificationAcquisitionState(PostgresAcquisitionState):
    """Preserve explicit inaccessible dispositions across parent rediscovery."""

    def __init__(self, connect: Callable[[], Connection[Any]]) -> None:
        super().__init__(connect)
        self._qualification_connect = connect

    def register_resource(self, resource: AcquisitionResourceV1, *, now: datetime) -> None:
        with self._qualification_connect() as connection:
            row = connection.execute(
                """
                SELECT enabled FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (
                    resource.tenant_id,
                    resource.source_instance_id,
                    resource.connector_installation_id,
                    resource.installation_generation,
                    resource.resource_id,
                    resource.lane.value,
                ),
            ).fetchone()
        if row == (False,):
            return
        super().register_resource(resource, now=now)


def _required(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"{name} is required")
    return value


def _digest_json(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _connection_factory(database_url: str) -> Callable[[], Connection[Any]]:
    def connect() -> Connection[Any]:
        return psycopg.connect(database_url)

    return connect


def _verify_required_schema(connect: Callable[[], Connection[Any]]) -> str:
    required = (
        "connector_runtime.ingestion_installations",
        "connector_runtime.ingestion_resources",
        "connector_runtime.raw_capture_attempts",
        "connector_runtime.notion_installation_authorities",
        "connector_runtime.notion_single_operator_authorizations",
        "evidence.items",
        "evidence.document_heads",
        "evidence.document_revisions",
        "evidence.document_revision_sections",
    )
    with connect() as connection:
        row = connection.execute("SELECT current_database()").fetchone()
        if row is None:
            raise RuntimeError("PostgreSQL did not report its current database")
        database_name = str(row[0])
        for relation in required:
            if connection.execute("SELECT to_regclass(%s)", (relation,)).fetchone() != (relation,):
                raise RuntimeError(f"required Notion qualification relation is absent: {relation}")
    return database_name


def _drain_acquisition(
    worker: NotionGovernedAcquisitionWorker,
    *,
    now: datetime,
    label: str,
    maximum: int = 100_000,
) -> tuple[datetime, int, int]:
    inaccessible = 0
    successful = 0
    for _attempt in range(maximum):
        try:
            result = worker.process_one(now=now)
        except NotionResourceInaccessible:
            inaccessible += 1
            now += timedelta(microseconds=2)
            continue
        if result is None:
            print(
                json.dumps({"stage": label, "captures": successful, "inaccessible": inaccessible}),
                flush=True,
            )
            return now, successful, inaccessible
        successful += 1
        now += timedelta(microseconds=2)
        if successful % 100 == 0:
            print(json.dumps({"stage": label, "captures": successful}), flush=True)
    raise RuntimeError(f"{label} acquisition bound exceeded")


def _database_counts(
    connect: Callable[[], Connection[Any]], tenant_id: str, source_instance_id: str
) -> dict[str, int]:
    with connect() as connection:
        connection.execute("SELECT set_config('fyralis.tenant_id', %s, false)", (tenant_id,))
        queries = {
            "evidence_items": """
                SELECT count(*) FROM evidence.items
                WHERE tenant_id = %s AND source_instance_id = %s
            """,
            "document_heads": """
                SELECT count(*) FROM evidence.document_heads
                WHERE tenant_id = %s AND source_instance_id = %s
            """,
            "document_revisions": """
                SELECT count(*) FROM evidence.document_revisions
                WHERE tenant_id = %s AND source_instance_id = %s
            """,
            "document_sections": """
                SELECT count(*) FROM evidence.document_revision_sections
                WHERE tenant_id = %s AND source_instance_id = %s
            """,
            "raw_receipts": """
                SELECT count(*) FROM connector_runtime.raw_capture_attempts
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND status = 'complete'
                  AND receipt_payload IS NOT NULL AND receipt_digest IS NOT NULL
            """,
            "inaccessible_resources": """
                SELECT count(*) FROM connector_runtime.ingestion_resources
                WHERE tenant_id = %s AND source_instance_id = %s AND enabled = false
            """,
        }
        counts: dict[str, int] = {}
        for name, query in queries.items():
            row = connection.execute(query, (tenant_id, source_instance_id)).fetchone()
            if row is None:
                raise RuntimeError("Notion qualification count query returned no row")
            counts[name] = int(row[0])
        return counts


def _inaccessible_resource_digest(
    connect: Callable[[], Connection[Any]], tenant_id: str, source_instance_id: str
) -> str:
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT resource_id FROM connector_runtime.ingestion_resources
            WHERE tenant_id = %s AND source_instance_id = %s AND enabled = false
            ORDER BY connector_installation_id, resource_id, lane
            """,
            (tenant_id, source_instance_id),
        ).fetchall()
    return _digest_json([hashlib.sha256(str(row[0]).encode()).hexdigest() for row in rows])


def _authorization_observed_at(
    connect: Callable[[], Connection[Any]],
    *,
    tenant_id: str,
    source_instance_id: str,
    connector_installation_id: str,
    fallback: datetime,
) -> datetime:
    with connect() as connection:
        row = connection.execute(
            """
            SELECT min(observed_at)
            FROM connector_runtime.notion_single_operator_authorizations
            WHERE tenant_id = %s AND source_instance_id = %s
              AND connector_installation_id = %s
            """,
            (tenant_id, source_instance_id, connector_installation_id),
        ).fetchone()
    if row is None or row[0] is None:
        return fallback
    observed = row[0]
    if not isinstance(observed, datetime):
        raise RuntimeError("stored Notion authorization clock is malformed")
    return observed


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-search-pages", type=int, default=1_000)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    token = _required("FYRALIS_COMPANY_NOTION_TOKEN")
    database_url = _required("FYRALIS_DATABASE_URL")
    tenant_id = TenantId(os.environ.get("FYRALIS_NOTION_LIVE_TENANT", "tenant-notion-live"))
    principal_id = PrincipalId("notion-live-operator")
    started_at = datetime.now(UTC)
    http_limits = SourceHttpLimitsV1(
        minimum_request_interval_milliseconds=350,
        max_attempts=4,
        request_timeout_seconds=30,
    )
    discovery = NotionDiscoveryClientV1(
        NotionDiscoveryConfigV1(
            base_url="https://api.notion.com",
            notion_version=NOTION_VERSION,
            http_limits=http_limits,
            max_search_pages=args.max_search_pages,
            page_size=100,
        ),
        SourceRuntimeCredentialV1(secret=SecretStr(token)),
    ).discover()
    if not discovery.pages and not discovery.data_sources:
        raise RuntimeError("Notion discovery returned no accessible resources")
    inventory_digest = _digest_json(
        {
            "pages": sorted(item.page_id for item in discovery.pages),
            "data_sources": sorted(item.data_source_id for item in discovery.data_sources),
        }
    )
    workspace_digest = hashlib.sha256(discovery.workspace_identity.encode()).hexdigest()
    source_instance_id = SourceInstanceId(f"notion:live:{workspace_digest[:16]}")
    print(
        json.dumps(
            {
                "stage": "discovery",
                "pages": len(discovery.pages),
                "data_sources": len(discovery.data_sources),
                "inventory_digest": inventory_digest,
            },
            sort_keys=True,
        ),
        flush=True,
    )

    connect = _connection_factory(database_url)
    database_name = _verify_required_schema(connect)

    kafka = KafkaRuntimeConfig(
        bootstrap_servers="127.0.0.1:9092",
        client_id=f"notion-live-{uuid.uuid4().hex[:12]}",
        security_protocol="PLAINTEXT",
        allow_insecure_plaintext=True,
        poll_timeout_seconds=1,
        topic_partitions=3,
    )
    raw_consumer = Consumer(
        {
            "bootstrap.servers": kafka.bootstrap_servers,
            "group.id": f"notion-live-{uuid.uuid4().hex}",
            "client.id": f"notion-live-consumer-{uuid.uuid4().hex[:8]}",
            "security.protocol": "PLAINTEXT",
            "enable.auto.commit": False,
            "enable.auto.offset.store": False,
            "auto.offset.reset": "latest",
            "allow.auto.create.topics": False,
            "partition.assignment.strategy": "cooperative-sticky",
            "max.poll.interval.ms": 3_600_000,
        }
    )
    consumer = KafkaManualConsumer(
        kafka,
        topics=(RAW_TOPIC,),
        group_id=f"notion-live-wrapper-{uuid.uuid4().hex}",
        consumer=raw_consumer,
    )
    consumer.check_ready()
    consumer.poll()  # establish latest offsets before this qualification publishes

    objects_config = S3RawObjectStoreConfig(
        bucket=os.environ.get("FYRALIS_LOCAL_RAW_BUCKET", "fyralis-v1-raw"),
        endpoint_url="http://127.0.0.1:9000",
        allow_insecure_http=True,
        region=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        retention_class="native-notion-live",
    )
    objects = S3RawObjectStore(objects_config)
    publisher = KafkaConfirmedPublisher(kafka)
    objects.check_ready()
    publisher.check_ready(topics=(RAW_TOPIC,))

    state = _QualificationAcquisitionState(connect)
    authority_store = PostgresNotionInstallationAuthorityStore(connect)
    authorization_store = PostgresNotionSingleOperatorAuthorizationStore(connect)
    credential = NotionRuntimeCredentialV1(secret=SecretStr(token))
    now = started_at
    installations: list[tuple[Any, Any, NotionGovernedAcquisitionWorker]] = []
    inaccessible_resource_digests: list[str] = []

    def disable_inaccessible(resource: AcquisitionResourceV1) -> None:
        with connect() as connection:
            changed = connection.execute(
                """
                UPDATE connector_runtime.ingestion_resources
                SET enabled = false, updated_at = %s
                WHERE tenant_id = %s AND source_instance_id = %s
                  AND connector_installation_id = %s AND installation_generation = %s
                  AND resource_id = %s AND lane = %s
                """,
                (
                    datetime.now(UTC),
                    resource.tenant_id,
                    resource.source_instance_id,
                    resource.connector_installation_id,
                    resource.installation_generation,
                    resource.resource_id,
                    resource.lane.value,
                ),
            ).rowcount
        if changed != 1:
            raise RuntimeError("inaccessible Notion resource could not be disabled exactly once")
        inaccessible_resource_digests.append(
            hashlib.sha256(resource.resource_id.encode()).hexdigest()
        )

    if discovery.pages:
        page_authority = NotionInstallationAuthorityV1(
            enabled=True,
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
            connector_installation_id=f"notion-live-pages-{workspace_digest[:12]}",
            installation_generation=1,
            workspace_id=discovery.workspace_identity,
            selected_pages=tuple(
                NotionTrustedPageV1(
                    page_id=item.page_id,
                    display_name=item.display_name,
                    access=AccessLabel(
                        tenant_id=tenant_id,
                        required_compartments=frozenset(
                            {notion_resource_compartment_v1("pages", item.page_id)}
                        ),
                    ),
                )
                for item in discovery.pages
            ),
        )
        page_installation = notion_acquisition_installation_v1(
            page_authority,
            authority_digest=notion_authority_digest_v1(page_authority),
            credential_reference="secret://native-ingestion-testing/notion-token",
        )
        state.register_installation(page_installation, now=now)
        authority_store.record(page_authority, recorded_at=now)
        page_authorized_at = _authorization_observed_at(
            connect,
            tenant_id=str(tenant_id),
            source_instance_id=str(source_instance_id),
            connector_installation_id=page_installation.connector_installation_id,
            fallback=now,
        )
        for item in discovery.pages:
            authorization_store.record(
                NotionSingleOperatorAuthorizationV1(
                    tenant_id=tenant_id,
                    source_instance_id=source_instance_id,
                    connector_installation_id=page_installation.connector_installation_id,
                    installation_generation=1,
                    authority_kind="pages",
                    resource_id=item.page_id,
                    principal_id=principal_id,
                    policy_version=1,
                    observed_at=page_authorized_at,
                ),
                authority=page_authority,
            )
        for resource in notion_selected_page_resources_v1(
            page_installation, authority=page_authority
        ):
            state.register_resource(resource, now=now)
        page_client = NotionResourceClientV1(
            NotionProviderFreeAcquisitionConfigV1(
                authority=page_authority,
                base_url="https://api.notion.com",
                notion_version=NOTION_VERSION,
                http_limits=http_limits,
            ),
            credential,
            current_authority=lambda: page_authority,
        )
        installations.append(
            (
                page_installation,
                page_authority,
                NotionGovernedAcquisitionWorker(
                    state=state,
                    installation=page_installation,
                    client=page_client,
                    objects=objects,
                    broker=publisher,
                    owner_id="notion-live-pages",
                    on_inaccessible=disable_inaccessible,
                ),
            )
        )

    if discovery.data_sources:
        data_authority = NotionDataSourceAuthorityV1(
            enabled=True,
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
            connector_installation_id=f"notion-live-data-{workspace_digest[:12]}",
            installation_generation=1,
            workspace_id=discovery.workspace_identity,
            selected_data_sources=tuple(
                NotionTrustedDataSourceV1(
                    data_source_id=item.data_source_id,
                    display_name=item.display_name,
                    access=AccessLabel(
                        tenant_id=tenant_id,
                        required_compartments=frozenset(
                            {notion_resource_compartment_v1("data_sources", item.data_source_id)}
                        ),
                    ),
                )
                for item in discovery.data_sources
            ),
        )
        data_installation = notion_data_source_acquisition_installation_v1(
            data_authority,
            authority_digest=notion_authority_digest_v1(data_authority),
            credential_reference="secret://native-ingestion-testing/notion-token",
        )
        state.register_installation(data_installation, now=now)
        authority_store.record(data_authority, recorded_at=now)
        data_authorized_at = _authorization_observed_at(
            connect,
            tenant_id=str(tenant_id),
            source_instance_id=str(source_instance_id),
            connector_installation_id=data_installation.connector_installation_id,
            fallback=now,
        )
        for data_item in discovery.data_sources:
            authorization_store.record(
                NotionSingleOperatorAuthorizationV1(
                    tenant_id=tenant_id,
                    source_instance_id=source_instance_id,
                    connector_installation_id=data_installation.connector_installation_id,
                    installation_generation=1,
                    authority_kind="data_sources",
                    resource_id=data_item.data_source_id,
                    principal_id=principal_id,
                    policy_version=1,
                    observed_at=data_authorized_at,
                ),
                authority=data_authority,
            )
        for resource in notion_selected_data_source_resources_v1(
            data_installation, authority=data_authority
        ):
            state.register_resource(resource, now=now)
        data_client = NotionDataSourceResourceClientV1(
            NotionProviderFreeDataSourceConfigV1(
                authority=data_authority,
                base_url="https://api.notion.com",
                notion_version=NOTION_VERSION,
                http_limits=http_limits,
            ),
            credential,
            current_authority=lambda: data_authority,
        )
        installations.append(
            (
                data_installation,
                data_authority,
                NotionGovernedAcquisitionWorker(
                    state=state,
                    installation=data_installation,
                    client=data_client,
                    objects=objects,
                    broker=publisher,
                    owner_id="notion-live-data-sources",
                    on_inaccessible=disable_inaccessible,
                ),
            )
        )

    capture_counts: dict[str, int] = {}
    for installation, _authority, worker in installations:
        now, count, inaccessible = _drain_acquisition(
            worker,
            now=now,
            label=f"initial-{installation.connector_installation_id}",
        )
        capture_counts[f"initial:{installation.connector_installation_id}"] = count
        capture_counts[f"initial_inaccessible:{installation.connector_installation_id}"] = (
            inaccessible
        )
    now += timedelta(minutes=6)
    for installation, _authority, worker in installations:
        now, count, inaccessible = _drain_acquisition(
            worker,
            now=now,
            label=f"reconcile-{installation.connector_installation_id}",
        )
        capture_counts[f"reconcile:{installation.connector_installation_id}"] = count
        capture_counts[f"reconcile_inaccessible:{installation.connector_installation_id}"] = (
            inaccessible
        )

    publisher.close()
    capability = build_persisted_notion_aggregate_capability(
        connect,
        objects=objects,
        clock=FrozenClock(now + timedelta(minutes=1)),
    )
    aggregate = NotionAggregateWorker(
        consumer=consumer,
        installation_loader=PostgresNotionAcquisitionInstallationLoader(connect),
        capability=capability,
    )
    projected = not_ready = ignored = empty_polls = 0
    while empty_polls < 5:
        outcome = aggregate.process_one()
        if outcome is None:
            empty_polls += 1
            continue
        empty_polls = 0
        if outcome.status is NotionAggregateDeliveryStatusV1.PROJECTED:
            projected += outcome.projection_count
        elif outcome.status is NotionAggregateDeliveryStatusV1.NOT_READY:
            not_ready += 1
        else:
            ignored += 1
        if (projected + not_ready + ignored) % 100 == 0:
            print(
                json.dumps(
                    {
                        "stage": "aggregate",
                        "projected_documents": projected,
                        "not_ready_triggers": not_ready,
                        "ignored_deliveries": ignored,
                    }
                ),
                flush=True,
            )

    counts = _database_counts(connect, str(tenant_id), source_instance_id)
    if counts["evidence_items"] == 0 or counts["document_heads"] == 0:
        raise RuntimeError("Notion live qualification produced no canonical Evidence")
    receipt = {
        "schema_version": "notion-native-live-qualification-v1",
        "started_at": started_at.isoformat(),
        "completed_at": datetime.now(UTC).isoformat(),
        "workspace_identity_digest": workspace_digest,
        "inventory_digest": inventory_digest,
        "discovered_page_count": len(discovery.pages),
        "discovered_data_source_count": len(discovery.data_sources),
        "capture_counts": capture_counts,
        "inaccessible_resource_count": counts["inaccessible_resources"],
        "inaccessible_resource_digest": _inaccessible_resource_digest(
            connect, str(tenant_id), str(source_instance_id)
        ),
        "aggregate": {
            "projected_documents": projected,
            "not_ready_triggers": not_ready,
            "ignored_deliveries": ignored,
        },
        "database": counts,
        "database_name": database_name,
        "coverage": {
            "search_exhausted_within_page_bound": True,
            "workspace_inventory_complete": False,
            "historical_versions_complete": False,
            "absence_is_deletion": False,
        },
        "model_or_think_runs": 0,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, sort_keys=True), flush=True)
    consumer.close()
    objects.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"Notion native live qualification failed: {error}", file=sys.stderr)
        raise
