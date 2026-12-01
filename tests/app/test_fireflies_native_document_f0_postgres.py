"""F0 exact-role Fireflies transcript/analysis lifecycle and durable pre-Think boundary."""

import json
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.fireflies.governed import (
    fireflies_acquisition_installation_v1,
    fireflies_poll_resource_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.workflows import DocumentRouteCoordinator
from tests.connectors.test_fireflies_governed_acquisition import (
    NOW,
    _configuration,
    _fixture,
    _mock_graphql,
    _worker,
)
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_fireflies_f0_native_current_read_and_route_fences(tmp_path, monkeypatch):
    page = b'{"data":{"transcripts":[{"date":1793214000000,"id":"meeting-synthetic-001"}]}}'
    responses = []

    def batch(body):
        responses.extend(
            [
                (200, {}, _fixture("user.json")),
                (200, {}, page),
                (200, {}, _fixture("user.json")),
                (200, {}, body),
            ]
        )

    batch(_fixture("transcript_full.json"))
    with (
        _mock_graphql(responses) as (url, _requests),
        _disposable_database() as (dsn, roles, passwords),
    ):
        from fyralis.app.fireflies_current_authority import (
            fireflies_runtime_generation_v1,
            load_current_fireflies_configuration_v1,
        )
        from fyralis.app.source_onboarding import write_private_contract
        from fyralis.app.source_onboarding_machine_runtime import (
            FirefliesSourceOnboardingRuntimeConfigV1,
        )
        from fyralis.connectors.http import EnvironmentSecretReferenceV1

        current = _configuration(
            url,
            webhook_enabled=True,
            webhook_resend_on_change=True,
            webhook_signing_secret_reference=EnvironmentSecretReferenceV1(
                variable_name="TEST_FIREFLIES_WEBHOOK"
            ),
        )
        settings = FirefliesSourceOnboardingRuntimeConfigV1(
            source_instance_id=current.source_instance_id,
            connector_installation_id=current.connector_installation_id,
            installation_generation=current.installation_generation,
            canary_item_limit=2,
            secret_namespace="fyralis",
            secret_name="fireflies",
            secret_mount_root=tmp_path / "secret",
            artifact_directory=tmp_path / "artifacts",
            credential_variable_name=current.credential_reference.variable_name,
            webhook_signing_secret_variable_name="TEST_FIREFLIES_WEBHOOK",
            webhook_secret_namespace="fyralis",
            webhook_secret_name="fireflies-webhook",
            webhook_secret_mount_root=tmp_path / "webhook",
            api_url=url,
        )

        tenant, clock = current.tenant_id, FrozenClock(NOW)

        def factory(role):
            def connect():
                connection = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                bind_tenant_session(connection, tenant)
                assert connection.info.transaction_status.name == "IDLE"
                return connection

            return connect

        source, canonical = factory("source-runtime"), factory("document-projection")
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        state = PostgresAcquisitionState(source)

        def native_current():
            return load_current_fireflies_configuration_v1(settings, store=store, tenant_id=tenant)

        def approve(config, predecessor=None):
            generation = config.installation_generation
            selected = fireflies_runtime_generation_v1(settings, generation)
            _, disabled, enabled, _ = selected.artifact_paths()
            write_private_contract(disabled, config.model_copy(update={"enabled": False}))
            write_private_contract(enabled, config)
            lifecycle = (
                SourceConnectionLifecycleV1(
                    connector_installation_id=config.connector_installation_id,
                    installation_generation=generation,
                    canary_item_limit=2,
                    commit_transition=store.commit_transition,
                )
                if predecessor is None
                else store.start_successor(
                    connector_installation_id=config.connector_installation_id,
                    predecessor_generation=predecessor,
                )
            )
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(
                    secret_id="secret://kubernetes/fyralis/fireflies/credential"
                ),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation, authority_reference=config.expected_user_id
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=("coverage:" + config.coverage_mode.value,),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            installation = fireflies_acquisition_installation_v1(config)
            state.register_installation(installation, now=clock.now())
            state.register_resource(
                fireflies_poll_resource_v1(installation, lane=AcquisitionLaneV1.LIVE),
                now=clock.now(),
            )
            return lifecycle

        from types import SimpleNamespace

        from psycopg.conninfo import make_conninfo

        from fyralis.app import source_document_projection_runtime_environment as composition
        from fyralis.app.commands import RuntimeRole
        from fyralis.connectors.runtime import KafkaRuntimeConfig
        from tests.app.test_local_role_entrypoint import _environment

        runtime = SimpleNamespace(
            tenant_id=tenant, machine_sources=(settings,), google_workspace=None, slack_notion=None
        )
        monkeypatch.setattr(
            composition, "load_source_onboarding_runtime_config_v1", lambda path: runtime
        )
        monkeypatch.setattr(
            composition,
            "compose_concrete_document_projection_role_process",
            lambda environment, **values: values["capabilities"],
        )
        monkeypatch.setattr(
            composition,
            "_kafka_configuration",
            lambda environment: KafkaRuntimeConfig(
                bootstrap_servers="fixture.invalid:9093",
                client_id="fireflies-f0",
                security_protocol="SSL",
            ),
        )
        environment = {
            **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["document-projection"], password=passwords["document-projection"]
            ),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_KAFKA_CLUSTER_ID": "fireflies-f0",
        }
        # Actual owner composes before activation and discovers the later current generation hot.
        capabilities = composition.compose_environment_source_document_projection_role_process(
            environment,
            clock=clock,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        assert capabilities.sources == ("fireflies",)
        capability = SimpleNamespace(
            raw_normalizer=capabilities.raw_normalizers().resolve(
                RawDeliveryV1(
                    stream_name="fyralis.v1.raw.fireflies",
                    partition=0,
                    offset=0,
                    message=b"registry-only",
                )
            ),
            document_projection=capabilities.document_projections().resolve("fireflies"),
        )
        assert native_current() is None
        lifecycle = approve(current)
        ledger = EvidenceLedger(canonical, clock=clock)

        class RepublishBroker(InMemoryRawBroker):
            def publish_confirmed(self, **values):
                # Kafka may append identical bytes at a fresh offset after lost ACK.
                self._receipts.pop(values["message_key"], None)
                return super().publish_confirmed(**values)

        raw_objects, broker = InMemoryRawObjectStore(), RepublishBroker()

        def capture(*, fail_before_journal=False):
            before = len(broker.messages)
            from fyralis.connectors.fireflies.postgres import FirefliesTranscriptCustodyStoreV1

            producer = _worker(current, state, raw_objects, broker)
            producer.transcript_custody = FirefliesTranscriptCustodyStoreV1(source)
            if fail_before_journal:

                def crash(receipt):
                    raise RuntimeError("injected child publication before journal")

                producer.transcript_custody.record = crash
                with pytest.raises(RuntimeError, match="before journal"):
                    producer.process_one(now=clock.now())
                assert len(broker.messages) == 2
                with source() as connection:
                    assert connection.execute(
                        "SELECT count(*) FROM connector_runtime.fireflies_transcript_custody "
                        "WHERE status='complete'"
                    ).fetchone() == (0,)
                # The provider is now unavailable: recovery must use prepared original bytes,
                # with no HTTP context/identity/hydration request before parent completion.
                request_count = len(_requests)
                producer = _worker(current, state, raw_objects, broker)
                producer.transcript_custody = FirefliesTranscriptCustodyStoreV1(source)
            assert (
                producer.process_one(
                    now=clock.now()
                    + (timedelta(seconds=1) if fail_before_journal else timedelta(0))
                )
                is not None
            )
            if fail_before_journal:
                assert len(_requests) == request_count
                assert broker.messages[1] == broker.messages[2]
            outputs = []
            for offset, wire in enumerate(broker.messages[before:], start=before):
                msg = deserialize_raw_capture_message(wire)
                if msg.resource_kind == "fireflies_transcript_index":
                    from fyralis.app.raw_normalizer import RawNormalizerWorker
                    from fyralis.connectors.runtime import (
                        InMemoryNormalizationBroker,
                        NormalizationOutputKindV1,
                    )

                    raw_delivery = RawDeliveryV1(
                        stream_name=msg.stream_name, partition=0, offset=offset, message=wire
                    )

                    class IndexConsumer:
                        def __init__(self, delivery):
                            self.delivery = delivery
                            self.terminal = []

                        def poll(self):
                            return self.delivery

                        def commit(self, receipt):
                            self.terminal.append(receipt)

                    consumer = IndexConsumer(raw_delivery)

                    control_broker = InMemoryNormalizationBroker()
                    receipt = RawNormalizerWorker(
                        consumer=consumer,
                        objects=raw_objects,
                        broker=control_broker,
                        registry=capabilities.raw_normalizers(),
                    ).process_one()
                    assert receipt.outcome == "control" and consumer.terminal == [receipt]
                    assert len(control_broker.messages) == 1
                    assert control_broker.messages[0].kind is NormalizationOutputKindV1.CONTROL
                    assert control_broker.messages[0].stream_name == "fyralis.v1.control.fireflies"
                if msg.resource_kind == "fireflies_transcript":
                    delivery = RawDeliveryV1(
                        stream_name=msg.stream_name, partition=0, offset=offset, message=wire
                    )
                    outputs.extend(
                        capability.raw_normalizer.normalizer(
                            msg, raw_objects.read(msg.object_key), delivery
                        )
                    )
            return outputs

        from fyralis.app.document_projection_worker import (
            DocumentProjectionWorkerV1,
            StaticDocumentProjectionRegistryV1,
        )

        commits = []

        class Consumer:
            def __init__(self, outputs, fail_ack=False):
                self.outputs, self.index, self.fail_ack = outputs, 0, fail_ack

            def poll(self):
                if self.index >= len(self.outputs):
                    return None
                output = self.outputs[self.index]
                return RawDeliveryV1(
                    stream_name=output.stream_name,
                    partition=0,
                    offset=self.index,
                    message=output.payload,
                )

            def commit_durable(self, receipt):
                commits.append(receipt)
                if self.fail_ack:
                    self.fail_ack = False
                    raise RuntimeError("injected lost normalized ACK")
                self.index += 1

        def worker(consumer):
            return DocumentProjectionWorkerV1(
                consumer=consumer,
                registry=StaticDocumentProjectionRegistryV1((capability.document_projection,)),
            )

        def publish(outputs):
            consumer = Consumer(outputs)
            assert len(worker(consumer).run_bounded(max_messages=len(outputs))) == len(outputs)

        def ids():
            with canonical() as connection:
                return tuple(
                    row[0]
                    for row in connection.execute(
                        "SELECT s.evidence_id FROM evidence.document_revision_sections s JOIN "
                        "evidence.document_heads h "
                        "USING(tenant_id,source_instance_id,document_key) WHERE s.tenant_id=%s "
                        "AND s.revision_key=h.current_revision_key",
                        (tenant,),
                    )
                )

        def principal():
            from fyralis.connectors.fireflies.types import fireflies_authority_digest_v1

            return PrincipalContext(
                tenant_id=tenant,
                principal_id=PrincipalId(
                    "fireflies-grounding:" + fireflies_authority_digest_v1(current)
                ),
                policy_version=1,
            )

        first = capture(fail_before_journal=True)
        assert len(first) == 4
        from fyralis.app.fireflies_current_authority import assert_fireflies_custody_v1
        from fyralis.connectors.document_projection import decode_document_projection_v1

        original_envelope = deserialize_normalized_envelope(first[0].payload).root
        adaptation = decode_document_projection_v1(original_envelope)
        # Earlier duplicate delivery positions are recoverable only for this exact raw observation.
        for fault in (
            {"raw_content_digest": "f" * 64},
            {"raw_topic": "fyralis.v1.raw.notion"},
            {"partition": 1},
            {"offset": 1000000},
            {"raw_object_key": "raw/v3/" + "f" * 64},
        ):
            bad = original_envelope.model_copy(
                update={"raw_lineage": original_envelope.raw_lineage.model_copy(update=fault)}
            )
            with pytest.raises(PermissionError):
                assert_fireflies_custody_v1(canonical, current, bad, adaptation)
        publish(first)
        original = ids()
        assert original and len(ledger.get_many(tenant, original, principal())) == len(original)
        assert ledger.visible_ids(tenant, original, principal()) == frozenset(original)
        # Historical missing user/connector stamps cannot borrow the unmanaged component path
        # once this source has any native managed lifecycle.
        with psycopg.connect(dsn) as administrator:
            removed = administrator.execute(
                "DELETE FROM evidence.document_revision_attributes WHERE tenant_id=%s "
                "AND attribute_key IN ('fireflies_expected_user_id',"
                "'fireflies_connector_installation_id') RETURNING *",
                (tenant,),
            ).fetchall()
        assert not ledger.get_many(tenant, original, principal())
        with psycopg.connect(dsn) as administrator:
            for row in removed:
                administrator.execute(
                    "INSERT INTO evidence.document_revision_attributes VALUES (%s,%s,%s,%s,%s,%s)",
                    row,
                )
        assert len(ledger.get_many(tenant, original, principal())) == len(original)
        assert not ledger.get_many(
            tenant,
            original,
            principal().model_copy(update={"principal_id": PrincipalId("unapproved")}),
        )
        coordinator = DocumentRouteCoordinator(ledger, clock=clock)
        assert coordinator.run_once(
            tenant, "f0", limit=10, source_instance_id=current.source_instance_id
        )
        # Same content at a different raw Kafka offset preserves canonical sections/revisions.
        batch(_fixture("transcript_full.json"))
        clock._instant += timedelta(minutes=6)
        duplicate = capture()
        publish(duplicate)
        assert ids() == original
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id=%s", (tenant,)
            ).fetchone() == (2,)
        # A new source-owned semantic body updates only its document; prior exact lineage is used.
        body = json.loads(_fixture("transcript_full.json"))
        body["data"]["transcript"]["sentences"][0]["text"] += " Current corrected source sentence."
        batch(json.dumps(body).encode())
        clock._instant += timedelta(minutes=6)
        changed = capture()
        publish(changed)
        changed_ids = ids()
        assert changed_ids != original
        assert ledger.get_many(tenant, changed_ids, principal())
        # Reconnect same body under the exact successor;
        # Canonical authority is reattested without a content revision.
        lifecycle.disconnect(installation_generation=current.installation_generation)
        old = current
        assert not ledger.get_many(tenant, changed_ids, principal())
        current = current.model_copy(
            update={"installation_generation": current.installation_generation + 1}
        )
        clock._instant += timedelta(minutes=1)
        lifecycle = approve(current, predecessor=old.installation_generation)
        assert not ledger.get_many(tenant, changed_ids, principal())
        batch(json.dumps(body).encode())
        successor = capture()
        publish(successor)
        assert ids() == changed_ids
        assert len(ledger.get_many(tenant, changed_ids, principal())) == len(changed_ids)
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id=%s", (tenant,)
            ).fetchone() == (4,)
        with pytest.raises(ValueError):
            capability.document_projection.authority_check(
                deserialize_normalized_envelope(first[0].payload).authority_assertion
            )
        stale = Consumer(first[:2], fail_ack=True)
        same_consumer = worker(stale)
        with pytest.raises(RuntimeError, match="lost normalized ACK"):
            same_consumer.process_one()
        assert same_consumer.process_one() is None
        assert same_consumer.process_one() is None
        assert stale.index == 2
        assert [receipt.outcome for receipt in commits[-3:]] == ["QUARANTINED"] * 3
        assert ids() == changed_ids
        lifecycle.pause(installation_generation=current.installation_generation)
        assert ledger.get_many(tenant, changed_ids, principal()) == ()
        assert ledger.visible_ids(tenant, changed_ids, principal()) == frozenset()
        assert (
            coordinator.run_once(
                tenant, "f0-paused", limit=10, source_instance_id=current.source_instance_id
            )
            == ()
        )
        lifecycle.resume_to_ready(installation_generation=current.installation_generation)
        lifecycle.activate(installation_generation=current.installation_generation)
        restarted_ledger = EvidenceLedger(canonical, clock=clock)
        assert len(restarted_ledger.get_many(tenant, changed_ids, principal())) == len(changed_ids)
        restarted_routes = DocumentRouteCoordinator(restarted_ledger, clock=clock)
        assert restarted_routes.run_once(
            tenant, "f0-restarted", limit=10, source_instance_id=current.source_instance_id
        )
        from fyralis.app.source_activation_supervisor import (
            SourceAcquisitionBindingV1,
            SourceActivationSupervisorV1,
        )
        from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
        from fyralis.app.source_native_runner import (
            GovernedNativeAcquisitionRunnerV1,
            durable_cycle_complete_probe_v1,
        )
        from fyralis.connectors.fireflies.postgres import FirefliesTranscriptCustodyStoreV1

        installation = fireflies_acquisition_installation_v1(current)
        resource = fireflies_poll_resource_v1(installation, lane=AcquisitionLaneV1.LIVE)
        live_worker = _worker(current, state, raw_objects, broker)
        live_worker.transcript_custody = FirefliesTranscriptCustodyStoreV1(source)
        runner = GovernedNativeAcquisitionRunnerV1(
            live_worker,
            (durable_cycle_complete_probe_v1(state, installation, resource),),
            now=clock.now,
        )
        monotonic = [0.0]
        supervisor = SourceActivationSupervisorV1(
            (SourceAcquisitionBindingV1(lifecycle, runner),), monotonic=lambda: monotonic[0]
        )
        clock._instant += timedelta(minutes=6)
        responses.append(
            (503, {"Retry-After": "7"}, b'{"private":"never forward provider payload"}')
        )
        before_cursor = state.cursor(installation, resource).cursor_version
        seen = len(_requests)
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert state.cursor(installation, resource).cursor_version == before_cursor
        assert len(_requests) == seen + 1
        monotonic[0] = 0.999
        assert supervisor.process_once() == 0 and len(_requests) == seen + 1
        # Preserve existing one-second 503 backoff and 30-second source resource defer.
        clock._instant += timedelta(seconds=30)
        monotonic[0] = 1.0
        responses.append((429, {"Retry-After": "7"}, b'{"private":"never forward payload"}'))
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert state.cursor(installation, resource).cursor_version == before_cursor
        monotonic[0] = 7.999
        assert supervisor.process_once() == 0 and len(_requests) == seen + 2
        clock._instant += timedelta(seconds=30)
        monotonic[0] = 8.0
        responses.extend(
            [(200, {}, _fixture("user.json")), (200, {}, b'{"data":{"transcripts":[]}}')]
        )
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.HEALTHY
        assert state.cursor(installation, resource).cursor_version == before_cursor + 1
        clock._instant += timedelta(minutes=6)
        responses.append((401, {}, b'{"private":"never forward provider payload"}'))
        assert supervisor.process_once() == 1
        assert lifecycle.snapshot.state is SourceConnectionStateV1.ACTION_REQUIRED
        assert state.cursor(installation, resource).cursor_version == before_cursor + 1
        assert not restarted_ledger.get_many(tenant, changed_ids, principal())
