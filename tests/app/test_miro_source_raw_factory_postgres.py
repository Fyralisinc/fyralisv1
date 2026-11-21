"""Actual Miro activation and SourceRaw composition under the source-runtime nonowner role."""

import json

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_activation_miro as activation
from fyralis.app import source_raw_normalizer_runtime_environment as raw_runtime
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.miro_runtime_checkpoint import MiroCheckpointConflict, PostgresMiroCheckpointStore
from fyralis.app.settings import load_role_settings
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
from fyralis.app.source_poll_runtime_environment import load_current_miro_configuration_v1
from fyralis.app.worker import RoleProcess
from fyralis.connectors import miro
from fyralis.connectors.http import SourceHttpClient, SourceRuntimeCredentialV1
from fyralis.connectors.miro import MiroRejected, authority_digest
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from tests.app.test_source_activation_miro import BOARD, CONTEXT, NOW, _artifact, _raw
from tests.app.test_source_raw_normalizer_runtime_environment import _environment
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_native_provider_registers_before_body_and_source_raw_factory_uses_only_current_approval(
    tmp_path, monkeypatch
):
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, "tenant-a")
            return connection

        with connect() as connection:
            assert connection.execute("SELECT current_user").fetchone() == (
                roles["source-runtime"],
            )
        source_store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-a")
        artifact = _artifact()
        config = MiroSourceOnboardingRuntimeConfigV1(
            source_instance_id=artifact.source_instance_id,
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=3,
            canary_item_limit=10,
            secret_namespace="fyralis",
            secret_name="miro-token",
            secret_mount_root=tmp_path / "mount",
            artifact_directory=tmp_path / "artifacts",
            required_compartments=artifact.required_compartments,
            native_credential_reference=artifact.credential_reference,
            run_id="production",
            oauth_client_id="miro-client",
            oauth_client_secret_reference={"variable_name": "MIRO_CLIENT_SECRET"},
        )
        reference = SourceSecretReferenceV1(
            secret_id="secret://kubernetes/fyralis/miro-token/credential"
        )

        def pair(configuration, value):
            _, approved, enabled, _ = configuration.artifact_paths()
            if approved.exists():
                # Intentional protected-file tamper/correction fixture, not a production writer.
                approved.write_text(value.model_copy(update={"enabled": False}).model_dump_json())
                enabled.write_text(value.model_dump_json())
                approved.chmod(0o600)
                enabled.chmod(0o600)
            else:
                write_private_contract(approved, value.model_copy(update={"enabled": False}))
                write_private_contract(enabled, value)

        pair(config, artifact)

        def activate(value):
            lifecycle = source_store.load(
                connector_installation_id=value.connector_installation_id,
                installation_generation=value.installation_generation,
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=value.connector_installation_id,
                    installation_generation=value.installation_generation,
                    canary_item_limit=10,
                    commit_transition=source_store.commit_transition,
                )
            generation = value.installation_generation
            lifecycle.record_authorization_ready(
                installation_generation=generation, secret_reference=reference
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=f"team:{value.team_id}:user:{value.user_id}",
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=tuple(f"board:{board}" for board in value.selected_board_ids),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            return lifecycle

        lifecycle = activate(artifact)
        objects = InMemoryRawObjectStore()
        broker = InMemoryRawBroker()
        credentials = []

        def credential():
            # This assertion is before even constructing the actual HTTP client. No test seed
            # creates ingestion_installations: the real provider must register it itself.
            with connect() as connection:
                row = connection.execute(
                    "SELECT installation_generation, source_type, authority_digest, "
                    "credential_reference, enabled FROM connector_runtime.ingestion_installations "
                    "WHERE tenant_id=%s AND connector_installation_id=%s",
                    (artifact.tenant_id, artifact.connector_installation_id),
                ).fetchone()
            assert row == (
                artifact.installation_generation,
                "miro",
                authority_digest(artifact),
                reference.secret_id,
                True,
            )
            credentials.append(True)
            return SourceRuntimeCredentialV1(secret=SecretStr("synthetic-miro-access"))

        def provider():
            return activation.MiroActivationBindingProviderV1(
                connect=connect,
                load_enabled=lambda: load_current_miro_configuration_v1(
                    config, store=source_store, tenant_id="tenant-a"
                ),
                load_lifecycle=lambda value: source_store.load(
                    connector_installation_id=value.connector_installation_id,
                    installation_generation=value.installation_generation,
                ),
                resolve_credential=credential,
                refresh_credential=None,
                objects=objects,
                reader=objects,
                broker=broker,
                run_id="production",
                now=lambda: NOW,
            )

        response_cycle = [
            CONTEXT,
            _raw({"data": [BOARD], "total": 1, "size": 1, "offset": 0, "limit": 10}),
            _raw(BOARD),
            _raw({"data": [], "size": 0, "limit": 10}),
        ]
        with mock_source([(200, {}, raw) for raw in response_cycle * 2]) as (origin, requests):
            # Only the provider HTTP origin is replaced; all real provider/client/checkpoint/custody
            # code runs, without a live Miro call or any provider-free production configuration.
            monkeypatch.setattr(
                miro.native,
                "SourceHttpClient",
                lambda **values: SourceHttpClient(**{**values, "base_url": origin}),
            )
            first = provider()
            binding = first()[0]
            assert first()[0].runner is binding.runner
            assert requests == [] and credentials == [True]
            binding.runner.process_once(on_initial_backfill_complete=lambda: None)
            checkpoint = PostgresMiroCheckpointStore(connect, artifact).current("production")
            assert checkpoint.kind == "discovery"
            restarted = provider()()[0].runner
            assert (
                PostgresMiroCheckpointStore(connect, artifact).current("production") == checkpoint
            )
            for _ in range(3):
                restarted.process_once(on_initial_backfill_complete=lambda: None)
            assert len(requests) == 4
            board_message = RawCaptureMessageV3.model_validate_json(broker.messages[2], strict=True)
            raw = objects.read(board_message.object_key)
            delivery = RawDeliveryV1(
                stream_name=board_message.stream_name,
                partition=0,
                offset=2,
                message=broker.messages[2],
            )
            path = tmp_path / "source-onboarding.json"
            path.write_text(
                json.dumps(
                    {
                        "tenant_id": "tenant-a",
                        "origin": "https://fyralis.example",
                        "machine_raw_custody": {
                            "s3": {
                                "bucket": "fyralis-raw",
                                "region": "us-east-1",
                                "retention_class": "raw-30d",
                            },
                            "kafka": {
                                "bootstrap_servers": "kafka.internal:9093",
                                "client_id": "miro-source-proof",
                                "security_protocol": "SSL",
                            },
                        },
                        "machine_sources": [config.model_dump(mode="json")],
                    }
                )
            )
            captured = {}

            def compose(environment, **values):
                captured.update(values)
                return RoleProcess(
                    settings=load_role_settings(RuntimeRole.RAW_NORMALIZER, environment)
                )

            monkeypatch.setattr(
                raw_runtime, "compose_concrete_raw_normalizer_role_process", compose
            )
            environment = {
                **_environment(enabled=True),
                "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(path),
                "FYRALIS_DATABASE_URL": make_conninfo(
                    dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
                ),
                "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
                "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
                "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
                "FYRALIS_RAW_S3_REGION": "us-east-1",
                "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
            }

            def factory_normalizer():
                raw_runtime.compose_environment_source_raw_normalizer_role_process(
                    environment,
                    now=lambda: NOW,
                    shutdown_requested=lambda: True,
                    idle_wait=lambda: None,
                    readiness=lambda: True,
                )
                capabilities = captured["capabilities"]
                assert capabilities.sources == ("miro",)
                return capabilities.registrations[0].normalizer

            normalizer = factory_normalizer()
            assert type(normalizer).__name__ == "PersistedMiroRawNormalizerV2"
            outputs = normalizer(board_message, raw, delivery)
            assert [item.kind.value for item in outputs] == ["normalized_envelope", "control"]
            assert factory_normalizer()(board_message, raw, delivery) == outputs
            original_connect = psycopg.connect
            failed_connections = []
            with monkeypatch.context() as failure_patch:

                def tracked_connect(*args, **kwargs):
                    value = original_connect(*args, **kwargs)
                    failed_connections.append(value)
                    return value

                def fail_binding(connection, tenant_id):
                    assert tenant_id == "tenant-a"
                    raise RuntimeError("synthetic tenant binding failure")

                failure_patch.setattr(raw_runtime.psycopg, "connect", tracked_connect)
                failure_patch.setattr(raw_runtime, "bind_tenant_session", fail_binding)
                with pytest.raises(RuntimeError, match="tenant binding failure"):
                    normalizer._connect()
                assert len(failed_connections) == 1 and failed_connections[0].closed
            # Both protected files can agree yet belong to a different tenant: no fallback to a
            # checkpoint/old parser is allowed by the actual environment composition.
            pair(config, artifact.model_copy(update={"tenant_id": "tenant-foreign"}))
            with pytest.raises(PermissionError, match="reviewed authority"):
                normalizer(board_message, raw, delivery)
            pair(config, artifact)
            for bad in (
                artifact.model_copy(update={"selected_board_ids": ("board-other",)}),
                artifact.model_copy(update={"installation_generation": 2}),
            ):
                before = len(credentials), len(requests)
                denied = activation.MiroActivationBindingProviderV1(
                    connect=connect,
                    load_enabled=lambda bad=bad: bad,
                    load_lifecycle=lambda _: lifecycle,
                    resolve_credential=credential,
                    refresh_credential=None,
                    objects=objects,
                    reader=objects,
                    broker=broker,
                    run_id="denied",
                    now=lambda: NOW,
                )
                with pytest.raises(MiroRejected, match="reviewed lifecycle"):
                    denied()
                assert (len(credentials), len(requests)) == before
            # Deliberately retain enabled predecessor bytes while a newer native generation is
            # SETUP. The old generation must not become a fallback normalization authority.
            lifecycle.disconnect(installation_generation=3)
            setup = source_store.start_successor(
                connector_installation_id=artifact.connector_installation_id,
                predecessor_generation=3,
            )
            assert setup.snapshot.state is SourceConnectionStateV1.SETUP
            next_config = miro_runtime_generation_v1(config, 4)
            successor = artifact.model_copy(update={"installation_generation": 4})
            pair(next_config, successor)
            with pytest.raises(MiroRejected, match="unavailable"):
                normalizer(board_message, raw, delivery)
            lifecycle = activate(successor)
            artifact = successor
            actual = provider()()[0].runner
            for _ in range(4):
                actual.process_once(on_initial_backfill_complete=lambda: None)
            latest = RawCaptureMessageV3.model_validate_json(broker.messages[6], strict=True)
            latest_delivery = RawDeliveryV1(
                stream_name=latest.stream_name, partition=0, offset=6, message=broker.messages[6]
            )
            assert [
                item.kind.value
                for item in normalizer(latest, objects.read(latest.object_key), latest_delivery)
            ] == ["normalized_envelope", "control"]
            with pytest.raises(MiroCheckpointConflict, match="authority is invalid"):
                normalizer(board_message, raw, delivery)
            assert len(requests) == 8
