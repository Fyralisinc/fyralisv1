from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session, inspect_database_access_policy
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_credential_versions import SourceCredentialVersionError
from fyralis.app.source_oauth_state import SourceOAuthStateError
from fyralis.connectors.runtime.acquisition import (
    AcquisitionInstallationV1,
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    PostgresAcquisitionState,
)
from fyralis.foundation import SourceInstanceId, TenantId
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_source_runtime_native_state_rotation_acquisition_and_denial() -> None:
    with _disposable_database() as (database_url, roles, passwords):

        def connect():
            connection = psycopg.connect(
                database_url, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-source-runtime")
            return connection

        now = datetime.now(UTC)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-source-runtime")
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="jira-native",
            installation_generation=1,
            canary_item_limit=3,
            commit_transition=store.commit_transition,
        )
        store.save_jira_setup_context(
            lifecycle.snapshot, "https://example.atlassian.net", "cloud-1"
        )
        lifecycle.record_authorization_ready(
            installation_generation=1,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://source-runtime/jira"),
        )
        loaded = store.load(connector_installation_id="jira-native", installation_generation=1)
        assert loaded is not None and loaded.snapshot == lifecycle.snapshot
        assert len(loaded.receipts) == 1
        other_store = PostgresSourceConnectionStoreV1(
            lambda: psycopg.connect(database_url), tenant_id="tenant-other"
        )
        other_lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id="jira-other-native",
            installation_generation=1,
            canary_item_limit=3,
            commit_transition=other_store.commit_transition,
        )
        other_lifecycle.record_authorization_ready(
            installation_generation=1,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://other/jira"),
        )
        assert (
            PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-other").load(
                connector_installation_id="jira-other-native", installation_generation=1
            )
            is None
        )
        loaded.record_authority_verified(installation_generation=1, authority_reference="cloud-1")
        loaded.record_scope_selected(installation_generation=1, scope_ids=("10000",))
        assert (
            store.load_jira_setup_context(
                connector_installation_id="jira-native", installation_generation=1
            )
            is None
        )

        versions = store.credential_version_store(
            source_key="jira", connector_installation_id="jira-native", installation_generation=1
        )
        credential = SecretStr("synthetic-source-runtime-token")
        staged = versions.stage_projection(credential, now=now, provider_expires_at=None)
        with pytest.raises(SourceCredentialVersionError, match="digest"):
            versions.confirm_projection(staged.credential_version, SecretStr("wrong"), now=now)
        assert (
            versions.confirm_projection(staged.credential_version, credential, now=now).state
            == "active"
        )
        assert (
            versions.stage_projection(
                credential, now=now, provider_expires_at=None
            ).credential_version
            == staged.credential_version
        )

        states = store.oauth_state_store(
            source_key="jira", connector_installation_id="jira-native", installation_generation=1
        )
        states.issue("synthetic-one-use-state", expires_at=now + timedelta(minutes=5))
        states.consume("synthetic-one-use-state", now=now)
        with pytest.raises(SourceOAuthStateError):
            states.consume("synthetic-one-use-state", now=now)

        acquisition = PostgresAcquisitionState(connect)
        installation = AcquisitionInstallationV1(
            tenant_id=TenantId("tenant-source-runtime"),
            source_instance_id=SourceInstanceId("jira:native"),
            connector_installation_id="jira-native",
            installation_generation=1,
            source_type="jira",
            authority_digest="a" * 64,
            credential_reference="secret://source-runtime/jira",
            enabled=True,
        )
        acquisition.register_installation(installation, now=now)
        resource = AcquisitionResourceV1(
            tenant_id=installation.tenant_id,
            source_instance_id=installation.source_instance_id,
            connector_installation_id="jira-native",
            installation_generation=1,
            resource_id="10000",
            lane=AcquisitionLaneV1.LIVE,
        )
        acquisition.register_resource(resource, now=now)
        acquisition.set_paused(
            installation, paused=True, operator_id="operator", reason="explicit test pause", now=now
        )
        with connect() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM connector_runtime.ingestion_operator_events"
                ).fetchone()[0]
                == 1
            )
            assert (
                connection.execute(
                    "SELECT count(*) FROM connector_runtime.source_connection_snapshots "
                    "WHERE tenant_id <> 'tenant-source-runtime'"
                ).fetchone()[0]
                == 0
            )
            for table in (
                "evidence.items",
                "evidence.route_readiness",
                "ingestion.grounding_readiness_work",
            ):
                with pytest.raises(psycopg.errors.InsufficientPrivilege), connection.transaction():
                    connection.execute(f"SELECT * FROM {table}")
        with psycopg.connect(database_url) as admin:
            assert inspect_database_access_policy(admin, roles) == ()


@pytest.mark.postgres
def test_actual_ui_and_poll_composition_restore_active_state_as_nonowner(tmp_path, monkeypatch):
    import json
    from urllib.parse import urlencode

    from psycopg.conninfo import make_conninfo

    from fyralis.app import source_onboarding_runtime as ui
    from fyralis.app import source_poll_runtime_environment as poll
    from fyralis.app.source_onboarding import write_private_contract
    from fyralis.connectors import EnvironmentSecretReferenceV1
    from fyralis.foundation import SystemClock
    from tests.app.test_source_activation_jira import _artifact
    from tests.app.test_source_onboarding_runtime import _config, _parse
    from tests.app.test_source_poll_runtime_environment import _role_environment

    values = _config(tmp_path)
    config = _parse(values)
    jira = config.jira
    assert jira is not None
    jira.secret_mount_root.mkdir()
    artifact = _artifact().model_copy(
        update={
            "tenant_id": TenantId(config.tenant_id),
            "source_instance_id": SourceInstanceId(jira.source_instance_id),
            "connector_installation_id": jira.connector_installation_id,
            "installation_generation": jira.installation_generation,
            "credential_reference": EnvironmentSecretReferenceV1(
                variable_name=jira.credential_variable_name
            ),
        }
    )
    write_private_contract(jira.activation_directory / "jira-installation.json", artifact)
    baseline_artifact_bytes = (jira.activation_directory / "jira-installation.json").read_bytes()
    write_private_contract(
        jira.disabled_configuration_path, artifact.model_copy(update={"enabled": False})
    )
    config_path = tmp_path / "source-onboarding.json"
    config_path.write_text(json.dumps(values))

    with _disposable_database() as (database_url, roles, passwords):
        source_url = make_conninfo(
            database_url, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def seed_connect():
            connection = psycopg.connect(source_url)
            bind_tenant_session(connection, config.tenant_id)
            return connection

        store = PostgresSourceConnectionStoreV1(seed_connect, tenant_id=config.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=jira.connector_installation_id,
            installation_generation=jira.installation_generation,
            canary_item_limit=jira.canary_item_limit,
            commit_transition=store.commit_transition,
        )
        reference = SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{jira.secret_namespace}/{jira.secret_name}/{jira.secret_key}"
            )
        )
        lifecycle.record_authorization_ready(installation_generation=3, secret_reference=reference)
        lifecycle.record_authority_verified(
            installation_generation=3, authority_reference="account-a"
        )
        lifecycle.record_scope_selected(installation_generation=3, scope_ids=("10001", "10002"))
        lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=2)
        lifecycle.record_ready(installation_generation=3)
        lifecycle.activate(installation_generation=3)
        original_snapshot, original_receipts = lifecycle.snapshot, lifecycle.receipts

        # Neither production composition receives seed_connect or a pre-bound connection.
        environment = {
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_BOOTSTRAP_TOKEN": "synthetic-bootstrap",
            "JIRA_OAUTH_CLIENT_SECRET": "synthetic-client-secret",
        }
        composed = ui.compose_source_onboarding_runtime_v1(
            config, environment=environment, patch_secret=lambda **_: None
        )
        try:
            application = composed.application
            restored = application._controller._bindings["jira"].current_lifecycle()
            assert restored.snapshot == original_snapshot
            assert restored.receipts == original_receipts
            login = application.handle(
                "POST",
                "/session",
                {"Content-Type": "application/x-www-form-urlencoded"},
                urlencode({"token": "synthetic-bootstrap"}).encode(),
            )
            assert login.status == 303
            page = application.handle(
                "GET",
                "/sources/jira/setup",
                {"Cookie": login.headers["Set-Cookie"].split(";", 1)[0]},
                b"",
            )
            assert page.status == 200 and b"Jira connected" in page.body
        finally:
            composed.close()

        closed = []

        class Transport:
            def __init__(self, *_args, **_kwargs):
                pass

            def close(self):
                closed.append(True)

        observed = []
        credential_calls = []

        class Manager:
            def __init__(self, **kwargs):
                assert kwargs["secret_reference"] == reference
                self.generation = kwargs["installation_generation"]

            def credential(self, *, force_refresh=False):
                credential_calls.append((self.generation, force_refresh))
                from fyralis.connectors.http import SourceRuntimeCredentialV1

                return SourceRuntimeCredentialV1(secret=SecretStr("synthetic-current-token"))

        def provider(**kwargs):
            observed.append(kwargs)
            return lambda: ()

        monkeypatch.setattr(poll, "JiraOAuthCredentialManagerV1", Manager)

        monkeypatch.setattr(poll, "S3RawObjectStore", Transport)
        monkeypatch.setattr(poll, "KafkaConfirmedPublisher", Transport)
        monkeypatch.setattr(poll, "InClusterKubernetesSecretPatchV1", lambda: lambda **_: None)
        monkeypatch.setattr(poll, "JiraActivationBindingProviderV1", provider)
        poll_environment = {
            **environment,
            **_role_environment(enabled=True),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
            "FYRALIS_ACQUISITION_OWNER_ID": "poll-native-nonowner",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }

        def compose_poll():
            return poll.compose_environment_source_poll_role_process(
                poll_environment,
                clock=SystemClock(),
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        process = compose_poll()
        assert observed[0]["load_enabled"]() == artifact
        observed[0]["resolve_credential"]()
        observed[0]["refresh_credential"]()
        assert credential_calls == [(3, False), (3, True)]
        restored = observed[0]["load_lifecycle"](artifact)
        assert restored.snapshot == original_snapshot and restored.receipts == original_receipts
        reloaded = store.load(
            connector_installation_id=jira.connector_installation_id, installation_generation=3
        )
        assert reloaded.snapshot == original_snapshot and reloaded.receipts == original_receipts

        # The same managed process must stop using predecessor closures immediately,
        # even while a successor still awaits its explicit authorization/review.
        reloaded.disconnect(installation_generation=3)
        successor = store.start_successor(
            connector_installation_id=jira.connector_installation_id, predecessor_generation=3
        )
        assert observed[0]["load_enabled"]() is None
        for operation in ("resolve_credential", "refresh_credential"):
            with pytest.raises(PermissionError, match="generation"):
                observed[0][operation]()
        assert credential_calls == [(3, False), (3, True)]
        assert process.runtime.process_one() is None
        assert len(observed) == 1
        successor.record_authorization_ready(installation_generation=4, secret_reference=reference)
        assert process.runtime.process_one() is None
        assert len(observed) == 2
        assert observed[1]["load_enabled"]() is None
        with pytest.raises(PermissionError, match="active"):
            observed[1]["resolve_credential"]()
        successor.record_authority_verified(
            installation_generation=4, authority_reference="account-a"
        )
        successor.record_scope_selected(installation_generation=4, scope_ids=("10001", "10002"))
        successor.record_bounded_canary_passed(installation_generation=4, item_count=2)
        successor.record_ready(installation_generation=4)
        successor.activate(installation_generation=4)
        effective = ui.jira_runtime_generation_v1(jira, 4)
        successor_artifact = artifact.model_copy(update={"installation_generation": 4})
        write_private_contract(
            effective.disabled_configuration_path,
            successor_artifact.model_copy(update={"enabled": False}),
        )
        write_private_contract(
            effective.activation_directory / "jira-installation.json", successor_artifact
        )
        assert process.runtime.process_one() is None
        assert observed[1]["load_enabled"]() == successor_artifact
        observed[1]["resolve_credential"]()
        observed[1]["refresh_credential"]()
        assert credential_calls[-2:] == [(4, False), (4, True)]
        loaded_successor = observed[1]["load_lifecycle"](successor_artifact)
        assert loaded_successor.snapshot == successor.snapshot
        assert loaded_successor.receipts == successor.receipts
        process.close()
        restarted = compose_poll()
        assert observed[2]["load_enabled"]() == successor_artifact
        observed[2]["resolve_credential"]()
        assert credential_calls[-1] == (4, False)
        assert observed[0]["load_enabled"]() is None
        assert (
            jira.activation_directory.joinpath("jira-installation.json").read_bytes()
            == baseline_artifact_bytes
        )
        restarted.close()
        assert len(closed) == 4


@pytest.mark.postgres
@pytest.mark.parametrize("provider_kind", ["slack", "notion"])
def test_slack_poll_successor_rebinds_and_fences_credentials_as_nonowner(
    tmp_path, monkeypatch, provider_kind
):
    import json

    from psycopg.conninfo import make_conninfo

    from fyralis.app import source_poll_runtime_environment as poll
    from fyralis.app.source_onboarding import write_private_contract
    from fyralis.foundation import SystemClock
    from tests.app.test_source_activation_notion import _artifact as notion_artifact
    from tests.app.test_source_onboarding_runtime import _config, _parse
    from tests.app.test_source_onboarding_slack_notion_native import _slack
    from tests.app.test_source_onboarding_slack_notion_runtime import configuration
    from tests.app.test_source_poll_runtime_environment import _role_environment

    values = _config(tmp_path)
    values["jira"] = None
    values["slack_notion"] = configuration(tmp_path).model_dump(mode="json")
    config = _parse(values)
    settings = config.slack_notion
    assert settings is not None
    token_target = settings.slack_token if provider_kind == "slack" else settings.notion_token
    token_target.secret_mount_root.mkdir()
    original = _slack("https://slack.com") if provider_kind == "slack" else notion_artifact()
    selected_field = "selected_conversations" if provider_kind == "slack" else "selected_pages"
    artifact = original.model_copy(
        update={
            "tenant_id": TenantId(config.tenant_id),
            "installation_generation": 3,
            "enabled": True,
            selected_field: tuple(
                item.model_copy(
                    update={
                        "access": item.access.model_copy(
                            update={"tenant_id": TenantId(config.tenant_id)}
                        )
                    }
                )
                for item in getattr(original, selected_field)
            ),
        }
    )
    workspace_identity = (
        artifact.expected_workspace_id
        if provider_kind == "slack"
        else artifact.expected_workspace_identity
    )
    scope_ids = tuple(
        sorted(
            artifact.allowed_channel_ids if provider_kind == "slack" else artifact.allowed_page_ids
        )
    )
    active_path = settings.activation_directory / f"{provider_kind}-installation.json"
    approved_path = settings.disabled_configuration_directory / f"{provider_kind}-installation.json"

    def write_pair(value):
        from fyralis.app.source_onboarding_slack_notion_runtime import (
            notion_runtime_generation_v1,
            slack_runtime_generation_v1,
        )

        select_generation = (
            slack_runtime_generation_v1
            if provider_kind == "slack"
            else notion_runtime_generation_v1
        )
        current = select_generation(settings, value.installation_generation)
        current_active = current.activation_directory / f"{provider_kind}-installation.json"
        current_approved = (
            current.disabled_configuration_directory / f"{provider_kind}-installation.json"
        )
        current_active.unlink(missing_ok=True)
        current_approved.unlink(missing_ok=True)
        write_private_contract(current_active, value)
        write_private_contract(current_approved, value.model_copy(update={"enabled": False}))

    write_pair(artifact)
    config_path = tmp_path / "source-onboarding.json"
    config_path.write_text(json.dumps(values))
    target = token_target.target()
    reference = SourceSecretReferenceV1(
        secret_id=f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
    )
    with _disposable_database() as (database_url, roles, passwords):
        source_url = make_conninfo(
            database_url, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect():
            connection = psycopg.connect(source_url)
            bind_tenant_session(connection, config.tenant_id)
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=3,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )

        def activate(value, generation):
            value.record_authorization_ready(
                installation_generation=generation, secret_reference=reference
            )
            value.record_authority_verified(
                installation_generation=generation,
                authority_reference=workspace_identity,
            )
            value.record_scope_selected(
                installation_generation=generation,
                scope_ids=scope_ids,
            )
            value.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            value.record_ready(installation_generation=generation)
            value.activate(installation_generation=generation)

        activate(lifecycle, 3)
        observed, calls, provider_calls = [], [], []

        class Transport:
            def __init__(self, *_args, **_kwargs):
                pass

            def close(self):
                pass

        class Manager:
            def __init__(self, **kwargs):
                self.generation = kwargs["installation_generation"]
                assert kwargs["secret_reference"] == reference

            def credential(self, *, force_refresh=False):
                calls.append((self.generation, force_refresh))
                return poll.SourceRuntimeCredentialV1(secret=SecretStr("fixture-token"))

        def provider(**kwargs):
            observed.append(kwargs)

            def bindings():
                provider_calls.append(True)
                return ()

            return bindings

        monkeypatch.setattr(poll, "SourceOAuthCredentialManagerV1", Manager)
        monkeypatch.setattr(poll, f"{provider_kind.title()}ActivationBindingProviderV1", provider)
        monkeypatch.setattr(poll, "S3RawObjectStore", Transport)
        monkeypatch.setattr(poll, "KafkaConfirmedPublisher", Transport)
        monkeypatch.setattr(poll, "InClusterKubernetesSecretPatchV1", lambda: lambda **_: None)
        environment = {
            **_role_environment(enabled=True),
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
            "FYRALIS_ACQUISITION_OWNER_ID": "slack-native-nonowner",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }

        def compose():
            return poll.compose_environment_source_poll_role_process(
                environment,
                clock=SystemClock(),
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        process = compose()
        assert process.runtime.process_one() is None
        old = observed[0]
        assert old["load_enabled"]() == artifact
        old["resolve_credential"]()
        old["refresh_credential"]()
        assert calls == [(3, False), (3, True)]
        # An altered approved artifact cannot reach either initial read or forced refresh.
        approved_path.unlink()
        write_private_contract(
            approved_path,
            artifact.model_copy(
                update={
                    "enabled": False,
                    selected_field: tuple(
                        item.model_copy(
                            update={
                                "access": item.access.model_copy(
                                    update={"required_compartments": frozenset({"unapproved"})}
                                )
                            }
                        )
                        for item in getattr(artifact, selected_field)
                    ),
                }
            ),
        )
        before = len(observed), len(calls), len(provider_calls)
        with pytest.raises(PermissionError, match="reviewed"):
            process.runtime.process_one()
        assert (len(observed), len(calls), len(provider_calls)) == before
        for operation in ("resolve_credential", "refresh_credential"):
            with pytest.raises(PermissionError, match="reviewed"):
                old[operation]()
        assert calls == [(3, False), (3, True)]
        write_pair(artifact)
        foreign = artifact.model_copy(
            update={
                "tenant_id": TenantId("tenant-foreign"),
                selected_field: tuple(
                    item.model_copy(
                        update={
                            "access": item.access.model_copy(
                                update={"tenant_id": TenantId("tenant-foreign")}
                            )
                        }
                    )
                    for item in getattr(artifact, selected_field)
                ),
            }
        )
        write_pair(foreign)
        before = len(observed), len(calls), len(provider_calls)
        with pytest.raises(PermissionError, match="floor"):
            process.runtime.process_one()
        assert (len(observed), len(calls), len(provider_calls)) == before
        for operation in ("resolve_credential", "refresh_credential"):
            with pytest.raises(PermissionError, match="floor"):
                old[operation]()
        assert calls == [(3, False), (3, True)]
        write_pair(artifact)
        lifecycle.disconnect(installation_generation=3)
        successor = store.start_successor(
            connector_installation_id=artifact.connector_installation_id, predecessor_generation=3
        )
        for operation in ("resolve_credential", "refresh_credential"):
            with pytest.raises(PermissionError, match="generation"):
                old[operation]()
        assert old["load_enabled"]() is None
        assert calls == [(3, False), (3, True)]
        assert process.runtime.process_one() is None
        assert len(observed) == 1
        assert old["load_enabled"]() is None
        successor_artifact = artifact.model_copy(update={"installation_generation": 4})
        floor_bytes = active_path.read_bytes(), approved_path.read_bytes()
        write_pair(successor_artifact)
        assert (active_path.read_bytes(), approved_path.read_bytes()) == floor_bytes
        # A new artifact alone does not authorize the new credential manager.
        successor.record_authorization_ready(installation_generation=4, secret_reference=reference)
        assert process.runtime.process_one() is None
        assert len(observed) == 1
        assert calls == [(3, False), (3, True)]
        successor.record_authority_verified(
            installation_generation=4, authority_reference=workspace_identity
        )
        successor.record_scope_selected(installation_generation=4, scope_ids=scope_ids)
        successor.record_bounded_canary_passed(installation_generation=4, item_count=1)
        successor.record_ready(installation_generation=4)
        successor.activate(installation_generation=4)
        assert process.runtime.process_one() is None
        assert len(observed) == 2
        new = observed[1]
        assert new["load_enabled"]() == successor_artifact
        new["resolve_credential"]()
        new["refresh_credential"]()
        assert calls[-2:] == [(4, False), (4, True)]
        assert new["load_lifecycle"](successor_artifact).snapshot == successor.snapshot
        for operation in ("resolve_credential", "refresh_credential"):
            with pytest.raises(PermissionError, match="generation"):
                old[operation]()
        process.close()
        restarted = compose()
        assert restarted.runtime.process_one() is None
        assert observed[2]["load_enabled"]() == successor_artifact
        observed[2]["resolve_credential"]()
        observed[2]["refresh_credential"]()
        assert calls[-2:] == [(4, False), (4, True)]
        restarted.close()
