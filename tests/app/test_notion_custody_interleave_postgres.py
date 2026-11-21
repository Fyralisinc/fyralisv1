"""Real producer publication/receipt/cursor interleavings cannot crash or skip raw deliveries."""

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
from fyralis.connectors.notion.managed_types import (
    ManagedNotionInstallationConfigV2,
    managed_notion_authority_v2,
)
from fyralis.connectors.notion.types import NotionTrialLimitsV1, NotionTrustedDataSourceV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from tests.app.test_notion_managed_resources_postgres import NOW
from tests.app.test_notion_visibility_lifecycle_postgres import lifecycle_provider
from tests.deployment.test_database_access_postgres import _disposable_database


class QueuedConsumer:
    def __init__(self):
        self.deliveries = []
        self.commits = []
        self.polls = 0
        self.fail_next = False

    def poll(self):
        self.polls += 1
        return self.deliveries.pop(0) if self.deliveries else None

    def commit_durable(self, receipt):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("synthetic acknowledgement failure")
        self.commits.append(receipt)


def test_native_broker_before_receipt_holds_then_current_publishes_and_recorded_fences_ack():
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-custody")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate = factory("source-runtime"), factory("notion-aggregate")
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector, instance = "notion-custody", "notion:custody"
        objects = InMemoryRawObjectStore()
        consumer = QueuedConsumer()
        clock = FrozenClock(NOW + timedelta(hours=1))
        moment = [NOW + timedelta(minutes=2)]
        config = ManagedNotionInstallationConfigV2(
            tenant_id=tenant,
            source_instance_id=instance,
            connector_installation_id=connector,
            installation_generation=1,
            enabled=True,
            base_url="https://api.notion.com",
            expected_workspace_identity="workspace-synthetic",
            authorized_bot_id="bot-synthetic",
            credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
            selected_data_sources=(
                NotionTrustedDataSourceV1(
                    data_source_id="table-alpha",
                    display_name="Tasks",
                    access=AccessLabel(tenant_id=tenant),
                ),
            ),
            http_limits=SourceHttpLimitsV1(),
            limits=NotionTrialLimitsV1(page_size=2, max_pages=10),
        )
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=1,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=1,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/notion/token"),
        )
        lifecycle.record_authority_verified(
            installation_generation=1, authority_reference="workspace-synthetic"
        )
        lifecycle.record_scope_selected(installation_generation=1, scope_ids=config.scope_ids)
        lifecycle.record_bounded_canary_passed(installation_generation=1, item_count=1)
        lifecycle.record_ready(installation_generation=1)
        lifecycle.activate(installation_generation=1)
        capability = build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=clock
        )
        loader = PostgresNotionAcquisitionInstallationLoader(aggregate, expected_tenant_id=tenant)
        aggregate_worker = NotionAggregateWorker(
            consumer,
            loader,
            capability,
            expected_tenant_id=tenant,
            visibility_observer=capability.visibility_observer,
            validate_fenced_delivery=loader.validate_fenced_delivery,
        )
        phases = []
        last = [None]
        fence_next = [False]
        fenced_capture = [None]

        class InterleavingBroker(InMemoryRawBroker):
            def publish_confirmed(self, **kwargs):
                receipt = super().publish_confirmed(**kwargs)
                delivery = RawDeliveryV1(
                    stream_name=receipt.stream_name,
                    partition=receipt.partition,
                    offset=receipt.offset,
                    message=self.messages[receipt.offset],
                )
                last[0] = delivery
                consumer.deliveries.append(delivery)
                before = len(consumer.commits)
                assert (
                    aggregate_worker.process_one().status is NotionAggregateDeliveryStatusV1.PENDING
                )
                polls = consumer.polls
                assert (
                    aggregate_worker.process_one().status is NotionAggregateDeliveryStatusV1.PENDING
                )
                assert consumer.polls == polls and len(consumer.commits) == before
                message = deserialize_raw_capture_message(delivery.message)
                # Even PREPARED is not a license to defer an inconsistent or unknown capture.
                for changes in ({"object_content_digest": "e" * 64}, {"capture_id": "f" * 32}):
                    wire = json.dumps(
                        dict(json.loads(delivery.message), **changes),
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                    bad_consumer = QueuedConsumer()
                    bad_consumer.deliveries.append(delivery.model_copy(update={"message": wire}))
                    bad_worker = NotionAggregateWorker(
                        bad_consumer,
                        loader,
                        capability,
                        expected_tenant_id=tenant,
                        visibility_observer=capability.visibility_observer,
                        validate_fenced_delivery=loader.validate_fenced_delivery,
                    )
                    with pytest.raises(ValueError):
                        bad_worker.process_one()
                    assert bad_consumer.commits == []
                phases.append(("prepared", message.resource_kind))
                return receipt

        broker = InterleavingBroker()

        def after_stage(stage):
            if stage != "custody_recorded":
                return
            delivery = last[0]
            message = deserialize_raw_capture_message(delivery.message)
            polls = consumer.polls
            if fence_next[0]:
                lifecycle.disconnect(installation_generation=1)
                store.start_successor(connector_installation_id=connector, predecessor_generation=1)
                consumer.fail_next = True
                with pytest.raises(RuntimeError, match="acknowledgement failure"):
                    aggregate_worker.process_one()
                assert (
                    aggregate_worker.process_one().status is NotionAggregateDeliveryStatusV1.FENCED
                )
                assert consumer.polls == polls
                fenced_capture[0] = message.capture_id
                raise RuntimeError("stop after fenced recorded custody")
            outcome = aggregate_worker.process_one()
            if message.resource_kind == "notion_data_source_query":
                assert outcome.status is NotionAggregateDeliveryStatusV1.PENDING
            elif message.resource_kind == "notion_resource_access_observation":
                assert outcome.status is NotionAggregateDeliveryStatusV1.WITHDRAWN
            else:
                assert outcome.projection_count == 0
            assert consumer.polls == polls
            phases.append(("recorded", message.resource_kind))

        with lifecycle_provider() as (origin, state):
            provider = NotionActivationBindingProviderV1(
                state=PostgresAcquisitionState(source),
                authorities=PostgresNotionInstallationAuthorityStore(source),
                record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                    source
                ).issue,
                load_enabled=lambda: config,
                load_lifecycle=lambda _: store.load(
                    connector_installation_id=connector, installation_generation=1
                ),
                resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                credential_reference="secret://synthetic/notion/token",
                objects=objects,
                broker=broker,
                owner_id="interleaved-native",
                now=lambda: moment[0],
                provider_free_base_url=origin,
            )
            runner = provider()[0].runner
            runner.worker.after_stage = after_stage
            outcomes = []
            for minute in (2, 7):
                for tick in range(40):
                    result = runner.worker.process_one(
                        now=NOW + timedelta(minutes=minute, microseconds=tick)
                    )
                    if result is None:
                        break
                    if aggregate_worker._held_delivery:
                        outcome = aggregate_worker.process_one()
                        outcomes.append(outcome)
                        assert outcome.status is not NotionAggregateDeliveryStatusV1.PENDING
            assert any(outcome.projection_count == 2 for outcome in outcomes)
            authority = managed_notion_authority_v2(config)
            principal, _ = PostgresNotionSingleOperatorAuthorizationStore(
                aggregate
            ).load_data_source(authority, "table-alpha")
            ledger = EvidenceLedger(aggregate, clock=clock)
            key = "notion:data_source:table-alpha:page:row-one"
            assert ledger.document_manifest(tenant, instance, key, principal) is not None
            state["denied"]["/v1/pages/row-one"] = 404
            for tick in range(40):
                result = runner.worker.process_one(
                    now=NOW + timedelta(minutes=12, microseconds=tick)
                )
                if result is None:
                    break
                if aggregate_worker._held_delivery:
                    aggregate_worker.process_one()
            assert ledger.document_manifest(tenant, instance, key, principal) is None
            assert ("recorded", "notion_resource_access_observation") in phases
            fence_next[0] = True
            with pytest.raises(RuntimeError, match="stop after fenced recorded custody"):
                runner.worker.process_one(now=NOW + timedelta(minutes=17))
            with source() as connection:
                assert connection.execute(
                    "SELECT status FROM connector_runtime.raw_capture_attempts "
                    "WHERE tenant_id=%s AND capture_id=%s",
                    (tenant, fenced_capture[0]),
                ).fetchone() == ("custody_recorded",)
            assert consumer.commits[-1].outcome == "NO_ROUTE_COMPLETE"
            assert not aggregate_worker._held_delivery
