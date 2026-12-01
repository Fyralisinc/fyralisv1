"""Actual poll composition isolates app projection/config failures before provider custody."""

import base64
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.notion_app_credentials import NotionAppCredentialStoreV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_slack_notion_runtime import notion_runtime_generation_v1
from fyralis.app.trial_onboarding_oauth import notion_token_bundle_v1
from fyralis.connectors import EnvironmentSecretReferenceV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from tests.app.test_source_activation_jira import _artifact as jira_artifact
from tests.app.test_source_activation_notion import _artifact as notion_artifact
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database

CLIENT = "21111111-1111-4111-8111-111111111111"


@pytest.mark.postgres
@pytest.mark.parametrize("corruption", ["foreign", "malformed"])
def test_actual_poll_app_projection_outage_peer_progress_and_reviewed_correction(
    tmp_path, monkeypatch, corruption
):
    values = _config(tmp_path)
    values["slack_notion"] = configuration(tmp_path).model_dump(mode="json")
    values["slack_notion"]["notion_app"] = {
        "secret_target": {
            "namespace": "fyralis",
            "secret_name": "notion-app",
            "secret_key": "credential",
        },
        "secret_mount_root": str(tmp_path / "app"),
        "state_directory": str(tmp_path / "app-state"),
    }
    config = _parse(values)
    settings, jira = config.slack_notion, config.jira
    assert settings is not None and settings.notion_app is not None and jira is not None
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(values))
    original = notion_artifact()
    notion = original.model_copy(
        update={
            "tenant_id": TenantId(config.tenant_id),
            "installation_generation": 3,
            "enabled": True,
            "allowed_page_ids": frozenset({"page-one"}),
            "selected_pages": (
                original.selected_pages[0].model_copy(
                    update={
                        "access": original.selected_pages[0].access.model_copy(
                            update={"tenant_id": TenantId(config.tenant_id)}
                        )
                    }
                ),
            ),
        }
    )
    jira_value = jira_artifact().model_copy(
        update={
            "tenant_id": TenantId(config.tenant_id),
            "source_instance_id": SourceInstanceId(jira.source_instance_id),
            "connector_installation_id": jira.connector_installation_id,
            "credential_reference": EnvironmentSecretReferenceV1(
                variable_name=jira.credential_variable_name
            ),
        }
    )

    class Objects(InMemoryRawObjectStore):
        def close(self):
            pass

    class Broker(InMemoryRawBroker):
        def close(self):
            pass

    objects, broker = Objects(), Broker()
    monkeypatch.setattr(poll, "S3RawObjectStore", lambda *_, **__: objects)
    monkeypatch.setattr(poll, "KafkaConfirmedPublisher", lambda *_, **__: broker)
    patches = {}

    def patch(*, target, merge_patch):
        raw = base64.b64decode(json.loads(merge_patch)["data"][target.secret_key])
        patches[target.secret_name] = raw
        if target.secret_name == settings.notion_token.secret_name:
            path = settings.notion_token.secret_mount_root / target.secret_key
            path.write_bytes(raw)
            path.chmod(0o600)

    monkeypatch.setattr(poll, "InClusterKubernetesSecretPatchV1", lambda: patch)
    ran = []

    def peer_runner(provider, artifact):
        provider._resolve_credential()
        return SimpleNamespace(process_once=lambda **_: ran.append("jira"))

    monkeypatch.setattr(poll.JiraActivationBindingProviderV1, "_build_runner", peer_runner)
    native_build = poll.NotionActivationBindingProviderV1._build_runner
    notion_providers = []
    queue = []
    now = datetime.now(UTC)
    with (
        _disposable_database() as (dsn, roles, passwords),
        mock_source(queue) as (endpoint, requests),
    ):

        def actual_runner(provider, artifact):
            provider._provider_free_base_url = endpoint
            notion_providers.append(provider)
            return native_build(provider, artifact)

        monkeypatch.setattr(poll.NotionActivationBindingProviderV1, "_build_runner", actual_runner)
        original_settings = type(settings).oauth_settings
        monkeypatch.setattr(
            type(settings),
            "oauth_settings",
            lambda self, origin: original_settings(self, origin).model_copy(
                update={"notion_api_origin": endpoint}
            ),
        )
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect():
            conn = psycopg.connect(source_url)
            bind_tenant_session(conn, config.tenant_id)
            return conn

        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)

        def app_store(generation):
            return NotionAppCredentialStoreV1(
                settings.notion_app,
                tenant_id=config.tenant_id,
                connector_installation_id=notion.connector_installation_id,
                installation_generation=generation,
                origin=config.origin,
                store=store,
                patch_secret=patch,
            )

        settings.notion_app.secret_mount_root.mkdir(mode=0o700)
        app_store(3).configure(client_id=CLIENT, client_secret=SecretStr("old-app"))
        app_path = settings.notion_app.secret_mount_root / "credential"
        app_path.write_bytes(patches["notion-app"])
        app_path.chmod(0o600)
        app_store(3).configure(client_id=CLIENT, client_secret=SecretStr("current-app"))

        def activate(kind, artifact, lifecycle=None):
            generation = artifact.installation_generation
            target = jira if kind == "jira" else settings.notion_token
            namespace = target.secret_namespace
            reference = SourceSecretReferenceV1(
                secret_id=f"secret://kubernetes/{namespace}/{target.secret_name}/{target.secret_key}"
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=generation,
                    canary_item_limit=2,
                    commit_transition=store.commit_transition,
                )
            lifecycle.record_authorization_ready(
                installation_generation=generation, secret_reference=reference
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=artifact.expected_account_id
                if kind == "jira"
                else artifact.expected_workspace_identity,
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=tuple(
                    sorted(
                        artifact.allowed_project_ids
                        if kind == "jira"
                        else artifact.allowed_page_ids
                    )
                ),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            if kind == "jira":
                active = jira.activation_directory / "jira-installation.json"
                approved = jira.disabled_configuration_path
                pair = SecretStr(
                    json.dumps(
                        {
                            "schema_version": "jira-oauth-token-pair-v1",
                            "access_token": "synthetic-jira",
                            "refresh_token": "synthetic-r",
                            "expires_at": (now + timedelta(hours=1)).isoformat(),
                        }
                    )
                )
            else:
                selected = notion_runtime_generation_v1(settings, generation)
                active = selected.activation_directory / "notion-installation.json"
                approved = selected.disabled_configuration_directory / "notion-installation.json"
                pair = notion_token_bundle_v1(
                    "synthetic-notion", "synthetic-r", workspace_id="workspace-a", bot_id="bot-a"
                )
            write_private_contract(active, artifact)
            write_private_contract(approved, artifact.model_copy(update={"enabled": False}))
            target.secret_mount_root.mkdir(mode=0o700, exist_ok=True)
            mounted = target.secret_mount_root / target.secret_key
            mounted.write_text(pair.get_secret_value())
            mounted.chmod(0o600)
            versions = store.credential_version_store(
                source_key=kind,
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
            )
            pending = versions.stage_projection(
                pair, now=now, provider_expires_at=now + timedelta(hours=1)
            )
            versions.confirm_projection(pending.credential_version, pair, now=now)
            return versions

        activate("jira", jira_value)
        versions = activate("notion", notion)
        environment = {
            **_role_environment(enabled=True),
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
            "FYRALIS_ACQUISITION_OWNER_ID": "notion-app-native",
            "JIRA_OAUTH_CLIENT_SECRET": "synthetic-jira-app",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }

        def compose():
            return poll.compose_environment_source_poll_role_process(
                environment,
                clock=FrozenClock(now),
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        process = compose()
        assert process.runtime.process_one() == 1 and ran == ["jira"] and not requests
        assert not notion_providers
        assert (
            store.load(
                connector_installation_id=notion.connector_installation_id,
                installation_generation=3,
            ).snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        app_path.write_bytes(patches["notion-app"])

        def enqueue(value):
            queue.append((200, {}, json.dumps(value).encode()))

        def page_capture():
            enqueue({"object": "user", "type": "bot", "bot": {"workspace_id": "workspace-a"}})
            enqueue({"object": "page", "id": "page-one"})

        page_capture()
        assert (
            process.runtime.process_one() == 2 and len(requests) == 2 and len(broker.messages) == 1
        )
        enqueue(
            {
                "token_type": "bearer",
                "access_token": "rotated",
                "refresh_token": "rotated-r",
                "workspace_id": "workspace-a",
                "bot_id": "bot-a",
            }
        )
        notion_providers[-1]._refresh_credential()
        assert (
            requests[-1][1]
            == "Basic " + base64.b64encode(f"{CLIENT}:current-app".encode()).decode()
        )
        original_app = app_path.read_bytes()
        if corruption == "foreign":
            altered = json.loads(original_app)
            altered["tenant_id"] = "foreign"
            app_path.write_text(json.dumps(altered))
        else:
            app_path.write_bytes(b"not-json")
        assert process.runtime.process_one() == 1 and len(requests) == 3
        failed = store.load(
            connector_installation_id=notion.connector_installation_id, installation_generation=3
        )
        assert failed.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert process.runtime.process_one() == 1 and len(requests) == 3
        failed.disconnect(installation_generation=3)
        for version in (versions.pending(), versions.active()):
            if version is not None:
                versions.require_reconnect(version.credential_version, now=now)
        successor = store.start_successor(
            connector_installation_id=notion.connector_installation_id, predecessor_generation=3
        )
        app_store(4).configure(client_id=CLIENT, client_secret=SecretStr("current-app"))
        app_path.write_bytes(patches["notion-app"])
        activate("notion", notion.model_copy(update={"installation_generation": 4}), successor)
        page_capture()
        assert (
            process.runtime.process_one() == 2 and len(requests) == 5 and len(broker.messages) == 2
        )
        with pytest.raises(PermissionError):
            notion_providers[0]._refresh_credential()
        process.close()
        process = compose()
        # Restart reconstructs the exact current generation without refetching a completed
        # metadata resource before its governed due time.
        assert process.runtime.process_one() == 2 and len(requests) == 5
        assert len(notion_providers) == 3
        assert store.load(
            connector_installation_id=notion.connector_installation_id, installation_generation=4
        ).snapshot.state in {SourceConnectionStateV1.ACTIVE, SourceConnectionStateV1.HEALTHY}
        process.close()
