"""Actual managed factory dispatch, current-generation only, with native nonowner roles."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import timedelta

import pytest
from psycopg.conninfo import make_conninfo
from psycopg.pq import TransactionStatus

from fyralis.app import source_evidence_runtime_environment as evidence_root
from fyralis.app import source_raw_normalizer_runtime_environment as raw_root
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.settings import load_role_settings
from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
from fyralis.app.worker import RoleProcess
from fyralis.connectors.discord.normalization import DiscordNativeControlV1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    NormalizationDlqReasonV1,
    RawDeliveryV1,
    deserialize_normalization_dlq_v1,
    deserialize_raw_capture_message,
    redrive_raw_message_v1,
)
from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable
from tests.app import test_discord_native_prethink_postgres as p
from tests.app.test_discord_gateway_core import ready as gateway_ready
from tests.app.test_discord_gateway_hydration_postgres import hydration, source_worker
from tests.app.test_discord_gateway_ingestion_postgres import canonical_boundary, gateway, native
from tests.app.test_discord_gateway_retirement_postgres import Retained, successor
from tests.app.test_discord_gateway_runtime_postgres import attach, dispatch
from tests.app.test_source_evidence_runtime_environment import _environment as evidence_environment
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, GUILD, ORIGIN, _message
from tests.app.test_source_raw_normalizer_runtime_environment import _environment as raw_environment
from tests.connectors.test_chat_native_transport import NOW


@pytest.mark.postgres
@pytest.mark.parametrize(
    "authority_interruption", [False, True], ids=["current", "action-required"]
)
def test_current_discord_root_raw_and_evidence_dispatch_three_ingresses_to_native_ready(
    tmp_path, monkeypatch, authority_interruption
):
    with native(tmp_path) as n:
        # The helper supplies the existing reader/preThink/principal; its standalone
        # ingestion callback is never invoked. This test uses the root registry alone.
        b = canonical_boundary(n)
        b.clock._instant = NOW + timedelta(minutes=3)
        configuration = SourceOnboardingRuntimeConfigV1(
            tenant_id="tenant-atlas", origin=ORIGIN, discord=n.config
        )
        observed, roles_seen, reads = {}, set(), []

        class Reader:
            def read(self, key):
                reads.append(key)
                return n.objects.read(key)

        reader = Reader()

        def binding(stage):
            def bind(connection, tenant):
                assert connection.info.transaction_status is TransactionStatus.IDLE
                bind_tenant_session(connection, tenant)
                assert connection.info.transaction_status is TransactionStatus.IDLE
                with connection.transaction():
                    role, bound = connection.execute(
                        "SELECT current_user,current_setting('fyralis.tenant_id')"
                    ).fetchone()
                assert bound == "tenant-atlas"
                assert role in n.roles.values()
                roles_seen.add((stage, role))
                assert connection.info.transaction_status is TransactionStatus.IDLE

            return bind

        common = {
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(tmp_path / "injected-config.json"),
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "kafka.internal:9093",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
            "FYRALIS_RAW_S3_BUCKET": "fyralis-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
            "FYRALIS_KAFKA_CLUSTER_ID": "discord-factory-native",
        }

        def dsn(role):
            return make_conninfo(n.dsn, user=n.roles[role], password=n.passwords[role])

        for root, name, role in (
            (raw_root, "raw", RuntimeRole.RAW_NORMALIZER),
            (evidence_root, "evidence", RuntimeRole.EVIDENCE_COORDINATOR),
        ):
            monkeypatch.setattr(
                root, "load_source_onboarding_runtime_config_v1", lambda _: configuration
            )
            monkeypatch.setattr(root, "bind_tenant_session", binding(name))

            def compose(environment, *, _name=name, _role=role, **kwargs):
                observed[_name] = kwargs
                return RoleProcess(settings=load_role_settings(_role, environment))

            monkeypatch.setattr(
                root,
                "compose_concrete_"
                + ("raw_normalizer" if name == "raw" else "evidence_coordinator")
                + "_role_process",
                compose,
            )

        raw_root.compose_environment_source_raw_normalizer_role_process(
            raw_environment(enabled=True)
            | common
            | {"FYRALIS_DATABASE_URL": dsn("source-runtime")},
            now=b.clock.now,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        evidence_root.compose_environment_native_evidence_role_process(
            evidence_environment()
            | common
            | {
                "FYRALIS_DATABASE_URL": dsn("evidence-coordinator"),
                "FYRALIS_AUTHORITY_DATABASE_URL": dsn("identity-repair-redrive"),
            },
            clock=b.clock,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
            retired_raw_reader=reader,
        )
        (raw_registration,) = observed["raw"]["capabilities"].registrations
        assert raw_registration.ingress_kinds == {
            "discord_rest",
            "discord_gateway",
            "discord_hydration",
        }
        observed["raw"]["bind_raw_object_reader"](reader)
        evidence_capabilities = observed["evidence"]["capabilities"]
        registry = evidence_capabilities.evidence_capabilities()
        evidence_raw = evidence_capabilities.raw_normalizers()
        controls = observed["evidence"]["control_handlers"]
        offsets, ingresses = {}, set()

        def normalize(wire):
            message = deserialize_raw_capture_message(wire)
            delivery = RawDeliveryV1(
                stream_name=message.stream_name,
                partition=0,
                offset=len(n.raw_broker.messages),
                message=wire,
            )
            raw = n.objects.read(message.object_key)
            left = raw_registration.normalizer(message, raw, delivery)
            right = evidence_raw.resolve(delivery).normalizer(message, raw, delivery)
            assert left == right
            ingresses.add(message.ingress_kind)
            return left

        def ingest(output, *, lost_ack=False):
            offset = offsets.get(output.stream_name, 0)
            offsets[output.stream_name] = offset + 1
            delivery = RawDeliveryV1(
                stream_name=output.stream_name,
                partition=0,
                offset=offset,
                message=output.payload,
            )
            consumer = Retained([delivery]) if lost_ack else p._EvidenceConsumer(delivery)
            worker = EvidenceCoordinatorWorker(
                consumer=consumer,
                registry=registry,
                non_evidence_store=PostgresPipelineDeliveryStore(n.canonical, clock=b.clock.now),
                cluster_id="discord-factory-native",
                control_handlers=controls,
            )
            if lost_ack:
                consumer.fail_ack = True
                with pytest.raises(KafkaTransportUnavailable):
                    worker.process_one()
                assert not consumer.commits and consumer.position == 0
            result = worker.process_one()
            assert len(consumer.commits) == 1
            return result

        # The real REST source fixture has already sealed and confirmed this page.
        if authority_interruption:
            wire = n.raw_broker.messages[0]
            (queued_rest,) = normalize(wire)
            queued_owner = gateway(n)
            (queued_control,) = normalize(n.raw_broker.messages[-1])
            queued_owner.close(now=NOW + timedelta(seconds=1))
            message = deserialize_raw_capture_message(wire)
            original_raw = n.objects.read(message.object_key)
            delivery = RawDeliveryV1(
                stream_name=message.stream_name, partition=0, offset=0, message=wire
            )
            lifecycle = n.store.load(
                connector_installation_id=n.installation.connector_installation_id,
                installation_generation=n.installation.installation_generation,
            )
            lifecycle.require_action(installation_generation=n.installation.installation_generation)
            assert n.current() is None
            fenced_snapshot = lifecycle.snapshot

            def current_heads():
                with n.authority() as c:
                    return tuple(
                        c.execute(
                            f"SELECT to_jsonb(h) FROM ingestion.{table} h "
                            "WHERE tenant_id=%s AND source_instance_id=%s "
                            "ORDER BY to_jsonb(h)::text",
                            ("tenant-atlas", n.installation.source_instance_id),
                        ).fetchall()
                        for table in (
                            "installation_authorization_heads",
                            "scope_authorization_heads",
                            "item_lifecycle_heads",
                            "primary_lifecycle_heads",
                        )
                    )

            before_heads = current_heads()
            original_objects = {
                key: hashlib.sha256(raw).hexdigest() for key, raw in n.objects._objects.items()
            }
            queued = (
                (queued_rest, "source_authority_denied"),
                (queued_control, "source_control_authority_denied"),
            )
            for output, reason in queued:
                rejected = ingest(output, lost_ack=True)
                assert rejected.outcome == "QUARANTINED" and rejected.reason == reason
                assert rejected.payload_digest == hashlib.sha256(output.payload).hexdigest()
            with n.canonical() as c:
                journal = c.execute(
                    "SELECT stream_name,payload_digest,outcome,reason FROM "
                    "ingestion.pipeline_delivery_receipts WHERE cluster_id=%s",
                    ("discord-factory-native",),
                ).fetchall()
                assert set(journal) == {
                    (
                        output.stream_name,
                        hashlib.sha256(output.payload).hexdigest(),
                        "QUARANTINED",
                        reason,
                    )
                    for output, reason in queued
                }
                assert len(journal) == 2
                assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
            assert current_heads() == before_heads and n.current() is None
            assert (
                n.store.load(
                    connector_installation_id=n.installation.connector_installation_id,
                    installation_generation=n.installation.installation_generation,
                ).snapshot
                == fenced_snapshot
            )
            assert original_objects == {
                key: hashlib.sha256(raw).hexdigest() for key, raw in n.objects._objects.items()
            }
            consumer, parked_broker = p._RawConsumer(delivery), InMemoryNormalizationBroker()
            calls = len(n.requests)
            receipt = RawNormalizerWorker(
                consumer=consumer,
                objects=n.objects,
                broker=parked_broker,
                registry=observed["raw"]["capabilities"].raw_normalizers(),
            ).process_one()
            assert receipt is not None and receipt.outcome == "dlq"
            assert len(consumer.commits) == 1 and len(parked_broker.messages) == 1
            assert parked_broker.messages[0].stream_name == "fyralis.v1.dlq.discord"
            parked = deserialize_normalization_dlq_v1(parked_broker.messages[0].payload)
            assert parked.reason is NormalizationDlqReasonV1.NORMALIZATION_REJECTED
            assert parked.raw_message_digest == hashlib.sha256(wire).hexdigest()
            assert parked.object_key == message.object_key
            assert n.objects.read(message.object_key) == original_raw and len(n.requests) == calls
            with n.canonical() as c:
                assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
            # Discord exposes reviewed reconnect, not an invented same-generation reverify.
            n = successor(n)
            assert n.selected.selected_channel_ids == (ENGINEERING,)
            assert n.selected.authority.installation_generation == 4
            calls = len(n.requests)
            redriven = redrive_raw_message_v1(
                delivery,
                prior=parked,
                expected_attempt_generation=1,
                operator_id="discord-native-reviewer",
                operator_reason="Reviewed successor; original generation remains retired",
                max_attempt_generations=2,
                objects=n.objects,
                broker=parked_broker,
                normalizer=raw_registration.normalizer,
            )
            assert redriven.outcome == "parked" and redriven.attempt_generation == 2
            assert len(consumer.commits) == 1
            assert [o.kind.value for o in parked_broker.messages] == ["dlq", "dlq", "control"]
            assert (
                deserialize_normalization_dlq_v1(
                    parked_broker.messages[1].payload
                ).raw_message_digest
                == parked.raw_message_digest
            )
            assert n.objects.read(message.object_key) == original_raw and len(n.requests) == calls
            n.state.register_resource(
                n.resource.model_copy(update={"installation_generation": 4}),
                now=NOW + timedelta(minutes=2),
            )
            assert (
                replace(n.worker, selection=n.selected).process_one(now=NOW + timedelta(minutes=2))
                is not None
            )
        (rest,) = normalize(n.raw_broker.messages[-1])
        assert ingest(rest).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert b.prethink.process_one()["ready"] == 1
        with n.authority() as c:
            (evidence_id,) = c.execute("SELECT evidence_id FROM evidence.items").fetchone()
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None

        live_start = 120 if authority_interruption else 0
        if authority_interruption:
            owner = source_worker(n)
            owner.start(now=NOW + timedelta(seconds=live_start))
            attach(owner, at=live_start)
            ready_packet = gateway_ready(
                _trace=["synthetic-ready-trace"],
                **{f"opaque_ready_metadata_{i}": {"unused": i} for i in range(9)},
            )
            dispatch(owner, ready_packet, live_start + 0.1)
            ready_message = deserialize_raw_capture_message(n.raw_broker.messages[-1])
            ready_bytes = json.dumps(ready_packet, separators=(",", ":")).encode()
            assert n.objects.read(ready_message.object_key) == ready_bytes
            assert ready_message.object_content_digest == hashlib.sha256(ready_bytes).hexdigest()
        else:
            owner = gateway(n)
        (ready,) = normalize(n.raw_broker.messages[-1])
        assert ready.kind.value == "control"
        assert ingest(ready).outcome == "CONTROL_COMPLETE"
        with n.canonical() as c:
            assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        full_body = _message(timestamp=(NOW - timedelta(hours=1)).isoformat(), guild_id=GUILD)
        dispatch(owner, {"op": 0, "s": 2, "t": "MESSAGE_CREATE", "d": full_body}, live_start + 0.2)
        (full,) = normalize(n.raw_broker.messages[-1])
        assert ingest(full).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        b.prethink.process_one()
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None

        dispatch(
            owner,
            {
                "op": 0,
                "s": 3,
                "t": "MESSAGE_UPDATE",
                "d": {
                    "id": full_body["id"],
                    "guild_id": GUILD,
                    "channel_id": ENGINEERING,
                },
            },
            live_start + 0.3,
        )
        (partial,) = normalize(n.raw_broker.messages[-1])
        assert ingest(partial).outcome == "CONTROL_COMPLETE"
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None

        n.responses.append(
            (200, {"Content-Type": "application/json"}, json.dumps(full_body).encode())
        )
        assert hydration(n).process_one(now=NOW + timedelta(seconds=live_start + 0.35)) is not None
        (hydrated,) = normalize(n.raw_broker.messages[-1])
        assert ingest(hydrated).outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        b.prethink.process_one()
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is not None

        dispatch(
            owner,
            {
                "op": 0,
                "s": 4,
                "t": "MESSAGE_DELETE",
                "d": {
                    "id": full_body["id"],
                    "guild_id": GUILD,
                    "channel_id": ENGINEERING,
                },
            },
            live_start + 0.4,
        )
        (deleted,) = normalize(n.raw_broker.messages[-1])
        assert ingest(deleted).outcome == "CONTROL_COMPLETE"
        assert b.reader.get("tenant-atlas", evidence_id, b.principal) is None
        with n.authority() as c:
            before = c.execute("SELECT * FROM ingestion.item_lifecycle_heads").fetchall()
        # Informational V1 REST completion stays metadata-only in the actual root
        # dispatcher, beside the original-custody V2 Gateway lifecycle owner.
        controls["discord"](
            DiscordNativeControlV1(
                authority_digest="a" * 64,
                raw_digest="b" * 64,
                resource_kind="channel_messages",
                resource_id=ENGINEERING,
            )
            .model_dump_json()
            .encode()
        )
        with n.authority() as c:
            assert c.execute("SELECT * FROM ingestion.item_lifecycle_heads").fetchall() == before
        assert ingresses == {"discord_rest", "discord_gateway", "discord_hydration"}
        assert reads
        assert ("raw", n.roles["source-runtime"]) in roles_seen
        assert ("evidence", n.roles["identity-repair-redrive"]) in roles_seen
        assert ("evidence", n.roles["evidence-coordinator"]) in roles_seen
        assert roles_seen <= {
            ("raw", n.roles["source-runtime"]),
            ("evidence", n.roles["identity-repair-redrive"]),
            ("evidence", n.roles["evidence-coordinator"]),
        }
        owner.close(now=NOW + timedelta(seconds=live_start + 1))
