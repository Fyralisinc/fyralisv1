"""Unknown old Telegram control must prove original custody before terminal no-op."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.source_activation_telegram import TelegramActivationBindingProviderV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.app.telegram_current import (
    load_current_telegram_configuration_v2,
    load_current_telegram_native_chat_authority_v2,
)
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable
from fyralis.foundation import FrozenClock
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.app.test_source_onboarding_telegram_runtime import _config
from tests.app.test_telegram_current import _installation, _lifecycle, _save
from tests.app.test_telegram_managed_native import NOW
from tests.app.test_telegram_normalized_retirement_postgres import (
    _compose_telegram_evidence_factory,
)
from tests.connectors.test_telegram_governed import ScriptedProcess
from tests.connectors.test_telegram_normalization import _bundle, _provider
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_unknown_pending_telegram_control_retires_without_heads_and_same_consumer_advances(
    tmp_path, monkeypatch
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
            role(n) for n in ("source-runtime", "identity-repair-redrive", "evidence-coordinator")
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=initial.tenant_id)

        def current():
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

        class Reader:
            def __init__(self):
                self.reads = 0
                self.fail_reads = False

            def read(self, key):
                if self.fail_reads:
                    raise AssertionError("completed control must not refetch custody")
                self.reads += 1
                return objects.read(key)

        reader = Reader()
        captured = _compose_telegram_evidence_factory(
            config, initial, dsn, roles, passwords, clock, reader, tmp_path, monkeypatch
        )
        caps = captured["capabilities"]
        handlers = captured["control_handlers"]
        binding = TelegramActivationBindingProviderV1(
            state=PostgresAcquisitionState(source),
            load_enabled=current,
            load_lifecycle=lambda a: store.load(
                connector_installation_id=a.connector_installation_id,
                installation_generation=a.installation_generation,
            ),
            transport=process,
            session_reference=config.session_secret_reference.secret_id,
            objects=objects,
            broker=broker,
            owner_id="pending-control-retirement",
            now=clock.now,
        )
        raw_index = normalized_offset = 0

        def capture(events=None):
            nonlocal raw_index, normalized_offset
            if events is None:
                provider = _provider()
                provider["messages"] = [m for m in provider["messages"] if m["id"] == 7002]
            else:
                provider = dict(
                    messages=[],
                    events=events,
                    native_responses=[],
                    schema_version="telegram-selected-native-page-v2",
                    transport_sequence="retirement-control:1",
                )
            bundle = json.loads(
                _bundle(configuration=current(), provider=provider, method="update_batch")
            )
            response = json.loads(base64.b64decode(bundle["process_response_base64"]))
            if events is not None:
                response["item_count"] = len(events)
            process.responses.append(json.dumps(response).encode())
            assert binding()[0].runner.worker.process_one(now=clock.now()) is not None
            result = []
            for wire in broker.messages[raw_index:]:
                message = deserialize_raw_capture_message_v3(wire)
                normalized = InMemoryNormalizationBroker()
                consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name=message.stream_name, partition=0, offset=raw_index, message=wire
                    )
                )
                assert (
                    RawNormalizerWorker(
                        consumer=consumer,
                        objects=objects,
                        broker=normalized,
                        registry=caps.raw_normalizers(),
                    ).process_one()
                    is not None
                )
                for output in normalized.messages:
                    result.append(
                        RawDeliveryV1(
                            stream_name=output.stream_name,
                            partition=0,
                            offset=normalized_offset,
                            message=output.payload,
                        )
                    )
                    normalized_offset += 1
                raw_index += 1
            return result

        def worker(consumer):
            return EvidenceCoordinatorWorker(
                consumer=consumer,
                registry=caps.evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(evidence, clock=clock.now),
                cluster_id="telegram-retirement",
                control_handlers=handlers,
            )

        def consume(deliveries):
            for delivery in deliveries:
                sink = _EvidenceConsumer(delivery)
                assert worker(sink).process_one().outcome in {
                    "CONTROL_COMPLETE",
                    "EVIDENCE_STORED_PENDING_GROUNDING",
                }
                assert sink.commits

        def ready():
            assert (
                ManagedSourcePreThinkWorker(
                    authority,
                    tenant_id=initial.tenant_id,
                    source_instance_id=initial.source_instance_id,
                    connector_installation_id=initial.connector_installation_id,
                    source_type="telegram",
                    clock=clock,
                    load_chat_authority=current_chat,
                ).process_one()["ready"]
                == 1
            )

        consume(capture())
        ready()
        clock._instant += timedelta(seconds=10)
        old = capture(
            [
                dict(
                    chat_id=-100103,
                    dimension="state",
                    lifecycle_state="closed",
                    related_chat_id=None,
                    resource_id=6900,
                    resource_kind="topic",
                )
            ]
        )
        assert len(old) == 1 and old[0].stream_name == "fyralis.v1.control.telegram"
        with evidence() as c:
            assert (
                c.execute(
                    "SELECT 1 FROM ingestion.pipeline_delivery_receipts "
                    "WHERE payload_digest=%s AND outcome='CONTROL_COMPLETE'",
                    (hashlib.sha256(old[0].message).hexdigest(),),
                ).fetchone()
                is None
            )
        lifecycle = store.load(
            connector_installation_id=initial.connector_installation_id, installation_generation=3
        )
        lifecycle.disconnect(installation_generation=3)
        store.start_successor(
            connector_installation_id=initial.connector_installation_id, predecessor_generation=3
        )
        lifecycle = activate(initial.model_copy(update={"installation_generation": 4}))
        clock._instant += timedelta(seconds=10)
        consume(capture())
        ready()
        clock._instant += timedelta(seconds=10)
        fresh = capture(
            [
                dict(
                    chat_id=-100103,
                    dimension="existence",
                    lifecycle_state="deleted",
                    related_chat_id=None,
                    resource_id=7002,
                    resource_kind="message",
                )
            ]
        )
        assert len(fresh) == 1

        class Retained:
            def __init__(self):
                self.deliveries = [old[0], fresh[0]]
                self.position = 0
                self.commits = []
                self.fail_ack = False

            def poll(self):
                return (
                    self.deliveries[self.position] if self.position < len(self.deliveries) else None
                )

            def commit_durable(self, receipt):
                if self.fail_ack:
                    self.fail_ack = False
                    raise KafkaTransportUnavailable("synthetic terminal control ACK lost")
                self.commits.append(receipt)
                self.position += 1

        consumer = Retained()
        retained_worker = worker(consumer)
        calls = len(process.requests)

        def heads():
            with authority() as c:
                return [
                    c.execute(
                        "SELECT to_jsonb(h) FROM ingestion."
                        + table
                        + " h WHERE tenant_id=%s AND source_instance_id=%s "
                        "ORDER BY to_jsonb(h)::text",
                        (initial.tenant_id, initial.source_instance_id),
                    ).fetchall()
                    for table in (
                        "scope_authorization_heads",
                        "item_lifecycle_heads",
                        "primary_lifecycle_heads",
                    )
                ]

        before = heads()
        from fyralis.connectors.telegram.managed import TelegramManagedControlV2

        parsed = TelegramManagedControlV2.model_validate_json(old[0].message, strict=True)
        forged = parsed.model_copy(
            update={
                "mutations": (
                    parsed.mutations[0].model_copy(update={"lifecycle_state": "deleted"}),
                )
            }
        )
        consumer.deliveries[0] = old[0].model_copy(
            update={"message": forged.model_dump_json().encode()}
        )
        with pytest.raises(PermissionError, match="original"):
            retained_worker.process_one()
        assert consumer.position == 0 and not consumer.commits and heads() == before
        consumer.deliveries[0] = old[0]
        consumer.fail_ack = True
        with pytest.raises(KafkaTransportUnavailable):
            retained_worker.process_one()
        assert consumer.position == 0 and heads() == before
        with evidence() as c:
            assert c.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts "
                "WHERE payload_digest=%s AND outcome='CONTROL_COMPLETE'",
                (hashlib.sha256(old[0].message).hexdigest(),),
            ).fetchone() == (1,)
        reads_after_terminal = reader.reads
        reader.fail_reads = True
        result = retained_worker.process_one()
        assert reader.reads == reads_after_terminal
        assert result.outcome == "CONTROL_COMPLETE" and consumer.position == 1
        assert heads() == before
        assert (
            retained_worker.process_one().outcome == "CONTROL_COMPLETE" and consumer.position == 2
        )
        assert len(process.requests) == calls
        with authority() as c:
            assert c.execute(
                "SELECT lifecycle_state FROM ingestion.item_lifecycle_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall() == [("deleted",)]
