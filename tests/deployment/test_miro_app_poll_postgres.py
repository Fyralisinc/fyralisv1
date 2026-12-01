"""MB0 actual poll factory: native app custody, acquisition and reviewed correction."""

import base64
import json
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_activation_miro as activation
from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.miro_app_credentials import MiroAppCredentialConfigV1, MiroAppCredentialStoreV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_credential_custody import KubernetesSecretTargetV1
from fyralis.app.source_onboarding_machine_runtime import (
    MiroSourceOnboardingRuntimeConfigV1,
    miro_runtime_generation_v1,
)
from fyralis.connectors import EnvironmentSecretReferenceV1
from fyralis.connectors.http import SourceHttpClient
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from tests.app.test_source_activation_jira import _artifact as jira_artifact
from tests.app.test_source_activation_miro import BOARD, CONTEXT
from tests.app.test_source_activation_miro import _artifact as miro_artifact
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.deployment.test_database_access_postgres import _disposable_database


@contextmanager
def _provider(queue):
    """Mock only the provider transport; retain actual form encoding and HTTP parsing."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def respond(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            requests.append((self.command, self.path, body, self.headers.get("Authorization")))
            status, payload = queue.pop(0)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        do_GET = respond
        do_POST = respond

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.postgres
@pytest.mark.parametrize("corruption", ["foreign", "malformed"])
def test_miro_app_poll_projection_refresh_and_reviewed_successor(tmp_path, monkeypatch, corruption):
    now = datetime.now(UTC)
    clock = FrozenClock(now)
    values = _config(tmp_path)
    machine = MiroSourceOnboardingRuntimeConfigV1(
        source_instance_id="miro:team-a",
        connector_installation_id="miro-team-a",
        installation_generation=3,
        canary_item_limit=10,
        secret_namespace="fyralis",
        secret_name="miro-token",
        secret_mount_root=tmp_path / "token",
        artifact_directory=tmp_path / "artifacts",
        required_compartments=frozenset({"company"}),
        native_credential_reference="secret-ref:miro/token",
        run_id="app-poll-native",
        oauth_app=MiroAppCredentialConfigV1(
            secret_target=KubernetesSecretTargetV1("fyralis", "miro-app", "credential"),
            secret_mount_root=tmp_path / "app",
            state_directory=tmp_path / "app-state",
        ),
    )
    assert machine.oauth_client_id is None and machine.oauth_client_secret_reference is None
    assert machine.oauth_app is not None
    values["machine_sources"] = [machine.model_dump(mode="json")]
    values["machine_raw_custody"] = {
        "s3": {"bucket": "unused-raw", "region": "us-east-1", "retention_class": "raw-30d"},
        "kafka": {"bootstrap_servers": "unused.internal:9093", "client_id": "app-poll-native"},
    }
    config = _parse(values)
    jira = config.jira
    assert jira is not None
    config_path = tmp_path / "onboarding.json"
    write_private_contract(config_path, config)
    miro = miro_artifact().model_copy(update={"tenant_id": TenantId(config.tenant_id)})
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
        if target.secret_name == machine.secret_name:
            path = machine.secret_mount_root / target.secret_key
            path.write_bytes(raw)
            path.chmod(0o600)

    monkeypatch.setattr(poll, "InClusterKubernetesSecretPatchV1", lambda: patch)
    ran = []

    def peer_runner(provider, artifact):
        provider._resolve_credential()
        return SimpleNamespace(process_once=lambda **_: ran.append("jira"))

    monkeypatch.setattr(poll.JiraActivationBindingProviderV1, "_build_runner", peer_runner)
    monkeypatch.setattr(
        poll.JiraOAuthCoordinatorV1,
        "refresh",
        lambda *_: pytest.fail("Miro app qualification must not exchange Jira credentials"),
    )
    providers = []
    native_build = poll.MiroActivationBindingProviderV1._build_runner
    original_client = activation.MiroReadOnlyClientV1
    original_oauth = poll.MiroOAuthCoordinatorV1
    queue = []
    with _disposable_database() as (dsn, roles, passwords), _provider(queue) as (origin, requests):

        def read_client(authority, token, **kwargs):
            client = original_client(authority, token, **kwargs)
            client._http = SourceHttpClient(
                base_url=origin,
                credential=client._http._credential,
                limits=authority.http_limits,
                request_budget=authority.maximum_pages * authority.http_limits.max_attempts,
                credential_refresh=kwargs.get("credential_refresh"),
            )
            return client

        monkeypatch.setattr(activation, "MiroReadOnlyClientV1", read_client)
        monkeypatch.setattr(
            poll,
            "MiroOAuthCoordinatorV1",
            lambda **kwargs: original_oauth(api_origin=origin, **kwargs),
        )

        def build(provider, artifact, reference):
            providers.append(provider)
            return native_build(provider, artifact, reference)

        monkeypatch.setattr(poll.MiroActivationBindingProviderV1, "_build_runner", build)
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def connect():
            conn = psycopg.connect(source_url)
            bind_tenant_session(conn, config.tenant_id)
            return conn

        with connect() as conn:
            assert conn.execute("SELECT current_user").fetchone() == (roles["source-runtime"],)
        store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)

        def app_store(generation):
            return MiroAppCredentialStoreV1(
                machine.oauth_app,
                tenant_id=config.tenant_id,
                source_instance_id=machine.source_instance_id,
                connector_installation_id=machine.connector_installation_id,
                installation_generation=generation,
                origin=config.origin,
                store=store,
                patch_secret=patch,
            )

        machine.oauth_app.secret_mount_root.mkdir(mode=0o700)
        app_store(3).configure(client_id="miro-client", client_secret=SecretStr("old-app"))
        app_path = machine.oauth_app.secret_mount_root / "credential"
        app_path.write_bytes(patches["miro-app"])
        app_path.chmod(0o600)
        app_store(3).configure(client_id="miro-client", client_secret=SecretStr("current-app"))

        def activate(kind, artifact, lifecycle=None):
            generation = artifact.installation_generation
            target = jira if kind == "jira" else machine
            reference = SourceSecretReferenceV1(
                secret_id=(
                    f"secret://kubernetes/{target.secret_namespace}/{target.secret_name}/{target.secret_key}"
                )
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=generation,
                    canary_item_limit=2 if kind == "jira" else 10,
                    commit_transition=store.commit_transition,
                )
            lifecycle.record_authorization_ready(
                installation_generation=generation, secret_reference=reference
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=artifact.expected_account_id
                if kind == "jira"
                else f"team:{artifact.team_id}:user:{artifact.user_id}",
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=tuple(sorted(artifact.allowed_project_ids))
                if kind == "jira"
                else tuple(f"board:{board}" for board in artifact.selected_board_ids),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            if kind == "jira":
                active, approved = (
                    jira.activation_directory / "jira-installation.json",
                    jira.disabled_configuration_path,
                )
            else:
                _, approved, active, _ = miro_runtime_generation_v1(
                    machine, generation
                ).artifact_paths()
            write_private_contract(active, artifact)
            write_private_contract(approved, artifact.model_copy(update={"enabled": False}))
            pair = SecretStr(
                json.dumps(
                    {
                        "schema_version": "jira-oauth-token-pair-v1"
                        if kind == "jira"
                        else "miro-oauth-token-bundle-v1",
                        "access_token": f"synthetic-{kind}-{generation}",
                        "refresh_token": f"refresh-{kind}-{generation}",
                        "token_type": "bearer",
                        "expires_in": 10800,
                        "issued_at": now.isoformat(),
                        "expires_at": (now + timedelta(hours=3)).isoformat(),
                    }
                )
            )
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
                pair, now=now, provider_expires_at=now + timedelta(hours=3)
            )
            versions.confirm_projection(pending.credential_version, pair, now=now)
            return versions

        activate("jira", jira_value)
        versions = activate("miro", miro)
        environment = {
            **_role_environment(enabled=True),
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
            "FYRALIS_ACQUISITION_OWNER_ID": "miro-app-native",
            "JIRA_OAUTH_CLIENT_SECRET": "synthetic-jira-app",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }

        def compose():
            return poll.compose_environment_source_poll_role_process(
                environment,
                clock=clock,
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        process = compose()
        assert process.runtime.process_one() == 1 and ran == ["jira"] and not requests
        assert not providers and not broker.messages
        assert (
            store.load(
                connector_installation_id=miro.connector_installation_id, installation_generation=3
            ).snapshot.state
            is SourceConnectionStateV1.ACTIVE
        )
        app_path.write_bytes(patches["miro-app"])

        def capture_cycle():
            queue.extend(
                (200, payload)
                for payload in (
                    json.loads(CONTEXT),
                    {"data": [BOARD], "size": 1, "offset": 0, "limit": 10, "total": 1},
                    BOARD,
                    {"data": [], "size": 0, "total": 0},
                )
            )
            for _ in range(4):
                assert process.runtime.process_one() == 2

        capture_cycle()
        assert len(requests) == 4 and len(broker.messages) == 4
        old = providers[-1]
        queue.append(
            (
                200,
                {
                    "access_token": "synthetic-rotated",
                    "refresh_token": "rotated-refresh",
                    "token_type": "bearer",
                    "expires_in": 10800,
                    "team_id": "team-a",
                },
            )
        )
        old._refresh_credential()
        method, path, raw, _ = requests[-1]
        assert method == "POST" and urlsplit(path).query == ""
        assert parse_qs(raw.decode()) == {
            "grant_type": ["refresh_token"],
            "client_id": ["miro-client"],
            "client_secret": ["current-app"],
            "refresh_token": ["refresh-miro-3"],
        }
        assert versions.pending() is not None
        assert process.runtime.process_one() == 2
        assert versions.pending() is None and versions.active().credential_version == 2
        if corruption == "foreign":
            altered = json.loads(app_path.read_bytes())
            altered["tenant_id"] = "foreign"
            app_path.write_text(json.dumps(altered))
        else:
            app_path.write_bytes(b"not-json")
        before = len(requests)
        assert process.runtime.process_one() == 1 and len(requests) == before
        failed = store.load(
            connector_installation_id=miro.connector_installation_id, installation_generation=3
        )
        assert failed.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert process.runtime.process_one() == 1 and len(requests) == before
        failed.disconnect(installation_generation=3)
        for version in (versions.pending(), versions.active()):
            if version is not None:
                versions.require_reconnect(version.credential_version, now=now)
        successor = store.start_successor(
            connector_installation_id=miro.connector_installation_id, predecessor_generation=3
        )
        app_store(4).configure(
            client_id="successor-client", client_secret=SecretStr("successor-app")
        )
        app_path.write_bytes(patches["miro-app"])
        activate("miro", miro.model_copy(update={"installation_generation": 4}), successor)
        capture_cycle()
        assert len(broker.messages) == 8
        before = len(requests)
        with pytest.raises(PermissionError):
            old._resolve_credential()
        with pytest.raises(PermissionError):
            old._refresh_credential()
        assert len(requests) == before
        process.close()
        process = compose()
        assert process.runtime.process_one() == 2 and len(requests) == before
        assert len(providers) == 3 and len(broker.messages) == 8
        assert (
            store.load(
                connector_installation_id=miro.connector_installation_id, installation_generation=4
            ).snapshot.state
            is SourceConnectionStateV1.HEALTHY
        )
        process.close()
