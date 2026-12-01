"""Exact nonowner Telegram raw/native canonical/current/READY provider-free gate."""

from __future__ import annotations

import base64
import json
from dataclasses import replace
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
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
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.connectors.telegram.managed import (
    TelegramManagedRawNormalizerV2,
    telegram_managed_custody_compartment_v2,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import IngestionCoordinator, deserialize_normalized_envelope
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.app.test_source_onboarding_telegram_runtime import _config
from tests.app.test_telegram_current import _installation, _lifecycle, _save
from tests.app.test_telegram_managed_native import NOW, VERSIONS
from tests.connectors.test_telegram_governed import ScriptedProcess
from tests.connectors.test_telegram_normalization import _bundle, _provider
from tests.deployment.test_database_access_postgres import _disposable_database


def _exercise_telegram_native_boundary(
    tmp_path, monkeypatch, *, retired_raw=False, update_recovery_hook=None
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
                with c.transaction():
                    assert c.execute("SELECT current_user").fetchone() == (roles[name],)
                assert c.info.transaction_status.name == "IDLE"
                return c

            return connect

        source, authority, evidence = (
            role(name)
            for name in (
                "source-runtime",
                "identity-repair-redrive",
                "evidence-coordinator",
            )
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=initial.tenant_id)
        reader, ledger = (
            EvidenceLedger(authority, clock=clock),
            EvidenceLedger(evidence, clock=clock),
        )
        publication = EvidenceLedger(role("assimilation"), clock=clock)
        descriptor = reader.register_source(
            SourceDescriptor(
                tenant_id=initial.tenant_id,
                source_instance_id=initial.source_instance_id,
                source_type="telegram",
                descriptor_version=1,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                semantic_role="selected native Telegram dialog",
                authority_notes="exact reviewed account/dialog/session",
                freshness_notes="provider-free original native process custody",
            )
        )

        def current_config():
            return load_current_telegram_configuration_v2(
                config, store=store, tenant_id=initial.tenant_id
            )

        def load_chat():
            return load_current_telegram_native_chat_authority_v2(
                config, store=store, tenant_id=initial.tenant_id
            )

        def current_chat():
            return current_managed_chat_authority_v2(authority, load_chat)

        projector = ManagedNativeChatAuthorizationProjectorV2(authority, load_chat)
        process, objects, broker = ScriptedProcess(), InMemoryRawObjectStore(), InMemoryRawBroker()
        provider = _provider()
        provider["messages"] = [item for item in provider["messages"] if item["id"] == 7002]
        wires = []
        control_wires = []
        raw_index = 0
        normalized_offset = 0

        def activate(installation):
            _save(config, installation)
            lifecycle = _lifecycle(config, installation, commit_transition=store.commit_transition)
            return lifecycle

        lifecycle = activate(initial)
        raw_factory_caps = None
        if retired_raw:
            from psycopg.conninfo import make_conninfo

            from fyralis.app import source_raw_normalizer_runtime_environment as raw_factory
            from fyralis.app.commands import RuntimeRole
            from fyralis.app.settings import load_role_settings
            from fyralis.app.source_onboarding_runtime import SourceOnboardingRuntimeConfigV1
            from fyralis.app.worker import RoleProcess

            configured = SourceOnboardingRuntimeConfigV1(
                tenant_id=initial.tenant_id, origin="https://fyralis.example", telegram=config
            )
            monkeypatch.setattr(
                raw_factory, "load_source_onboarding_runtime_config_v1", lambda _: configured
            )
            observed = {}

            def compose_raw(environment, **kwargs):
                observed.update(kwargs)
                return RoleProcess(
                    settings=load_role_settings(RuntimeRole.RAW_NORMALIZER, environment)
                )

            monkeypatch.setattr(
                raw_factory, "compose_concrete_raw_normalizer_role_process", compose_raw
            )
            raw_factory.compose_environment_source_raw_normalizer_role_process(
                dict(
                    FYRALIS_ROLE=RuntimeRole.RAW_NORMALIZER.value,
                    FYRALIS_ROLE_ENABLED="true",
                    FYRALIS_SOURCE_INTAKE_ENABLED="true",
                    FYRALIS_THINK_ENABLED="false",
                    FYRALIS_ROUTE_RELEASE_ENABLED="false",
                    FYRALIS_RELEASE_VERSION="0.1.0",
                    FYRALIS_DATABASE_CONNECTIONS_PER_POD="1",
                    FYRALIS_SOURCE_ONBOARDING_CONFIG=str(tmp_path / "fixture.json"),
                    FYRALIS_DATABASE_URL=make_conninfo(
                        dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
                    ),
                    FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS="unused:9093",
                    FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL="SSL",
                    FYRALIS_RAW_S3_BUCKET="qualification-raw",
                    FYRALIS_RAW_S3_REGION="us-east-1",
                    FYRALIS_RAW_S3_RETENTION_CLASS="raw-30d",
                ),
                now=clock.now,
                shutdown_requested=lambda: True,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )
            raw_factory_caps = observed["capabilities"]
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
            owner_id="telegram-native-prethink",
            now=clock.now,
        )

        def capability():
            cap = native_chat_ingestion_capability(
                source="telegram",
                ingress_kinds=frozenset({"telegram_process"}),
                normalizer=lambda message, raw, delivery: TelegramManagedRawNormalizerV2(
                    current_config(), producer_versions=VERSIONS
                )(message, raw, delivery),
                authority_loader=lambda _: current_chat(),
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
                    cap.evidence_capability, authority_observer=projector.observe
                ),
            )

        def capture(events=None, control_handler=None, *, page_override=None):
            nonlocal raw_index, normalized_offset
            a = current_config()
            selected_provider = (
                provider
                if events is None
                else {
                    "messages": [],
                    "events": events,
                    "native_responses": [],
                    "schema_version": "telegram-selected-native-page-v2",
                    "transport_sequence": "managed-controls:1",
                }
            )
            if page_override is None:
                bundle = json.loads(
                    _bundle(configuration=a, provider=selected_provider, method="update_batch")
                )
                response = json.loads(base64.b64decode(bundle["process_response_base64"]))
                if events is not None:
                    response["item_count"] = len(events)
            else:
                response = json.loads(page_override.raw_response)
            process.responses.append(json.dumps(response).encode())
            active = binding()[0]
            assert active.runner.worker.process_one(now=clock.now()) is not None
            caps = StaticIngestionCapabilitiesV1((capability(),))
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
                RawNormalizerWorker(
                    consumer=consumer,
                    objects=objects,
                    broker=normalized,
                    registry=(raw_factory_caps or caps).raw_normalizers(),
                ).process_one()
                assert consumer.commits
                for output in normalized.messages:
                    if output.kind.value == "control":
                        control_wires.append(output.payload)
                    sink = _EvidenceConsumer(
                        RawDeliveryV1(
                            stream_name=output.stream_name,
                            partition=0,
                            offset=normalized_offset,
                            message=output.payload,
                        )
                    )
                    outcome = EvidenceCoordinatorWorker(
                        consumer=sink,
                        registry=caps.evidence_capabilities(),
                        non_evidence_store=PostgresPipelineDeliveryStore(evidence, clock=clock.now),
                        cluster_id="telegram-native-prethink",
                        control_handlers={}
                        if control_handler is None
                        else {"telegram": control_handler},
                    ).process_one()
                    assert outcome.outcome == (
                        "CONTROL_COMPLETE"
                        if output.kind.value == "control"
                        else "EVIDENCE_STORED_PENDING_GROUNDING"
                    ), outcome
                    assert sink.commits
                    wires.append(output.payload)
                    normalized_offset += 1
                raw_index += 1

        def ready(expected):
            result = ManagedSourcePreThinkWorker(
                authority,
                tenant_id=initial.tenant_id,
                source_instance_id=initial.source_instance_id,
                connector_installation_id=initial.connector_installation_id,
                source_type="telegram",
                clock=clock,
                load_chat_authority=load_chat,
            ).process_one()
            assert result["ready"] == expected, result

        principal = PrincipalContext(
            tenant_id=initial.tenant_id,
            principal_id=PrincipalId("telegram-ingestion"),
            compartments=frozenset({telegram_managed_custody_compartment_v2(initial, -100103)}),
            policy_version=1,
        )
        capture()
        ready(1)
        with evidence() as c:
            original = c.execute(
                "SELECT evidence_id,stable_payload_digest,revision_order FROM "
                "evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall()
            route = c.execute(
                "SELECT route_event_id FROM ingestion.grounding_readiness_work WHERE "
                "tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone()[0]
        assert len(original) == 1
        evidence_id = original[0][0]

        def reads(allowed):
            assert (reader.get(initial.tenant_id, evidence_id, principal) is not None) is allowed
            assert bool(reader.get_many(initial.tenant_id, (evidence_id,), principal)) is allowed
            assert bool(reader.visible_ids(initial.tenant_id, (evidence_id,), principal)) is allowed
            assert (
                AuthorizationCoordinator(authority, clock=clock).route_is_currently_authorized(
                    tenant_id=initial.tenant_id, route_event_id=route, principal=principal
                )
                is allowed
            )
            if not allowed:
                assert (
                    publication.claim_outbox(
                        initial.tenant_id, "denied", 1, clock.now() + timedelta(minutes=1)
                    )
                    == ()
                )
                assert (
                    publication.claim_outbox_events(
                        initial.tenant_id, (route,), "denied", clock.now() + timedelta(minutes=1)
                    )
                    == ()
                )

        reads(True)
        claimed = publication.claim_outbox(
            initial.tenant_id,
            "telegram-native-authorized",
            1,
            clock.now() + timedelta(minutes=1),
        )
        assert len(claimed) == 1 and str(claimed[0].evidence_id) == str(evidence_id)
        publication.release_outbox_batch(
            initial.tenant_id,
            tuple(item.event_id for item in claimed),
            "telegram-native-authorized",
        )
        assert (
            reader.get(
                initial.tenant_id,
                evidence_id,
                PrincipalContext(
                    tenant_id=initial.tenant_id,
                    principal_id=initial.account_owner_principal_id,
                    policy_version=1,
                ),
            )
            is None
        )
        if update_recovery_hook is not None:
            update_recovery_hook(
                capture=capture,
                provider=provider,
                ready=ready,
                clock=clock,
                configuration=current_config(),
                authority=authority,
                evidence=evidence,
                reader=reader,
                publication=publication,
                principal=principal,
                load_chat=load_chat,
                control_wires=control_wires,
            )
            return
        if retired_raw:
            lifecycle.disconnect(installation_generation=3)
            store.start_successor(
                connector_installation_id=initial.connector_installation_id,
                predecessor_generation=3,
            )
            lifecycle = activate(_installation(config, 4))
            clock._instant += timedelta(seconds=10)
            capture()
            ready(1)
            reads(True)
            from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

            class Retained:
                def __init__(self):
                    self.deliveries = [
                        RawDeliveryV1(
                            stream_name="fyralis.v1.raw.telegram",
                            partition=0,
                            offset=index,
                            message=broker.messages[index],
                        )
                        for index in (0, len(broker.messages) - 1)
                    ]
                    self.position = 0
                    self.commits = []
                    self.fail_ack = True

                def poll(self):
                    return (
                        self.deliveries[self.position]
                        if self.position < len(self.deliveries)
                        else None
                    )

                def commit(self, receipt):
                    if self.fail_ack:
                        self.fail_ack = False
                        raise KafkaTransportUnavailable("synthetic lost ACK after durable raw DLQ")
                    assert receipt.raw_offset == self.deliveries[self.position].offset
                    self.commits.append(receipt)
                    self.position += 1

            retained = Retained()
            normalized = InMemoryNormalizationBroker()
            raw_worker = RawNormalizerWorker(
                consumer=retained,
                objects=objects,
                broker=normalized,
                registry=raw_factory_caps.raw_normalizers(),
            )
            before_objects = dict(objects._objects)
            before_provider_calls = len(process.requests)
            with pytest.raises(KafkaTransportUnavailable):
                raw_worker.process_one()
            assert retained.position == 0 and len(normalized.messages) == 1
            assert normalized.messages[0].kind.value == "dlq"
            raw_worker.process_one()
            assert retained.position == 1 and len(normalized.messages) == 1
            raw_worker.process_one()
            assert retained.position == 2 and len(normalized.messages) == 2
            output = normalized.messages[-1]
            assert output.kind.value == "normalized_envelope"
            sink = _EvidenceConsumer(
                RawDeliveryV1(
                    stream_name=output.stream_name,
                    partition=0,
                    offset=normalized_offset,
                    message=output.payload,
                )
            )
            result = EvidenceCoordinatorWorker(
                consumer=sink,
                registry=StaticIngestionCapabilitiesV1((capability(),)).evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(evidence, clock=clock.now),
                cluster_id="telegram-native-prethink",
            ).process_one()
            assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING" and sink.commits
            normalized_offset += 1
            ready(1)
            reads(True)
            retained.deliveries.append(retained.deliveries[-1])
            count = len(normalized.messages)
            lifecycle.pause(installation_generation=4)
            with pytest.raises(PermissionError):
                raw_worker.process_one()
            assert retained.position == 2 and len(normalized.messages) == count
            lifecycle.resume_to_ready(installation_generation=4)
            lifecycle.activate(installation_generation=4)

            def unavailable(*args, **kwargs):
                raise psycopg.OperationalError("synthetic current authority backend unavailable")

            with monkeypatch.context() as patch:
                patch.setattr(raw_factory, "load_current_telegram_configuration_v2", unavailable)
                with pytest.raises(psycopg.OperationalError):
                    raw_worker.process_one()
            assert retained.position == 2 and len(normalized.messages) == count
            raw_worker.process_one()
            assert retained.position == 3
            assert objects._objects == before_objects
            assert len(process.requests) == before_provider_calls
            reads(True)
            return

        lifecycle.pause(installation_generation=3)
        reads(False)
        assert load_chat() is None
        lifecycle.resume_to_ready(installation_generation=3)
        reads(False)
        lifecycle.activate(installation_generation=3)
        reads(True)
        from fyralis.app.telegram_managed_lifecycle import TelegramManagedLifecycleControlHandlerV2

        handler = TelegramManagedLifecycleControlHandlerV2(
            authority, load_chat, journal_connect=evidence
        )
        clock._instant += timedelta(seconds=10)
        capture(
            events=[
                {
                    "chat_id": -100103,
                    "dimension": "state",
                    "lifecycle_state": "closed",
                    "related_chat_id": None,
                    "resource_id": 6900,
                    "resource_kind": "topic",
                }
            ],
            control_handler=handler,
        )
        retained_topic = control_wires[-1]
        reads(False)
        with authority() as c:
            previous = c.execute(
                "SELECT authority_version FROM ingestion.scope_authorization_heads WHERE "
                "tenant_id=%s AND source_instance_id=%s AND scope_kind='primary'",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone()[0]
        claim = deserialize_normalized_envelope(wires[0]).root.payload.primary_object_claim
        AuthorizationCoordinator(authority, clock=clock).record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=initial.tenant_id,
                source_instance_id=initial.source_instance_id,
                scope_kind="primary",
                reference_namespace=claim.reference_namespace,
                reference_value=claim.reference_value,
                authority_version=previous + 1,
                access_state="revoked",
                required_compartments=frozenset(),
                installation_generation=3,
            )
        )
        reads(False)
        clock._instant += timedelta(seconds=10)
        capture()
        ready(0)
        reads(False)
        with authority() as c:
            scopes = c.execute(
                "SELECT scope_kind,access_state FROM ingestion.scope_authorization_heads "
                "WHERE tenant_id=%s AND source_instance_id=%s AND scope_kind IN "
                "('primary','item') ORDER BY scope_kind",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall()
        assert scopes == [("item", "revoked"), ("primary", "revoked")]
        lifecycle.disconnect(installation_generation=3)
        store.start_successor(
            connector_installation_id=initial.connector_installation_id, predecessor_generation=3
        )
        reads(False)
        current = _installation(config, 4)
        lifecycle = activate(current)
        clock._instant += timedelta(seconds=10)
        capture()
        ready(1)
        reads(True)
        with evidence() as c:
            repeated = c.execute(
                "SELECT evidence_id,stable_payload_digest,revision_order FROM "
                "evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall()
        assert repeated == original
        with pytest.raises(ValueError, match="assertion mismatch"):
            capability().evidence_capability.authority_loader(
                deserialize_normalized_envelope(wires[0]).authority_assertion
            )

        clock._instant += timedelta(seconds=10)
        from fyralis.app.telegram_managed_lifecycle import TelegramManagedLifecycleControlHandlerV2

        handler = TelegramManagedLifecycleControlHandlerV2(
            authority, load_chat, journal_connect=evidence
        )

        retained_consumer = _EvidenceConsumer(
            RawDeliveryV1(
                stream_name="fyralis.v1.control.telegram",
                partition=0,
                offset=normalized_offset,
                message=retained_topic,
            )
        )
        retired = EvidenceCoordinatorWorker(
            consumer=retained_consumer,
            registry=StaticIngestionCapabilitiesV1((capability(),)).evidence_capabilities(),
            non_evidence_store=PostgresPipelineDeliveryStore(evidence, clock=clock.now),
            cluster_id="telegram-native-prethink",
            control_handlers={"telegram": handler},
        ).process_one()
        assert retired.outcome == "CONTROL_COMPLETE" and retained_consumer.commits
        normalized_offset += 1
        reads(True)

        def fault(payload):
            def fail(*args, **kwargs):
                raise RuntimeError("synthetic lifecycle persistence failure")

            with monkeypatch.context() as patch:
                patch.setattr(AuthorizationCoordinator, "record_item_lifecycle", fail)
                handler(payload)

        with pytest.raises(RuntimeError, match="synthetic lifecycle persistence"):
            capture(
                events=[
                    {
                        "chat_id": -100103,
                        "dimension": "existence",
                        "lifecycle_state": "deleted",
                        "related_chat_id": None,
                        "resource_id": 7002,
                        "resource_kind": "message",
                    }
                ],
                control_handler=fault,
            )
        reads(True)
        exact_control = control_wires[-1]

        def deliver_control(wire, *, succeeds, quarantined=False):
            nonlocal normalized_offset
            sink = _EvidenceConsumer(
                RawDeliveryV1(
                    stream_name="fyralis.v1.control.telegram",
                    partition=0,
                    offset=normalized_offset,
                    message=wire,
                )
            )
            worker = EvidenceCoordinatorWorker(
                consumer=sink,
                registry=StaticIngestionCapabilitiesV1((capability(),)).evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(evidence, clock=clock.now),
                cluster_id="telegram-native-prethink",
                control_handlers={"telegram": handler},
            )
            if quarantined:
                result = worker.process_one()
                assert result.outcome == "QUARANTINED" and sink.commits
                normalized_offset += 1
            elif succeeds:
                result = worker.process_one()
                assert result.outcome == "CONTROL_COMPLETE" and sink.commits
                normalized_offset += 1
            else:
                with pytest.raises((ValueError, PermissionError)):
                    worker.process_one()
                assert not sink.commits

        # Retry the original retained delivery after its persistence fault.
        deliver_control(exact_control, succeeds=True)
        reads(False)
        malformed = json.loads(exact_control)
        malformed["raw_digest"] = "0" * 64
        deliver_control(json.dumps(malformed).encode(), succeeds=False, quarantined=True)
        reads(False)
        # Explicit correction reuses exact original sealed control, without provider refetch.
        deliver_control(exact_control, succeeds=True)
        reads(False)
        with authority() as c:
            before = c.execute(
                "SELECT count(*) FROM ingestion.item_lifecycle_transitions WHERE "
                "tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone()
        deliver_control(exact_control, succeeds=True)
        with authority() as c:
            after = c.execute(
                "SELECT count(*) FROM ingestion.item_lifecycle_transitions WHERE "
                "tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone()
        assert after == before
        crossgen = json.loads(exact_control)
        crossgen["authority_assertion"]["installation_generation"] = 3
        deliver_control(json.dumps(crossgen).encode(), succeeds=False)
        foreign = json.loads(exact_control)
        foreign["mutations"][0]["chat_id"] = -42
        deliver_control(json.dumps(foreign).encode(), succeeds=False)
        reads(False)

        clock._instant += timedelta(seconds=10)
        capture(
            events=[
                {
                    "chat_id": -100103,
                    "dimension": "access",
                    "lifecycle_state": "revoked",
                    "related_chat_id": None,
                    "resource_id": -100103,
                    "resource_kind": "dialog",
                }
            ],
            control_handler=handler,
        )
        with authority() as c:
            denied_primary = c.execute(
                "SELECT access_state,authority_version FROM "
                "ingestion.scope_authorization_heads WHERE tenant_id=%s AND "
                "source_instance_id=%s AND scope_kind='primary'",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone()
        assert denied_primary[0] == "revoked"
        clock._instant += timedelta(seconds=10)
        capture(
            events=[
                {
                    "chat_id": -100103,
                    "dimension": "access",
                    "lifecycle_state": "active",
                    "related_chat_id": None,
                    "resource_id": -100103,
                    "resource_kind": "dialog",
                }
            ],
            control_handler=handler,
        )
        with authority() as c:
            still_denied = c.execute(
                "SELECT access_state,authority_version FROM "
                "ingestion.scope_authorization_heads WHERE tenant_id=%s AND "
                "source_instance_id=%s AND scope_kind='primary'",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone()
        assert still_denied == denied_primary
        reads(False)


@pytest.mark.postgres
def test_telegram_native_nonowner_current_read_ready_pause_denial_and_successor(
    tmp_path, monkeypatch
):
    _exercise_telegram_native_boundary(tmp_path, monkeypatch)
