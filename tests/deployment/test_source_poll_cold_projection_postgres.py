"""Cold composition must fence expired pending credentials before native provider construction."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_runtime import jira_runtime_generation_v1
from fyralis.app.source_onboarding_slack_notion_runtime import (
    notion_runtime_generation_v1,
    slack_runtime_generation_v1,
)
from fyralis.connectors import EnvironmentSecretReferenceV1
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from tests.app.test_source_activation_jira import _artifact as jira_artifact
from tests.app.test_source_activation_notion import _artifact as notion_artifact
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.app.test_source_onboarding_slack_notion_native import _slack
from tests.app.test_source_onboarding_slack_notion_runtime import configuration
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("expired_provider", ["jira", "slack", "notion"])
def test_cold_expired_pending_fences_one_source_and_native_successor_corrects_it(
    tmp_path, monkeypatch, expired_provider
):
    values = _config(tmp_path)
    values["slack_notion"] = configuration(tmp_path).model_dump(mode="json")
    config = _parse(values)
    jira, slack = config.jira, config.slack_notion
    assert jira is not None and slack is not None
    config_path = tmp_path / "configuration.json"
    config_path.write_text(json.dumps(values))
    artifacts = {
        "jira": jira_artifact().model_copy(
            update={
                "tenant_id": TenantId(config.tenant_id),
                "source_instance_id": SourceInstanceId(jira.source_instance_id),
                "connector_installation_id": jira.connector_installation_id,
                "credential_reference": EnvironmentSecretReferenceV1(
                    variable_name=jira.credential_variable_name
                ),
            }
        ),
        "slack": _slack("https://slack.com").model_copy(
            update={
                "tenant_id": TenantId(config.tenant_id),
                "enabled": True,
                "installation_generation": 3,
                "selected_conversations": tuple(
                    item.model_copy(
                        update={
                            "access": item.access.model_copy(
                                update={"tenant_id": TenantId(config.tenant_id)}
                            )
                        }
                    )
                    for item in _slack("https://slack.com").selected_conversations
                ),
            }
        ),
    }
    if expired_provider == "notion":
        artifacts.pop("slack")
        original = notion_artifact()
        artifacts["notion"] = original.model_copy(
            update={
                "tenant_id": TenantId(config.tenant_id),
                "installation_generation": 3,
                "selected_pages": tuple(
                    item.model_copy(
                        update={
                            "access": item.access.model_copy(
                                update={"tenant_id": TenantId(config.tenant_id)}
                            )
                        }
                    )
                    for item in original.selected_pages
                ),
            }
        )
    targets = {
        "jira": SimpleNamespace(
            namespace=jira.secret_namespace,
            secret_name=jira.secret_name,
            secret_key=jira.secret_key,
        ),
        "slack": slack.slack_token.target(),
        "notion": slack.notion_token.target(),
    }
    mounts = {
        "jira": jira.secret_mount_root,
        "slack": slack.slack_token.secret_mount_root,
        "notion": slack.notion_token.secret_mount_root,
    }
    references = {
        kind: SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )
        for kind, target in targets.items()
    }
    now = datetime.now(UTC)

    def bundle(kind, label, expires):
        return SecretStr(
            json.dumps(
                {
                    "schema_version": {
                        "jira": "jira-oauth-token-pair-v1",
                        "slack": "slack-oauth-user-token-bundle-v1",
                        "notion": "notion-oauth-token-pair-v1",
                    }[kind],
                    "access_token": f"synthetic-{kind}-{label}",
                    "refresh_token": f"synthetic-refresh-{label}",
                    "issued_at": (now - timedelta(hours=1)).isoformat(),
                    "expires_at": expires.isoformat(),
                    "expires_in": 10800,
                    "token_type": "Bearer",
                }
            )
        )

    def write_pair(kind, artifact):
        generation = artifact.installation_generation
        selected = (
            jira_runtime_generation_v1(jira, generation)
            if kind == "jira"
            else {"slack": slack_runtime_generation_v1, "notion": notion_runtime_generation_v1}[
                kind
            ](slack, generation)
        )
        active = selected.activation_directory / f"{kind}-installation.json"
        approved = (
            selected.disabled_configuration_path
            if kind == "jira"
            else selected.disabled_configuration_directory / f"{kind}-installation.json"
        )
        write_private_contract(active, artifact)
        write_private_contract(approved, artifact.model_copy(update={"enabled": False}))
        return active

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def close(self):
            pass

    monkeypatch.setattr(poll, "S3RawObjectStore", Transport)
    monkeypatch.setattr(poll, "KafkaConfirmedPublisher", Transport)
    monkeypatch.setattr(poll, "InClusterKubernetesSecretPatchV1", lambda: lambda **kwargs: None)

    def no_provider_exchange(*args, **kwargs):
        pytest.fail("Cold projection recovery must not exchange an OAuth credential")

    monkeypatch.setattr(poll.JiraOAuthCoordinatorV1, "refresh", no_provider_exchange)
    monkeypatch.setattr(poll.TrialOAuthCoordinator, "refresh", no_provider_exchange)
    built, ran = [], []

    def build(kind):
        def build_runner(provider, artifact):
            # Keep the actual provider's lifecycle checks and native credential manager. Only
            # the external transport runner is replaced; no OAuth/provider request is made.
            credential = provider._resolve_credential()
            assert credential.secret.get_secret_value().startswith(f"synthetic-{kind}-")
            key = kind, artifact.installation_generation
            built.append(key)
            return SimpleNamespace(process_once=lambda **kwargs: ran.append(key))

        return build_runner

    monkeypatch.setattr(poll.JiraActivationBindingProviderV1, "_build_runner", build("jira"))
    monkeypatch.setattr(poll.SlackActivationBindingProviderV1, "_build_runner", build("slack"))
    monkeypatch.setattr(poll.NotionActivationBindingProviderV1, "_build_runner", build("notion"))
    with _disposable_database() as (dsn, roles, passwords):
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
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

        def activate(kind, lifecycle, generation):
            artifact = artifacts[kind]
            lifecycle.record_authorization_ready(
                installation_generation=generation, secret_reference=references[kind]
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=artifact.expected_account_id
                if kind == "jira"
                else artifact.expected_workspace_id
                if kind == "slack"
                else artifact.expected_workspace_identity,
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=tuple(
                    sorted(
                        artifact.allowed_project_ids
                        if kind == "jira"
                        else artifact.allowed_channel_ids
                        if kind == "slack"
                        else artifact.allowed_page_ids
                    )
                ),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)

        floor_bytes = {}
        for kind, artifact in artifacts.items():
            lifecycle = SourceConnectionLifecycleV1(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=3,
                canary_item_limit=2,
                commit_transition=store.commit_transition,
            )
            activate(kind, lifecycle, 3)
            path = write_pair(kind, artifact)
            floor_bytes[kind] = path.read_bytes()
            mounts[kind].mkdir(exist_ok=True)
            old = bundle(kind, "old", now + timedelta(hours=2))
            (mounts[kind] / targets[kind].secret_key).write_text(old.get_secret_value())
            versions = store.credential_version_store(
                source_key=kind,
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=3,
            )
            first = versions.stage_projection(
                old, now=now - timedelta(hours=1), provider_expires_at=now + timedelta(hours=2)
            )
            versions.confirm_projection(
                first.credential_version, old, now=now - timedelta(minutes=59)
            )
            if kind == expired_provider:
                pending = versions.stage_projection(
                    bundle(kind, "expired-unmounted", now - timedelta(minutes=1)),
                    now=now - timedelta(minutes=10),
                    provider_expires_at=now - timedelta(minutes=1),
                )
                expired_version = pending.credential_version
        environment = {
            **_role_environment(enabled=True),
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
            "FYRALIS_ACQUISITION_OWNER_ID": "cold-projection-native",
            "JIRA_OAUTH_CLIENT_SECRET": "synthetic-client-secret",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }
        process = poll.compose_environment_source_poll_role_process(
            environment,
            clock=FrozenClock(now),
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        assert process.runtime.process_one() == 1
        other = "slack" if expired_provider == "jira" else "jira"
        assert built == [(other, 3)] and ran == [(other, 3)]
        failed_artifact = artifacts[expired_provider]
        failed = store.load(
            connector_installation_id=failed_artifact.connector_installation_id,
            installation_generation=3,
        )
        assert failed.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        with connect() as connection:
            assert connection.execute(
                "SELECT state FROM connector_runtime.source_credential_versions "
                "WHERE tenant_id=%s AND source_key=%s AND credential_version=%s",
                (config.tenant_id, expired_provider, expired_version),
            ).fetchone() == ("reconnect_required",)
        for _ in range(2):
            assert process.runtime.process_one() == 1
        assert built == [(other, 3)] and ran == [(other, 3)] * 3
        failed.disconnect(installation_generation=3)
        successor = store.start_successor(
            connector_installation_id=failed_artifact.connector_installation_id,
            predecessor_generation=3,
        )
        activate(expired_provider, successor, 4)
        fresh = bundle(expired_provider, "fresh", now + timedelta(hours=2))
        successor_versions = store.credential_version_store(
            source_key=expired_provider,
            connector_installation_id=failed_artifact.connector_installation_id,
            installation_generation=4,
        )
        successor_versions.stage_projection(
            fresh, now=now, provider_expires_at=now + timedelta(hours=2)
        )
        (mounts[expired_provider] / targets[expired_provider].secret_key).write_text(
            fresh.get_secret_value()
        )
        write_pair(
            expired_provider, failed_artifact.model_copy(update={"installation_generation": 4})
        )
        assert process.runtime.process_one() == 2
        assert (expired_provider, 4) in built and (expired_provider, 4) in ran
        assert successor_versions.pending() is None and successor_versions.active() is not None
        assert (expired_provider, 3) not in built
        for kind in artifacts:
            root = jira.activation_directory if kind == "jira" else slack.activation_directory
            assert (root / f"{kind}-installation.json").read_bytes() == floor_bytes[kind]
        process.close()
