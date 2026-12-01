"""Actual bounded Notion resource observations preserve peer documents and reversible access."""

from __future__ import annotations

from datetime import timedelta

import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
    NotionAggregateWorker,
    PostgresNotionAcquisitionInstallationLoader,
)
from fyralis.app.notion_coverage_state import PostgresNotionCoverageStoreV1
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
from fyralis.connectors.notion.types import (
    NotionTrialLimitsV1,
    NotionTrustedDataSourceV1,
)
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, TenantId
from tests.app.test_notion_aggregate_fences_postgres import Queue
from tests.app.test_notion_custody_interleave_postgres import QueuedConsumer
from tests.app.test_notion_managed_resources_postgres import NOW
from tests.app.test_notion_visibility_lifecycle_postgres import lifecycle_provider
from tests.deployment.test_database_access_postgres import _disposable_database


def test_complete_current_row_publishes_before_unrelated_rows_and_query_seal(monkeypatch):
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-lifecycle")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate, _route = (
            factory("source-runtime"),
            factory("notion-aggregate"),
            factory("document-projection"),
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector, instance = "notion-lifecycle", "notion:lifecycle"
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        moment = [NOW + timedelta(minutes=2)]

        class Clock:
            def now(self):
                return moment[0]

        clock = Clock()
        artifact = ManagedNotionInstallationConfigV2(
            tenant_id=tenant,
            source_instance_id=instance,
            connector_installation_id=connector,
            installation_generation=1,
            enabled=True,
            base_url="https://api.notion.com",
            expected_workspace_identity="workspace-synthetic",
            authorized_bot_id="bot-synthetic",
            credential_reference=EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
            selected_pages=(),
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
        lc = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=1,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        lc.record_authorization_ready(
            installation_generation=1,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/notion/token"),
        )
        lc.record_authority_verified(
            installation_generation=1, authority_reference="workspace-synthetic"
        )
        lc.record_scope_selected(installation_generation=1, scope_ids=artifact.scope_ids)
        lc.record_bounded_canary_passed(installation_generation=1, item_count=2)
        lc.record_ready(installation_generation=1)
        lc.activate(installation_generation=1)
        loader = PostgresNotionAcquisitionInstallationLoader(aggregate, expected_tenant_id=tenant)
        coverage_store = PostgresNotionCoverageStoreV1(aggregate, tenant_id=tenant)
        recorded = []

        def record(*args):
            recorded.append(args)
            coverage_store.record(*args)

        capability = build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=clock, record_coverage=record
        )

        outcomes = []

        def trigger(delivery):
            queue = Queue([delivery])
            result = NotionAggregateWorker(
                queue,
                loader,
                capability,
                expected_tenant_id=tenant,
                validate_fenced_delivery=loader.validate_fenced_delivery,
                visibility_observer=capability.visibility_observer,
            ).process_one()
            assert len(queue.commits) == 1
            outcomes.append(result)
            return result

        changed = [False]
        edited_at = [NOW + timedelta(minutes=1)]

        def transform(path, body):
            rows = (
                body["results"]
                if path.endswith("/query")
                else ([body] if path == "/v1/pages/row-one" else [])
            )
            for row in rows:
                if row.get("id") == "row-one":
                    row["last_edited_time"] = edited_at[0].isoformat()
            if changed[0] and path == "/v1/blocks/row-one/children":
                value = "F0-current-row-change"
                body["results"][0]["paragraph"]["rich_text"] = [
                    {"type": "text", "plain_text": value, "text": {"content": value}}
                ]
            return body

        with lifecycle_provider(transform) as (origin, _provider_state):

            def provider():
                return NotionActivationBindingProviderV1(
                    state=PostgresAcquisitionState(source),
                    authorities=PostgresNotionInstallationAuthorityStore(source),
                    record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                        source
                    ).issue,
                    load_enabled=lambda: artifact,
                    load_lifecycle=lambda _: store.load(
                        connector_installation_id=connector, installation_generation=1
                    ),
                    resolve_credential=lambda: SourceRuntimeCredentialV1(
                        secret=SecretStr("synthetic")
                    ),
                    credential_reference="secret://synthetic/notion/token",
                    objects=objects,
                    broker=broker,
                    owner_id="freshness-native",
                    now=lambda: moment[0],
                    provider_free_base_url=origin,
                )

            runner = provider()()[0].runner
            authority = managed_notion_authority_v2(artifact)
            policy = PostgresNotionSingleOperatorAuthorizationStore(aggregate)
            principal, _ = policy.load_data_source(authority, "table-alpha")
            ledger = EvidenceLedger(aggregate, clock=clock)
            akey = "notion:data_source:table-alpha:page:row-one"
            bkey = "notion:data_source:table-alpha:page:row-two"
            messages = []
            matching_query = None
            held = {}

            def observe_recorded(stage):
                if stage != "custody_recorded" or not changed[0] or matching_query is None or held:
                    return
                offset = len(broker.messages) - 1
                message = deserialize_raw_capture_message(broker.messages[offset])
                if message.resource_id != "data_source/table-alpha/page/row-one/metadata":
                    return
                delivery = RawDeliveryV1(
                    stream_name="fyralis.v1.raw.notion",
                    partition=0,
                    offset=offset,
                    message=broker.messages[offset],
                )
                consumer = QueuedConsumer()
                consumer.deliveries.append(delivery)
                aggregate_worker = NotionAggregateWorker(
                    consumer,
                    loader,
                    capability,
                    expected_tenant_id=tenant,
                    validate_fenced_delivery=loader.validate_fenced_delivery,
                    visibility_observer=capability.visibility_observer,
                )
                assert aggregate_worker.process_one().status.value == "pending"
                assert aggregate_worker.process_one().status.value == "pending"
                assert consumer.polls == 1 and not consumer.commits
                assert ledger.document_manifest(tenant, instance, akey, principal) == baseline_a
                held[message.capture_id] = (aggregate_worker, consumer)

            runner.worker.after_stage = observe_recorded
            import fyralis.app.source_activation_notion as activation

            original_probe = activation.durable_cycle_complete_probe_v1
            probes = []

            def count_probe(*args):
                probes.append(True)
                return original_probe(*args)

            monkeypatch.setattr(activation, "durable_cycle_complete_probe_v1", count_probe)

            def complete():
                if lc.snapshot.state.value == "active":
                    lc.record_initial_sync_healthy(installation_generation=1)

            def tick():
                first = len(broker.messages)
                result = runner.process_once(on_initial_backfill_complete=complete)
                produced = []
                for offset in range(first, len(broker.messages)):
                    delivery = RawDeliveryV1(
                        stream_name="fyralis.v1.raw.notion",
                        partition=0,
                        offset=offset,
                        message=broker.messages[offset],
                    )
                    message = deserialize_raw_capture_message(delivery.message)
                    if message.capture_id in held:
                        aggregate_worker, consumer = held[message.capture_id]
                        consumer.fail_next = True
                        with pytest.raises(RuntimeError, match="acknowledgement"):
                            aggregate_worker.process_one()
                        assert not consumer.commits and consumer.polls == 1
                        assert aggregate_worker.process_one().projection_count == 1
                        assert len(consumer.commits) == 1 and consumer.polls == 1
                    else:
                        trigger(delivery)
                    produced.append(message)
                    messages.append(message)
                moment[0] += timedelta(seconds=20)
                return result, produced

            for _ in range(60):
                tick()
                baseline_a = ledger.document_manifest(tenant, instance, akey, principal)
                baseline_b = ledger.document_manifest(tenant, instance, bkey, principal)
                if baseline_a is not None and baseline_b is not None:
                    break
            else:
                pytest.fail("baseline complete native family did not publish")
            initial_probe_count = len(probes)
            assert initial_probe_count > 0 and lc.snapshot.state.value == "healthy"
            changed[0] = True
            edited_at[0] = moment[0]
            matching_query = None
            for _ in range(90):
                _, produced = tick()
                for message in produced:
                    if message.resource_kind == "notion_data_source_query":
                        matching_query = message
                    if (
                        matching_query is not None
                        and message.resource_id == "data_source/table-alpha/page/row-one/metadata"
                    ):
                        break
                else:
                    continue
                break
            else:
                pytest.fail("changed row never acquired its own complete current observation")
            assert matching_query is not None
            assert len(held) == 1
            assert len(probes) == initial_probe_count
            assert not any(
                message.resource_id == "data_source/table-alpha/page/row-two/metadata"
                and message.captured_at > matching_query.captured_at
                for message in messages
            )
            current_a = ledger.document_manifest(tenant, instance, akey, principal)
            assert current_a is not None
            assert current_a.revision_key != baseline_a.revision_key, (
                "a complete current row must publish before unrelated rows and the next query seal"
            )
            current_b = ledger.document_manifest(tenant, instance, bkey, principal)
            assert current_b == baseline_b
            assert any(
                "F0-current-row-change"
                in ledger.get(tenant, section.evidence_id, principal).candidate.content
                for section in current_a.sections
            )
            from fyralis.workflows import DocumentRouteCoordinator

            coordinator = DocumentRouteCoordinator(EvidenceLedger(_route, clock=clock), clock=clock)
            assert coordinator.run_once(tenant, "freshness", source_instance_id=instance)
            with _route() as connection:
                pending = {
                    row[0]
                    for row in connection.execute(
                        "SELECT evidence_id FROM evidence.route_outbox WHERE tenant_id=%s",
                        (tenant,),
                    ).fetchall()
                }
            assert {s.evidence_id for s in current_a.sections} <= pending

            from fyralis.app.notion_installation_authority import NotionAuthorityUnavailable
            from fyralis.app.notion_single_operator_authorization import (
                NotionSingleOperatorAuthorizationUnavailable,
            )
            from fyralis.ingestion import AuthorityAssertionV1

            point = next(
                m
                for m in reversed(messages)
                if m.resource_id == "data_source/table-alpha/page/row-one/metadata"
            )
            assertion = AuthorityAssertionV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=1,
                source_type="notion",
            )
            installation = loader(assertion)
            lc.pause(installation_generation=1)
            assert ledger.document_manifest(tenant, instance, akey, principal) is None
            with pytest.raises(
                (NotionAuthorityUnavailable, NotionSingleOperatorAuthorizationUnavailable)
            ):
                capability.project_data_source_row(
                    installation=installation,
                    assertion=assertion,
                    data_source_id="table-alpha",
                    row_id="row-one",
                    closing_capture_id=point.capture_id,
                )
            lc.resume_to_ready(installation_generation=1)
            lc.activate(installation_generation=1)
            tick()
            assert lc.snapshot.state.value == "healthy"
            assert len(probes) == initial_probe_count
            restarted = build_persisted_notion_aggregate_capability(
                aggregate, objects=objects, clock=clock, record_coverage=record
            )
            before_restart = ledger.document_manifest(tenant, instance, akey, principal)
            assert restarted.project_data_source_row(
                installation=loader(assertion),
                assertion=assertion,
                data_source_id="table-alpha",
                row_id="row-one",
                closing_capture_id=point.capture_id,
            )
            assert ledger.document_manifest(tenant, instance, akey, principal) == before_restart
            # A fresh managed runner rechecks initial completion once, then reuses that proof.
            runner = provider()()[0].runner
            before_probes = len(probes)
            tick()
            reproved = len(probes)
            assert reproved > before_probes
            tick()
            assert len(probes) == reproved
            # Actual broker replay remains idempotent after both owners are reconstructed.
            replay_offset = next(
                i
                for i, raw in enumerate(broker.messages)
                if deserialize_raw_capture_message(raw).capture_id == point.capture_id
            )
            capability = restarted
            trigger(
                RawDeliveryV1(
                    stream_name="fyralis.v1.raw.notion",
                    partition=0,
                    offset=replay_offset,
                    message=broker.messages[replay_offset],
                )
            )
            assert ledger.document_manifest(tenant, instance, akey, principal) == before_restart
