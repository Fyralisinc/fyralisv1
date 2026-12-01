"""Actual Miro activation/checkpoint owner resumes read outages across restart."""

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
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.miro import MiroRejected
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.app.test_source_activation_miro import NOW, Client, _artifact
from tests.connectors.test_miro_native import Opener, http_error
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_native_miro_read_recovery_restart_and_terminal_credential_fence():
    with _disposable_database() as (dsn, roles, passwords):
        artifact = _artifact()

        def connect():
            c = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(c, artifact.tenant_id)
            return c

        with connect() as c:
            assert c.execute(
                "SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user"
            ).fetchone() == (roles["source-runtime"], False, False)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=artifact.tenant_id)
        generation = artifact.installation_generation

        def current():
            return store.load(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
            )

        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=generation,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/miro-recovery"),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference="team:team-a:user:admin-a"
        )
        lifecycle.record_scope_selected(
            installation_generation=generation, scope_ids=("board:board-a",)
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        clock, tick = [NOW], [0.0]

        def provider():
            return MiroActivationBindingProviderV1(
                connect=connect,
                load_enabled=lambda: artifact,
                load_lifecycle=lambda _: current(),
                resolve_credential=lambda: SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                refresh_credential=None,
                objects=objects,
                reader=objects,
                broker=broker,
                run_id="read-recovery",
                now=lambda: clock[0],
            )

        first = provider()
        runner = first()[0].runner
        initial = runner.store.current("read-recovery")
        responses = Client(artifact).responses[:4]
        runner.client._http._sleep = lambda _: None
        runner.client._http._opener = Opener([http_error(429, "10")] * 3 + responses[:1])
        supervisor = SourceActivationSupervisorV1(first, monotonic=lambda: tick[0])
        supervisor.process_once()
        assert current().snapshot.state is SourceConnectionStateV1.ACTIVE
        assert runner.store.current("read-recovery") == initial and broker.publish_count == 0
        tick[0] = 9.999
        assert supervisor.process_once() == 0
        tick[0] = 10
        assert supervisor.process_once() == 1
        assert runner.store.current("read-recovery").page_number == 1
        assert broker.publish_count == 1

        restarted = provider()
        replacement = restarted()[0].runner
        assert replacement.store.current("read-recovery").page_number == 1
        assert replacement.store.current("read-recovery").captured_at == initial.captured_at
        replacement.client._http._sleep = lambda _: None
        replacement.client._http._opener = Opener(responses[1:])
        resumed = SourceActivationSupervisorV1(restarted, monotonic=lambda: tick[0])
        for _ in range(3):
            assert resumed.process_once() == 1
        assert current().snapshot.state is SourceConnectionStateV1.HEALTHY
        assert replacement.store.current("read-recovery").kind == "done"
        assert broker.publish_count == 4
        with connect() as c:
            assert c.execute(
                "SELECT count(*) FROM connector_runtime.miro_capture_checkpoints"
            ).fetchone() == (4,)

        # A later cycle's invalid credential remains fenced; restart does not clear it.
        clock[0] += timedelta(minutes=6)
        replacement.client._http._opener = Opener([http_error(401), http_error(401)])
        resumed.process_once()
        assert current().snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert broker.publish_count == 4
        restarted_after_failure = provider()
        with pytest.raises(MiroRejected, match="reviewed lifecycle authority"):
            restarted_after_failure()
