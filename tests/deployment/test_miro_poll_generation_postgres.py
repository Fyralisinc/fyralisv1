"""Native nonowner Miro poll custody/generation gates; bounded loopback HTTP only.

Only acquisition runner bodies and shared Kafka/S3 transports are replaced. Lifecycle stores,
credential projection/version leases, OAuth refresh parsing, poll discovery and SourceHttpClient
are actual implementations. This is not Miro content/backfill qualification.
"""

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
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_machine_runtime import (
    MiroSourceOnboardingRuntimeConfigV1,
    miro_runtime_generation_v1,
)
from fyralis.app.source_onboarding_runtime import jira_runtime_generation_v1
from fyralis.connectors import EnvironmentSecretReferenceV1
from fyralis.connectors.http import SourceHttpClient, SourceHttpLimitsV1
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from tests.app.test_source_activation_jira import _artifact as jira_artifact
from tests.app.test_source_activation_miro import _artifact as miro_artifact
from tests.app.test_source_onboarding_runtime import _config, _parse
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def test_miro_poll_current_generation_projection_and_cold_terminal_isolation(tmp_path, monkeypatch):
    now = datetime.now(UTC)
    values = _config(tmp_path)
    machine = MiroSourceOnboardingRuntimeConfigV1(
        source_instance_id="miro:team-a",
        connector_installation_id="miro-team-a",
        installation_generation=3,
        canary_item_limit=10,
        secret_namespace="fyralis",
        secret_name="miro-token",
        secret_mount_root=tmp_path / "miro-mount",
        artifact_directory=tmp_path / "miro-artifacts",
        required_compartments=frozenset({"company"}),
        native_credential_reference="secret-ref:miro/token",
        run_id="poll-native",
        oauth_client_id="miro-client",
        oauth_client_secret_reference=EnvironmentSecretReferenceV1(
            variable_name="MIRO_CLIENT_SECRET"
        ),
    )
    values["machine_sources"] = [machine.model_dump(mode="json")]
    values["machine_raw_custody"] = {
        "s3": {"bucket": "unused-raw", "region": "us-east-1", "retention_class": "raw-30d"},
        "kafka": {"bootstrap_servers": "unused.internal:9093", "client_id": "native-miro"},
    }
    config = _parse(values)
    jira = config.jira
    assert jira is not None
    config_path = tmp_path / "onboarding.json"
    write_private_contract(config_path, config)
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
        "miro": miro_artifact().model_copy(update={"tenant_id": TenantId(config.tenant_id)}),
    }
    targets = {
        "jira": SimpleNamespace(
            namespace=jira.secret_namespace,
            secret_name=jira.secret_name,
            secret_key=jira.secret_key,
        ),
        "miro": machine.target(),
    }
    mounts = {"jira": jira.secret_mount_root, "miro": machine.secret_mount_root}
    references = {
        kind: SourceSecretReferenceV1(
            secret_id=(
                f"secret://kubernetes/{target.namespace}/{target.secret_name}/{target.secret_key}"
            )
        )
        for kind, target in targets.items()
    }

    def bundle(kind, label, expires):
        return SecretStr(
            json.dumps(
                {
                    "schema_version": "jira-oauth-token-pair-v1"
                    if kind == "jira"
                    else "miro-oauth-token-bundle-v1",
                    "access_token": f"synthetic-{kind}-{label}",
                    "refresh_token": f"refresh-{label}",
                    "token_type": "Bearer",
                    "expires_in": 10800,
                    "issued_at": (now - timedelta(hours=1)).isoformat(),
                    "expires_at": expires.isoformat(),
                }
            )
        )

    def write_pair(kind, artifact):
        selected = (
            jira_runtime_generation_v1(jira, artifact.installation_generation)
            if kind == "jira"
            else miro_runtime_generation_v1(machine, artifact.installation_generation)
        )
        if kind == "jira":
            active = selected.activation_directory / "jira-installation.json"
            approved = selected.disabled_configuration_path
        else:
            _, approved, active, _ = selected.artifact_paths()
        write_private_contract(active, artifact)
        write_private_contract(approved, artifact.model_copy(update={"enabled": False}))
        return active

    class Transport:
        def __init__(self, *args, **kwargs):
            pass

        def close(self):
            pass

    def no_jira_exchange(*args, **kwargs):
        raise AssertionError("This Miro gate must not exchange Jira credentials")

    monkeypatch.setattr(poll.JiraOAuthCoordinatorV1, "refresh", no_jira_exchange)
    monkeypatch.setattr(poll, "S3RawObjectStore", Transport)
    monkeypatch.setattr(poll, "KafkaConfirmedPublisher", Transport)
    projected = []

    def patch_secret(*, target, merge_patch):
        assert target == targets["miro"]
        projected.append(base64.b64decode(json.loads(merge_patch)["data"][target.secret_key]))

    monkeypatch.setattr(poll, "InClusterKubernetesSecretPatchV1", lambda: patch_secret)
    body = json.dumps(
        {
            "access_token": "synthetic-miro-rotated",
            "refresh_token": "rotated-refresh",
            "token_type": "Bearer",
            "expires_in": 10800,
            "team_id": "team-a",
        }
    ).encode()
    providers, built, ran = [], [], []
    with mock_source([(200, {}, body)] * 64) as (origin, requests):
        original_oauth = poll.MiroOAuthCoordinatorV1
        monkeypatch.setattr(
            poll, "MiroOAuthCoordinatorV1", lambda **kw: original_oauth(api_origin=origin, **kw)
        )

        def build(kind):
            def build_runner(provider, artifact, *args):
                credential = provider._resolve_credential()
                assert credential.secret.get_secret_value().startswith(f"synthetic-{kind}-")
                key = kind, artifact.installation_generation
                providers.append((key, provider))
                built.append(key)

                def process_once(**kwargs):
                    current = provider._resolve_credential()
                    SourceHttpClient(
                        base_url=origin,
                        credential=current,
                        limits=SourceHttpLimitsV1(),
                        request_budget=1,
                    ).get(f"/{kind}")
                    ran.append(key)

                return SimpleNamespace(process_once=process_once)

            return build_runner

        monkeypatch.setattr(poll.JiraActivationBindingProviderV1, "_build_runner", build("jira"))
        monkeypatch.setattr(poll.MiroActivationBindingProviderV1, "_build_runner", build("miro"))
        with _disposable_database() as (dsn, roles, passwords):
            source_url = make_conninfo(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )

            def connect():
                connection = psycopg.connect(source_url)
                bind_tenant_session(connection, config.tenant_id)
                return connection

            with connect() as connection:
                assert connection.execute(
                    "SELECT current_user,current_setting('fyralis.tenant_id')"
                ).fetchone() == (roles["source-runtime"], config.tenant_id)
            store = PostgresSourceConnectionStoreV1(connect, tenant_id=config.tenant_id)

            def approve(kind, lifecycle, generation):
                artifact = artifacts[kind]
                lifecycle.record_authorization_ready(
                    installation_generation=generation, secret_reference=references[kind]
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
                lifecycle.record_bounded_canary_passed(
                    installation_generation=generation, item_count=1
                )
                lifecycle.record_ready(installation_generation=generation)
                lifecycle.activate(installation_generation=generation)

            def versions(generation):
                return store.credential_version_store(
                    source_key="miro",
                    connector_installation_id=machine.connector_installation_id,
                    installation_generation=generation,
                )

            def stage(kind, generation, value, *, mounted):
                version_store = store.credential_version_store(
                    source_key=kind,
                    connector_installation_id=artifacts[kind].connector_installation_id,
                    installation_generation=generation,
                )
                expiry = now + timedelta(hours=2)
                pending = version_store.stage_projection(value, now=now, provider_expires_at=expiry)
                if mounted:
                    mounts[kind].mkdir(exist_ok=True)
                    (mounts[kind] / targets[kind].secret_key).write_text(value.get_secret_value())
                    version_store.confirm_projection(pending.credential_version, value, now=now)
                return pending

            for kind, artifact in artifacts.items():
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=3,
                    canary_item_limit=10 if kind == "miro" else 2,
                    commit_transition=store.commit_transition,
                )
                approve(kind, lifecycle, 3)
                write_pair(kind, artifact)
                stage(kind, 3, bundle(kind, "old", now + timedelta(hours=2)), mounted=True)
            floor = machine.artifact_paths()[2].read_bytes()
            environment = {
                **_role_environment(enabled=True),
                "FYRALIS_DATABASE_URL": source_url,
                "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(config_path),
                "FYRALIS_ACQUISITION_OWNER_ID": "miro-poll-native",
                "JIRA_OAUTH_CLIENT_SECRET": "synthetic-jira-client",
                "MIRO_CLIENT_SECRET": "synthetic-client",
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
            assert process.runtime.process_one() == 2, (built, ran)
            old_provider = next(value for key, value in providers if key == ("miro", 3))
            old_resolve, old_refresh = (
                old_provider._resolve_credential,
                old_provider._refresh_credential,
            )
            # Every known same-generation identity/scope drift is rejected before provider HTTP.
            for change in (
                {"tenant_id": TenantId("foreign")},
                {"team_id": "other-team"},
                {"user_id": "other-user"},
                {"selected_board_ids": ("other-board",)},
                {"credential_reference": "secret-ref:other/token"},
            ):
                before = len(requests)
                # Deliberately corrupt both protected fixture files, bypassing the immutable
                # artifact writer, so native approval checks must reject the fabricated pair.
                _, approved_path, enabled_path, _ = machine.artifact_paths()
                originals = {path: path.read_bytes() for path in (approved_path, enabled_path)}
                changed = artifacts["miro"].model_copy(update=change)
                enabled_path.write_bytes(changed.model_dump_json().encode())
                approved_path.write_bytes(
                    changed.model_copy(update={"enabled": False}).model_dump_json().encode()
                )
                with pytest.raises(PermissionError):
                    process.runtime.process_one()
                assert len(requests) == before
                for path, raw in originals.items():
                    path.write_bytes(raw)
            assert process.runtime.process_one() == 2
            # Actual native forced rotation is durable before its delayed mount is admitted.
            assert old_refresh().secret.get_secret_value() == "synthetic-miro-rotated"
            assert len(projected) == 1 and versions(3).pending() is not None
            assert process.runtime.process_one() == 1
            assert (
                store.load(
                    connector_installation_id=machine.connector_installation_id,
                    installation_generation=3,
                ).snapshot.state
                is SourceConnectionStateV1.ACTIVE
            )
            (mounts["miro"] / targets["miro"].secret_key).write_bytes(projected[0])
            assert process.runtime.process_one() == 2
            assert versions(3).pending() is None and versions(3).active().credential_version == 2
            prior = store.load(
                connector_installation_id=machine.connector_installation_id,
                installation_generation=3,
            )
            prior.disconnect(installation_generation=3)
            successor = store.start_successor(
                connector_installation_id=machine.connector_installation_id,
                predecessor_generation=3,
            )
            assert process.runtime.process_one() == 1
            before = len(requests)
            assert old_provider._load_enabled() is None
            for callback in (old_resolve, old_refresh):
                with pytest.raises(PermissionError):
                    callback()
            assert len(requests) == before
            approve("miro", successor, 4)
            artifact4 = artifacts["miro"].model_copy(update={"installation_generation": 4})
            write_pair("miro", artifact4)
            fresh = bundle("miro", "fresh4", now + timedelta(hours=2))
            stage("miro", 4, fresh, mounted=False)
            assert process.runtime.process_one() == 1
            (mounts["miro"] / targets["miro"].secret_key).write_text(fresh.get_secret_value())
            assert process.runtime.process_one() == 2
            assert versions(4).pending() is None
            process.close()
            process = compose()
            assert process.runtime.process_one() == 2
            assert ("miro", 4) in built and machine.artifact_paths()[2].read_bytes() == floor
            # Cold expired projection fences only Miro; valid Jira continues actual HTTP.
            expired = bundle("miro", "expired", now - timedelta(minutes=1))
            pending = versions(4).stage_projection(
                expired,
                now=now - timedelta(minutes=10),
                provider_expires_at=now - timedelta(minutes=1),
            )
            process.close()
            process = compose()
            assert process.runtime.process_one() == 1
            failed = store.load(
                connector_installation_id=machine.connector_installation_id,
                installation_generation=4,
            )
            assert failed.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
            with connect() as connection:
                assert connection.execute(
                    "SELECT state FROM connector_runtime.source_credential_versions "
                    "WHERE tenant_id=%s AND source_key='miro' AND installation_generation=4 "
                    "AND credential_version=%s",
                    (config.tenant_id, pending.credential_version),
                ).fetchone() == ("reconnect_required",)
            assert process.runtime.process_one() == 1
            assert (
                store.load(
                    connector_installation_id=jira.connector_installation_id,
                    installation_generation=3,
                ).snapshot.state
                is SourceConnectionStateV1.ACTIVE
            )
            before = len(requests)
            for (kind, generation), provider in providers:
                if kind == "miro" and generation <= 4:
                    assert provider._load_enabled() is None
                    for callback in (provider._resolve_credential, provider._refresh_credential):
                        with pytest.raises(PermissionError):
                            callback()
            assert len(requests) == before
            failed.disconnect(installation_generation=4)
            corrected = store.start_successor(
                connector_installation_id=machine.connector_installation_id,
                predecessor_generation=4,
            )
            approve("miro", corrected, 5)
            write_pair("miro", artifacts["miro"].model_copy(update={"installation_generation": 5}))
            stage("miro", 5, bundle("miro", "fresh5", now + timedelta(hours=2)), mounted=True)
            assert process.runtime.process_one() == 2
            for callback in (old_resolve, old_refresh):
                with pytest.raises(PermissionError):
                    callback()
            assert len([path for path, _ in requests if path == "/v1/oauth/token"]) == 1
            assert ("miro", 5) in ran and machine.artifact_paths()[2].read_bytes() == floor
            process.close()
