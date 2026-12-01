"""A bounded Miro reconciliation budget belongs to one durable cycle, not pod lifetime."""

from datetime import timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_activation_miro import MiroActivationBindingProviderV1
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.http import SourceHttpClient, SourceHttpLimitsV1, SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.app.test_source_activation_miro import BOARD, CONTEXT, NOW, _artifact, _raw
from tests.connectors.test_google_workspace_dwd import MutableClock
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def _cycle():
    return [
        (200, {}, raw)
        for raw in (
            CONTEXT,
            _raw({"data": [BOARD], "total": 1, "size": 1, "offset": 0, "limit": 10}),
            _raw(BOARD),
            _raw({"data": [], "size": 0, "limit": 10}),
        )
    ]


@pytest.mark.postgres
def test_native_repeated_durable_cycles_get_fresh_bounded_http_context(tmp_path, monkeypatch):
    queue = []
    clock = MutableClock(NOW)
    with (
        mock_source(queue) as (origin, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):
        artifact = _artifact().model_copy(
            update={"maximum_pages": 11, "http_limits": SourceHttpLimitsV1(max_attempts=1)}
        )
        current = [artifact]

        def connect():
            conn = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(conn, artifact.tenant_id)
            return conn

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=artifact.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        generation = artifact.installation_generation
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://miro/a"),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference="team:team-a:user:admin-a"
        )
        lifecycle.record_scope_selected(
            installation_generation=generation, scope_ids=("board:board-a",)
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=4)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        clients = []

        def http(**kwargs):
            assert kwargs["request_budget"] == 11
            kwargs["base_url"] = origin
            client = SourceHttpClient(**kwargs)
            clients.append(client)
            return client

        monkeypatch.setattr("fyralis.connectors.miro.native.SourceHttpClient", http)
        credentials = []

        def credential():
            credentials.append(clock.now())
            return SourceRuntimeCredentialV1(secret=SecretStr("synthetic"))

        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def load_enabled():
            latest = store.load(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
            )
            return (
                current[0]
                if latest.snapshot.state
                in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
                else None
            )

        def provider():
            return MiroActivationBindingProviderV1(
                connect=connect,
                load_enabled=load_enabled,
                load_lifecycle=lambda a: store.load(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                ),
                resolve_credential=credential,
                refresh_credential=None,
                objects=objects,
                reader=objects,
                broker=broker,
                run_id="bounded-production",
                now=clock.now,
            )

        source = provider()
        timer = [0.0]
        supervisor = SourceActivationSupervisorV1(source, monotonic=lambda: timer[0])
        queue.append((503, {}, b"private-outage"))
        supervisor.process_once()
        assert (
            store.load(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
            ).snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        assert len(clients) == len(requests) == 1 and not broker.messages
        timer[0] = 0.9
        assert supervisor.process_once() == 0
        timer[0] = 1.0
        for cycle in range(4):
            clock.instant = NOW + timedelta(minutes=cycle * 5)
            queue.extend(_cycle())
            for _ in range(4):
                assert supervisor.process_once() == 1
            latest = store.load(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
            )
            assert latest.snapshot.state is SourceConnectionStateV1.HEALTHY
            runner = source()[0].runner
            checkpoint = runner.store.current("bounded-production")
            assert checkpoint.kind == "done" and checkpoint.page_number == 4
            assert checkpoint.captured_at == clock.now()
            assert len(requests) == (cycle + 1) * 4 + 1
            assert len(broker.messages) == objects.write_count == (cycle + 1) * 4
            client_count = len(clients)
            supervisor.process_once()  # completed, not yet due: no reset, no request
            assert len(clients) == client_count
        assert len(clients) == 4
        # A fresh process/runner resumes the exact DONE checkpoint without another HTTP read.
        restarted_source = provider()
        restarted = SourceActivationSupervisorV1(restarted_source)
        restarted.process_once()
        assert len(requests) == 17 and len(clients) == 5
        # Auth failure in the next cycle remains terminal; budget renewal cannot mask it.
        clock.instant += timedelta(minutes=5)
        queue.extend([(401, {}, b"private-auth-error"), (401, {}, b"private-auth-error")])
        restarted.process_once()
        assert (
            store.load(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        assert restarted_source._runner.store.current("bounded-production").kind == "context"
        assert len(requests) == 19 and len(broker.messages) == 16
        assert len(clients) == 6  # cold DONE client is replaced for the next durable cycle
        restarted.process_once()
        assert len(requests) == 19


def test_incomplete_paginated_cycle_keeps_one_budget_and_hard_page_ceiling(monkeypatch):
    from fyralis.app.source_activation_miro import MiroNativeAcquisitionRunnerV1
    from fyralis.connectors.miro import (
        MiroCheckpointV1,
        MiroReadOnlyClientV1,
        MiroRejected,
        authority_digest,
    )
    from tests.connectors.test_miro_native import Checkpoints

    artifact = _artifact().model_copy(
        update={"maximum_pages": 11, "http_limits": SourceHttpLimitsV1(max_attempts=1)}
    )
    current = [artifact]

    class Store(Checkpoints):
        def restart_if_due(self, run_id, *, now):
            return self.current  # The provider has not supplied a complete cycle.

    initial = MiroCheckpointV1(
        authority_digest=authority_digest(artifact), run_id="partial", captured_at=NOW
    )
    store = Store(initial)
    responses = _cycle()[:3]
    for number in range(8):
        responses.append(
            (
                200,
                {},
                _raw(
                    {
                        "data": [
                            {"id": f"item-{number}", "type": "text", "data": {"content": "bounded"}}
                        ],
                        "size": 1,
                        "limit": 10,
                        "cursor": f"cursor-{number}",
                    }
                ),
            )
        )
    with mock_source(responses) as (origin, requests):
        clients = []

        def http(**kwargs):
            kwargs["base_url"] = origin
            value = SourceHttpClient(**kwargs)
            clients.append(value)
            return value

        monkeypatch.setattr("fyralis.connectors.miro.native.SourceHttpClient", http)

        def new_client():
            return MiroReadOnlyClientV1(artifact, SecretStr("synthetic"))

        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        runner = MiroNativeAcquisitionRunnerV1(
            authority=artifact,
            store=store,
            client=new_client(),
            objects=objects,
            reader=objects,
            broker=broker,
            current_authority=lambda: current[0],
            run_id="partial",
            now=lambda: NOW,
            new_cycle_client=new_client,
        )
        for _ in range(11):
            runner.process_once(
                on_initial_backfill_complete=lambda: pytest.fail("incomplete cycle")
            )
        assert store.current.page_number == 11 and store.current.kind == "items"
        with pytest.raises(MiroRejected, match="page budget exhausted"):
            runner.process_once(on_initial_backfill_complete=lambda: None)
        assert len(clients) == 1 and len(requests) == len(broker.messages) == 11
        current[0] = artifact.model_copy(update={"installation_generation": 4})
        with pytest.raises(MiroRejected, match="current authority changed"):
            runner.process_once(on_initial_backfill_complete=lambda: None)
        assert len(clients) == 1 and len(requests) == 11
