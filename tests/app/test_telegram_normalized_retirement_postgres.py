"""Retained normalized Telegram Evidence, exact native V3 custody and same consumer."""

from __future__ import annotations

import base64
import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.managed_native_chat_authority import (
    ManagedNativeChatAuthorizationProjectorV2,
    current_managed_chat_authority_v2,
)
from fyralis.app.native_chat_ingestion_capability import native_chat_ingestion_capability
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.source_activation_telegram import TelegramActivationBindingProviderV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.app.telegram_current import (
    load_current_telegram_configuration_v2,
    load_current_telegram_native_chat_authority_v2,
)
from fyralis.app.telegram_normalized_retirement import build_retired_telegram_evidence_callback
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable
from fyralis.connectors.telegram.managed import TelegramManagedRawNormalizerV2
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock
from fyralis.ingestion import IngestionCoordinator, ProducerVersionsV1
from tests.app.test_jira_v3_ingestion_capability import _RawConsumer
from tests.app.test_source_onboarding_telegram_runtime import _config
from tests.app.test_telegram_current import _installation, _lifecycle, _save
from tests.app.test_telegram_managed_native import NOW
from tests.connectors.test_telegram_governed import ScriptedProcess
from tests.connectors.test_telegram_normalization import _bundle, _provider
from tests.deployment.test_database_access_postgres import _disposable_database

VERSIONS = ProducerVersionsV1(
    connector_version="telegram-native-v1",
    parser_version="telegram-parser-v1",
    normalizer_version="telegram-native-v2",
)


def _compose_telegram_evidence_factory(
    config, initial, dsn, roles, passwords, clock, proof_reader, tmp_path, monkeypatch
):
    from fyralis.app import source_evidence_runtime_environment as environment_factory
    from fyralis.app.commands import RuntimeRole
    from fyralis.app.settings import load_role_settings
    from fyralis.app.worker import RoleProcess

    configured = SimpleNamespace(
        tenant_id=initial.tenant_id,
        telegram=config,
        discord=None,
        github=None,
        jira=None,
        slack_notion=None,
        google_workspace=None,
        machine_sources=(),
    )
    monkeypatch.setattr(
        environment_factory,
        "load_source_onboarding_runtime_config_v1",
        lambda _: configured,
    )
    captured = {}

    def compose(environment, **values):
        captured.update(values)
        return RoleProcess(
            settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
        )

    monkeypatch.setattr(
        environment_factory, "compose_concrete_evidence_coordinator_role_process", compose
    )
    environment_factory.compose_environment_native_evidence_role_process(
        {
            "FYRALIS_ROLE": RuntimeRole.EVIDENCE_COORDINATOR.value,
            "FYRALIS_ROLE_ENABLED": "true",
            "FYRALIS_RELEASE_VERSION": "0.1.0",
            "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(tmp_path / "config.json"),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn,
                user=roles["evidence-coordinator"],
                password=passwords["evidence-coordinator"],
            ),
            "FYRALIS_AUTHORITY_DATABASE_URL": make_conninfo(
                dsn,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            ),
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
            "FYRALIS_KAFKA_CLUSTER_ID": "telegram-retirement",
        },
        clock=clock,
        shutdown_requested=lambda: True,
        idle_wait=lambda: None,
        readiness=lambda: True,
        retired_raw_reader=proof_reader,
    )
    assert captured["capabilities"].sources == ("telegram",)
    return captured


@pytest.mark.postgres
@pytest.mark.parametrize("mode", ("lost_ack", "pending"))
@pytest.mark.parametrize("composition", ("direct", "factory"))
def test_telegram_same_consumer_old_generation_corrects_and_advances(
    mode, composition, tmp_path, monkeypatch
):
    with _disposable_database() as (dsn, roles, passwords):
        config = _config(tmp_path)
        initial = _installation(config, 3)
        clock = FrozenClock(NOW)

        def role(name):
            def connect():
                c = psycopg.connect(dsn, user=roles[name], password=passwords[name])
                bind_tenant_session(c, initial.tenant_id)
                assert c.info.transaction_status.name == "IDLE"
                return c

            return connect

        source, authority, evidence = (
            role(name)
            for name in ("source-runtime", "identity-repair-redrive", "evidence-coordinator")
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=initial.tenant_id)
        ledger = EvidenceLedger(evidence, clock=clock)
        descriptor = EvidenceLedger(authority, clock=clock).register_source(
            SourceDescriptor(
                tenant_id=initial.tenant_id,
                source_instance_id=initial.source_instance_id,
                source_type="telegram",
                descriptor_version=1,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                semantic_role="selected native message",
                authority_notes="exact reviewed account/dialog/session",
                freshness_notes="provider-free process fixture",
            )
        )

        def current_config():
            return load_current_telegram_configuration_v2(
                config, store=store, tenant_id=initial.tenant_id
            )

        def current_chat():
            return load_current_telegram_native_chat_authority_v2(
                config, store=store, tenant_id=initial.tenant_id
            )

        def activate(a):
            _save(config, a)
            return _lifecycle(config, a, commit_transition=store.commit_transition)

        lifecycle = activate(initial)
        process, objects, broker = ScriptedProcess(), InMemoryRawObjectStore(), InMemoryRawBroker()

        class ProofReader:
            def __init__(self):
                self.reads = 0
                self.fail_reads = False

            def read(self, key):
                if self.fail_reads:
                    raise AssertionError("terminal journal must avoid raw refetch")
                self.reads += 1
                return objects.read(key)

        proof_reader = ProofReader()
        binding = TelegramActivationBindingProviderV1(
            state=PostgresAcquisitionState(source),
            load_enabled=current_config,
            load_lifecycle=lambda a: store.load(
                connector_installation_id=a.connector_installation_id,
                installation_generation=a.installation_generation,
            ),
            transport=process,
            session_reference=config.session_secret_reference.secret_id,
            objects=objects,
            broker=broker,
            owner_id="telegram-retirement-fixture",
            now=clock.now,
        )
        projector = ManagedNativeChatAuthorizationProjectorV2(authority, current_chat)
        factory_cap = None
        if composition == "factory":
            captured = _compose_telegram_evidence_factory(
                config, initial, dsn, roles, passwords, clock, proof_reader, tmp_path, monkeypatch
            )
            factory_cap = captured["capabilities"]._capabilities["telegram"]
            assert factory_cap.evidence_capability.retire_delivery is not None

        def capability():
            if factory_cap is not None:
                return factory_cap
            cap = native_chat_ingestion_capability(
                source="telegram",
                ingress_kinds=frozenset({"telegram_process"}),
                normalizer=lambda m, r, d: TelegramManagedRawNormalizerV2(
                    current_config(), producer_versions=VERSIONS
                )(m, r, d),
                authority_loader=lambda _: current_managed_chat_authority_v2(
                    authority, current_chat
                ),
                accepted_normalizer_version="telegram-native-v2",
                descriptor_loader=lambda _: descriptor,
                coordinator=IngestionCoordinator(
                    evidence,
                    ledger,
                    clock=clock.now,
                    accepted_normalizer_version="telegram-native-v2",
                    source_grounding_policy_version="telegram-dialog-v2",
                ),
                authorization=AuthorizationCoordinator(authority, clock=clock),
            )
            return replace(
                cap,
                evidence_capability=replace(
                    cap.evidence_capability,
                    authority_observer=projector.observe,
                    retire_delivery=build_retired_telegram_evidence_callback(
                        config,
                        tenant_id=initial.tenant_id,
                        connect=evidence,
                        authority_connect=authority,
                        reader=proof_reader,
                        cluster_id="telegram-retirement",
                    ),
                ),
            )

        raw_index = 0
        normalized_offset = 0

        def capture():
            nonlocal raw_index, normalized_offset
            provider = _provider()
            provider["messages"] = [m for m in provider["messages"] if m["id"] == 7002]
            bundle = json.loads(
                _bundle(configuration=current_config(), provider=provider, method="update_batch")
            )
            process.responses.append(base64.b64decode(bundle["process_response_base64"]))
            assert binding()[0].runner.worker.process_one(now=clock.now()) is not None
            outputs = []
            for raw_wire in broker.messages[raw_index:]:
                message = deserialize_raw_capture_message_v3(raw_wire)
                normalized = InMemoryNormalizationBroker()
                consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name=message.stream_name,
                        partition=0,
                        offset=raw_index,
                        message=raw_wire,
                    )
                )
                assert (
                    RawNormalizerWorker(
                        consumer=consumer,
                        objects=objects,
                        broker=normalized,
                        registry=StaticIngestionCapabilitiesV1((capability(),)).raw_normalizers(),
                    ).process_one()
                    is not None
                )
                for output in normalized.messages:
                    if output.kind.value == "normalized_envelope":
                        outputs.append(
                            RawDeliveryV1(
                                stream_name=output.stream_name,
                                partition=0,
                                offset=normalized_offset,
                                message=output.payload,
                            )
                        )
                        normalized_offset += 1
                raw_index += 1
            assert len(outputs) == 1
            return outputs[0]

        original = capture()

        class RetainedConsumer:
            def __init__(self):
                self.deliveries = [original]
                self.position = 0
                self.fail_ack = mode == "lost_ack"
                self.commits = []

            def poll(self):
                return (
                    self.deliveries[self.position] if self.position < len(self.deliveries) else None
                )

            def commit_durable(self, receipt):
                if self.fail_ack:
                    self.fail_ack = False
                    raise KafkaTransportUnavailable(
                        "synthetic lost ACK after durable native outcome"
                    )
                assert receipt.offset == self.deliveries[self.position].offset
                self.commits.append(receipt)
                self.position += 1

        consumer = RetainedConsumer()
        worker = EvidenceCoordinatorWorker(
            consumer=consumer,
            registry=StaticIngestionCapabilitiesV1((capability(),)).evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(evidence, clock=clock.now),
            cluster_id="telegram-retirement",
        )
        if mode == "lost_ack":
            with pytest.raises(KafkaTransportUnavailable):
                worker.process_one()
        assert consumer.position == 0 and not consumer.commits
        lifecycle = store.load(
            connector_installation_id=initial.connector_installation_id, installation_generation=3
        )
        lifecycle.disconnect(installation_generation=3)
        store.start_successor(
            connector_installation_id=initial.connector_installation_id, predecessor_generation=3
        )
        lifecycle = activate(initial.model_copy(update={"installation_generation": 4}))
        clock._instant += timedelta(seconds=10)
        consumer.deliveries.append(capture())
        calls = len(process.requests)
        from fyralis.ingestion import (
            NormalizedEnvelopeV1,
            deserialize_normalized_envelope,
            serialize_normalized_envelope_v1,
        )

        old_envelope = deserialize_normalized_envelope(original.message)
        forged = NormalizedEnvelopeV1(
            old_envelope.root.model_copy(
                update={
                    "payload": old_envelope.root.payload.model_copy(
                        update={"content": "forged native Telegram body"}
                    )
                }
            )
        )
        consumer.deliveries[0] = original.model_copy(
            update={"message": serialize_normalized_envelope_v1(forged)}
        )
        with pytest.raises(PermissionError, match="original"):
            worker.process_one()
        assert consumer.position == 0 and not consumer.commits
        consumer.deliveries[0] = original
        if composition == "factory":
            consumer.fail_ack = True
            with pytest.raises(KafkaTransportUnavailable):
                worker.process_one()
            assert consumer.position == 0
            reads_after_terminal = proof_reader.reads
            proof_reader.fail_reads = True
        result = worker.process_one()
        if composition == "factory":
            assert proof_reader.reads == reads_after_terminal
        assert (
            result.outcome == "QUARANTINED"
            and result.reason == "retired_native_evidence_generation"
        )
        assert worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        assert (
            consumer.position == 2 and len(consumer.commits) == 2 and len(process.requests) == calls
        )
        result = ManagedSourcePreThinkWorker(
            authority,
            tenant_id=initial.tenant_id,
            source_instance_id=initial.source_instance_id,
            connector_installation_id=initial.connector_installation_id,
            source_type="telegram",
            clock=clock,
            load_chat_authority=current_chat,
        ).process_one()
        assert result["ready"] == 1
        with evidence() as c:
            assert c.execute(
                "SELECT count(*) FROM evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone() == (1,)
