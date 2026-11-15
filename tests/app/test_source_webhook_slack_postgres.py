"""Slack's native webhook composition under its deployed nonowner database role."""

import json
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_webhook_runtime_environment as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_slack_notion_runtime import SlackNotionTokenTargetV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import TenantId
from tests.app.test_source_activation_slack import _artifact
from tests.app.test_source_webhook_runtime_environment import _environment
from tests.connectors.test_slack_governed_events import NOW, SECRET, _fixture, _headers
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_native_slack_webhook_binds_nonowner_tenant_before_lifecycle_read_and_custody(
    tmp_path, monkeypatch
):
    signing_mount = tmp_path / "slack-signing"
    signing_mount.mkdir(mode=0o700)
    signing_file = signing_mount / "signing-secret"
    signing_file.write_text(SECRET.get_secret_value())
    signing_file.chmod(0o600)
    artifact = _artifact()
    active_path = tmp_path / "active" / "slack-installation.json"
    write_private_contract(active_path, artifact)
    configuration = SimpleNamespace(
        tenant_id=str(artifact.tenant_id),
        github=None,
        machine_sources=(),
        slack_notion=SimpleNamespace(
            activation_directory=active_path.parent,
            slack_signing_secret=SlackNotionTokenTargetV1(
                secret_namespace="fyralis",
                secret_name="slack-signing",
                secret_key="signing-secret",
                secret_mount_root=signing_mount,
            ),
        ),
    )
    monkeypatch.setattr(
        runtime, "load_source_onboarding_runtime_config_v1", lambda path: configuration
    )
    monkeypatch.setattr(runtime, "_object_configuration", lambda env: object())
    monkeypatch.setattr(runtime, "_kafka_configuration", lambda env: object())

    class Objects(InMemoryRawObjectStore):
        def __init__(self, config):
            super().__init__()

        def close(self):
            pass

    class Broker(InMemoryRawBroker):
        def __init__(self, config, **kwargs):
            super().__init__()

        def close(self):
            pass

    objects = Objects(None)
    broker = Broker(None)
    monkeypatch.setattr(runtime, "S3RawObjectStore", lambda config: objects)
    monkeypatch.setattr(runtime, "KafkaConfirmedPublisher", lambda config, **kwargs: broker)
    applications = []

    class Server:
        timeout = None

        def handle_request(self):
            pass

        def server_close(self):
            pass

    def server(application, **kwargs):
        applications.append(application)
        return Server()

    monkeypatch.setattr(runtime, "build_webhook_ingress_server_v1", server)

    with _disposable_database() as (database_url, roles, passwords):
        source_url = make_conninfo(
            database_url, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect(tenant):
            connection = psycopg.connect(source_url)
            bind_tenant_session(connection, tenant)
            return connection

        def seed(tenant):
            lifecycle = SourceConnectionLifecycleV1(
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=artifact.installation_generation,
                canary_item_limit=2,
                commit_transition=PostgresSourceConnectionStoreV1(
                    lambda: connect(tenant), tenant_id=tenant
                ).commit_transition,
            )
            lifecycle.record_authorization_ready(
                installation_generation=3,
                secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/slack"),
            )
            lifecycle.record_authority_verified(
                installation_generation=3, authority_reference=artifact.expected_workspace_id
            )
            lifecycle.record_scope_selected(
                installation_generation=3, scope_ids=tuple(sorted(artifact.allowed_channel_ids))
            )
            lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=1)
            lifecycle.record_ready(installation_generation=3)
            lifecycle.activate(installation_generation=3)
            return lifecycle

        own = seed(str(artifact.tenant_id))
        seed("tenant-foreign")
        environment = {**_environment(), "FYRALIS_DATABASE_URL": source_url}
        process = runtime.compose_environment_source_webhook_role_process(
            environment, now=lambda: NOW, shutdown_requested=lambda: True, readiness=lambda: True
        )
        application = applications[-1]
        value = json.loads(_fixture("event_message_created.json"))
        value["team_id"] = artifact.expected_workspace_id
        value["event"]["channel"] = "C-ONE"
        body = json.dumps(value, separators=(",", ":")).encode()

        def deliver(headers=None):
            return application.handle(
                "POST", "/webhooks/slack", _headers(body) if headers is None else headers, body
            )

        assert deliver().status == 200
        assert deliver().status == 200
        assert objects.write_count == 1 and len(broker.messages) == 1
        bad_signature = {**_headers(body), "X-Slack-Signature": "v0=" + "0" * 64}
        assert deliver(bad_signature).status == 503
        own.pause(installation_generation=3)
        assert deliver().status == 503
        assert objects.write_count == 1 and len(broker.messages) == 1
        own.resume_to_ready(installation_generation=3)
        own.activate(installation_generation=3)
        assert deliver().status == 200
        with connect(str(artifact.tenant_id)) as connection:
            assert connection.execute(
                "SELECT count(*) FROM connector_runtime.source_connection_snapshots "
                "WHERE tenant_id='tenant-foreign'"
            ).fetchone() == (0,)
        # An artifact from another tenant cannot borrow this runtime's matching active lifecycle.
        foreign = artifact.model_copy(
            update={
                "tenant_id": TenantId("tenant-foreign"),
                "selected_conversations": tuple(
                    item.model_copy(
                        update={
                            "access": item.access.model_copy(
                                update={"tenant_id": TenantId("tenant-foreign")}
                            )
                        }
                    )
                    for item in artifact.selected_conversations
                ),
            }
        )
        original_bytes = active_path.read_bytes()
        active_path.write_text(foreign.model_dump_json())
        assert deliver().status == 503
        assert objects.write_count == 1 and len(broker.messages) == 1
        active_path.write_bytes(original_bytes)
        assert deliver().status == 200
        process.close()
