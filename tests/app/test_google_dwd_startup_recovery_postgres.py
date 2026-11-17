"""DWD minting belongs to each native source binding's retry/fence boundary."""

from datetime import UTC, datetime, timedelta
from email.message import Message
from urllib.error import HTTPError

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_activation_google_workspace import (
    GoogleWorkspaceActivationBindingProviderV1,
)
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
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdTokenIssuerV1
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.app.test_source_activation_google_workspace import SECRET
from tests.app.test_source_activation_supervisor import Runner
from tests.app.test_source_activation_supervisor import lifecycle as peer_lifecycle
from tests.app.test_source_onboarding_google_gmail import configuration, profile, response
from tests.app.test_source_onboarding_google_workspace_services import (
    _calendar_configuration,
    _drive_configuration,
)
from tests.connectors.test_google_workspace_dwd import (
    CapturingOpener,
    MutableClock,
    authority,
    private_key_pem,
    service_account_json,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("status", [429, 401])
def test_native_startup_mint_retry_or_auth_fence_keeps_peer_progressing(status):
    now = datetime.now(UTC)
    clock = MutableClock(now)
    timer = [0.0]
    queue = []
    with (
        mock_source(queue) as (origin, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):
        template = configuration(origin).model_copy(update={"query": None, "label_ids": ()})
        selected = template.model_copy(
            update={"enabled": True, "selected_mailboxes": (template.selected_mailboxes[0],)}
        )

        def connect():
            conn = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(conn, template.tenant_id)
            return conn

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=template.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=selected.connector_installation_id,
            installation_generation=selected.installation_generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        headers = Message()
        headers["Retry-After"] = "10"
        dwd = authority(http_limits=SourceHttpLimitsV1(max_attempts=1))
        opener = CapturingOpener(
            [
                HTTPError(dwd.token_url, status, "private-token-error", headers, None),
                b'{"access_token":"synthetic","expires_in":3600,"token_type":"Bearer"}',
            ]
        )
        issuer = GoogleWorkspaceDwdTokenIssuerV1(
            dwd,
            key_loader=lambda _: service_account_json(private_key_pem()),
            current_authority=lambda: dwd,
            opener=opener,
            clock=clock,
        )
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def provider():
            return GoogleWorkspaceActivationBindingProviderV1(
                state=PostgresAcquisitionState(connect),
                connect=connect,
                authority=dwd,
                issuer=issuer,
                load_gmail=lambda: selected,
                load_calendar=lambda: None,
                load_drive=lambda: None,
                load_drive_policy=lambda: None,
                load_lifecycle=lambda connector, generation: store.load(
                    connector_installation_id=connector, installation_generation=generation
                ),
                credential_reference=SECRET,
                drive_subject="alice@example.com",
                directory_base_url=origin,
                directory_customer_id="C-fixture",
                directory_administrator_subject="alice@example.com",
                directory_max_pages=10,
                objects=objects,
                broker=broker,
                owner_id="google-startup",
                gmail_template=template,
                calendar_template=_calendar_configuration(origin),
                drive_template=_drive_configuration(origin),
                now=clock.now,
            )

        source = provider()

        def approve(lifecycle):
            reference, scopes = source._review("gmail", selected)
            generation = selected.installation_generation
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(secret_id=SECRET),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation, authority_reference=reference
            )
            lifecycle.record_scope_selected(installation_generation=generation, scope_ids=scopes)
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=0)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)

        generation = selected.installation_generation
        approve(lifecycle)
        held = source()[0]
        peer, peer_runner = peer_lifecycle(state=SourceConnectionStateV1.ACTIVE), Runner()
        supervisor = SourceActivationSupervisorV1(
            lambda: (*source(), SourceAcquisitionBindingV1(peer, peer_runner)),
            monotonic=lambda: timer[0],
        )
        supervisor.process_once()
        assert peer_runner.calls == 1
        assert not requests and not broker.messages
        expected = (
            SourceConnectionStateV1.ACTIVE
            if status == 429
            else SourceConnectionStateV1.ACTION_REQUIRED
        )
        assert (
            store.load(
                connector_installation_id=selected.connector_installation_id,
                installation_generation=generation,
            ).snapshot.state
            is expected
        )
        if status == 401:
            supervisor.process_once()
            assert len(opener.requests) == 1 and peer_runner.calls == 2
            retired = store.load(
                connector_installation_id=selected.connector_installation_id,
                installation_generation=generation,
            )
            retired.disconnect(installation_generation=generation)
            successor = store.start_successor(
                connector_installation_id=selected.connector_installation_id,
                predecessor_generation=generation,
            )
            generation += 1
            selected = selected.model_copy(update={"installation_generation": generation})
            approve(successor)
            with pytest.raises(ValueError, match="configuration changed"):
                held.runner.process_once(on_initial_backfill_complete=lambda: None)
            assert len(opener.requests) == 1 and not requests
        else:
            timer[0] = 9.9
            supervisor.process_once()
            assert len(opener.requests) == 1 and peer_runner.calls == 2
        timer[0] = 10
        clock.instant += timedelta(seconds=10)
        queue.extend([profile(), response({"messages": [], "resultSizeEstimate": 0})])
        supervisor.process_once()
        assert len(opener.requests) == 2 and len(requests) == 2
        assert len(broker.messages) == 1
        assert (
            store.load(
                connector_installation_id=selected.connector_installation_id,
                installation_generation=generation,
            ).snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        # Fresh provider/runner reuses valid DWD token and durable cursor; no startup refetch.
        restarted = SourceActivationSupervisorV1(lambda: provider()(), monotonic=lambda: timer[0])
        queue.append(response({"history": [], "historyId": "12"}))
        clock.instant += timedelta(microseconds=1)
        restarted.process_once()
        assert len(opener.requests) == 2 and len(requests) == 3
        assert (
            store.load(
                connector_installation_id=selected.connector_installation_id,
                installation_generation=generation,
            ).snapshot.state
            is SourceConnectionStateV1.HEALTHY
        )
        # Held unbuilt current-generation binding must observe a later native pause BEFORE mint.
        unbuilt = provider()()[0]
        latest = store.load(
            connector_installation_id=selected.connector_installation_id,
            installation_generation=generation,
        )
        latest.pause(installation_generation=generation)
        with pytest.raises(ValueError, match="reviewed lifecycle"):
            unbuilt.runner.process_once(on_initial_backfill_complete=lambda: None)
        assert len(opener.requests) == 2 and len(requests) == 3
