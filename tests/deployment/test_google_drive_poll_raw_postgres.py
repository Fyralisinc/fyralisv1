"""Drive production poll/raw factories follow the current reviewed native grant."""

from datetime import UTC, datetime
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_poll_runtime_environment as poll
from fyralis.app import source_raw_normalizer_runtime_environment as raw
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.google_drive_native_current_authority import (
    drive_native_authority_reference_v1,
    google_drive_runtime_generation_v1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.connectors import google_drive_authority_digest_v1
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdTokenIssuerV1
from fyralis.connectors.runtime import RawDeliveryV1, deserialize_raw_capture_message_v2
from fyralis.foundation import FrozenClock
from fyralis.ingestion import deserialize_normalized_envelope
from tests.app.test_google_drive_native_document_d0_postgres import (
    KEYREF,
    _capture_doc_and_sheet,
    _workspace,
)
from tests.app.test_source_poll_runtime_environment import _role_environment
from tests.app.test_source_raw_normalizer_runtime_environment import _environment
from tests.connectors.test_google_drive_provider_free_inventory import _authority
from tests.connectors.test_google_workspace_dwd import (
    CapturingOpener,
    private_key_pem,
    service_account_json,
)
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_drive_current_factory_pause_successor_raw_selection_and_restart(tmp_path, monkeypatch):
    with _disposable_database() as (dsn, roles, passwords):
        source_url = make_conninfo(
            dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
        )

        def source():
            connection = psycopg.connect(source_url)
            bind_tenant_session(connection, _authority().tenant_id)
            return connection

        authority, config, policy, objects, broker, _ = _capture_doc_and_sheet(source)
        workspace = _workspace(tmp_path, config)
        workspace.gmail.secret_mount_root.mkdir(mode=0o700)
        keypath = workspace.gmail.secret_mount_root / workspace.gmail.secret_key
        keypath.write_text(service_account_json(private_key_pem()).get_secret_value())
        keypath.chmod(0o600)
        token_opener = CapturingOpener(
            [b'{"access_token":"synthetic-dwd","token_type":"Bearer","expires_in":3600}'] * 4
        )
        original_issuer = GoogleWorkspaceDwdTokenIssuerV1
        monkeypatch.setattr(
            poll,
            "GoogleWorkspaceDwdTokenIssuerV1",
            lambda *a, **kw: original_issuer(*a, opener=token_opener, **kw),
        )

        runtime = SimpleNamespace(
            tenant_id=authority.tenant_id,
            google_workspace=workspace,
            jira=None,
            github=None,
            telegram=None,
            slack_notion=None,
            machine_sources=(),
        )
        for module in (poll, raw):
            monkeypatch.setattr(
                module, "load_source_onboarding_runtime_config_v1", lambda _: runtime
            )
        # Factories use real native state; the governed fixture has already produced sealed bytes.
        # Token acquisition uses a synthetic key and intercepted OAuth exchange, never Google.
        monkeypatch.setattr(poll, "S3RawObjectStore", lambda *_: objects)
        monkeypatch.setattr(poll, "KafkaConfirmedPublisher", lambda *_, **__: broker)
        supervisors = []
        original = poll.SourceActivationSupervisorV1

        def supervisor(*args, **kwargs):
            value = original(*args, **kwargs)
            supervisors.append(value)
            return value

        monkeypatch.setattr(poll, "SourceActivationSupervisorV1", supervisor)
        monkeypatch.setattr(
            raw,
            "compose_concrete_raw_normalizer_role_process",
            lambda _env, **kw: kw["capabilities"].raw_normalizers(),
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=authority.tenant_id)

        def approve(generation, artifact, permission_policy, lifecycle=None):
            selected = google_drive_runtime_generation_v1(workspace, generation)
            write_private_contract(
                selected.drive_disabled_configuration_path,
                artifact.model_copy(
                    update={"authority": artifact.authority.model_copy(update={"enabled": False})}
                ),
            )
            write_private_contract(
                selected.drive_activation_directory / "google-drive-installation.json", artifact
            )
            write_private_contract(
                selected.drive_activation_directory / "google-drive-permission-policy.json",
                permission_policy,
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=generation,
                    canary_item_limit=2,
                    commit_transition=store.commit_transition,
                )
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(secret_id=KEYREF),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=drive_native_authority_reference_v1(selected),
            )
            lifecycle.record_scope_selected(
                installation_generation=generation, scope_ids=("folder-root",)
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=2)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            return lifecycle

        env = {
            "FYRALIS_DATABASE_URL": source_url,
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_ACQUISITION_OWNER_ID": "drive-current-factory",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }
        shared = dict(
            shutdown_requested=lambda: True, idle_wait=lambda: None, readiness=lambda: True
        )

        def compose_poll():
            return poll.compose_environment_source_poll_role_process(
                {**_role_environment(enabled=True), **env},
                clock=FrozenClock(datetime.now(UTC)),
                **shared,
            )

        def compose_raw():
            return raw.compose_environment_source_raw_normalizer_role_process(
                {**_environment(enabled=True), **env}, now=lambda: datetime.now(UTC), **shared
            )

        def normalize(registry, message_bytes, offset):
            message = deserialize_raw_capture_message_v2(message_bytes)
            delivery = RawDeliveryV1(
                stream_name=message.stream_name, partition=0, offset=offset, message=message_bytes
            )
            return registry.resolve(delivery).normalizer(
                message, objects.read(message.object_key), delivery
            )

        generation = authority.installation_generation
        approve(generation, config, policy)
        compose_poll()
        registry = compose_raw()
        assert len(supervisors[-1]._bindings()) == 1
        selected_messages = [
            (i, value)
            for i, value in enumerate(broker.messages)
            if deserialize_raw_capture_message_v2(value).resource_kind
            == "google_drive_document_adaptation"
        ]
        assert len(selected_messages) == 2
        for offset, message in selected_messages:
            outputs = normalize(registry, message, offset)
            assert outputs and all(
                deserialize_normalized_envelope(
                    value.payload
                ).authority_assertion.installation_generation
                == generation
                for value in outputs
            )
        current = store.load(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=generation,
        )
        current.pause(installation_generation=generation)
        assert supervisors[-1]._bindings() == ()
        with pytest.raises(ValueError):
            normalize(registry, selected_messages[0][1], selected_messages[0][0])
        current.disconnect(installation_generation=generation)
        successor = store.start_successor(
            connector_installation_id=authority.connector_installation_id,
            predecessor_generation=generation,
        )
        assert supervisors[-1]._bindings() == ()
        next_generation = generation + 1
        next_config = config.model_copy(
            update={
                "authority": authority.model_copy(
                    update={"installation_generation": next_generation}
                )
            }
        )
        next_policy = policy.model_copy(
            update={
                "installation_generation": next_generation,
                "authority_digest": google_drive_authority_digest_v1(next_config.authority),
                "policy_version": f"workspace-dwd-generation-{next_generation}",
            }
        )
        approve(next_generation, next_config, next_policy, successor)
        _, fresh_config, fresh_policy, fresh_objects, fresh_broker, _ = _capture_doc_and_sheet(
            source, generation=next_generation
        )
        # Capture used fresh loopback ports, while reviewed config retains its exact origins.
        # The sealed replay binds authority/custody rather than a client transport hostname.
        assert fresh_config.authority == next_config.authority
        assert fresh_policy == next_policy
        for value in fresh_broker.messages:
            capture = deserialize_raw_capture_message_v2(value)
            objects.put_if_absent(
                capture.object_key,
                fresh_objects.read(capture.object_key),
                capture.object_content_digest,
            )
        fresh_messages = [
            (i, value)
            for i, value in enumerate(fresh_broker.messages)
            if deserialize_raw_capture_message_v2(value).resource_kind
            == "google_drive_document_adaptation"
        ]
        assert len(fresh_messages) == 2
        for offset, message in fresh_messages:
            outputs = normalize(registry, message, offset)
            assert outputs and all(
                deserialize_normalized_envelope(
                    value.payload
                ).authority_assertion.installation_generation
                == next_generation
                for value in outputs
            )
        assert (
            supervisors[-1]._bindings()[0].lifecycle.snapshot.installation_generation
            == next_generation
        )
        with pytest.raises((ValueError, PermissionError)):
            normalize(registry, selected_messages[0][1], selected_messages[0][0])
        # A restarted factory must also derive the successor, never silently fall back.
        compose_poll()
        assert (
            supervisors[-1]._bindings()[0].lifecycle.snapshot.installation_generation
            == next_generation
        )
        restarted = compose_raw()
        for offset, message in fresh_messages:
            before = normalize(registry, message, offset)
            after = normalize(restarted, message, offset)
            assert len(before) == len(after)
            for original_output, restarted_output in zip(before, after, strict=True):
                assert original_output.message_key == restarted_output.message_key
                # V2 records have a legacy observation-time callback, not a captured_at field.
                # Stable projection/command/lineage must survive a wall-clock change.
                assert deserialize_normalized_envelope(original_output.payload).model_dump(
                    exclude={"normalized_at"}
                ) == deserialize_normalized_envelope(restarted_output.payload).model_dump(
                    exclude={"normalized_at"}
                )
        with pytest.raises((ValueError, PermissionError)):
            normalize(restarted, selected_messages[0][1], selected_messages[0][0])
