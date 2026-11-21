"""Discord actual REST and native-role raw/canonical/current READY boundary."""

import hashlib
import json
from datetime import timedelta

import psycopg
import pytest
from psycopg.pq import TransactionStatus

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_sourceauthority import (
    confirm_discord_selection_projection_v1,
    load_current_discord_selection_v1,
    resolve_discord_selection_credential_v1,
)
from fyralis.app.evidence_coordinator import (
    EvidenceCapabilityRegistrationV1,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import (
    IngestionSourceCapabilityV1,
    StaticIngestionCapabilitiesV1,
)
from fyralis.app.managed_native_chat_authority import (
    ManagedNativeChatAuthorizationProjectorV2,
    current_managed_chat_authority_v2,
)
from fyralis.app.raw_normalizer import RawNormalizerRegistrationV1, RawNormalizerWorker
from fyralis.app.source_activation_discord import (
    DISCORD_MANAGED_PRODUCER_VERSIONS,
    DiscordGovernedRestWorkerV1,
    PersistedDiscordRestRawNormalizerV1,
    discord_acquisition_installation_v1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_discord_runtime import (
    compose_discord_source_onboarding_runtime_v1,
)
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.connectors.discord import DiscordOnboardingRestClientV1
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    AcquisitionResourceV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import IngestionCoordinator
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.app.test_source_onboarding_discord_runtime import (
    ENGINEERING,
    GUILD,
    ORIGIN,
    _config,
    _discovery_responses,
    _identity_responses,
    _message,
    _post,
    _project_token,
)
from tests.connectors.test_chat_native_transport import NOW
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def _exercise_discord_native_boundary(
    tmp_path, monkeypatch=None, retained_mode=None, retired_raw=False
):
    with _disposable_database() as (dsn, roles, passwords):

        def connection(role):
            def connect():
                value = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                assert value.info.transaction_status is TransactionStatus.IDLE
                bind_tenant_session(value, "tenant-atlas")
                assert value.info.transaction_status is TransactionStatus.IDLE
                return value

            return connect

        source = connection("source-runtime")
        canonical = connection("evidence-coordinator")
        authority = connection("identity-repair-redrive")
        for role in ("source-runtime", "evidence-coordinator", "identity-repair-redrive"):
            with connection(role)() as c:
                assert c.execute("SELECT current_user").fetchone() == (roles[role],)
        store = PostgresSourceConnectionStoreV1(source, tenant_id="tenant-atlas")
        state = PostgresAcquisitionState(source)
        raw = json.dumps([_message(timestamp=(NOW - timedelta(hours=1)).isoformat())]).encode()
        body = (200, {"Content-Type": "application/json"}, raw)
        responses = (
            _discovery_responses() + _identity_responses() + _identity_responses() + [body, body]
        ) * 2
        with mock_source(responses) as (base_url, requests):
            config = _config(tmp_path, base_url)
            runtime = compose_discord_source_onboarding_runtime_v1(
                config,
                tenant_id="tenant-atlas",
                origin=ORIGIN,
                store=store,
                patch_secret=_project_token(config.secret_mount_root),
            )
            app = runtime.mounted_app
            assert _post(app, "/connect", "csrf", bot_token="exact-reviewed-token").status == 303
            assert _post(app, "/guild", "csrf", guild_id=GUILD).status == 303
            assert _post(app, "/selection", "csrf", channel_id=[ENGINEERING]).status == 303
            assert _post(app, "/canary", "csrf").status == 303
            assert _post(app, "/ready", "csrf").status == 303
            assert _post(app, "/activate", "csrf").status == 303

            def current():
                return load_current_discord_selection_v1(
                    config, store=store, tenant_id="tenant-atlas"
                )

            selected = current()
            assert selected is not None

            def trusted():
                value = current()
                return None if value is None else value.trusted_authority()

            def confirm(value):
                confirm_discord_selection_projection_v1(
                    config, value, store=store, tenant_id="tenant-atlas"
                )

            def client(value, budget):
                return DiscordOnboardingRestClientV1(
                    resolve_discord_selection_credential_v1(
                        config, value, store=store, tenant_id="tenant-atlas"
                    ),
                    base_url=base_url,
                    request_budget=budget,
                    limits=config.http_limits,
                )

            objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
            # Factory mode is the new reviewed Gateway generation policy. The public
            # standalone REST component keeps its original one-slot default.
            managed_leases = 2 if monkeypatch is not None else 1
            installation = discord_acquisition_installation_v1(
                selected,
                credential_reference="secret://kubernetes/fyralis/discord-bot/bot-token",
                maximum_concurrent_leases=managed_leases,
            )
            state.register_installation(installation, now=NOW)
            resource = AcquisitionResourceV1(
                tenant_id=installation.tenant_id,
                source_instance_id=installation.source_instance_id,
                connector_installation_id=installation.connector_installation_id,
                installation_generation=installation.installation_generation,
                resource_id=ENGINEERING,
                lane=AcquisitionLaneV1.BACKFILL,
                range_start=NOW - timedelta(days=1),
                range_end=NOW,
            )
            state.register_resource(resource, now=NOW)
            worker = DiscordGovernedRestWorkerV1(
                state=state,
                selection=selected,
                load_current=current,
                credential_reference=installation.credential_reference,
                new_client=client,
                objects=objects,
                reader=objects,
                broker=raw_broker,
                owner_id="discord-native-ready",
                confirm_projection=confirm,
                maximum_concurrent_leases=managed_leases,
            )
            capture = worker.process_one(now=NOW)
            assert capture is not None and len(raw_broker.messages) == 1
            clock = FrozenClock(NOW + timedelta(minutes=2))
            ledger = EvidenceLedger(canonical, clock=clock)
            reader = EvidenceLedger(authority, clock=clock)
            descriptor = reader.register_source(
                SourceDescriptor(
                    tenant_id=selected.authority.tenant_id,
                    source_instance_id=selected.authority.source_instance_id,
                    source_type="discord",
                    descriptor_version=1,
                    revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                    semantic_role="selected channel message",
                    authority_notes="actual managed native source approval",
                    freshness_notes="bounded REST window",
                )
            )
            coordinator = IngestionCoordinator(
                canonical, ledger, clock=clock.now, accepted_normalizer_version="discord-native-v2"
            )
            projector = ManagedNativeChatAuthorizationProjectorV2(authority, trusted)
            capability = IngestionSourceCapabilityV1(
                source="discord",
                raw_normalizer=RawNormalizerRegistrationV1(
                    source="discord",
                    ingress_kinds=frozenset({"discord_rest"}),
                    normalizer=PersistedDiscordRestRawNormalizerV1(
                        state=state,
                        load_current=current,
                        producer_versions=DISCORD_MANAGED_PRODUCER_VERSIONS,
                        credential_reference=installation.credential_reference,
                        maximum_concurrent_leases=managed_leases,
                    ),
                ),
                evidence_capability=EvidenceCapabilityRegistrationV1(
                    source="discord",
                    accepted_normalizer_version="discord-native-v2",
                    authority_loader=lambda _: current_managed_chat_authority_v2(
                        authority, trusted
                    ),
                    descriptor_loader=lambda _: descriptor,
                    coordinator=lambda delivery, grant, active_descriptor: (
                        coordinator.coordinate_native_chat_v1(
                            delivery, authority=grant, active_descriptor=active_descriptor
                        )
                    ),
                    authority_observer=projector.observe,
                ),
            )
            caps = StaticIngestionCapabilitiesV1((capability,))
            raw_caps = caps
            if retained_mode is not None or retired_raw:
                from types import SimpleNamespace

                from psycopg.conninfo import make_conninfo

                from fyralis.app import source_evidence_runtime_environment as factory
                from fyralis.app.commands import RuntimeRole
                from fyralis.app.settings import load_role_settings
                from fyralis.app.worker import RoleProcess

                configured = SimpleNamespace(
                    tenant_id="tenant-atlas",
                    github=None,
                    jira=None,
                    slack_notion=None,
                    discord=config,
                    telegram=None,
                    machine_sources=(),
                    google_workspace=None,
                )
                monkeypatch.setattr(
                    factory, "load_source_onboarding_runtime_config_v1", lambda _: configured
                )
                captured = {}

                def compose(environment, **values):
                    captured.update(values)
                    return RoleProcess(
                        settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
                    )

                monkeypatch.setattr(
                    factory, "compose_concrete_evidence_coordinator_role_process", compose
                )
                factory.compose_environment_native_evidence_role_process(
                    dict(
                        FYRALIS_ROLE=RuntimeRole.EVIDENCE_COORDINATOR.value,
                        FYRALIS_ROLE_ENABLED="true",
                        FYRALIS_SOURCE_INTAKE_ENABLED="true",
                        FYRALIS_THINK_ENABLED="false",
                        FYRALIS_ROUTE_RELEASE_ENABLED="false",
                        FYRALIS_RELEASE_VERSION="0.1.0",
                        FYRALIS_DATABASE_CONNECTIONS_PER_POD="1",
                        FYRALIS_SOURCE_ONBOARDING_CONFIG=str(tmp_path / "fixture.json"),
                        FYRALIS_DATABASE_URL=make_conninfo(
                            dsn,
                            user=roles["evidence-coordinator"],
                            password=passwords["evidence-coordinator"],
                        ),
                        FYRALIS_AUTHORITY_DATABASE_URL=make_conninfo(
                            dsn,
                            user=roles["identity-repair-redrive"],
                            password=passwords["identity-repair-redrive"],
                        ),
                        FYRALIS_KAFKA_CLUSTER_ID="discord-native-ready",
                        FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS="unused:9093",
                        FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL="SSL",
                    ),
                    clock=clock,
                    shutdown_requested=lambda: True,
                    idle_wait=lambda: None,
                    readiness=lambda: True,
                    retired_raw_reader=objects,
                )
                caps = captured["capabilities"]
                from fyralis.app import source_raw_normalizer_runtime_environment as raw_factory

                monkeypatch.setattr(
                    raw_factory, "load_source_onboarding_runtime_config_v1", lambda _: configured
                )
                captured_raw = {}

                def compose_raw(environment, **values):
                    captured_raw.update(values)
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
                raw_caps = captured_raw["capabilities"]

            normalized_broker = InMemoryNormalizationBroker()
            raw_consumer = _RawConsumer(
                RawDeliveryV1(
                    stream_name="fyralis.v1.raw.discord",
                    partition=0,
                    offset=0,
                    message=raw_broker.messages[0],
                )
            )
            assert (
                RawNormalizerWorker(
                    consumer=raw_consumer,
                    objects=objects,
                    broker=normalized_broker,
                    registry=raw_caps.raw_normalizers(),
                ).process_one()
                is not None
            )
            assert len(raw_consumer.commits) == 1 and len(normalized_broker.messages) == 1
            output = normalized_broker.messages[0]
            assert output.stream_name == "fyralis.v1.normalized.discord"
            if retained_mode is not None or retired_raw:
                from fyralis.connectors.runtime import deserialize_raw_capture_message

                original_raw = RawDeliveryV1(
                    stream_name="fyralis.v1.raw.discord",
                    partition=0,
                    offset=0,
                    message=raw_broker.messages[0],
                )
                message = deserialize_raw_capture_message(original_raw.message)
                proof = (
                    caps.raw_normalizers()
                    .resolve(original_raw)
                    .normalizer(message, objects.read(message.object_key), original_raw)
                )
                assert len(proof) == 1 and proof[0].payload == output.payload

            first_delivery = RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=0, message=output.payload
            )

            class RetainedConsumer:
                def __init__(self):
                    self.deliveries = [first_delivery]
                    self.position = 0
                    self.fail_ack = retained_mode == "lost_ack"
                    self.commits = []

                def poll(self):
                    return (
                        self.deliveries[self.position]
                        if self.position < len(self.deliveries)
                        else None
                    )

                def commit_durable(self, receipt):
                    if self.fail_ack:
                        self.fail_ack = False
                        from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

                        raise KafkaTransportUnavailable("synthetic lost ACK after durable outcome")
                    assert receipt.offset == self.deliveries[self.position].offset
                    self.commits.append(receipt)
                    self.position += 1

            consumer = RetainedConsumer() if retained_mode else _EvidenceConsumer(first_delivery)
            evidence_worker = EvidenceCoordinatorWorker(
                consumer=consumer,
                registry=caps.evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(canonical, clock=clock.now),
                cluster_id="discord-native-ready",
            )
            if retained_mode == "lost_ack":
                from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

                with pytest.raises(KafkaTransportUnavailable):
                    evidence_worker.process_one()
                assert consumer.position == 0 and not consumer.commits
            elif retained_mode != "pending":
                assert evidence_worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
                assert len(consumer.commits) == 1
            prethink = ManagedSourcePreThinkWorker(
                authority,
                tenant_id="tenant-atlas",
                source_instance_id=selected.authority.source_instance_id,
                connector_installation_id=selected.authority.connector_installation_id,
                source_type="discord",
                clock=clock,
                load_chat_authority=trusted,
            )
            principal = PrincipalContext(
                tenant_id=selected.authority.tenant_id,
                principal_id=PrincipalId("discord-ingestion"),
                compartments=selected.trusted_authority()
                .accepted_references[0]
                .access.required_compartments,
                policy_version=1,
            )
            evidence_id = None
            if retained_mode != "pending":
                assert prethink.process_one()["ready"] == 1
                with authority() as c:
                    row = c.execute(
                        "SELECT evidence_id,source_grounding_policy_version "
                        "FROM ingestion.grounding_readiness_work"
                    ).fetchone()
                    assert row[1] == "discord-channel-v1"
                    evidence_id = row[0]
                    assert (
                        c.execute(
                            "SELECT count(*) FROM ingestion.grounding_reference_decisions "
                            "WHERE object_id IS NOT NULL"
                        ).fetchone()[0]
                        == 2
                    )
                assert reader.get("tenant-atlas", evidence_id, principal) is not None
                assert len(reader.get_many("tenant-atlas", (evidence_id,), principal)) == 1
                assert reader.visible_ids("tenant-atlas", (evidence_id,), principal) == frozenset(
                    {evidence_id}
                )
            # The same source callbacks and capability follow a freshly reviewed successor.
            assert _post(app, "/reconnect", "csrf").status == 303
            assert current() is None
            if evidence_id is not None:
                assert reader.get("tenant-atlas", evidence_id, principal) is None
            for path, values in (
                ("/connect", {"bot_token": "successor-token"}),
                ("/guild", {"guild_id": GUILD}),
                ("/selection", {"channel_id": [ENGINEERING]}),
                ("/canary", {}),
                ("/ready", {}),
                ("/activate", {}),
            ):
                assert _post(app, path, "csrf", generation="4", **values).status == 303
            successor = current()
            assert successor is not None and successor.authority.installation_generation == 4
            successor_installation = discord_acquisition_installation_v1(
                successor,
                credential_reference=installation.credential_reference,
                maximum_concurrent_leases=managed_leases,
            )
            state.register_installation(successor_installation, now=NOW + timedelta(minutes=2))
            state.register_resource(
                resource.model_copy(update={"installation_generation": 4}),
                now=NOW + timedelta(minutes=2),
            )
            from dataclasses import replace

            successor_worker = replace(worker, selection=successor)
            assert successor_worker.process_one(now=NOW + timedelta(minutes=2)) is not None
            if retired_raw:
                from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

                class RetainedRawConsumer:
                    def __init__(self):
                        self.deliveries = [
                            RawDeliveryV1(
                                stream_name="fyralis.v1.raw.discord",
                                partition=0,
                                offset=i,
                                message=wire,
                            )
                            for i, wire in enumerate(raw_broker.messages)
                        ]
                        self.position = 0
                        self.fail_ack = True
                        self.commits = []

                    def poll(self):
                        return (
                            self.deliveries[self.position]
                            if self.position < len(self.deliveries)
                            else None
                        )

                    def commit(self, receipt):
                        if self.fail_ack:
                            self.fail_ack = False
                            raise KafkaTransportUnavailable(
                                "synthetic lost ACK after raw durable DLQ"
                            )
                        assert receipt.raw_offset == self.deliveries[self.position].offset
                        self.commits.append(receipt)
                        self.position += 1

                retained = RetainedRawConsumer()
                successor_broker = InMemoryNormalizationBroker()
                raw_worker = RawNormalizerWorker(
                    consumer=retained,
                    objects=objects,
                    broker=successor_broker,
                    registry=raw_caps.raw_normalizers(),
                )
                calls = len(requests)
                before_raw = {
                    key: hashlib.sha256(value).hexdigest()
                    for key, value in objects._objects.items()
                }
                with pytest.raises(KafkaTransportUnavailable):
                    raw_worker.process_one()
                assert retained.position == 0 and not retained.commits
                assert raw_worker.process_one() is not None
                assert retained.position == 1
                assert len(successor_broker.messages) == 1
                rejected = successor_broker.messages[0]
                assert rejected.stream_name == "fyralis.v1.dlq.discord"
                assert json.loads(rejected.payload)["reason"] == "normalization_rejected"
                assert raw_worker.process_one() is not None
                assert retained.position == 2 and len(retained.commits) == 2
                assert len(successor_broker.messages) == 2
                successor_output = successor_broker.messages[1]
                assert successor_output.stream_name == "fyralis.v1.normalized.discord"
                assert len(requests) == calls
                assert before_raw == {
                    key: hashlib.sha256(value).hexdigest()
                    for key, value in objects._objects.items()
                }
            else:
                new_raw_consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name="fyralis.v1.raw.discord",
                        partition=0,
                        offset=1,
                        message=raw_broker.messages[1],
                    )
                )
                successor_broker = InMemoryNormalizationBroker()
                assert (
                    RawNormalizerWorker(
                        consumer=new_raw_consumer,
                        objects=objects,
                        broker=successor_broker,
                        registry=raw_caps.raw_normalizers(),
                    ).process_one()
                    is not None
                )
                (successor_output,) = successor_broker.messages
            successor_delivery = RawDeliveryV1(
                stream_name=successor_output.stream_name,
                partition=0,
                offset=1,
                message=successor_output.payload,
            )
            if retained_mode is not None:
                from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable
                from fyralis.ingestion import (
                    NormalizedEnvelopeV1,
                    deserialize_normalized_envelope,
                    serialize_normalized_envelope_v1,
                )

                consumer.deliveries.append(successor_delivery)
                original = consumer.deliveries[0]
                envelope = deserialize_normalized_envelope(original.message)
                forged = NormalizedEnvelopeV1(
                    envelope.root.model_copy(
                        update={
                            "payload": envelope.root.payload.model_copy(
                                update={"content": "forged source body"}
                            )
                        }
                    )
                )
                consumer.deliveries[0] = original.model_copy(
                    update={"message": serialize_normalized_envelope_v1(forged)}
                )
                calls = len(requests)
                with pytest.raises(PermissionError):
                    evidence_worker.process_one()
                assert consumer.position == 0 and not consumer.commits
                with canonical() as c:
                    assert c.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == int(
                        retained_mode == "lost_ack"
                    )
                    assert (
                        c.execute(
                            "SELECT count(*) FROM ingestion.pipeline_delivery_receipts "
                            "WHERE reason='retired_native_evidence_generation'"
                        ).fetchone()[0]
                        == 0
                    )
                consumer.deliveries[0] = original
                consumer.fail_ack = True
                with pytest.raises(KafkaTransportUnavailable):
                    evidence_worker.process_one()
                assert consumer.position == 0 and not consumer.commits
                retired = evidence_worker.process_one()
                assert (
                    retired.outcome == "QUARANTINED"
                    and retired.reason == "retired_native_evidence_generation"
                )
                assert evidence_worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
                assert consumer.position == 2 and len(consumer.commits) == 2
                assert len(requests) == calls
            else:
                successor_consumer = _EvidenceConsumer(successor_delivery)
                outcome = EvidenceCoordinatorWorker(
                    consumer=successor_consumer,
                    registry=caps.evidence_capabilities(),
                    non_evidence_store=PostgresPipelineDeliveryStore(canonical, clock=clock.now),
                    cluster_id="discord-native-ready",
                ).process_one()
                assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
            assert prethink.process_one()["ready"] >= 1
            with authority() as c:
                assert (
                    c.execute(
                        "SELECT count(DISTINCT evidence_id) FROM ingestion.grounding_readiness_work"
                    ).fetchone()[0]
                    == 1
                )
                assert c.execute("SELECT count(*) FROM evidence.items").fetchone()[0] == 1
            if evidence_id is None:
                with authority() as c:
                    evidence_id = c.execute("SELECT evidence_id FROM evidence.items").fetchone()[0]
            assert reader.get("tenant-atlas", evidence_id, principal) is not None
            assert len(reader.get_many("tenant-atlas", (evidence_id,), principal)) == 1
            assert reader.visible_ids("tenant-atlas", (evidence_id,), principal) == frozenset(
                {evidence_id}
            )
            lifecycle = store.load(
                connector_installation_id=selected.authority.connector_installation_id,
                installation_generation=4,
            )
            lifecycle.pause(installation_generation=4)
            assert current() is None
            assert reader.get("tenant-atlas", evidence_id, principal) is None
            assert not reader.get_many("tenant-atlas", (evidence_id,), principal)
            assert not reader.visible_ids("tenant-atlas", (evidence_id,), principal)
            count = len(requests)
            with pytest.raises(PermissionError):
                worker.process_one(now=NOW + timedelta(minutes=1))
            assert len(requests) == count
        assert not responses


@pytest.mark.postgres
def test_discord_selected_rest_body_reaches_native_current_prethink_and_pause_fences(tmp_path):
    _exercise_discord_native_boundary(tmp_path)
