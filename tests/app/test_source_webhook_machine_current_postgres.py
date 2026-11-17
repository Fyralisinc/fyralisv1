"""Original signed machine webhooks under current-generation, tenant-bound native composition."""

import hashlib
import hmac
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_webhook_runtime_environment as runtime
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_activation_figma import _root_resource
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    FigmaSourceOnboardingRuntimeConfigV1,
    FirefliesSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_machine_successor import machine_runtime_generation_v1
from fyralis.app.webhook_ingress import WebhookIngressRequestV1
from fyralis.connectors.grafana import grafana_acquisition_installation_v1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
)
from tests.app.test_source_webhook_runtime_environment import _environment
from tests.connectors.test_figma_native import authority as figma_authority
from tests.connectors.test_fireflies_webhooks import _fixture as ff_fixture
from tests.connectors.test_fireflies_webhooks import _webhook_configuration as ff_configuration
from tests.connectors.test_grafana_custody import _configuration as gf_configuration
from tests.connectors.test_grafana_custody import _fixture as gf_fixture
from tests.deployment.test_database_access_postgres import _disposable_database

NOW = datetime(2026, 11, 16, 17, tzinfo=UTC)


@pytest.mark.postgres
def test_composed_machine_webhooks_current_prepared_ping_hot_successor_and_bound_rls(
    tmp_path, monkeypatch
):
    artifacts = {
        "figma": figma_authority(
            enabled=False,
            installation_generation=3,
            webhook_ids=("22",),
            webhook_passcode_reference="secret://kubernetes/synthetic/figma-webhook/passcode",
        ),
        "fireflies": ff_configuration(),
        "grafana": gf_configuration(),
    }
    configs = []
    for source, value in artifacts.items():
        common = dict(
            source_instance_id=value.source_instance_id,
            connector_installation_id=value.connector_installation_id,
            installation_generation=3,
            canary_item_limit=1,
            secret_namespace="synthetic",
            secret_name=source + "-api",
            secret_mount_root=tmp_path / (source + "-api"),
            artifact_directory=tmp_path / source,
            webhook_secret_namespace="synthetic",
            webhook_secret_name=source + "-webhook",
            webhook_secret_mount_root=tmp_path / (source + "-webhook"),
        )
        if source == "figma":
            config = FigmaSourceOnboardingRuntimeConfigV1(
                **common,
                required_compartments=value.required_compartments,
                operator_id="approved-admin",
                cycle_id="0123456789abcdef0123456789abcdef",
                webhook_secret_key="passcode",
            )
            artifacts[source] = value.model_copy(
                update={
                    "credential_reference": "secret://kubernetes/synthetic/figma-api/credential"
                }
            )
        elif source == "fireflies":
            config = FirefliesSourceOnboardingRuntimeConfigV1(
                **common,
                credential_variable_name=value.credential_reference.variable_name,
                webhook_signing_secret_variable_name=value.webhook_signing_secret_reference.variable_name,
            )
        else:
            config = GrafanaSourceOnboardingRuntimeConfigV1(
                **common,
                credential_variable_name=value.credential_reference.variable_name,
                webhook_signing_secret_variable_name=value.webhook.signing_secret_reference.variable_name,
            )
        config.webhook_secret_mount_root.mkdir(mode=0o700)
        configs.append(config)
    configuration = SimpleNamespace(
        tenant_id="tenant-synthetic",
        origin="https://fyralis.example",
        github=None,
        slack_notion=None,
        machine_sources=tuple(configs),
    )
    monkeypatch.setattr(
        runtime, "load_source_onboarding_runtime_config_v1", lambda _: configuration
    )
    monkeypatch.setattr(runtime, "_object_configuration", lambda _: object())
    monkeypatch.setattr(runtime, "_kafka_configuration", lambda _: object())
    objects, brokers, applications = [], [], []

    class Objects(InMemoryRawObjectStore):
        def __init__(self, *_args):
            super().__init__()
            objects.append(self)

        def close(self):
            pass

    class Broker(InMemoryRawBroker):
        def __init__(self, *_args, **_kwargs):
            super().__init__()
            brokers.append(self)

        def close(self):
            pass

    class Server:
        timeout = None

        def handle_request(self):
            pass

        def server_close(self):
            pass

    def server(application, **_kwargs):
        applications.append(application)
        return Server()

    monkeypatch.setattr(runtime, "S3RawObjectStore", Objects)
    monkeypatch.setattr(runtime, "KafkaConfirmedPublisher", Broker)
    monkeypatch.setattr(runtime, "build_webhook_ingress_server_v1", server)

    with _disposable_database() as (dsn, roles, passwords):
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect(tenant="tenant-synthetic"):
            c = psycopg.connect(source_url)
            bind_tenant_session(c, tenant)
            return c

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-synthetic")
        foreign = PostgresSourceConnectionStoreV1(lambda: connect("foreign"), tenant_id="foreign")
        lifecycles = {}

        def reference(value):
            if value.source_instance_id.startswith("figma"):
                return "organization:" + value.organization_id
            if value.source_instance_id.startswith("fireflies"):
                return value.expected_user_id
            return "org:" + str(value.expected_organization_id)

        def scopes(value):
            if value.source_instance_id.startswith("figma"):
                return tuple(
                    sorted(
                        ["file:" + v for v in value.file_keys]
                        + ["project:" + v for v in value.project_ids]
                    )
                )
            if value.source_instance_id.startswith("fireflies"):
                return ("coverage:" + value.coverage_mode.value,)
            return tuple(
                sorted(
                    ["folder:" + v for v in value.selected_folder_uids]
                    + ["dashboard:" + v for v in value.selected_dashboard_uids]
                    + ["alert:" + v for v in value.selected_alert_rule_uids]
                )
            )

        def prepare(config, value, target_store=store):
            life = target_store.load(
                connector_installation_id=value.connector_installation_id,
                installation_generation=value.installation_generation,
            )
            if life is None:
                life = SourceConnectionLifecycleV1(
                    connector_installation_id=value.connector_installation_id,
                    installation_generation=value.installation_generation,
                    canary_item_limit=1,
                    commit_transition=target_store.commit_transition,
                )
            g = value.installation_generation
            life.record_authorization_ready(
                installation_generation=g,
                secret_reference=SourceSecretReferenceV1(
                    secret_id=f"secret://kubernetes/{config.secret_namespace}/{config.secret_name}/{config.secret_key}"
                ),
            )
            life.record_authority_verified(
                installation_generation=g, authority_reference=reference(value)
            )
            life.record_scope_selected(installation_generation=g, scope_ids=scopes(value))
            return life

        def write_fixture_artifact(path, value):
            # Fault injection and explicit restoration intentionally replace this tmp
            # artifact; production onboarding producers retain their immutable versions.
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.write_text(value.model_dump_json())
            path.chmod(0o600)

        def write_pair(config, value, enabled):
            selected = machine_runtime_generation_v1(config, value.installation_generation)
            _, disabled_path, enabled_path, _ = selected.artifact_paths()
            write_fixture_artifact(disabled_path, value.model_copy(update={"enabled": False}))
            if enabled:
                write_fixture_artifact(enabled_path, value.model_copy(update={"enabled": True}))

        def secret(source, g):
            return source + "-signing-secret-g" + str(g)

        def mount(config, g):
            path = config.webhook_secret_mount_root / config.webhook_secret_key
            path.write_text(secret(config.source_key, g))
            path.chmod(0o600)

        def activate(config, value):
            life = lifecycles[config.source_key]
            g = value.installation_generation
            life.record_bounded_canary_passed(installation_generation=g, item_count=1)
            life.record_ready(installation_generation=g)
            life.activate(installation_generation=g)
            write_pair(config, value, True)
            if config.source_key == "figma":
                a = value.model_copy(update={"enabled": True}).acquisition_installation()
                state = PostgresAcquisitionState(connect)
                state.register_installation(a, now=NOW)
                for key in value.file_keys:
                    state.register_resource(
                        _root_resource(a, kind="file", resource_id=key), now=NOW
                    )
            elif config.source_key == "grafana":
                PostgresAcquisitionState(connect).register_installation(
                    grafana_acquisition_installation_v1(value.model_copy(update={"enabled": True})),
                    now=NOW,
                )

        def request(source, g, *, event="FILE_UPDATE"):
            if source == "figma":
                body = json.dumps(
                    {
                        "event_type": event,
                        "file_key": "Selected",
                        "file_name": "Design",
                        "timestamp": NOW.isoformat(),
                        "webhook_id": 22 if g == 3 else 44,
                        "passcode": secret(source, g),
                    }
                ).encode()
                headers = {}
            elif source == "fireflies":
                body = ff_fixture("webhook_transcribed.json")
                headers = {
                    "X-Hub-Signature": "sha256="
                    + hmac.new(secret(source, g).encode(), body, hashlib.sha256).hexdigest()
                }
            else:
                body = gf_fixture("grouped_webhook.json")
                timestamp = str(int(NOW.timestamp()))
                headers = {
                    "X-Fyralis-Timestamp": timestamp,
                    "X-Grafana-Alerting-Signature": hmac.new(
                        secret(source, g).encode(), timestamp.encode() + b":" + body, hashlib.sha256
                    ).hexdigest(),
                }
            return "/webhooks/" + source, headers, body

        def deliver(source, g, *, event="FILE_UPDATE", expected=204):
            count = brokers[-1].publish_count
            writes = objects[-1].write_count
            response = applications[-1].handle("POST", *request(source, g, event=event))
            if expected == 204 and response.status != expected:
                path, headers, body = request(source, g, event=event)
                applications[-1]._routes[path](
                    WebhookIngressRequestV1(path=path, headers=headers, body=body)
                )
            assert response.status == expected, (source, g, response.status)
            if expected != 204:
                assert brokers[-1].publish_count == count
                assert objects[-1].write_count == writes

        environment = {**_environment(), "FYRALIS_DATABASE_URL": source_url}
        process = runtime.compose_environment_source_webhook_role_process(
            environment, now=lambda: NOW, shutdown_requested=lambda: True, readiness=lambda: True
        )
        # Configured before approval: nothing may be accepted or published.
        for config in configs:
            deliver(config.source_key, 3, expected=503)
        for config in configs:
            value = artifacts[config.source_key]
            lifecycles[config.source_key] = prepare(config, value)
            prepare(config, value, foreign)
            mount(config, 3)
            write_pair(config, value, False)
        # Mistaken tenant/source/install/credential bindings receive rejection before
        # custody; restoring the current reviewed artifact completes the original PING.
        figma_config = configs[0]
        for patch in (
            {"tenant_id": "foreign"},
            {"source_instance_id": "figma:foreign"},
            {"connector_installation_id": "foreign-installation"},
            {"installation_generation": 2},
            {"credential_reference": "secret://foreign/api"},
            {"webhook_passcode_reference": "secret://foreign/webhook"},
        ):
            selected = machine_runtime_generation_v1(figma_config, 3)
            write_fixture_artifact(
                selected.artifact_paths()[1], artifacts["figma"].model_copy(update=patch)
            )
            deliver("figma", 3, event="PING", expected=503)
        write_pair(figma_config, artifacts["figma"], False)
        # Provider setup challenge works under the current selected scope before activation.
        deliver("figma", 3, event="PING")
        observations = []

        def observed_bind(connection, tenant):
            bind_tenant_session(connection, tenant)
            assert connection.info.transaction_status.name == "IDLE"
            with connection.transaction():
                user, actual = connection.execute(
                    "SELECT current_user,current_setting('fyralis.tenant_id')"
                ).fetchone()
                assert user == roles["source-runtime"] and actual == "tenant-synthetic"
                assert connection.execute(
                    "SELECT count(*) FROM connector_runtime.source_connection_snapshots "
                    "WHERE tenant_id='foreign'"
                ).fetchone() == (0,)
            observations.append((user, actual))

        monkeypatch.setattr(runtime, "bind_tenant_session", observed_bind)
        for config in configs:
            activate(config, artifacts[config.source_key])
        for config in configs:
            deliver(config.source_key, 3)
        for patch in (
            {"credential_reference": "secret://foreign/api"},
            {"webhook_passcode_reference": "secret://foreign/webhook"},
        ):
            write_pair(figma_config, artifacts["figma"].model_copy(update=patch), True)
            deliver("figma", 3, expected=503)
        write_pair(figma_config, artifacts["figma"], True)
        deliver("figma", 3)
        assert observations  # Real nonowner sessions are tenant-bound before the native queries.
        for config in configs:
            life = lifecycles[config.source_key]
            life.pause(installation_generation=3)
            deliver(config.source_key, 3, expected=503)
            life.resume_to_ready(installation_generation=3)
            life.activate(installation_generation=3)
            life.disconnect(installation_generation=3)
            store.start_successor(
                connector_installation_id=config.connector_installation_id, predecessor_generation=3
            )
            deliver(config.source_key, 3, expected=503)
            value = artifacts[config.source_key].model_copy(update={"installation_generation": 4})
            if config.source_key == "figma":
                value = value.model_copy(update={"webhook_ids": ("44",)})
            artifacts[config.source_key] = value
            lifecycles[config.source_key] = prepare(config, value)
            mount(config, 4)
            write_pair(config, value, False)
        deliver("figma", 3, event="PING", expected=503)
        deliver("figma", 4, event="PING")
        deliver("fireflies", 4, expected=503)
        deliver("grafana", 4, expected=503)
        for config in configs:
            activate(config, artifacts[config.source_key])
        for config in configs:
            deliver(config.source_key, 3, expected=503)
            deliver(config.source_key, 4)
        # A current reviewed identity mismatch cannot silently fall back to the valid
        # old floor pair; explicit restoration completes the original current delivery.
        for config in configs:
            value = artifacts[config.source_key]
            patch = (
                {"source_instance_id": "figma:foreign"}
                if config.source_key == "figma"
                else {"expected_user_id": "foreign-user"}
                if config.source_key == "fireflies"
                else {"expected_organization_id": 43}
            )
            write_pair(config, value.model_copy(update=patch), True)
            deliver(config.source_key, 4, expected=503)
            write_pair(config, value, True)
            deliver(config.source_key, 4)
        # Cold composition chooses the same current artifacts, not floor-generation paths.
        process.close()
        restarted = runtime.compose_environment_source_webhook_role_process(
            environment, now=lambda: NOW, shutdown_requested=lambda: True, readiness=lambda: True
        )
        for config in configs:
            deliver(config.source_key, 4)
        config = configs[0]
        value = artifacts["figma"]
        polling = value.model_copy(update={"webhook_ids": (), "webhook_passcode_reference": None})
        write_pair(config, polling, True)
        deliver("figma", 4, event="PING", expected=503)
        # All three changed connection factories close the new socket if tenant binding
        # fails, before a lifecycle/native SQL statement can run.
        closed = []

        class FailedBindingConnection:
            def close(self):
                closed.append(self)

        def fail_binding(_connection, _tenant):
            raise PermissionError("synthetic tenant binding failure")

        with monkeypatch.context() as fault:
            fault.setattr(
                runtime.psycopg, "connect", lambda *_args, **_kwargs: FailedBindingConnection()
            )
            fault.setattr(runtime, "bind_tenant_session", fail_binding)
            for config in configs:
                deliver(config.source_key, 4, expected=503)
        assert len(closed) == 3
        restarted.close()
