"""Actual governed Calendar custody must replay independently of broker position."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_document_projection_runtime_environment as document_runtime
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.document_projection_worker import DocumentProjectionWorkerV1
from fyralis.app.google_calendar_current_authority import (
    calendar_configuration_scope_ids_v1,
    calendar_native_authority_reference_v1,
    load_current_calendar_configuration_v1,
)
from fyralis.app.google_workspace_ingestion_capability import (
    google_calendar_raw_normalizer_registration_v1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
)
from fyralis.app.source_onboarding_google_workspace_runtime import (
    GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
)
from fyralis.connectors.google_calendar import (
    GoogleCalendarAuthorizationModeV1,
    GoogleCalendarReadOnlyClientV1,
    GoogleCalendarSelectedCalendarV1,
    google_calendar_authority_digest_v1,
)
from fyralis.connectors.google_calendar.governed import GoogleCalendarGovernedAcquisitionWorker
from fyralis.connectors.google_calendar.lifecycle import (
    PostgresGoogleCalendarLifecycleState,
    google_calendar_acquisition_installation_v1,
    google_calendar_live_resources_v1,
)
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    KafkaRuntimeConfig,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v2,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import ProducerVersionsV1
from tests.app.test_local_role_entrypoint import _environment
from tests.app.test_source_onboarding_google_gmail import configuration as gmail_configuration
from tests.app.test_source_onboarding_google_workspace_services import _drive_configuration
from tests.connectors.test_google_calendar_custody import (
    CALENDAR,
    SUBJECT,
    _configuration,
    _fixture,
)
from tests.connectors.test_google_calendar_governed import _terminal_calendar_list_page
from tests.connectors.test_google_workspace_dwd import authority
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_calendar_actual_governed_repeated_offsets_and_provider_metadata(tmp_path, monkeypatch):
    now = datetime(2026, 11, 16, tzinfo=UTC)
    clock = FrozenClock(now)
    queue = []
    with (
        mock_source(queue) as (origin, _requests),
        _disposable_database() as (dsn, roles, passwords),
    ):

        def connection(role):
            conn = psycopg.connect(dsn, user=roles[role], password=passwords[role])
            bind_tenant_session(conn, "tenant-synthetic")
            return conn

        def source():
            return connection("source-runtime")

        def canonical():
            return connection("document-projection")

        base = _configuration(origin, generation=1)
        selected = base.selected_subjects[0].model_copy(
            update={
                "selected_calendars": (GoogleCalendarSelectedCalendarV1(calendar_id=CALENDAR),),
            }
        )
        current = base.model_copy(
            update={
                "authorization_mode": GoogleCalendarAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
                "selected_subjects": (selected,),
            }
        )
        delegated = authority(
            tenant_id=current.tenant_id,
            workspace_domain="example.invalid",
            allowed_subjects=(SUBJECT,),
            key_reference=GoogleWorkspaceDwdKeyReferenceV1(
                secret_id="secret://kubernetes/fyralis/google-workspace/service-account.json"
            ),
        )
        keyref = delegated.key_reference.secret_id
        # Use the exact configured native reference, not a real account or credential lookup.
        namespace, name, key = keyref.removeprefix("secret://kubernetes/").split("/")
        gmail = gmail_configuration(origin).model_copy(update={"tenant_id": current.tenant_id})
        gmail_settings = GoogleGmailSourceOnboardingRuntimeConfigV1(
            authority=delegated,
            gmail=gmail,
            directory_customer_id="C-fixture",
            administrator_subject=SUBJECT,
            canary_item_limit=2,
            secret_namespace=namespace,
            secret_name=name,
            secret_key=key,
            secret_mount_root=tmp_path / "key",
            disabled_configuration_path=tmp_path / "gmail-reviewed.json",
            activation_directory=tmp_path / "gmail-active",
        )
        drive = _drive_configuration(origin)
        drive = drive.model_copy(
            update={
                "tenant_id": current.tenant_id,
                "root_access_ceiling": drive.root_access_ceiling.model_copy(
                    update={"tenant_id": current.tenant_id}
                ),
            }
        )
        workspace = GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
            gmail=gmail_settings,
            calendar=current.model_copy(update={"enabled": False}),
            drive=drive,
            drive_impersonation_subject=SUBJECT,
            calendar_canary_item_limit=2,
            drive_canary_item_limit=2,
            calendar_disabled_configuration_path=tmp_path / "calendar-reviewed.json",
            calendar_activation_directory=tmp_path / "calendar-active",
            drive_disabled_configuration_path=tmp_path / "drive-reviewed.json",
            drive_activation_directory=tmp_path / "drive-active",
        )
        store = PostgresSourceConnectionStoreV1(source, tenant_id=current.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=current.connector_installation_id,
            installation_generation=1,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        write_private_contract(workspace.calendar_disabled_configuration_path, workspace.calendar)
        write_private_contract(
            workspace.calendar_activation_directory / "google-calendar-installation.json", current
        )
        lifecycle.record_authorization_ready(
            installation_generation=1, secret_reference=SourceSecretReferenceV1(secret_id=keyref)
        )
        lifecycle.record_authority_verified(
            installation_generation=1,
            authority_reference=calendar_native_authority_reference_v1(workspace),
        )
        lifecycle.record_scope_selected(
            installation_generation=1, scope_ids=calendar_configuration_scope_ids_v1(current)
        )
        lifecycle.record_bounded_canary_passed(installation_generation=1, item_count=1)
        lifecycle.record_ready(installation_generation=1)
        lifecycle.activate(installation_generation=1)

        def load_current():
            return load_current_calendar_configuration_v1(
                workspace, store=store, tenant_id=current.tenant_id
            )

        acquisition = PostgresAcquisitionState(source)
        state = PostgresGoogleCalendarLifecycleState(source)
        state.register_configuration(current, now=now)
        for resource in google_calendar_live_resources_v1(current):
            acquisition.register_resource(resource, now=now)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        producer = GoogleCalendarGovernedAcquisitionWorker(
            state=acquisition,
            lifecycle_state=state,
            installation=google_calendar_acquisition_installation_v1(current),
            configuration=current,
            client=GoogleCalendarReadOnlyClientV1(
                current,
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                credential_subject=SUBJECT,
                current_configuration=load_current,
            ),
            current_configuration=load_current,
            objects=objects,
            broker=broker,
            owner_id="calendar-repeat-gate",
        )
        queue.extend(
            (200, {}, body)
            for body in (
                _fixture("acl_page.json"),
                _fixture("calendar_list_page.json"),
                _fixture("events_page.json"),
                _terminal_calendar_list_page(),
            )
        )
        for index in range(4):
            assert producer.process_one(now=now + timedelta(microseconds=index)) is not None
        captures = [deserialize_raw_capture_message_v2(wire) for wire in broker.messages]
        captured = next(
            c for c in captures if json.loads(objects.read(c.object_key))["collection"] == "events"
        )
        raw = objects.read(captured.object_key)
        assert hashlib.sha256(raw).hexdigest() == captured.object_content_digest
        versions = ProducerVersionsV1(
            connector_version="google-calendar-native-v1",
            parser_version="google-calendar-parser-v1",
            normalizer_version="google-calendar-document-v1",
        )
        registration = google_calendar_raw_normalizer_registration_v1(
            load_configuration=load_current,
            producer_versions=versions,
            legacy_normalized_at=clock.now,
        )
        runtime = SimpleNamespace(
            tenant_id=current.tenant_id,
            google_workspace=workspace,
            slack_notion=None,
            machine_sources=(),
        )
        monkeypatch.setattr(
            document_runtime, "load_source_onboarding_runtime_config_v1", lambda _: runtime
        )
        monkeypatch.setattr(
            document_runtime,
            "compose_concrete_document_projection_role_process",
            lambda env, **kw: kw["capabilities"],
        )
        monkeypatch.setattr(
            document_runtime,
            "_kafka_configuration",
            lambda _: KafkaRuntimeConfig(
                bootstrap_servers="fixture.invalid:9093", client_id="calendar-repeat"
            ),
        )
        env = {
            **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["document-projection"], password=passwords["document-projection"]
            ),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_KAFKA_CLUSTER_ID": "calendar-repeat-normalized",
        }

        def compose():
            return document_runtime.compose_environment_source_document_projection_role_process(
                env,
                clock=clock,
                shutdown_requested=lambda: False,
                idle_wait=lambda: None,
                readiness=lambda: True,
            ).document_projections()

        def normalize(capture, body, offset):
            return registration.normalizer(
                capture,
                body,
                RawDeliveryV1(
                    stream_name=capture.stream_name,
                    partition=0,
                    offset=offset,
                    message=capture.model_dump_json().encode(),
                ),
            )

        def publish(output, registry, offset):
            receipts = []

            class Consumer:
                def poll(self):
                    return RawDeliveryV1(
                        stream_name=output.stream_name,
                        partition=0,
                        offset=offset,
                        message=output.payload,
                    )

                def commit_durable(self, receipt):
                    receipts.append(receipt)

            outcome = DocumentProjectionWorkerV1(
                consumer=Consumer(), registry=registry
            ).process_one()
            assert receipts and outcome.retrieval_ready

        registry = compose()
        from fyralis.connectors.document_projection import DocumentRawNormalizerV1
        from fyralis.connectors.google_calendar.replay import (
            replay_google_calendar_governed_documents_v1,
        )

        legacy = DocumentRawNormalizerV1(
            source="google_calendar",
            replay=lambda m, b, d: replay_google_calendar_governed_documents_v1(
                m,
                b,
                configuration=current,
                revision_order=d.offset,
            ),
            projection_contract=lambda _: "google_calendar.event.document.v1",
            producer_versions=versions,
            normalized_at=clock.now,
        )
        legacy_delivery = RawDeliveryV1(
            stream_name=captured.stream_name,
            partition=0,
            offset=9,
            message=captured.model_dump_json().encode(),
        )
        with pytest.raises(ValueError, match="provider observation"):
            publish(legacy(captured, raw, legacy_delivery)[0], registry, 9)
        with canonical() as conn:
            assert conn.execute("SELECT count(*) FROM evidence.document_heads").fetchone() == (0,)
        for output in normalize(captured, raw, 10):
            publish(output, registry, 10)
        evidence = EvidenceLedger(canonical, clock=clock)
        principal = PrincipalContext(
            tenant_id=current.tenant_id,
            principal_id=PrincipalId(
                "google-calendar-grounding:" + google_calendar_authority_digest_v1(current)
            ),
            policy_version=1,
        )
        with canonical() as conn:
            ids = tuple(
                row[0]
                for row in conn.execute(
                    "SELECT evidence_id FROM evidence.document_revision_sections "
                    "WHERE tenant_id=%s",
                    (current.tenant_id,),
                )
            )
        assert ids and evidence.visible_ids(current.tenant_id, ids, principal) == frozenset(ids)
        # A new broker position changes delivery custody, not immutable provider content.
        for output in normalize(captured, raw, 20):
            publish(output, compose(), 20)
        assert evidence.visible_ids(current.tenant_id, ids, principal) == frozenset(ids)
        # Real subsequent governed captures: metadata-only update, changed body, then A again.
        from fyralis.connectors.document_projection import decode_document_projection_v1
        from fyralis.evidence.errors import DocumentCommandConflict
        from fyralis.ingestion import deserialize_normalized_envelope

        original = {
            dict(value.occurrence.attributes)["google_calendar_event_id"]: value
            for output in normalize(captured, raw, 21)
            for value in (
                decode_document_projection_v1(deserialize_normalized_envelope(output.payload).root),
            )
        }
        retained_b_observation = None
        retained_observation = None
        newest_outputs = None
        latest_provider = None
        for phase in range(1, 4):
            provider = json.loads(_fixture("events_page.json"))
            target = next(item for item in provider["items"] if item["id"] == "event-series-1")
            timestamp = datetime.fromisoformat(
                target["updated"].replace("Z", "+00:00")
            ) + timedelta(hours=phase)
            target["updated"] = timestamp.isoformat().replace("+00:00", "Z")
            target["etag"] = f"provider-observation-{phase}"
            if phase == 2:
                target["summary"] = "Changed meeting body"
            body = json.dumps(provider, sort_keys=True, separators=(",", ":")).encode()
            queue.extend(
                (200, {}, value)
                for value in (
                    _fixture("acl_page.json"),
                    body,
                    _fixture("calendar_list_page.json"),
                    _terminal_calendar_list_page(),
                )
            )
            start = len(broker.messages)
            for step in range(4):
                assert (
                    producer.process_one(now=now + timedelta(minutes=6 * phase, microseconds=step))
                    is not None
                )
            assert not queue and len(broker.messages) == start + 4
            observation = next(
                c
                for c in (
                    deserialize_raw_capture_message_v2(wire) for wire in broker.messages[start:]
                )
                if json.loads(objects.read(c.object_key))["collection"] == "events"
            )
            observed_raw = objects.read(observation.object_key)
            assert hashlib.sha256(observed_raw).hexdigest() == observation.object_content_digest
            updated_outputs = normalize(observation, observed_raw, 30 + phase)
            adaptations = {
                dict(value.occurrence.attributes)["google_calendar_event_id"]: value
                for output in updated_outputs
                for value in (
                    decode_document_projection_v1(
                        deserialize_normalized_envelope(output.payload).root
                    ),
                )
            }
            if phase == 2:
                assert (
                    adaptations["event-series-1"].semantic_revision_sha256
                    != original["event-series-1"].semantic_revision_sha256
                )
            else:
                assert (
                    adaptations["event-series-1"].semantic_revision_sha256
                    == original["event-series-1"].semantic_revision_sha256
                )
            assert (
                adaptations["event-series-1"].occurrence.source_updated_at
                != original["event-series-1"].occurrence.source_updated_at
            )
            if phase == 1:
                retained_observation = next(
                    output
                    for output in updated_outputs
                    if dict(
                        decode_document_projection_v1(
                            deserialize_normalized_envelope(output.payload).root
                        ).occurrence.attributes
                    )["google_calendar_event_id"]
                    == "event-series-1"
                )
            if phase == 3:
                newest_outputs = updated_outputs
                latest_provider = provider
                break
            for output in updated_outputs:
                publish(output, compose(), 30 + phase)
            if phase == 2:
                retained_b_observation = next(
                    output
                    for output in updated_outputs
                    if dict(
                        decode_document_projection_v1(
                            deserialize_normalized_envelope(output.payload).root
                        ).occurrence.attributes
                    )["google_calendar_event_id"]
                    == "event-series-1"
                )
                with canonical() as conn:
                    before = conn.execute(
                        "SELECT count(*) FROM evidence.document_revisions"
                    ).fetchone()[0]
                for output in normalize(observation, observed_raw, 80):
                    publish(output, compose(), 80)
                with canonical() as conn:
                    assert (
                        conn.execute("SELECT count(*) FROM evidence.document_revisions").fetchone()[
                            0
                        ]
                        == before
                    )
        assert retained_observation is not None and newest_outputs is not None

        class RetainedConsumer:
            def __init__(self, outputs, base=100):
                self.outputs = list(outputs)
                self.base = base
                self.position = 0
                self.receipts = []
                self.fail_commit = False

            def poll(self):
                if self.position == len(self.outputs):
                    return None
                output = self.outputs[self.position]
                return RawDeliveryV1(
                    stream_name=output.stream_name,
                    partition=0,
                    offset=self.base + self.position,
                    message=output.payload,
                )

            def commit_durable(self, receipt):
                if self.fail_commit:
                    self.fail_commit = False
                    raise RuntimeError("injected Calendar acknowledgement loss")
                self.receipts.append(receipt)
                self.position += 1

        fresh = next(
            output
            for output in newest_outputs
            if dict(
                decode_document_projection_v1(
                    deserialize_normalized_envelope(output.payload).root
                ).occurrence.attributes
            )["google_calendar_event_id"]
            == "event-series-1"
        )
        consumer = RetainedConsumer([retained_observation, fresh])
        from fyralis.app.evidence_coordinator import PostgresPipelineDeliveryStore

        original_retirement = document_runtime.calendar_observation_superseded_v2
        with monkeypatch.context() as missing:
            missing.setattr(
                document_runtime, "calendar_observation_superseded_v2", lambda *a, **kw: False
            )
            with pytest.raises(DocumentCommandConflict):
                DocumentProjectionWorkerV1(consumer=consumer, registry=compose()).process_one()
        assert consumer.position == 0 and not consumer.receipts
        assert document_runtime.calendar_observation_superseded_v2 is original_retirement

        def fail_receipt(*args, **kwargs):
            raise RuntimeError("injected Calendar receipt failure")

        with monkeypatch.context() as fault:
            fault.setattr(PostgresPipelineDeliveryStore, "quarantine", fail_receipt)
            with pytest.raises(RuntimeError, match="receipt failure"):
                DocumentProjectionWorkerV1(consumer=consumer, registry=compose()).process_one()
        assert consumer.position == 0 and not consumer.receipts
        resumed = DocumentProjectionWorkerV1(consumer=consumer, registry=compose())
        assert resumed.process_one() is None
        assert consumer.position == 1 and consumer.receipts[0].outcome == "QUARANTINED"
        assert resumed.process_one().retrieval_ready
        assert consumer.position == 2
        # B -> fresh A completed in the SAME generation and consumer after stale A was retired.
        fresh_adaptation = decode_document_projection_v1(
            deserialize_normalized_envelope(fresh.payload).root
        )
        assert (
            evidence.current_document_lineage(
                current.tenant_id,
                current.source_instance_id,
                fresh_adaptation.occurrence.document_key,
            ).current_revision_key
            == fresh_adaptation.occurrence.revision_key
        )
        assert retained_b_observation is not None
        lost = RetainedConsumer([retained_b_observation], base=200)
        lost.fail_commit = True
        with pytest.raises(RuntimeError, match="acknowledgement loss"):
            DocumentProjectionWorkerV1(consumer=lost, registry=compose()).process_one()
        assert lost.position == 0 and not lost.receipts
        # The native fixture's reviewed successor retains the shared delegation key/scope;
        # actual human UI successor verification is independently qualified by its native gate.
        lifecycle.disconnect(installation_generation=1)
        successor = store.start_successor(
            connector_installation_id=current.connector_installation_id, predecessor_generation=1
        )
        assert successor.snapshot.selected_scope_ids == ()
        for altered_wire in (b" " + retained_b_observation.payload, b"{}"):
            altered = RetainedConsumer(
                [
                    SimpleNamespace(
                        stream_name=retained_b_observation.stream_name, payload=altered_wire
                    )
                ],
                base=200,
            )
            with pytest.raises(ValueError):
                DocumentProjectionWorkerV1(consumer=altered, registry=compose()).process_one()
            assert altered.position == 0 and not altered.receipts
        assert DocumentProjectionWorkerV1(consumer=lost, registry=compose()).process_one() is None
        assert lost.position == 1 and lost.receipts[0].outcome == "QUARANTINED"
        from fyralis.app.google_calendar_current_authority import (
            google_calendar_runtime_generation_v1,
        )

        configured2 = google_calendar_runtime_generation_v1(workspace, 2)
        current = current.model_copy(update={"installation_generation": 2})
        write_private_contract(
            configured2.calendar_disabled_configuration_path,
            current.model_copy(update={"enabled": False}),
        )
        write_private_contract(
            configured2.calendar_activation_directory / "google-calendar-installation.json", current
        )
        successor.record_authorization_ready(
            installation_generation=2, secret_reference=SourceSecretReferenceV1(secret_id=keyref)
        )
        successor.record_authority_verified(
            installation_generation=2,
            authority_reference=calendar_native_authority_reference_v1(configured2),
        )
        successor.record_scope_selected(
            installation_generation=2, scope_ids=calendar_configuration_scope_ids_v1(current)
        )
        successor.record_bounded_canary_passed(installation_generation=2, item_count=1)
        successor.record_ready(installation_generation=2)
        successor.activate(installation_generation=2)
        state.register_configuration(current, now=now + timedelta(minutes=24))
        for resource in google_calendar_live_resources_v1(current):
            acquisition.register_resource(resource, now=now + timedelta(minutes=24))
        producer2 = GoogleCalendarGovernedAcquisitionWorker(
            state=acquisition,
            lifecycle_state=state,
            installation=google_calendar_acquisition_installation_v1(current),
            configuration=current,
            client=GoogleCalendarReadOnlyClientV1(
                current,
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                credential_subject=SUBJECT,
                current_configuration=load_current,
            ),
            current_configuration=load_current,
            objects=objects,
            broker=broker,
            owner_id="calendar-repeat-successor",
        )
        assert latest_provider is not None
        start = len(broker.messages)
        queue.extend(
            (200, {}, body)
            for body in (
                _fixture("acl_page.json"),
                _fixture("calendar_list_page.json"),
                json.dumps(latest_provider, sort_keys=True, separators=(",", ":")).encode(),
                _terminal_calendar_list_page(),
            )
        )
        for step in range(4):
            assert (
                producer2.process_one(now=now + timedelta(minutes=24, microseconds=step))
                is not None
            )
        produced2 = next(
            c
            for c in (deserialize_raw_capture_message_v2(wire) for wire in broker.messages[start:])
            if json.loads(objects.read(c.object_key))["collection"] == "events"
        )
        newer_outputs = normalize(produced2, objects.read(produced2.object_key), 300)
        newer = next(
            output
            for output in newer_outputs
            if dict(
                decode_document_projection_v1(
                    deserialize_normalized_envelope(output.payload).root
                ).occurrence.attributes
            )["google_calendar_event_id"]
            == "event-series-1"
        )
        lost.outputs.append(newer)
        assert (
            DocumentProjectionWorkerV1(consumer=lost, registry=compose())
            .process_one()
            .retrieval_ready
        )
        assert lost.position == 2
        with canonical() as conn:
            assert conn.execute(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts"
            ).fetchone() == (2,)
        newer_adaptation = decode_document_projection_v1(
            deserialize_normalized_envelope(newer.payload).root
        )
        lineage = evidence.current_document_lineage(
            current.tenant_id, current.source_instance_id, newer_adaptation.occurrence.document_key
        )
        assert lineage.current_revision_key == newer_adaptation.occurrence.revision_key
        # Equal provider clock, different semantic body is an anomaly, not a terminal stale frame.
        anomalous = json.loads(json.dumps(latest_provider))
        next(item for item in anomalous["items"] if item["id"] == "event-series-1")["summary"] = (
            "Conflicting equal-clock body"
        )
        start = len(broker.messages)
        queue.extend(
            (200, {}, body)
            for body in (
                _fixture("acl_page.json"),
                json.dumps(anomalous, sort_keys=True, separators=(",", ":")).encode(),
                _fixture("calendar_list_page.json"),
                _terminal_calendar_list_page(),
            )
        )
        for step in range(4):
            assert (
                producer2.process_one(now=now + timedelta(minutes=30, microseconds=step))
                is not None
            )
        anomalous_capture = next(
            c
            for c in (deserialize_raw_capture_message_v2(wire) for wire in broker.messages[start:])
            if json.loads(objects.read(c.object_key))["collection"] == "events"
        )
        anomaly_outputs = normalize(
            anomalous_capture, objects.read(anomalous_capture.object_key), 400
        )
        anomaly = next(
            output
            for output in anomaly_outputs
            if dict(
                decode_document_projection_v1(
                    deserialize_normalized_envelope(output.payload).root
                ).occurrence.attributes
            )["google_calendar_event_id"]
            == "event-series-1"
        )
        blocked = RetainedConsumer([anomaly], base=400)
        from fyralis.evidence.errors import DocumentHeadConflict

        with pytest.raises(DocumentHeadConflict):
            DocumentProjectionWorkerV1(consumer=blocked, registry=compose()).process_one()
        assert blocked.position == 0 and not blocked.receipts
        assert (
            evidence.current_document_lineage(
                current.tenant_id,
                current.source_instance_id,
                newer_adaptation.occurrence.document_key,
            )
            == lineage
        )
        with canonical() as conn:
            assert conn.execute(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts"
            ).fetchone() == (2,)
