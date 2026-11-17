"""Queued managed Notion generations progress using exact native receipts and nonowner roles."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateDeliveryStatusV1,
    NotionAggregateWorker,
    NotionInstallationUnavailable,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.app.notion_ingestion_service_authorization import (
    NotionIngestionServiceAuthorizationIssuerV1,
)
from fyralis.app.notion_installation_authority import PostgresNotionInstallationAuthorityStore
from fyralis.app.notion_single_operator_authorization import (
    PostgresNotionSingleOperatorAuthorizationStore,
)
from fyralis.app.source_activation_notion import NotionActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.notion.types import (
    NotionInstallationConfigV1,
    NotionTrialLimitsV1,
    NotionTrustedPageV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from tests.app.test_notion_managed_g0_postgres import NOW, responses
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


class Queue:
    def __init__(self, deliveries):
        self.deliveries = list(deliveries)
        self.commits = []

    def poll(self):
        return self.deliveries.pop(0) if self.deliveries else None

    def commit_durable(self, receipt):
        self.commits.append(receipt)


def test_queued_superseded_setup_and_inactive_notion_raw_fences_then_current_publishes():
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-queue")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate = factory("source-runtime"), factory("notion-aggregate")
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector, instance = "notion-queue", "notion:queue"
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        moment = [NOW]
        clock = FrozenClock(NOW + timedelta(hours=1))

        def config(gen):
            return NotionInstallationConfigV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=gen,
                enabled=True,
                base_url="https://api.notion.com",
                expected_workspace_identity="notion-workspace-synthetic",
                credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
                allowed_page_ids=frozenset({"page-root"}),
                selected_pages=(
                    NotionTrustedPageV1(
                        page_id="page-root",
                        display_name="Root",
                        access=AccessLabel(tenant_id=tenant),
                    ),
                ),
                notion_version="2022-06-28",
                http_limits=SourceHttpLimitsV1(),
                limits=NotionTrialLimitsV1(page_size=2, max_pages=10),
            )

        def activate(lc):
            gen = lc.snapshot.installation_generation
            lc.record_authorization_ready(
                installation_generation=gen,
                secret_reference=SourceSecretReferenceV1(
                    secret_id="secret://synthetic/notion/token"
                ),
            )
            lc.record_authority_verified(
                installation_generation=gen, authority_reference="notion-workspace-synthetic"
            )
            lc.record_scope_selected(installation_generation=gen, scope_ids=("page-root",))
            lc.record_bounded_canary_passed(installation_generation=gen, item_count=1)
            lc.record_ready(installation_generation=gen)
            lc.activate(installation_generation=gen)

        def capture(gen, origin):
            artifact = config(gen)
            provider = NotionActivationBindingProviderV1(
                state=PostgresAcquisitionState(source),
                authorities=PostgresNotionInstallationAuthorityStore(source),
                record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                    source
                ).issue,
                load_enabled=lambda: artifact,
                load_lifecycle=lambda _: store.load(
                    connector_installation_id=connector, installation_generation=gen
                ),
                resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                credential_reference="secret://synthetic/notion/token",
                objects=objects,
                broker=broker,
                owner_id="native-queue",
                now=lambda: moment[0],
                provider_free_base_url=origin,
            )
            runner = provider()[0].runner
            for tick in range(4):
                assert (
                    runner.worker.process_one(now=moment[0] + timedelta(microseconds=tick))
                    is not None
                )
            assert runner.worker.process_one(now=moment[0] + timedelta(minutes=5)) is not None
            offset = len(broker.messages) - 1
            return RawDeliveryV1(
                stream_name="fyralis.v1.raw.notion",
                partition=0,
                offset=offset,
                message=broker.messages[offset],
            )

        loader = PostgresNotionAcquisitionInstallationLoader(aggregate, expected_tenant_id=tenant)
        capability = build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=clock
        )

        def worker(queue):
            return NotionAggregateWorker(
                queue,
                loader,
                capability,
                expected_tenant_id=tenant,
                validate_fenced_delivery=loader.validate_fenced_delivery,
            )

        def count():
            with aggregate() as connection:
                return connection.execute(
                    "SELECT count(*) FROM evidence.items WHERE tenant_id=%s", (tenant,)
                ).fetchone()[0]

        first = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=1,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        activate(first)
        with mock_source(responses() + responses()) as (origin, _requests):
            old = capture(1, origin)
            assert count() == 0
            first.disconnect(installation_generation=1)
            successor = store.start_successor(
                connector_installation_id=connector, predecessor_generation=1
            )
            # SETUP already fences old raw before a new native acquisition installation exists.
            for _ in range(2):
                queue = Queue([old])
                assert worker(queue).process_one().status is NotionAggregateDeliveryStatusV1.FENCED
                assert [receipt.outcome for receipt in queue.commits] == ["NO_ROUTE_COMPLETE"]
            assert count() == 0
            payload = json.loads(old.message)
            payload["object_content_digest"] = "e" * 64
            bad = old.model_copy(
                update={
                    "message": json.dumps(
                        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    ).encode()
                }
            )
            queue = Queue([bad])
            with pytest.raises(ValueError, match="durable V3 custody"):
                worker(queue).process_one()
            assert queue.commits == []
            for changes in (
                {"installation_generation": 99},
                {"connector_installation_id": "unknown-connector"},
            ):
                queue = Queue(
                    [
                        old.model_copy(
                            update={
                                "message": json.dumps(
                                    dict(json.loads(old.message), **changes),
                                    ensure_ascii=False,
                                    sort_keys=True,
                                    separators=(",", ":"),
                                ).encode()
                            }
                        )
                    ]
                )
                with pytest.raises(NotionInstallationUnavailable):
                    worker(queue).process_one()
                assert queue.commits == []
            activate(successor)
            moment[0] = NOW + timedelta(minutes=10)
            current = capture(2, origin)
            queue = Queue([old, current])
            current_worker = worker(queue)
            assert current_worker.process_one().status is NotionAggregateDeliveryStatusV1.FENCED
            assert current_worker.process_one().status is NotionAggregateDeliveryStatusV1.PROJECTED
            assert [receipt.offset for receipt in queue.commits] == [old.offset, current.offset]
            assert [receipt.outcome for receipt in queue.commits] == [
                "NO_ROUTE_COMPLETE",
                "EVIDENCE_STORED_PENDING_GROUNDING",
            ]
            assert count() > 0
            assertion = AuthorityAssertionV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=2,
                source_type="notion",
            )
            authority = PostgresNotionInstallationAuthorityStore(aggregate).load_pages(assertion)
            _, principal = PostgresNotionSingleOperatorAuthorizationStore(aggregate).load_page(
                authority, "page-root"
            )
            ledger = EvidenceLedger(aggregate, clock=clock)
            assert (
                ledger.document_manifest(tenant, instance, "notion:page:page-root", principal)
                is not None
            )
            unchanged = count()
            queue = Queue([old, current])
            restarted = worker(queue)
            assert restarted.process_one().status is NotionAggregateDeliveryStatusV1.FENCED
            assert restarted.process_one().status is NotionAggregateDeliveryStatusV1.PROJECTED
            assert count() == unchanged
            current_lc = store.load(connector_installation_id=connector, installation_generation=2)
            current_lc.pause(installation_generation=2)
            queue = Queue([current])
            assert worker(queue).process_one().status is NotionAggregateDeliveryStatusV1.FENCED
            assert count() == unchanged and len(queue.commits) == 1
            assert (
                ledger.document_manifest(tenant, instance, "notion:page:page-root", principal)
                is None
            )
            # Historical custody remains intact; fenced handling did not fetch or publish bodies.
            message = deserialize_raw_capture_message(old.message)
            assert objects.read(message.object_key)
