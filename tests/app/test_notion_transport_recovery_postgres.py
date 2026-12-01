"""Native Notion worker/supervisor resumes bounded transport outages without reauthorization."""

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
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpClient,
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
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, TenantId
from fyralis.ingestion import AuthorityAssertionV1
from tests.app.test_notion_aggregate_fences_postgres import Queue
from tests.app.test_notion_managed_g0_postgres import NOW, responses
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def test_native_notion_transport_retry_preserves_authority_cursor_and_retry_after_then_publishes(
    monkeypatch,
):
    sleeps = []

    def actual_http(*args, **kwargs):
        kwargs["sleep"] = sleeps.append
        return SourceHttpClient(*args, **kwargs)

    monkeypatch.setattr("fyralis.connectors.notion.governed.SourceHttpClient", actual_http)
    with _disposable_database() as (database, roles, passwords):
        tenant = TenantId("tenant-notion-transport")

        def factory(role):
            return PostgresConnectionFactoryV1(
                lambda: make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate = factory("source-runtime"), factory("notion-aggregate")
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        for status, retry_after, wait in ((503, {}, 4), (429, {"Retry-After": "10"}, 10)):
            connector, instance = f"notion-transport-{status}", f"notion:transport:{status}"
            secret_ref = f"secret://synthetic/notion/{status}/token"
            objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
            moment = [NOW + timedelta(minutes=2)]
            monotonic = [0.0]
            lc = SourceConnectionLifecycleV1(
                connector_installation_id=connector,
                installation_generation=1,
                canary_item_limit=10,
                commit_transition=store.commit_transition,
            )
            lc.record_authorization_ready(
                installation_generation=1,
                secret_reference=SourceSecretReferenceV1(secret_id=secret_ref),
            )
            lc.record_authority_verified(
                installation_generation=1, authority_reference="notion-workspace-synthetic"
            )
            lc.record_scope_selected(installation_generation=1, scope_ids=("page-root",))
            lc.record_bounded_canary_passed(installation_generation=1, item_count=1)
            lc.record_ready(installation_generation=1)
            lc.activate(installation_generation=1)
            config = NotionInstallationConfigV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=1,
                enabled=True,
                base_url="https://api.notion.com",
                expected_workspace_identity="notion-workspace-synthetic",
                credential_reference=EnvironmentSecretReferenceV1(
                    variable_name=f"NOTION_TOKEN_{status}"
                ),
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
            with mock_source(
                [(status, retry_after, b'{"private":"transport error body"}')] * 3 + responses()
            ) as (origin, requests):
                state = PostgresAcquisitionState(source)
                provider = NotionActivationBindingProviderV1(
                    state=state,
                    authorities=PostgresNotionInstallationAuthorityStore(source),
                    record_ingestion_authorization=NotionIngestionServiceAuthorizationIssuerV1(
                        source
                    ).issue,
                    load_enabled=lambda config=config: config,
                    load_lifecycle=lambda _, connector=connector: store.load(
                        connector_installation_id=connector, installation_generation=1
                    ),
                    resolve_credential=lambda: SourceRuntimeCredentialV1(
                        secret=SecretStr("synthetic")
                    ),
                    credential_reference=secret_ref,
                    objects=objects,
                    broker=broker,
                    owner_id=f"transport-{status}",
                    now=lambda moment=moment: moment[0],
                    provider_free_base_url=origin,
                )
                supervisor = SourceActivationSupervisorV1(
                    provider, monotonic=lambda monotonic=monotonic: monotonic[0]
                )
                assert supervisor.process_once() == 1
                assert len(requests) == 3 and not broker.messages
                current = store.load(connector_installation_id=connector, installation_generation=1)
                assert (
                    current.snapshot.state.value == "active"
                    and current.snapshot.secret_reference.secret_id == secret_ref
                )
                binding = provider()[0]
                installation = binding.runner.installation
                resource = state.registered_resources(installation)[0]
                assert state.cursor(installation, resource).cursor_version == 0
                with source() as connection:
                    assert connection.execute(
                        "SELECT count(*) FROM connector_runtime.raw_capture_attempts "
                        "WHERE tenant_id=%s AND source_instance_id=%s",
                        (tenant, instance),
                    ).fetchone() == (0,)
                monotonic[0] = wait - 0.1
                assert supervisor.process_once() == 0 and len(requests) == 3
                monotonic[0] = wait
                moment[0] = NOW + timedelta(minutes=2, seconds=wait)
                for tick in range(4):
                    moment[0] = NOW + timedelta(minutes=2, seconds=wait, microseconds=tick)
                    assert supervisor.process_once() == 1
                assert (
                    store.load(
                        connector_installation_id=connector, installation_generation=1
                    ).snapshot.state.value
                    == "healthy"
                )
                assert len(broker.messages) == 4
                moment[0] = NOW + timedelta(minutes=7, seconds=wait)
                assert supervisor.process_once() == 1
                assert len(broker.messages) == 5
                loader = PostgresNotionAcquisitionInstallationLoader(
                    aggregate, expected_tenant_id=tenant
                )
                capability = build_persisted_notion_aggregate_capability(
                    aggregate, objects=objects, clock=FrozenClock(NOW + timedelta(hours=1))
                )
                queue = Queue(
                    [
                        RawDeliveryV1(
                            stream_name="fyralis.v1.raw.notion",
                            partition=0,
                            offset=4,
                            message=broker.messages[4],
                        )
                    ]
                )
                outcome = NotionAggregateWorker(
                    queue,
                    loader,
                    capability,
                    expected_tenant_id=tenant,
                    validate_fenced_delivery=loader.validate_fenced_delivery,
                    visibility_observer=capability.visibility_observer,
                ).process_one()
                assert outcome.projection_count == 1 and len(queue.commits) == 1
                assertion = AuthorityAssertionV1(
                    tenant_id=tenant,
                    source_instance_id=instance,
                    connector_installation_id=connector,
                    installation_generation=1,
                    source_type="notion",
                )
                authority = PostgresNotionInstallationAuthorityStore(aggregate).load_pages(
                    assertion
                )
                _, principal = PostgresNotionSingleOperatorAuthorizationStore(aggregate).load_page(
                    authority, "page-root"
                )
                assert (
                    EvidenceLedger(
                        aggregate, clock=FrozenClock(NOW + timedelta(hours=1))
                    ).document_manifest(tenant, instance, "notion:page:page-root", principal)
                    is not None
                )
            assert sleeps[-2:] == ([1.0, 2.0] if status == 503 else [10.0, 10.0])
