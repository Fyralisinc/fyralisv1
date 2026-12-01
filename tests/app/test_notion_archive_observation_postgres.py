"""Ordinary archive observations withdraw access and permit a fresh stable correction."""

from datetime import timedelta

from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
from fyralis.app.notion_aggregate_composition import build_persisted_notion_aggregate_capability
from fyralis.app.notion_aggregate_worker import (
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
from fyralis.connectors.notion.types import NotionTrialLimitsV1, NotionTrustedPageV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from tests.app import test_notion_managed_resources_postgres as fixture
from tests.app.test_notion_aggregate_fences_postgres import Queue
from tests.deployment.test_database_access_postgres import _disposable_database


def test_archived_page_point_observation_withdraws_only_current_access_then_restore(monkeypatch):
    mode = [False]
    lifecycle_flag = ["archived"]
    original_page = fixture._page

    def page(page_id, ds=None):
        payload = original_page(page_id, ds)
        if page_id == "standalone":
            payload[lifecycle_flag[0]] = mode[0]
        return payload

    monkeypatch.setattr(fixture, "_page", page)
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-archive")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate, route = (
            factory("source-runtime"),
            factory("notion-aggregate"),
            factory("document-projection"),
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector, instance = "notion-archive", "notion:archive"
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        moment = [fixture.NOW]
        clock = FrozenClock(fixture.NOW + timedelta(hours=1))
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
            selected_pages=tuple(
                NotionTrustedPageV1(
                    page_id=page_id, display_name=page_id, access=AccessLabel(tenant_id=tenant)
                )
                for page_id in ("peer", "standalone")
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
        capability = build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=clock
        )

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
            return result

        with fixture.provider_http() as (origin, _requests, _future):
            provider = NotionActivationBindingProviderV1(
                state=PostgresAcquisitionState(source),
                authorities=PostgresNotionInstallationAuthorityStore(source),
                record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                    source
                ).issue,
                load_enabled=lambda: artifact,
                load_lifecycle=lambda _: store.load(
                    connector_installation_id=connector, installation_generation=1
                ),
                resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                credential_reference="secret://synthetic/notion/token",
                objects=objects,
                broker=broker,
                owner_id="archive-native",
                now=lambda: moment[0],
                provider_free_base_url=origin,
            )
            runner = provider()[0].runner

            def capture(start, *, observe_immediately=False):
                first = len(broker.messages)
                for delta in (timedelta(), timedelta(minutes=5)):
                    for tick in range(15):
                        if (
                            runner.worker.process_one(
                                now=start + delta + timedelta(microseconds=tick)
                            )
                            is None
                        ):
                            break
                        if observe_immediately:
                            offset = len(broker.messages) - 1
                            trigger(
                                RawDeliveryV1(
                                    stream_name="fyralis.v1.raw.notion",
                                    partition=0,
                                    offset=offset,
                                    message=broker.messages[offset],
                                )
                            )
                    if observe_immediately and delta == timedelta():
                        assert ledger.document_manifest(tenant, instance, target, principal) is None
                return tuple(
                    RawDeliveryV1(
                        stream_name="fyralis.v1.raw.notion",
                        partition=0,
                        offset=offset,
                        message=broker.messages[offset],
                    )
                    for offset in range(first, len(broker.messages))
                )

            baseline = capture(fixture.NOW + timedelta(minutes=2))
            for delivery in baseline:
                trigger(delivery)
            lc.record_initial_sync_healthy(installation_generation=1)
            policy = PostgresNotionSingleOperatorAuthorizationStore(aggregate)
            authority = managed_notion_authority_v2(artifact)
            _, principal = policy.load_page(authority, "standalone")
            ledger = EvidenceLedger(aggregate, clock=clock)
            target = "notion:page:standalone"
            peer = "notion:page:peer"
            before = ledger.document_manifest(tenant, instance, target, principal)
            assert (
                before is not None
                and ledger.document_manifest(tenant, instance, peer, principal) is not None
            )
            mode[0] = True
            archived = capture(fixture.NOW + timedelta(minutes=12))
            faults = []
            for delivery in archived:
                try:
                    trigger(delivery)
                except ValueError as error:
                    faults.append(type(error).__name__)
            # Access withdrawal must preserve peer progress and healthy acquisition.
            withdrawn = ledger.document_manifest(tenant, instance, target, principal) is None
            peer_visible = ledger.document_manifest(tenant, instance, peer, principal) is not None
            healthy = (
                store.load(
                    connector_installation_id=connector, installation_generation=1
                ).snapshot.state.value
                == "healthy"
            )
            assert (not faults, withdrawn, peer_visible, healthy) == (True, True, True, True), (
                "archive gate: no aggregate fault, target withdrawn, peer visible, source healthy"
            )
            assert ledger.document_manifest(tenant, instance, target, principal) is None
            assert ledger.document_manifest(tenant, instance, peer, principal) is not None
            outbox = EvidenceLedger(route, clock=clock)
            claimed = outbox.claim_document_outbox(
                tenant,
                "archive-proof",
                10,
                clock.now() + timedelta(minutes=1),
                source_instance_id=instance,
            )
            assert all(event.document_key != target for event in claimed)
            for delivery in baseline:
                trigger(delivery)
            assert ledger.document_manifest(tenant, instance, target, principal) is None
            mode[0] = False
            restored = capture(fixture.NOW + timedelta(minutes=22), observe_immediately=True)
            for delivery in restored:
                trigger(delivery)
            after = ledger.document_manifest(tenant, instance, target, principal)
            assert after is not None
            assert tuple(section.evidence_id for section in after.sections) == tuple(
                section.evidence_id for section in before.sections
            )
            for delivery in archived:
                trigger(delivery)
            assert ledger.document_manifest(tenant, instance, target, principal) is not None
            restored_claims = outbox.claim_document_outbox(
                tenant,
                "restored-archive-proof",
                10,
                clock.now() + timedelta(minutes=1),
                source_instance_id=instance,
            )
            assert any(event.document_key == target for event in restored_claims)
            lifecycle_flag[0] = "in_trash"
            mode[0] = True
            trashed = capture(fixture.NOW + timedelta(minutes=32))
            for delivery in trashed:
                trigger(delivery)
            assert ledger.document_manifest(tenant, instance, target, principal) is None
            assert ledger.document_manifest(tenant, instance, peer, principal) is not None
            mode[0] = False
            capture(fixture.NOW + timedelta(minutes=42), observe_immediately=True)
            for delivery in trashed:
                trigger(delivery)
            final = ledger.document_manifest(tenant, instance, target, principal)
            assert final is not None
            assert tuple(section.evidence_id for section in final.sections) == tuple(
                section.evidence_id for section in before.sections
            )
