"""Actual Google workers preserve native source authority across HTTP outages."""

from dataclasses import replace
from datetime import timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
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
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.connectors import (
    GoogleDriveGovernedAcquisitionWorker,
    GoogleDriveProviderFreeClientV1,
    PostgresGoogleDriveRootCustody,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_gmail_governed_acquisition import (
    NOW as GMAIL_NOW,
)
from tests.connectors.test_gmail_governed_acquisition import (
    _fixture as gmail_fixture,
)
from tests.connectors.test_gmail_governed_acquisition import (
    _message_page,
    _registered_worker,
)
from tests.connectors.test_google_calendar_custody import _fixture as calendar_fixture
from tests.connectors.test_google_calendar_governed import NOW as CALENDAR_NOW
from tests.connectors.test_google_calendar_governed import _worker as calendar_worker
from tests.connectors.test_google_drive_governed_worker_postgres import (
    NOW as DRIVE_NOW,
)
from tests.connectors.test_google_drive_governed_worker_postgres import (
    _registered_state,
)
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_provider_free_inventory import _config as drive_config
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("source", ["gmail", "calendar", "drive"])
def test_google_worker_outage_deadline_recovery_and_terminal_restart(source):
    responses = [
        (429, {"Retry-After": "10"}, b'{"private":"not-rendered"}'),
        (503, {}, b'{"private":"not-rendered"}'),
    ]
    if source == "gmail":
        responses.extend(
            (200, {}, body)
            for body in (
                gmail_fixture("profile.json"),
                _message_page(),
                gmail_fixture("message_full.json"),
                gmail_fixture("attachment.json"),
            )
        )
        initial_requests = 4
    elif source == "calendar":
        # Native fairness defers failed ACL and calendar-list units, then visits events.
        responses.append((200, {}, calendar_fixture("events_page.json")))
        initial_requests = 1
    else:
        responses.extend(_drive_responses()[:5])
        initial_requests = 5
    responses.append((401, {}, b'{"error":"unauthorized"}'))
    now = {"gmail": GMAIL_NOW, "calendar": CALENDAR_NOW, "drive": DRIVE_NOW}[source]
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(responses) as (origin, requests),
    ):
        # Fixtures use distinct tenants. Bind each fresh connection to the actual source tenant.
        tenant = [None]

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, tenant[0])
            return connection

        if source == "gmail":
            from tests.connectors.test_gmail_custody import _configuration

            tenant[0] = _configuration(origin).tenant_id
            worker, state, _, _, installation, resource, objects, broker = _registered_worker(
                connect, origin
            )
        elif source == "calendar":
            from tests.connectors.test_google_calendar_custody import _configuration

            tenant[0] = _configuration(origin).tenant_id
            worker, state, _, configuration, installation, objects, broker = calendar_worker(
                connect, origin
            )
            from fyralis.connectors.google_calendar.lifecycle import (
                google_calendar_live_resources_v1,
            )

            resource = next(
                item
                for item in google_calendar_live_resources_v1(configuration)
                if item.resource_id.startswith("events:")
            )
        else:
            from tests.connectors.test_google_drive_provider_free_inventory import _authority

            tenant[0] = _authority().tenant_id
            authority, installation, state, resource = _registered_state(connect)
            objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
            worker = GoogleDriveGovernedAcquisitionWorker(
                state=state,
                custody_state=PostgresGoogleDriveRootCustody(connect),
                installation=installation,
                authority=authority,
                client=GoogleDriveProviderFreeClientV1(
                    drive_config(origin),
                    SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                    current_authority=lambda: authority,
                ),
                objects=objects,
                broker=broker,
                owner_id="transport-drive",
            )
        with connect() as connection:
            assert connection.execute(
                "SELECT current_user,rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user"
            ).fetchone() == (roles["source-runtime"], False, False)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=installation.tenant_id)
        generation = installation.installation_generation
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=installation.connector_installation_id,
            installation_generation=generation,
            canary_item_limit=1,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/google"),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference="fixture-reviewed-authority"
        )
        lifecycle.record_scope_selected(
            installation_generation=generation, scope_ids=("fixture-reviewed-scope",)
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        tick = [0.0]
        wall = [now]

        def runner(current_worker):
            # This gate qualifies one durable acquisition unit, not complete source backfill.
            return GovernedNativeAcquisitionRunnerV1(
                current_worker,
                (
                    lambda: (
                        worker.custody_state.current(authority, "folder-root") is not None
                        if source == "drive"
                        else state.cursor(installation, resource).cursor_version > 0
                    ),
                ),
                now=lambda: wall[0],
            )

        supervisor = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(lifecycle, runner(worker)),), monotonic=lambda: tick[0]
        )
        original_cursor = state.cursor(installation, resource)
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert state.cursor(installation, resource).cursor_version == original_cursor.cursor_version
        assert state.cursor(installation, resource).cursor_value == original_cursor.cursor_value
        assert objects.write_count == broker.publish_count == 0 and len(requests) == 1
        tick[0] = 9.999
        assert supervisor.process_once() == 0 and len(requests) == 1
        tick[0] = 10
        wall[0] += timedelta(seconds=31)
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert state.cursor(installation, resource).cursor_version == original_cursor.cursor_version
        assert state.cursor(installation, resource).cursor_value == original_cursor.cursor_value
        assert len(requests) == 2 and objects.write_count == broker.publish_count == 0
        tick[0] = 11.999
        assert supervisor.process_once() == 0 and len(requests) == 2
        tick[0] = 12
        wall[0] += timedelta(seconds=31)
        assert supervisor.process_once() == 1
        assert len(requests) == initial_requests + 2
        assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY
        if source == "drive":
            assert worker.custody_state.current(authority, "folder-root") is not None
        else:
            assert (
                state.cursor(installation, resource).cursor_version > original_cursor.cursor_version
            )
        assert objects.write_count == broker.publish_count > 0
        captured = (objects.write_count, broker.publish_count)
        persisted = state.cursor(installation, resource)
        restored = store.load(
            connector_installation_id=installation.connector_installation_id,
            installation_generation=generation,
        )
        restarted_worker = replace(worker, owner_id="transport-restarted")
        assert state.cursor(installation, resource) == persisted
        restarted = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(restored, runner(restarted_worker)),)
        )
        wall[0] += timedelta(minutes=6)
        assert restarted.process_once() == 1
        assert restored.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert len(requests) == initial_requests + 3
        assert (objects.write_count, broker.publish_count) == captured
        terminal = store.load(
            connector_installation_id=installation.connector_installation_id,
            installation_generation=generation,
        )
        assert (
            SourceActivationSupervisorV1(
                (SourceAcquisitionBindingV1(terminal, runner(restarted_worker)),)
            ).process_once()
            == 0
        )
        assert len(requests) == initial_requests + 3
