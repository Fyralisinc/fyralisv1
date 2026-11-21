"""A published Miro frame must be decodable before producer progress commits."""

import hashlib
from datetime import timedelta
from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.miro_ingestion_capability import PersistedMiroRawNormalizerV2
from fyralis.app.miro_runtime_checkpoint import MiroCheckpointConflict, PostgresMiroCheckpointStore
from fyralis.app.raw_normalizer import (
    RawNormalizerRegistrationV1,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.miro import MiroCheckpointV1, authority_digest
from fyralis.connectors.miro.native import MiroRejected, _command, capture_next
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureMessageV3,
    RawDeliveryV1,
    raw_object_key_v3,
)
from fyralis.connectors.runtime.custody import raw_broker_message_for_capture_v3
from tests.app.test_jira_v3_ingestion_capability import _RawConsumer
from tests.connectors.test_miro_native import NOW, Client, authority
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize(
    "crash_after_publish",
    (False, True),
    ids=("consumer-before-advance", "producer-crash-before-advance"),
)
def test_native_published_miro_context_is_decodable_before_advance(crash_after_publish):
    artifact = authority(enabled=True)
    checkpoint = MiroCheckpointV1(
        authority_digest=authority_digest(artifact), run_id="publication-boundary", captured_at=NOW
    )
    with _disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, artifact.tenant_id)
            return connection

        lifecycle_store = PostgresSourceConnectionStoreV1(connect, tenant_id=artifact.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=artifact.installation_generation,
            canary_item_limit=10,
            commit_transition=lifecycle_store.commit_transition,
        )
        generation = artifact.installation_generation
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id="secret://synthetic/miro"),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation,
            authority_reference=f"team:{artifact.team_id}:user:{artifact.user_id}",
        )
        lifecycle.record_scope_selected(
            installation_generation=generation,
            scope_ids=tuple(f"board:{b}" for b in artifact.selected_board_ids),
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        PostgresAcquisitionState(connect).register_installation(
            AcquisitionInstallationV1(
                tenant_id=artifact.tenant_id,
                source_instance_id=artifact.source_instance_id,
                connector_installation_id=artifact.connector_installation_id,
                installation_generation=generation,
                source_type="miro",
                authority_digest=authority_digest(artifact),
                credential_reference="secret://synthetic/miro",
                enabled=True,
            ),
            now=NOW,
        )
        store = PostgresMiroCheckpointStore(connect, artifact, now=lambda: NOW)
        store.initialize(checkpoint)
        objects, recorded = InMemoryRawObjectStore(), InMemoryRawBroker()
        normalizer = PersistedMiroRawNormalizerV2(connect=connect, load_authority=lambda: artifact)
        outputs = []

        def normalize_last():
            wire = recorded.messages[-1]
            message = RawCaptureMessageV3.model_validate_json(wire, strict=True)
            delivery = RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=len(recorded.messages) - 1,
                message=wire,
            )
            outputs.extend(normalizer(message, objects.read(message.object_key), delivery))

        class Broker:
            def publish_confirmed(self, **kwargs: Any):
                receipt = recorded.publish_confirmed(**kwargs)
                if crash_after_publish:
                    raise RuntimeError("synthetic producer lost after publication")
                normalize_last()
                return receipt

        if crash_after_publish:
            with pytest.raises(RuntimeError, match="lost after publication"):
                capture_next(
                    artifact,
                    checkpoint,
                    client=Client(artifact),
                    objects=objects,
                    reader=objects,
                    broker=Broker(),
                    checkpoints=store,
                    current_authority=lambda: artifact,
                )
            assert store.current(checkpoint.run_id) == checkpoint
            normalize_last()  # independent consumer/restart with original durable context
        else:
            capture_next(
                artifact,
                checkpoint,
                client=Client(artifact),
                objects=objects,
                reader=objects,
                broker=Broker(),
                checkpoints=store,
                current_authority=lambda: artifact,
            )
        assert outputs

        if crash_after_publish:
            wire = recorded.messages[0]
            message = RawCaptureMessageV3.model_validate_json(wire, strict=True)
            registry = StaticRawNormalizerRegistry(
                (
                    RawNormalizerRegistrationV1(
                        source="miro",
                        ingress_kinds=frozenset({"native_poll"}),
                        normalizer=normalizer,
                    ),
                )
            )

            def no_ack(payload=wire, match=None):
                consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name=message.stream_name,
                        partition=0,
                        offset=10,
                        message=payload,
                    )
                )
                with pytest.raises(MiroCheckpointConflict, match=match):
                    RawNormalizerWorker(
                        consumer, objects, InMemoryNormalizationBroker(), registry
                    ).process_one()
                assert not consumer.commits

            unknown = _command(
                artifact, checkpoint.model_copy(update={"captured_at": NOW + timedelta(seconds=1)})
            )
            body = objects.read(message.object_key)
            unknown_object = objects.put_if_absent(
                raw_object_key_v3(unknown), body, hashlib.sha256(body).hexdigest()
            )
            no_ack(raw_broker_message_for_capture_v3(unknown, unknown_object))
            with pytest.raises(MiroRejected):
                normalizer(
                    message,
                    b"malformed",
                    RawDeliveryV1(
                        stream_name=message.stream_name, partition=0, offset=11, message=wire
                    ),
                )
            lifecycle.pause(installation_generation=generation)
            no_ack()
            lifecycle.resume_to_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            normalize_last()
            # A corrupt duplicate runtime payload is not a unique original context.
            with connect() as conn:
                conn.execute(
                    "INSERT INTO connector_runtime.miro_runtime_checkpoints "
                    "(tenant_id,source_instance_id,connector_installation_id,installation_generation,"
                    "authority_digest,run_id,checkpoint_payload,complete,"
                    "next_eligible_at,updated_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,false,%s,%s)",
                    (
                        artifact.tenant_id,
                        artifact.source_instance_id,
                        artifact.connector_installation_id,
                        generation,
                        authority_digest(artifact),
                        "ambiguous-key",
                        Jsonb(checkpoint.model_dump(mode="json")),
                        NOW,
                        NOW,
                    ),
                )
            no_ack(match="runtime checkpoint identity")
            with connect() as conn:
                corrected = checkpoint.model_copy(update={"run_id": "ambiguous-key"})
                conn.execute(
                    "UPDATE connector_runtime.miro_runtime_checkpoints SET checkpoint_payload=%s "
                    "WHERE tenant_id=%s AND run_id='ambiguous-key'",
                    (Jsonb(corrected.model_dump(mode="json")), artifact.tenant_id),
                )
            normalize_last()
            lifecycle.disconnect(installation_generation=generation)
            lifecycle_store.start_successor(
                connector_installation_id=artifact.connector_installation_id,
                predecessor_generation=generation,
            )
            no_ack()  # latest SETUP generation cannot lend its predecessor's runtime context
            # A present immutable row with mismatched authority is corruption, never missing.
            with connect() as conn:
                conn.execute(
                    "INSERT INTO connector_runtime.miro_capture_checkpoints "
                    "(tenant_id,source_instance_id,connector_installation_id,installation_generation,"
                    "authority_digest,resource_id,checkpoint_payload,recorded_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        artifact.tenant_id,
                        artifact.source_instance_id,
                        artifact.connector_installation_id,
                        generation,
                        "f" * 64,
                        message.resource_id,
                        Jsonb(checkpoint.model_dump(mode="json")),
                        NOW,
                    ),
                )
            no_ack(match="authority differs")
