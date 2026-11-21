"""Current source workers retain native authority across bounded provider outages."""

from dataclasses import replace
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_activation_slack import SlackNativeAcquisitionRunnerV1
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
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.jira import (
    JiraAuthModeV1,
    JiraGovernedAcquisitionWorker,
    JiraResourceClientV1,
    jira_acquisition_installation_v1,
    jira_project_resource_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.connectors.slack import (
    SlackGovernedAcquisitionWorker,
    SlackResourceClientV1,
    slack_acquisition_installation_v1,
    slack_initial_public_resources_v1,
)
from tests.connectors.test_jira_acquisition_runtime import (
    config as jira_config,
)
from tests.connectors.test_jira_acquisition_runtime import (
    credential as jira_credential,
)
from tests.connectors.test_slack_governed_acquisition import (
    NOW,
)
from tests.connectors.test_slack_governed_acquisition import (
    _config as slack_config,
)
from tests.connectors.test_slack_governed_acquisition import (
    _credential as slack_credential,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("source", ["jira", "slack"])
def test_native_worker_outage_preserves_cursor_then_deadline_recovers_and_restarts(source):
    responses = [(429, {"Retry-After": "7"}, b'{"private":"DO-NOT-LOG-OUTAGE"}')]
    if source == "slack":
        responses.append((200, {}, b'{"ok":true,"team_id":"T-SYNTHETIC","user_id":"U-ADMIN"}'))
    responses.append(
        (
            200,
            {},
            b'{"isLast":true,"issues":[]}'
            if source == "jira"
            else (
                b'{"ok":true,"messages":[],"has_more":false,"response_metadata":{"next_cursor":""}}'
            ),
        )
    )
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(responses) as (origin, requests),
    ):
        if source == "jira":
            config = jira_config(
                origin,
                auth_mode=JiraAuthModeV1.OAUTH_BEARER,
                account_email=None,
                cloud_id="cloud-fixture",
            )
            config = config.model_copy(
                update={"limits": config.limits.model_copy(update={"max_attempts": 1})}
            )
            installation = jira_acquisition_installation_v1(config, authority_digest="a" * 64)
            resource = jira_project_resource_v1(
                installation,
                project_id="10001",
                lane=AcquisitionLaneV1.BACKFILL,
                range_start=NOW - timedelta(days=1),
                range_end=NOW,
            )
        else:
            config = replace(slack_config(origin), http_limits=SourceHttpLimitsV1(max_attempts=1))
            installation = slack_acquisition_installation_v1(
                config.authority,
                authority_digest="a" * 64,
                credential_reference="secret://fixture/source",
            )
            resource = slack_initial_public_resources_v1(
                installation, authority=config.authority, as_of=NOW
            )[0]

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, installation.tenant_id)
            return connection

        with connect() as connection:
            assert (
                connection.execute("SELECT current_user").fetchone()[0] == roles["source-runtime"]
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=installation.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=installation.connector_installation_id,
            installation_generation=installation.installation_generation,
            canary_item_limit=1,
            commit_transition=store.commit_transition,
        )
        generation = installation.installation_generation
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://fixture/source"),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference="fixture-provider-authority"
        )
        lifecycle.record_scope_selected(
            installation_generation=generation, scope_ids=("reviewed-scope",)
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        state = PostgresAcquisitionState(connect)
        state.register_installation(installation, now=NOW)
        state.register_resource(resource, now=NOW)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def make_runner():
            if source == "jira":
                worker = JiraGovernedAcquisitionWorker(
                    state=state,
                    installation=installation,
                    client=JiraResourceClientV1(config, jira_credential()),
                    objects=objects,
                    broker=broker,
                    owner_id="transient-proof",
                )
                return GovernedNativeAcquisitionRunnerV1(
                    worker,
                    (durable_cycle_complete_probe_v1(state, installation, resource),),
                    now=lambda: NOW,
                )
            worker = SlackGovernedAcquisitionWorker(
                state=state,
                installation=installation,
                client=SlackResourceClientV1(
                    config, slack_credential(), current_authority=lambda: config.authority
                ),
                objects=objects,
                broker=broker,
                owner_id="transient-proof",
            )
            return SlackNativeAcquisitionRunnerV1(
                state=state,
                installation=installation,
                authority=config.authority,
                worker=worker,
                initial_range_end=resource.range_end,
                now=lambda: NOW,
            )

        monotonic = [0.0]
        supervisor = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(lifecycle, make_runner()),), monotonic=lambda: monotonic[0]
        )
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert state.cursor(installation, resource).cursor_version == 0
        assert objects.write_count == broker.publish_count == 0 and len(requests) == 1
        assert (
            store.load(
                connector_installation_id=installation.connector_installation_id,
                installation_generation=generation,
            ).snapshot
            == lifecycle.snapshot
        )
        # The same real worker retries only after the validated final Retry-After deadline.
        monotonic[0] = 6.999
        assert supervisor.process_once() == 0 and len(requests) == 1
        monotonic[0] = 7.0
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY
        assert state.cursor(installation, resource).cursor_version == 1
        assert objects.write_count == broker.publish_count == 1
        # Restored native receipts/cursor do not repeat capture or fence the healthy grant.
        restored = store.load(
            connector_installation_id=installation.connector_installation_id,
            installation_generation=generation,
        )
        seen = len(requests)
        restarted = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(restored, make_runner()),)
        )
        assert restarted.process_once() == 1
        assert restored.snapshot.state is SourceConnectionStateV1.HEALTHY
        assert len(requests) == seen and objects.write_count == broker.publish_count == 1
        assert state.cursor(installation, resource).cursor_version == 1
