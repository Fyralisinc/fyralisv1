"""Native Slack completion reuse retains custody, pagination and lifecycle boundaries."""

from datetime import timedelta
from typing import cast

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.slack_installation_authority import PostgresSlackInstallationAuthorityStore
from fyralis.app.source_activation_slack import (
    SlackActivationBindingProviderV1,
    SlackNativeAcquisitionRunnerV1,
)
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from fyralis.connectors.slack import SlackAcquisitionError
from tests.app.test_source_activation_slack import NOW, _artifact, _lifecycle
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_native_slack_cached_completion_keeps_custody_new_windows_restart_and_fences():
    artifact = _artifact()
    current = [artifact]
    clock = [NOW]
    lifecycle = _lifecycle()
    responses = [
        (200, {}, b'{"ok":true,"team_id":"T-ACME","user_id":"U-ADMIN"}'),
        (
            200,
            {},
            b'{"ok":true,"messages":[{"type":"message","ts":"1794095900.000001","reply_count":1}],"has_more":true,"response_metadata":{"next_cursor":"next-page"}}',
        ),
        (200, {}, b'{"ok":true,"messages":[],"has_more":false}'),
        (200, {}, b'{"ok":true,"messages":[],"has_more":false}'),
        (200, {}, b'{"ok":true,"messages":[],"has_more":false}'),
    ]
    with (
        mock_source(responses) as (origin, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, artifact.tenant_id)
            return connection

        class State(PostgresAcquisitionState):
            proofs = 0

            def completed_cycle_attempts(self, installation, resource):
                self.proofs += 1
                return super().completed_cycle_attempts(installation, resource)

        state = State(connect)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def provider():
            return SlackActivationBindingProviderV1(
                state=state,
                authorities=PostgresSlackInstallationAuthorityStore(connect),
                load_enabled=lambda: current[0],
                load_lifecycle=lambda _: lifecycle,
                resolve_credential=lambda: SourceRuntimeCredentialV1(
                    secret=SecretStr("synthetic-only")
                ),
                credential_reference="secret://synthetic/slack/credential",
                objects=objects,
                broker=broker,
                owner_id="slack-completion-native",
                now=lambda: clock[0],
                provider_free_base_url=origin,
            )

        binding_provider = provider()
        binding = binding_provider()[0]
        runner = cast(SlackNativeAcquisitionRunnerV1, binding.runner)

        def interrupted(stage):
            if stage == "custody_recorded":
                raise RuntimeError("synthetic interrupted custody")

        runner.worker.after_stage = interrupted
        with pytest.raises(RuntimeError, match="custody"):
            runner.process_once(on_initial_backfill_complete=lambda: None)
        assert state.proofs == 0 and len(requests) == 2 and len(broker.messages) == 1
        # Current-generation rejection precedes replay/proof reuse; original custody remains.
        current[0] = artifact.model_copy(update={"installation_generation": 4})
        with pytest.raises(SlackAcquisitionError, match="generation changed"):
            runner.process_once(on_initial_backfill_complete=lambda: None)
        assert len(requests) == 2 and state.proofs == 0
        current[0] = artifact
        runner.worker.after_stage = None
        complete = []
        runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        assert len(requests) == 2 and not complete  # resumed original custody, no refetch
        for _ in range(3):
            clock[0] += timedelta(microseconds=1)
            runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        assert not responses and complete and len(broker.messages) == 4
        proven = state.proofs
        for _ in range(2):
            runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        assert state.proofs == proven and len(requests) == 5
        clock[0] = NOW + timedelta(minutes=6)
        runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        resources = state.registered_resources(runner.installation)
        assert len(resources) == 5  # two initial channels, late thread, two new windows
        assert (
            sum(
                not c.cycle_complete for c in state.registered_resource_cursors(runner.installation)
            )
            == 2
        )
        responses.extend([(200, {}, b'{"ok":true,"messages":[],"has_more":false}')] * 2)
        runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        assert not responses
        proven = state.proofs
        runner.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        assert state.proofs == proven
        restarted = cast(SlackNativeAcquisitionRunnerV1, provider()()[0].runner)
        restarted.process_once(on_initial_backfill_complete=lambda: complete.append(True))
        assert state.proofs == proven + 5  # a fresh runner reproves the current native cycles
        supervisor = SourceActivationSupervisorV1((binding,))
        lifecycle.pause(installation_generation=3)
        assert supervisor.process_once() == 0
        lifecycle.resume_to_ready(installation_generation=3)
        lifecycle.activate(installation_generation=3)
        assert supervisor.process_once() == 1 and lifecycle.snapshot.state.value == "healthy"
        assert len(requests) == 7
