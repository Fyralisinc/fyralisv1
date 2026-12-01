"""A bad private Google approval fences its own native source, before any HTTP."""

from datetime import UTC, datetime
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.google_calendar_current_authority import google_calendar_runtime_generation_v1
from fyralis.app.google_drive_native_current_authority import (
    drive_native_authority_reference_v1,
    google_drive_runtime_generation_v1,
)
from fyralis.app.google_gmail_current_authority import google_gmail_runtime_generation_v1
from fyralis.app.source_activation_google_workspace import (
    GoogleWorkspaceActivationBindingProviderV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.connectors import GoogleDrivePermissionBindingV1, GoogleDrivePermissionPolicyV1
from fyralis.connectors.google_drive import google_drive_authority_digest_v1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import FrozenClock
from tests.app.test_google_drive_native_document_d0_postgres import KEYREF, _workspace
from tests.app.test_source_activation_supervisor import Runner
from tests.app.test_source_onboarding_google_gmail import configuration as gmail_configuration
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.connectors.test_google_drive_provider_free_inventory import _config
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("kind", ["gmail", "calendar", "drive"])
def test_google_current_loader_fault_is_source_local_and_successor_recovers(
    tmp_path, monkeypatch, kind
):
    with _disposable_database() as (dsn, roles, passwords), mock_source([]) as (origin, requests):
        drive = _config(origin)
        workspace = _workspace(tmp_path, drive)
        gmail = workspace.gmail.gmail.model_copy(
            update={
                "query": None,
                "label_ids": (),
                "selected_mailboxes": gmail_configuration(origin).selected_mailboxes[:1],
            }
        )
        workspace = workspace.model_copy(
            update={"gmail": workspace.gmail.model_copy(update={"gmail": gmail})}
        )
        tenant = drive.authority.tenant_id
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect():
            connection = psycopg.connect(source_url)
            bind_tenant_session(connection, tenant)
            return connection

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=tenant)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        runtime = SimpleNamespace(
            tenant_id=tenant,
            google_workspace=workspace,
            jira=None,
            github=None,
            telegram=None,
            slack_notion=None,
            machine_sources=(),
        )
        monkeypatch.setattr(poll, "load_source_onboarding_runtime_config_v1", lambda _: runtime)
        monkeypatch.setattr(poll, "S3RawObjectStore", lambda *_: objects)
        monkeypatch.setattr(poll, "KafkaConfirmedPublisher", lambda *_, **__: broker)
        supervisors, providers, runners = [], [], {}
        real_supervisor = poll.SourceActivationSupervisorV1

        def supervisor(*args, **kwargs):
            value = real_supervisor(*args, **kwargs)
            supervisors.append(value)
            return value

        def provider(**kwargs):
            value = GoogleWorkspaceActivationBindingProviderV1(**kwargs)
            providers.append(value)
            return value

        # Only acquisition execution is replaced: the actual poll factory/current loaders,
        # protected pairs, reviewed lifecycle guard and deferred binding remain native.
        def build(self, source, configuration):
            value = Runner(complete_backfill=True)
            runners[
                (
                    source,
                    configuration.authority.installation_generation
                    if source == "drive"
                    else configuration.installation_generation,
                )
            ] = value
            return value

        monkeypatch.setattr(poll, "SourceActivationSupervisorV1", supervisor)
        monkeypatch.setattr(poll, "GoogleWorkspaceActivationBindingProviderV1", provider)
        monkeypatch.setattr(GoogleWorkspaceActivationBindingProviderV1, "_build", build)
        env = {
            **_role_environment(enabled=True),
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_ACQUISITION_OWNER_ID": "google-loader-fault",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }

        def compose():
            poll.compose_environment_source_poll_role_process(
                env,
                clock=FrozenClock(datetime.now(UTC)),
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )
            return providers[-1], supervisors[-1]

        current, supervisor = compose()
        templates = {
            "gmail": workspace.gmail.gmail,
            "calendar": workspace.calendar,
            "drive": workspace.drive,
        }

        def install(source, generation, lifecycle=None):
            if source == "gmail":
                selected = google_gmail_runtime_generation_v1(workspace.gmail, generation)
                artifact = selected.gmail.model_copy(update={"enabled": True})
                disabled, active = (
                    selected.disabled_configuration_path,
                    selected.activation_directory / "gmail-installation.json",
                )
                write_private_contract(disabled, artifact.model_copy(update={"enabled": False}))
            elif source == "calendar":
                selected = google_calendar_runtime_generation_v1(workspace, generation)
                artifact = selected.calendar.model_copy(update={"enabled": True})
                disabled, active = (
                    selected.calendar_disabled_configuration_path,
                    selected.calendar_activation_directory / "google-calendar-installation.json",
                )
                write_private_contract(disabled, artifact.model_copy(update={"enabled": False}))
            else:
                selected = google_drive_runtime_generation_v1(workspace, generation)
                authority = drive.authority.model_copy(
                    update={"installation_generation": generation}
                )
                artifact = drive.model_copy(update={"authority": authority})
                disabled, active = (
                    selected.drive_disabled_configuration_path,
                    selected.drive_activation_directory / "google-drive-installation.json",
                )
                write_private_contract(
                    disabled,
                    artifact.model_copy(
                        update={"authority": authority.model_copy(update={"enabled": False})}
                    ),
                )
                policy = GoogleDrivePermissionPolicyV1(
                    authority_digest=google_drive_authority_digest_v1(authority),
                    tenant_id=tenant,
                    source_instance_id=authority.source_instance_id,
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=generation,
                    policy_version=f"workspace-dwd-generation-{generation}",
                    bindings=(
                        GoogleDrivePermissionBindingV1(
                            permission_id=authority.provider_principal_id,
                            grantee_type="user",
                            fyralis_subject_id="principal-alice",
                            provider_email_address="alice@example.com",
                        ),
                    ),
                )
                write_private_contract(
                    selected.drive_activation_directory / "google-drive-permission-policy.json",
                    policy,
                )
            write_private_contract(active, artifact)
            if source == "drive":
                reference = drive_native_authority_reference_v1(selected)
                scopes = tuple(root.root_file_id for root in artifact.authority.selected_roots)
            else:
                reference, scopes = current._review(source, artifact)
            connector = templates[source].connector_installation_id
            lifecycle = lifecycle or SourceConnectionLifecycleV1(
                connector_installation_id=connector,
                installation_generation=generation,
                canary_item_limit=2,
                commit_transition=store.commit_transition,
            )
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(secret_id=KEYREF),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation, authority_reference=reference
            )
            lifecycle.record_scope_selected(installation_generation=generation, scope_ids=scopes)
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=0)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            return active, active.read_bytes()

        paths = {
            source: install(source, template.installation_generation)
            for source, template in templates.items()
        }
        assert (
            poll.load_current_gmail_configuration_v1(workspace.gmail, store=store, tenant_id=tenant)
            is not None
        )
        assert (
            poll.load_current_calendar_configuration_v1(workspace, store=store, tenant_id=tenant)
            is not None
        )
        assert (
            poll.load_current_drive_approval_v1(workspace, store=store, tenant_id=tenant)
            is not None
        )
        assert len(current()) == 3
        for binding in current():
            binding.runner.validate_current()
        failed_path, original = paths[kind]
        connector = templates[kind].connector_installation_id
        floor = templates[kind].installation_generation
        # Both named failures arise before configuration identity reaches the provider.
        failed_path.chmod(0o644)
        supervisor.process_once()
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=floor
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        assert not requests and not broker.messages
        assert all(
            runners[(peer, templates[peer].installation_generation)].calls == 1
            for peer in templates
            if peer != kind
        )
        failed_path.chmod(0o600)
        failed_path.write_bytes(original)
        supervisor.process_once()
        assert (kind, floor) not in runners  # Repair alone cannot resume a fenced approval.
        old = store.load(connector_installation_id=connector, installation_generation=floor)
        old.disconnect(installation_generation=floor)
        successor = store.start_successor(
            connector_installation_id=connector, predecessor_generation=floor
        )
        fresh_path, fresh_bytes = install(kind, floor + 1, successor)
        fresh_path.write_bytes(b'{"schema_version":')
        supervisor.process_once()
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=floor + 1
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=floor
            ).snapshot.state
            is SourceConnectionStateV1.DISCONNECTED
        )
        assert not requests and (kind, floor + 1) not in runners
        fresh_path.write_bytes(fresh_bytes)
        failed = store.load(connector_installation_id=connector, installation_generation=floor + 1)
        failed.disconnect(installation_generation=floor + 1)
        successor = store.start_successor(
            connector_installation_id=connector, predecessor_generation=floor + 1
        )
        final_path, _ = install(kind, floor + 2, successor)
        restarted_provider, restarted = compose()
        restarted.process_once()
        assert runners[(kind, floor + 2)].calls == 1
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=floor + 2
            ).snapshot.state
            is SourceConnectionStateV1.HEALTHY
        )
        assert not requests and not broker.messages
        # An artifact can change after discovery handed an ACTIVE/HEALTHY lifecycle
        # to the supervisor. Its fresh-store fence must not cause a second stale write.
        held = tuple(restarted_provider())
        final_path.chmod(0o644)
        held_supervisor = real_supervisor(held)
        assert held_supervisor.process_once() == 3
        assert (
            store.load(
                connector_installation_id=connector, installation_generation=floor + 2
            ).snapshot.state
            is SourceConnectionStateV1.ACTION_REQUIRED
        )
        assert not requests and not broker.messages


def test_google_loader_pending_and_unclassified_errors_do_not_touch_native_state():
    def unexpected_lookup(**_):
        raise AssertionError("pending or unclassified failure must not cause lifecycle lookup")

    store = SimpleNamespace(latest_generation=unexpected_lookup, load=unexpected_lookup)
    arguments = dict(store=store, connector_installation_id="trusted-source", minimum_generation=1)
    assert poll._load_current_or_fence_v1(lambda: None, **arguments) is None
    from fyralis.connectors.http import SourceHttpUnavailable

    for error in (
        ValueError("not an artifact error"),
        psycopg.OperationalError(),
        SourceHttpUnavailable("retry"),
    ):

        def fail(error=error):
            raise error

        with pytest.raises(type(error)) as raised:
            poll._load_current_or_fence_v1(fail, **arguments)
        assert raised.value is error
