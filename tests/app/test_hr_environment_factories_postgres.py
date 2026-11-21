"""Cold/hot/current-successor HR factory wiring with actual SDK and exact native roles."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from functools import partial
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_evidence_runtime_environment as evidence_runtime
from fyralis.app import source_poll_runtime_environment as poll_runtime
from fyralis.app import source_prethink as prethink_runtime
from fyralis.app import source_raw_normalizer_runtime_environment as raw_runtime
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.settings import load_role_settings
from fyralis.app.source_activation_supervisor import SourceActivationSupervisorV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_machine_runtime import (
    AshbySourceOnboardingRuntimeConfigV1,
    HiBobSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_machine_successor import machine_runtime_generation_v1
from fyralis.app.worker import RoleProcess
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.foundation import FrozenClock
from fyralis.ingestion import AuthorityAssertionV1, deserialize_normalized_envelope
from tests.app.test_figma_grafana_sdk_native_transport_postgres import HttpOpener
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.connectors.test_ashby_native import RAW
from tests.connectors.test_ashby_native import authority as ashby_authority
from tests.connectors.test_hibob_native import METADATA, PEOPLE
from tests.connectors.test_hibob_native import authority as hibob_authority
from tests.deployment.test_database_access_postgres import _disposable_database


def _exercise_hr_environment_factories(
    tmp_path, monkeypatch, stale_source=None, stale_mode="lost_ack"
):
    import fyralis.connectors.http as http
    from fyralis.connectors.ashby import native as ashby_native
    from fyralis.connectors.hibob.native import hibob_reviewed_scope_ids_v1

    tenant = "tenant-hr-factory"
    clock = FrozenClock(datetime(2026, 11, 17, 7, tzinfo=UTC))
    configs = []
    authorities = {}
    for source in ("ashby", "hibob"):
        common = dict(
            source_instance_id=f"{source}:factory",
            connector_installation_id=f"{source}-factory",
            installation_generation=1,
            canary_item_limit=1,
            secret_namespace="qualification",
            secret_name=f"{source}-token",
            secret_mount_root=tmp_path / source / "mount",
            artifact_directory=tmp_path / source / "artifacts",
            required_compartments=frozenset({source + "-private"}),
            operator_id="factory-admin",
            webhook_secret_namespace="qualification",
            webhook_secret_name=f"{source}-webhook",
            webhook_secret_mount_root=tmp_path / source / "webhook",
        )
        config = (
            AshbySourceOnboardingRuntimeConfigV1(**common, cycle_id="a" * 32)
            if source == "ashby"
            else HiBobSourceOnboardingRuntimeConfigV1(
                **common, run_id="factory", native_credential_reference="secret-ref:hibob/factory"
            )
        )
        config.secret_mount_root.mkdir(parents=True)
        secret = config.secret_mount_root / config.secret_key
        secret.write_text("synthetic-key")
        secret.chmod(0o600)
        reference = f"secret://kubernetes/qualification/{source}-token/credential"
        a = ashby_authority(enabled=True) if source == "ashby" else hibob_authority(enabled=True)
        a = a.model_copy(
            update=dict(
                tenant_id=tenant,
                source_instance_id=config.source_instance_id,
                connector_installation_id=config.connector_installation_id,
                required_compartments=config.required_compartments,
                credential_reference=reference
                if source == "ashby"
                else config.native_credential_reference,
            )
        )
        authorities[source] = a
        configs.append(config)
    configured = SimpleNamespace(
        tenant_id=tenant,
        github=None,
        jira=None,
        google_workspace=None,
        slack_notion=None,
        telegram=None,
        discord=None,
        machine_sources=tuple(configs),
    )
    for module in (poll_runtime, raw_runtime, evidence_runtime, prethink_runtime):
        monkeypatch.setattr(
            module, "load_source_onboarding_runtime_config_v1", lambda _: configured
        )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    objects.close = lambda: None
    broker.close = lambda: None
    monkeypatch.setattr(poll_runtime, "S3RawObjectStore", lambda _: objects)
    monkeypatch.setattr(poll_runtime, "KafkaConfirmedPublisher", lambda *args, **kwargs: broker)
    ashby_http, bob_http = HttpOpener([]), HttpOpener([])
    monkeypatch.setattr(ashby_native, "build_opener", lambda *_: ashby_http)
    monkeypatch.setattr(http, "build_opener", lambda *_: bob_http)
    monotonic = [0.0]
    monkeypatch.setattr(
        poll_runtime,
        "SourceActivationSupervisorV1",
        partial(SourceActivationSupervisorV1, monotonic=lambda: monotonic[0]),
    )
    captured = {}
    for module, name, role in (
        (raw_runtime, "compose_concrete_raw_normalizer_role_process", RuntimeRole.RAW_NORMALIZER),
        (
            evidence_runtime,
            "compose_concrete_evidence_coordinator_role_process",
            RuntimeRole.EVIDENCE_COORDINATOR,
        ),
    ):

        def capture(environment, _role=role, **values):
            captured[_role] = values
            return RoleProcess(settings=load_role_settings(_role, environment))

        monkeypatch.setattr(module, name, capture)
    with _disposable_database() as (dsn, roles, passwords):

        def role_url(name):
            return make_conninfo(dsn, user=roles[name], password=passwords[name])

        def role_connect(name):
            def connect():
                c = psycopg.connect(role_url(name))
                bind_tenant_session(c, tenant)
                assert c.info.transaction_status.name == "IDLE"
                return c

            return connect

        source_connect = role_connect("source-runtime")
        evidence_connect = role_connect("evidence-coordinator")
        authority_connect = role_connect("identity-repair-redrive")
        store = PostgresSourceConnectionStoreV1(source_connect, tenant_id=tenant)
        environment = dict(
            FYRALIS_ROLE_ENABLED="true",
            FYRALIS_SOURCE_INTAKE_ENABLED="true",
            FYRALIS_THINK_ENABLED="false",
            FYRALIS_ROUTE_RELEASE_ENABLED="false",
            FYRALIS_RELEASE_VERSION="0.1.0",
            FYRALIS_DATABASE_CONNECTIONS_PER_POD="1",
            FYRALIS_SOURCE_ONBOARDING_CONFIG=str(tmp_path / "config.json"),
            FYRALIS_DATABASE_URL=role_url("source-runtime"),
            FYRALIS_AUTHORITY_DATABASE_URL=role_url("identity-repair-redrive"),
            FYRALIS_ACQUISITION_OWNER_ID="hr-factory",
            FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS="unused:9093",
            FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL="SSL",
            FYRALIS_RAW_S3_BUCKET="qualification-raw",
            FYRALIS_RAW_S3_REGION="us-east-1",
            FYRALIS_RAW_S3_RETENTION_CLASS="raw-30d",
            FYRALIS_KAFKA_CLUSTER_ID="hr-factory",
        )
        shared = dict(
            clock=clock,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        poll = poll_runtime.compose_environment_source_poll_role_process(
            dict(
                environment,
                FYRALIS_ROLE=RuntimeRole.POLL_BACKFILL.value,
                FYRALIS_DATABASE_CONNECTIONS_PER_POD="2",
            ),
            **shared,
        )
        raw_runtime.compose_environment_source_raw_normalizer_role_process(
            dict(environment, FYRALIS_ROLE=RuntimeRole.RAW_NORMALIZER.value),
            now=clock.now,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        evidence_runtime.compose_environment_native_evidence_role_process(
            dict(
                environment,
                FYRALIS_ROLE=RuntimeRole.EVIDENCE_COORDINATOR.value,
                FYRALIS_DATABASE_URL=role_url("evidence-coordinator"),
            ),
            retired_raw_reader=objects,
            **shared,
        )
        prethink = prethink_runtime.compose_managed_prethink_role_process(
            dict(
                environment,
                FYRALIS_ROLE=RuntimeRole.IDENTITY_REPAIR_REDRIVE.value,
                FYRALIS_DATABASE_URL=role_url("identity-repair-redrive"),
            ),
            **shared,
        )
        raw_caps = captured[RuntimeRole.RAW_NORMALIZER]["capabilities"]
        evidence_caps = captured[RuntimeRole.EVIDENCE_COORDINATOR]["capabilities"]
        assert raw_caps.sources == ("ashby", "hibob")
        assert evidence_caps.sources == ("ashby", "hibob")
        assert poll.runtime.process_one() is None
        assert prethink.runtime.process_one() is True
        assert not broker.messages and not ashby_http.requests and not bob_http.requests
        for source, a in authorities.items():
            assertion = AuthorityAssertionV1(
                tenant_id=tenant,
                source_instance_id=a.source_instance_id,
                connector_installation_id=a.connector_installation_id,
                installation_generation=1,
                source_type=source,
            )
            with pytest.raises(PermissionError, match="unavailable"):
                evidence_caps.evidence_capabilities().resolve(source).authority_loader(assertion)

        def approve(config, a):
            selected = machine_runtime_generation_v1(config, a.installation_generation)
            _, disabled, enabled, _ = selected.artifact_paths()
            write_private_contract(disabled, a.model_copy(update={"enabled": False}))
            write_private_contract(enabled, a)
            lifecycle = store.load(
                connector_installation_id=a.connector_installation_id,
                installation_generation=a.installation_generation,
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=a.installation_generation,
                    canary_item_limit=1,
                    commit_transition=store.commit_transition,
                )
            generation = a.installation_generation
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(
                    secret_id=f"secret://kubernetes/qualification/{config.source_key}-token/credential"
                ),
            )
            versions = store.credential_version_store(
                source_key=config.source_key,
                connector_installation_id=a.connector_installation_id,
                installation_generation=generation,
            )
            pending = versions.stage_projection(
                SecretStr("synthetic-key"), now=clock.now(), provider_expires_at=None
            )
            versions.confirm_projection(
                pending.credential_version, SecretStr("synthetic-key"), now=clock.now()
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=f"organization:{a.organization_id}"
                if config.source_key == "ashby"
                else f"company:{a.company_id}:service-user:{a.service_user_id}",
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=("jobs:read",)
                if config.source_key == "ashby"
                else hibob_reviewed_scope_ids_v1(a),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            return lifecycle

        lifecycles = {
            config.source_key: approve(config, authorities[config.source_key]) for config in configs
        }
        normalized_offset = 0
        deliveries = []

        def run_generation(drain=True, body_overrides=None):
            nonlocal normalized_offset
            produced = []
            start = len(broker.messages)
            body_overrides = body_overrides or {}
            ashby_http.responses = [
                (200, {"Ashby-Version": "2026-01-01"}, body_overrides.get("ashby", RAW))
            ]
            bob_http.responses = [
                (200, {}, METADATA),
                (200, {}, body_overrides.get("hibob", PEOPLE)),
            ]
            assert poll.runtime.process_one() == 2
            assert poll.runtime.process_one() == 2
            for index in range(start, len(broker.messages)):
                wire = broker.messages[index]
                message = deserialize_raw_capture_message_v3(wire)
                normalized = InMemoryNormalizationBroker()
                consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name=message.stream_name, partition=0, offset=index, message=wire
                    )
                )
                assert (
                    RawNormalizerWorker(
                        consumer=consumer,
                        objects=objects,
                        broker=normalized,
                        registry=raw_caps.raw_normalizers(),
                    ).process_one()
                    is not None
                )
                assert consumer.commits
                for output in normalized.messages:
                    if output.kind.value != "normalized_envelope":
                        continue
                    envelope = deserialize_normalized_envelope(output.payload)
                    assert envelope.producer_versions.parser_version == (
                        "ashby-job-v1"
                        if envelope.authority_assertion.source_type == "ashby"
                        else "hibob-profile-v1"
                    )
                    delivery = RawDeliveryV1(
                        stream_name=output.stream_name,
                        partition=0,
                        offset=normalized_offset,
                        message=output.payload,
                    )
                    normalized_offset += 1
                    deliveries.append(delivery)
                    produced.append(delivery)
                    if not drain:
                        continue
                    sink = _EvidenceConsumer(delivery)
                    result = EvidenceCoordinatorWorker(
                        consumer=sink,
                        registry=evidence_caps.evidence_capabilities(),
                        non_evidence_store=PostgresPipelineDeliveryStore(
                            evidence_connect, clock=clock.now
                        ),
                        cluster_id="hr-factory",
                    ).process_one()
                    assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
            if drain:
                assert prethink.runtime.process_one() is True
            return produced

        run_generation()
        with authority_connect() as c:
            first = c.execute(
                "SELECT evidence_id,stable_payload_digest,revision_order FROM "
                "evidence.items WHERE tenant_id=%s ORDER BY "
                "source_instance_id,source_item_key",
                (tenant,),
            ).fetchall()
            assert len(first) == 3
            assert (
                c.execute(
                    "SELECT current_state FROM ingestion.grounding_readiness_work WHERE "
                    "tenant_id=%s",
                    (tenant,),
                ).fetchall()
                == [("READY_FOR_THINK",)] * 3
            )
        # Wrong bytes in the live mount must not inherit the durable active key authority.
        clock._instant += timedelta(minutes=6)
        with source_connect() as c:
            before_cursors = c.execute(
                "SELECT source_instance_id,cursor_value,cursor_version FROM "
                "connector_runtime.ingestion_resources WHERE tenant_id=%s ORDER BY "
                "source_instance_id",
                (tenant,),
            ).fetchall()
        calls = len(ashby_http.requests) + len(bob_http.requests)
        for config in configs:
            (config.secret_mount_root / config.secret_key).write_text("wrong-mounted-key")
        ashby_http.responses = [(200, {"Ashby-Version": "2026-01-01"}, RAW)]
        bob_http.responses = [(200, {}, METADATA)]
        poll.runtime.process_one()
        assert len(ashby_http.requests) + len(bob_http.requests) == calls
        with source_connect() as c:
            assert (
                c.execute(
                    "SELECT source_instance_id,cursor_value,cursor_version FROM "
                    "connector_runtime.ingestion_resources WHERE tenant_id=%s ORDER BY "
                    "source_instance_id",
                    (tenant,),
                ).fetchall()
                == before_cursors
            )
        for config in configs:
            (config.secret_mount_root / config.secret_key).write_text("synthetic-key")
        monotonic[0] += 60
        run_generation()
        retained = worker = None
        if stale_source is not None:
            from fyralis.connectors.runtime.kafka import KafkaTransportUnavailable

            if stale_mode == "pending":
                clock._instant += timedelta(minutes=6)
                edited_job = json.loads(RAW)
                edited_job["results"][0].update(
                    title="Unconsumed old generation job", updatedAt=clock.now().isoformat()
                )
                edited_people = json.loads(PEOPLE)
                for person in edited_people["employees"]:
                    person["/root/firstName"]["value"] = "Unconsumed old generation employee"
                pending = run_generation(
                    drain=False,
                    body_overrides={
                        "ashby": json.dumps(edited_job).encode(),
                        "hibob": json.dumps(edited_people).encode(),
                    },
                )
                unacked = next(d for d in pending if d.stream_name.endswith("." + stale_source))
            else:
                original = next(d for d in deliveries if d.stream_name.endswith("." + stale_source))
                unacked = original.model_copy(update={"offset": normalized_offset})
                normalized_offset += 1

            class RetainedConsumer:
                def __init__(self):
                    self.deliveries = [unacked]
                    self.position = 0
                    self.fail_ack = stale_mode == "lost_ack"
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
                        raise KafkaTransportUnavailable(
                            "synthetic lost ACK after durable canonical outcome"
                        )
                    assert receipt.offset == self.deliveries[self.position].offset
                    self.commits.append(receipt)
                    self.position += 1

            retained = RetainedConsumer()
            worker = EvidenceCoordinatorWorker(
                consumer=retained,
                registry=evidence_caps.evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(evidence_connect, clock=clock.now),
                cluster_id="hr-factory",
            )
            if stale_mode == "lost_ack":
                with pytest.raises(KafkaTransportUnavailable):
                    worker.process_one()
            assert retained.position == 0 and not retained.commits
        for config in configs:
            old = authorities[config.source_key]
            lifecycles[config.source_key] = store.load(
                connector_installation_id=config.connector_installation_id,
                installation_generation=1,
            )
            lifecycles[config.source_key].disconnect(installation_generation=1)
            store.start_successor(
                connector_installation_id=config.connector_installation_id, predecessor_generation=1
            )
            successor = old.model_copy(update={"installation_generation": 2})
            authorities[config.source_key] = successor
            lifecycles[config.source_key] = approve(config, successor)
            first_assertion = deserialize_normalized_envelope(
                next(
                    d.message for d in deliveries if d.stream_name.endswith("." + config.source_key)
                )
            ).authority_assertion
            with pytest.raises(PermissionError):
                evidence_caps.evidence_capabilities().resolve(config.source_key).authority_loader(
                    first_assertion
                )
        clock._instant += timedelta(minutes=6)
        next_deliveries = run_generation(drain=stale_source is None)
        if stale_source is not None:
            assert retained is not None and worker is not None
            retained.deliveries.extend(next_deliveries)
            calls_before_replay = len(ashby_http.requests) + len(bob_http.requests)
            # A well-formed forged normalized body must not acquire terminal retirement.
            from fyralis.ingestion import NormalizedEnvelopeV1, serialize_normalized_envelope_v1

            original_delivery = retained.deliveries[0]
            original_envelope = deserialize_normalized_envelope(original_delivery.message)
            forged = NormalizedEnvelopeV1(
                original_envelope.root.model_copy(
                    update={
                        "payload": original_envelope.root.payload.model_copy(
                            update={"content": "forged provider body"}
                        )
                    }
                )
            )
            retained.deliveries[0] = original_delivery.model_copy(
                update={"message": serialize_normalized_envelope_v1(forged)}
            )
            with pytest.raises(PermissionError, match="original"):
                worker.process_one()
            assert retained.position == 0 and not retained.commits
            retained.deliveries[0] = original_delivery
            retired = worker.process_one()
            assert retired.outcome == "QUARANTINED"
            assert retired.reason == "retired_native_evidence_generation"
            for _ in next_deliveries:
                assert worker.process_one().outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
            assert retained.position == 1 + len(next_deliveries)
            assert len(ashby_http.requests) + len(bob_http.requests) == calls_before_replay
            assert prethink.runtime.process_one() is True
        with authority_connect() as c:
            second = c.execute(
                "SELECT evidence_id,stable_payload_digest,revision_order FROM "
                "evidence.items WHERE tenant_id=%s ORDER BY "
                "source_instance_id,source_item_key",
                (tenant,),
            ).fetchall()
            assert second == first
            assert c.execute(
                "SELECT installation_generation FROM "
                "ingestion.installation_authorization_heads WHERE tenant_id=%s ORDER BY "
                "source_instance_id",
                (tenant,),
            ).fetchall() == [(2,), (2,)]
        poll.runtime.close()
        prethink.runtime.close()


@pytest.mark.postgres
def test_hr_environment_factories_cold_hot_and_reviewed_successor_same_process(
    tmp_path, monkeypatch
):
    _exercise_hr_environment_factories(tmp_path, monkeypatch)


@pytest.mark.postgres
@pytest.mark.parametrize("source", ("ashby", "hibob"))
@pytest.mark.parametrize("mode", ("lost_ack", "pending"))
def test_hr_same_consumer_lost_ack_then_retired_generation_advances_to_current(
    source, mode, tmp_path, monkeypatch
):
    _exercise_hr_environment_factories(tmp_path, monkeypatch, stale_source=source, stale_mode=mode)
