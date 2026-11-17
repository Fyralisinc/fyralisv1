"""Exact source role retains native retry/cursor authority through real SDK HTTP errors."""

import io
from datetime import timedelta
from email.message import Message
from types import SimpleNamespace
from urllib.error import HTTPError

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_activation_figma import FigmaActivationBindingProviderV1
from fyralis.app.source_activation_supervisor import (
    SourceAcquisitionBindingV1,
    SourceActivationSupervisorV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_native_runner import (
    GovernedNativeAcquisitionRunnerV1,
    durable_cycle_complete_probe_v1,
)
from fyralis.connectors.http import SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.foundation import FrozenClock
from tests.connectors.test_figma_native import FILE, authority
from tests.connectors.test_fireflies_governed_acquisition import NOW
from tests.connectors.test_grafana_raw_acquisition import _configuration as grafana_config
from tests.deployment.test_database_access_postgres import _disposable_database


class HttpOpener:
    """Only the socket seam; actual source HTTP/SDK parsing and error mapping run."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, request, **kwargs):
        self.requests.append((request.method, request.full_url))
        status, headers, raw = self.responses.pop(0)
        if status != 200:
            message = Message()
            for key, value in headers.items():
                message[key] = value
            raise HTTPError(
                request.full_url, status, "synthetic provider response", message, io.BytesIO(raw)
            )

        class Response:
            def __enter__(self):
                return SimpleNamespace(
                    status=200,
                    read=lambda limit: raw[:limit],
                    headers={"Content-Type": "application/json", **headers},
                )

            def __exit__(self, *args):
                return False

        return Response()


def source_connection(dsn, roles, passwords, tenant):
    def connect():
        result = psycopg.connect(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )
        with result.transaction():
            assert result.execute("SELECT current_user").fetchone() == (roles["source-runtime"],)
        bind_tenant_session(result, tenant)
        assert result.info.transaction_status.name == "IDLE"
        return result

    return connect


def activate(store, config, provider_authority, scopes):
    generation = config.installation_generation
    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id=config.connector_installation_id,
        installation_generation=generation,
        canary_item_limit=1,
        commit_transition=store.commit_transition,
    )
    lifecycle.record_authorization_ready(
        installation_generation=generation,
        secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/source-runtime"),
    )
    lifecycle.record_authority_verified(
        installation_generation=generation, authority_reference=provider_authority
    )
    lifecycle.record_scope_selected(installation_generation=generation, scope_ids=scopes)
    lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
    lifecycle.record_ready(installation_generation=generation)
    lifecycle.activate(installation_generation=generation)
    return lifecycle


@pytest.mark.postgres
def test_figma_real_sdk_429_persists_deadline_across_cold_supervisor_and_401_fences(monkeypatch):
    from fyralis.connectors.figma import native

    opener = HttpOpener(
        [
            (429, {"Retry-After": "45"}, b'{"private":"never display"}'),
            (200, {}, FILE),
            (401, {}, b'{"private":"never display"}'),
        ]
    )
    monkeypatch.setattr(native, "build_opener", lambda *args: opener)
    config = authority(enabled=True)
    clock = FrozenClock(NOW)
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, config.tenant_id)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
        lifecycle = activate(
            store, config, "organization:" + config.organization_id, ("file:Selected",)
        )
        # The production provider requires the exact reviewed secret reference.
        config = config.model_copy(
            update={"credential_reference": "secret://synthetic/source-runtime"}
        )
        state = PostgresAcquisitionState(connect)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def provider(lifecycle):
            return FigmaActivationBindingProviderV1(
                state=PostgresAcquisitionState(connect),
                load_enabled=lambda: config,
                load_lifecycle=lambda value: lifecycle,
                resolve_credential=lambda reference: SecretStr("synthetic-token"),
                objects=objects,
                reader=objects,
                broker=broker,
                owner_id="figma-native-retry",
                now=clock.now,
            )

        monotonic = [0.0]
        supervisor = SourceActivationSupervisorV1(
            provider(lifecycle), monotonic=lambda: monotonic[0]
        )
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        installation = config.acquisition_installation()
        resource = state.registered_resources(installation)[0]
        cursor = state.cursor(installation, resource)
        assert cursor.cursor_version == 0 and cursor.next_eligible_at == NOW + timedelta(seconds=45)
        assert len(opener.requests) == 1 and broker.publish_count == objects.write_count == 0
        restored = store.load(
            connector_installation_id=config.connector_installation_id,
            installation_generation=config.installation_generation,
        )
        assert restored.snapshot == lifecycle.snapshot
        cold = SourceActivationSupervisorV1(provider(restored), monotonic=lambda: 0.0)
        clock._instant = NOW + timedelta(seconds=44, milliseconds=999)
        assert cold.process_once() == 1
        assert (
            len(opener.requests) == 1 and state.cursor(installation, resource).cursor_version == 0
        )
        clock._instant = NOW + timedelta(seconds=45)
        assert cold.process_once() == 1
        assert restored.snapshot.state is SourceConnectionStateV1.HEALTHY
        assert (
            len(opener.requests) == 2 and state.cursor(installation, resource).cursor_version == 1
        )
        assert broker.publish_count == objects.write_count == 1
        clock._instant += timedelta(minutes=6)
        assert cold.process_once() == 1
        assert restored.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert (
            len(opener.requests) == 3 and state.cursor(installation, resource).cursor_version == 1
        )
        assert broker.publish_count == objects.write_count == 1


@pytest.mark.postgres
def test_grafana_real_sdk_503_429_supervisor_retry_raw_capture_and_401_fence(monkeypatch):
    from fyralis.connectors import http
    from fyralis.connectors.grafana import (
        GrafanaGovernedAcquisitionWorker,
        GrafanaReadOnlyClientV1,
        grafana_acquisition_installation_v1,
        grafana_poll_resource_v1,
    )

    opener = HttpOpener(
        [
            (503, {}, b'{"private":"never display"}'),
            (429, {"Retry-After": "45"}, b'{"private":"never display"}'),
            (200, {}, b'{"metadata":{"name":"dashboard-checkout"},"spec":{"title":"fixture"}}'),
            (401, {}, b'{"private":"never display"}'),
        ]
    )
    monkeypatch.setattr(http, "build_opener", lambda *args: opener)
    config = grafana_config().model_copy(update={"http_limits": SourceHttpLimitsV1(max_attempts=1)})
    clock = FrozenClock(NOW)
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, config.tenant_id)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
        lifecycle = activate(store, config, "org:42", ("dashboard:dashboard-checkout",))
        state = PostgresAcquisitionState(connect)
        installation = grafana_acquisition_installation_v1(config)
        resource = grafana_poll_resource_v1(
            installation, resource_id="dashboards:dashboard-checkout", lane=AcquisitionLaneV1.LIVE
        )
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        worker = GrafanaGovernedAcquisitionWorker(
            state=state,
            installation=installation,
            configuration=config,
            current_configuration=lambda: config,
            client=GrafanaReadOnlyClientV1(
                config, SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=objects,
            broker=broker,
            owner_id="grafana-native-retry",
        )
        runner = GovernedNativeAcquisitionRunnerV1(
            worker, (durable_cycle_complete_probe_v1(state, installation, resource),), now=clock.now
        )
        monotonic = [0.0]
        supervisor = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(lifecycle, runner),), monotonic=lambda: monotonic[0]
        )
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert state.cursor(installation, resource).cursor_version == 0
        assert state.cursor(installation, resource).next_eligible_at == NOW + timedelta(seconds=30)
        monotonic[0] = 0.999
        assert supervisor.process_once() == 0 and len(opener.requests) == 1
        clock._instant += timedelta(seconds=30)
        monotonic[0] = 1
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert state.cursor(installation, resource).next_eligible_at == NOW + timedelta(seconds=75)
        monotonic[0] = 45.999
        assert supervisor.process_once() == 0 and len(opener.requests) == 2
        # A cold supervisor has no in-memory Retry-After. Native resource state owns it.
        cold_worker = GrafanaGovernedAcquisitionWorker(
            state=PostgresAcquisitionState(connect),
            installation=installation,
            configuration=config,
            current_configuration=lambda: config,
            client=GrafanaReadOnlyClientV1(
                config, SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
            ),
            objects=objects,
            broker=broker,
            owner_id="grafana-cold-retry",
        )
        cold_runner = GovernedNativeAcquisitionRunnerV1(
            cold_worker,
            (durable_cycle_complete_probe_v1(state, installation, resource),),
            now=clock.now,
        )
        supervisor = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(lifecycle, cold_runner),), monotonic=lambda: 0.0
        )
        clock._instant += timedelta(seconds=44, milliseconds=999)
        assert supervisor.process_once() == 1 and len(opener.requests) == 2
        clock._instant += timedelta(milliseconds=1)
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY
        assert state.cursor(installation, resource).cursor_version == 1
        assert len(opener.requests) == 3 and broker.publish_count == objects.write_count == 1
        clock._instant += timedelta(minutes=6)
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert state.cursor(installation, resource).cursor_version == 1
        assert len(opener.requests) == 4 and broker.publish_count == objects.write_count == 1


@pytest.mark.postgres
@pytest.mark.parametrize("source", ("fireflies", "grafana"))
def test_repeated_durable_source_cycles_do_not_exhaust_a_pod_lifetime_budget(monkeypatch, source):
    from fyralis.connectors import http
    from fyralis.connectors.fireflies import (
        fireflies_acquisition_installation_v1,
        fireflies_poll_resource_v1,
    )
    from fyralis.connectors.grafana import (
        grafana_acquisition_installation_v1,
        grafana_poll_resource_v1,
    )
    from tests.connectors.test_fireflies_governed_acquisition import (
        _configuration as fireflies_config,
    )
    from tests.connectors.test_fireflies_governed_acquisition import _fixture as fireflies_fixture

    if source == "fireflies":
        config = fireflies_config("https://api.fireflies.ai")
        config = config.model_copy(
            update={"limits": config.limits.model_copy(update={"max_requests": 3})}
        )
        responses = [
            (200, {}, fireflies_fixture("user.json")),
            (200, {}, b'{"data":{"transcripts":[]}}'),
        ] * 4
        installation = fireflies_acquisition_installation_v1(config)
        resource = fireflies_poll_resource_v1(installation, lane=AcquisitionLaneV1.LIVE)
    else:
        config = grafana_config().model_copy(
            update={"http_limits": SourceHttpLimitsV1(max_attempts=1), "annotation_scopes": ()}
        )
        config = config.model_copy(
            update={"limits": config.limits.model_copy(update={"max_requests": 3})}
        )
        responses = [
            (200, {}, b'{"metadata":{"name":"dashboard-checkout"},"spec":{"title":"fixture"}}')
        ] * 4
        installation = grafana_acquisition_installation_v1(config)
        resource = grafana_poll_resource_v1(
            installation, resource_id="dashboards:dashboard-checkout", lane=AcquisitionLaneV1.LIVE
        )
    opener = HttpOpener(responses)
    monkeypatch.setattr(http, "build_opener", lambda *args: opener)
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, config.tenant_id)
        state = PostgresAcquisitionState(connect)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        from fyralis.app.source_activation_fireflies import FirefliesActivationBindingProviderV1
        from fyralis.app.source_activation_grafana import GrafanaActivationBindingProviderV1

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
        lifecycle = activate(
            store,
            config,
            config.expected_user_id if source == "fireflies" else "org:42",
            ("coverage:principal_accessible",)
            if source == "fireflies"
            else ("dashboard:dashboard-checkout",),
        )
        clock = FrozenClock(NOW)
        provider_type = (
            FirefliesActivationBindingProviderV1
            if source == "fireflies"
            else GrafanaActivationBindingProviderV1
        )
        provider = provider_type(
            state=state,
            load_enabled=lambda: config,
            load_lifecycle=lambda value: lifecycle,
            resolve_credential=lambda value: SourceRuntimeCredentialV1(
                secret=SecretStr("synthetic-token")
            ),
            credential_reference="secret://synthetic/source-runtime",
            objects=objects,
            broker=broker,
            backfill_start=NOW - timedelta(days=1),
            backfill_end=NOW,
            owner_id=source + "-bounded-cycles",
            now=clock.now,
        )
        runner = provider()[0].runner
        for cycle in range(4):
            clock._instant = NOW + timedelta(minutes=6 * cycle)
            assert provider()[0].runner is runner
            runner.process_once(on_initial_backfill_complete=lambda: None)
            assert state.cursor(installation, resource).cursor_version == cycle + 1
        assert len(opener.requests) == (8 if source == "fireflies" else 4)
        assert broker.publish_count == objects.write_count == 4


@pytest.mark.postgres
@pytest.mark.parametrize("source", ("fireflies", "grafana"))
def test_incomplete_cycle_budget_survives_page_retry_and_resource_interleaving(monkeypatch, source):
    from fyralis.connectors import http
    from fyralis.connectors.fireflies import (
        FirefliesAcquisitionError,
        fireflies_acquisition_installation_v1,
        fireflies_poll_resource_v1,
    )
    from fyralis.connectors.grafana import (
        GrafanaAcquisitionError,
        GrafanaGovernedAcquisitionWorker,
        GrafanaReadOnlyClientV1,
        grafana_acquisition_installation_v1,
        grafana_annotation_scope_resource_id_v1,
        grafana_poll_resource_v1,
    )
    from tests.connectors.test_fireflies_governed_acquisition import (
        _configuration as fireflies_config,
    )
    from tests.connectors.test_fireflies_governed_acquisition import _fixture as fireflies_fixture
    from tests.connectors.test_fireflies_governed_acquisition import _worker as fireflies_worker

    if source == "fireflies":
        config = fireflies_config("https://api.fireflies.ai")
        config = config.model_copy(
            update={"limits": config.limits.model_copy(update={"page_size": 1, "max_requests": 5})}
        )
        page = b'{"data":{"transcripts":[{"date":1793214000000,"id":"meeting-synthetic-001"}]}}'
        first_page = [
            (200, {}, fireflies_fixture("user.json")),
            (200, {}, page),
            (200, {}, fireflies_fixture("user.json")),
            (200, {}, fireflies_fixture("transcript_full.json")),
        ]
        responses = [*first_page, (200, {}, fireflies_fixture("user.json")), *first_page]
        installation = fireflies_acquisition_installation_v1(config)
        live = fireflies_poll_resource_v1(installation, lane=AcquisitionLaneV1.LIVE)
        backfill = fireflies_poll_resource_v1(
            installation,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(days=1),
            range_end=NOW,
        )
        error_type = FirefliesAcquisitionError
        first_pages, first_requests = 1, 5
    else:
        config = grafana_config().model_copy(
            update={"http_limits": SourceHttpLimitsV1(max_attempts=1)}
        )
        config = config.model_copy(
            update={"limits": config.limits.model_copy(update={"max_requests": 3})}
        )
        responses = [(200, {}, b"[]")] * 4
        installation = grafana_acquisition_installation_v1(config)
        resource_id = grafana_annotation_scope_resource_id_v1(config.annotation_scopes[0])
        live = grafana_poll_resource_v1(
            installation, resource_id=resource_id, lane=AcquisitionLaneV1.LIVE
        )
        backfill = grafana_poll_resource_v1(
            installation,
            resource_id=resource_id,
            lane=AcquisitionLaneV1.BACKFILL,
            range_start=NOW - timedelta(seconds=3),
            range_end=NOW,
        )
        error_type = GrafanaAcquisitionError
        first_pages, first_requests = 3, 3
    opener = HttpOpener(responses)
    monkeypatch.setattr(http, "build_opener", lambda *args: opener)
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, config.tenant_id)
        state = PostgresAcquisitionState(connect)
        state.register_installation(installation, now=NOW)
        state.register_resource(live, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        clients = []
        if source == "fireflies":

            def client():
                value = fireflies_worker(config, state, objects, broker).client
                clients.append(value)
                return value

            worker = fireflies_worker(config, state, objects, broker)
            worker.client = client()
        else:

            def client():
                value = GrafanaReadOnlyClientV1(
                    config, SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token"))
                )
                clients.append(value)
                return value

            worker = GrafanaGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                configuration=config,
                current_configuration=lambda: config,
                client=client(),
                objects=objects,
                broker=broker,
                owner_id="incomplete-native-budget",
                live_overlap=timedelta(seconds=5),
            )
        worker.new_cycle_client = client
        for page_number in range(first_pages):
            result = worker.process_one(now=NOW + timedelta(microseconds=page_number))
            assert result is not None and not result.cursor.cycle_complete
        with pytest.raises(error_type, match="request budget exhausted"):
            worker.process_one(now=NOW + timedelta(seconds=1))
        assert len(opener.requests) == first_requests and len(clients) == 1
        assert state.cursor(installation, live).cursor_version == first_pages
        state.register_resource(backfill, now=NOW + timedelta(seconds=2))
        result = worker.process_one(now=NOW + timedelta(seconds=2))
        assert result is not None and result.cursor.lane is AcquisitionLaneV1.BACKFILL
        assert len(clients) == 2
        after_other_resource = len(opener.requests)
        with pytest.raises(error_type, match="request budget exhausted"):
            worker.process_one(now=NOW + timedelta(seconds=32))
        assert len(opener.requests) == after_other_resource and len(clients) == 2
        assert state.cursor(installation, live).cursor_version == first_pages


@pytest.mark.postgres
@pytest.mark.parametrize("source", ("fireflies", "grafana"))
@pytest.mark.parametrize("mutation", ("pause", "reconnect"))
def test_native_cycle_client_rejects_authority_change_during_credential_resolution(
    monkeypatch, source, mutation
):
    from fyralis.app.source_activation_fireflies import FirefliesActivationBindingProviderV1
    from fyralis.app.source_activation_grafana import GrafanaActivationBindingProviderV1
    from fyralis.connectors import http
    from fyralis.connectors.fireflies import FirefliesAcquisitionError
    from fyralis.connectors.grafana import GrafanaAcquisitionError
    from tests.connectors.test_fireflies_governed_acquisition import (
        _configuration as fireflies_config,
    )

    config = (
        fireflies_config("https://api.fireflies.ai") if source == "fireflies" else grafana_config()
    )
    opener = HttpOpener([])
    monkeypatch.setattr(http, "build_opener", lambda *args: opener)
    with _disposable_database() as (dsn, roles, passwords):
        connect = source_connection(dsn, roles, passwords, config.tenant_id)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
        lifecycle = activate(
            store,
            config,
            config.expected_user_id if source == "fireflies" else "org:42",
            ("coverage:principal_accessible",)
            if source == "fireflies"
            else ("dashboard:dashboard-checkout",),
        )

        def current():
            generation = store.latest_generation(
                connector_installation_id=config.connector_installation_id,
                minimum_generation=config.installation_generation,
            )
            saved = store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=generation,
            )
            return (
                config
                if generation == config.installation_generation
                and saved.snapshot.state
                in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
                else None
            )

        calls = []

        def resolve(value):
            calls.append(value)
            if mutation == "pause":
                lifecycle.pause(installation_generation=config.installation_generation)
            else:
                lifecycle.disconnect(installation_generation=config.installation_generation)
                store.start_successor(
                    connector_installation_id=config.connector_installation_id,
                    predecessor_generation=config.installation_generation,
                )
            return SourceRuntimeCredentialV1(secret=SecretStr("synthetic-new-key-never-use"))

        provider_type = (
            FirefliesActivationBindingProviderV1
            if source == "fireflies"
            else GrafanaActivationBindingProviderV1
        )
        provider = provider_type(
            state=PostgresAcquisitionState(connect),
            load_enabled=current,
            load_lifecycle=lambda value: lifecycle,
            resolve_credential=resolve,
            credential_reference="secret://synthetic/source-runtime",
            objects=InMemoryRawObjectStore(),
            broker=InMemoryRawBroker(),
            backfill_start=NOW - timedelta(days=1),
            backfill_end=NOW,
            owner_id="native-key-resolution-fence",
            now=lambda: NOW,
        )
        with pytest.raises(
            FirefliesAcquisitionError if source == "fireflies" else GrafanaAcquisitionError,
            match="generation changed",
        ):
            provider()
        assert len(calls) == 1 and not opener.requests
        assert current() is None and provider() == ()
