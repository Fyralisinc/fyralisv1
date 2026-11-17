"""Actual authenticated Gmail forms, native current generation and retained DWD key."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.document_projection_worker import (
    DocumentProjectionWorkerV1,
)
from fyralis.app.google_gmail_current_authority import (
    GmailStructuralEvidenceReaderV1,
    assert_gmail_message_current_v1,
    gmail_document_native_reference_v1,
    google_gmail_runtime_generation_v1,
    load_current_gmail_configuration_v1,
)
from fyralis.app.google_workspace_document_projection import gmail_document_ingestion_capability_v1
from fyralis.app.google_workspace_ingestion_capability import gmail_raw_normalizer_registration_v1
from fyralis.app.source_connection_lifecycle import SourceConnectionStateV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_google_gmail_runtime import (
    GoogleGmailSourceOnboardingRuntimeConfigV1,
    compose_google_gmail_source_onboarding_runtime_v1,
)
from fyralis.app.source_onboarding_google_workspace_runtime import (
    GoogleWorkspaceCurrentLifecyclesV1,
)
from fyralis.connectors.gmail import (
    GmailGovernedAcquisitionWorker,
    GmailReadOnlyClientV1,
    PostgresGmailMailboxState,
    gmail_acquisition_installation_v1,
    gmail_authority_digest_v1,
    gmail_mailbox_resource_v1,
)
from fyralis.connectors.google_workspace import dwd
from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import ProducerVersionsV1
from fyralis.objects import ObjectRegistry
from tests.app.test_source_onboarding_google_gmail import (
    configuration,
    directory,
    profile,
    response,
)
from tests.connectors.test_gmail_custody import _fixture
from tests.connectors.test_gmail_governed_acquisition import (
    _history_page,
    _label_history_page,
    _message_page,
)
from tests.connectors.test_google_workspace_dwd import (
    CapturingOpener,
    authority,
    private_key_pem,
    service_account_json,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
def test_native_gmail_reviewed_successor_same_key_and_restart(tmp_path, monkeypatch):
    rows = [directory(suspended=True)]
    # Each successful review: connect, select, canary Directory, profile, references, activate.
    successful = [directory(bob_suspended=False)] * 3 + [
        profile(),
        response({"resultSizeEstimate": 0}),
        directory(bob_suspended=False),
    ]
    rows += [*successful[:1], directory(bob_suspended=False), *successful[1:], *successful]
    rows += [
        profile(),
        (200, {}, _message_page()),
        (200, {}, _fixture("message_normalization.json")),
        (200, {}, _fixture("attachment.json")),
    ]
    changed = json.loads(_fixture("message_normalization.json"))
    changed["historyId"] = "987654350"
    changed["labelIds"] = [*changed["labelIds"], "STARRED"]
    deletion = json.loads(_history_page(deleted=True, marker="987654360"))
    deletion["history"][0]["messagesAdded"] = [
        {"message": {"id": "message-004", "threadId": "thread-002"}}
    ]
    peer = json.loads(_fixture("message_normalization.json"))
    peer.update(id="message-004", threadId="thread-002", historyId="987654360")
    peer["internalDate"] = str(int(peer["internalDate"]) + 1000)
    rows += [
        (200, {}, _label_history_page()),
        response(changed),
        (200, {}, _fixture("attachment.json")),
        response(deletion),
        response(peer),
        (200, {}, _fixture("attachment.json")),
    ]
    rows += successful
    rows += [
        profile(),
        response(
            {"messages": [{"id": "message-004", "threadId": "thread-002"}], "resultSizeEstimate": 1}
        ),
        response(peer),
        (200, {}, _fixture("attachment.json")),
    ]
    tokens = CapturingOpener(
        [b'{"access_token":"synthetic-token","expires_in":3600,"token_type":"Bearer"}'] * 30
    )
    monkeypatch.setattr(dwd, "build_opener", lambda *args: tokens)
    with (
        mock_source(rows) as (base_url, requests),
        _disposable_database() as (dsn, roles, passwords),
    ):

        def connect():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            try:
                bind_tenant_session(connection, "tenant-atlas")
                return connection
            except BaseException:
                connection.close()
                raise

        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-atlas")
        mount = tmp_path / "key"
        mount.mkdir()
        key = service_account_json(private_key_pem()).get_secret_value()
        key_path = mount / "service-account.json"
        key_path.write_text(key)
        key_path.chmod(0o600)
        keyref = "secret://kubernetes/fyralis/google-workspace/service-account.json"
        settings = GoogleGmailSourceOnboardingRuntimeConfigV1(
            authority=authority().model_copy(
                update={
                    "key_reference": GoogleWorkspaceDwdKeyReferenceV1(secret_id=keyref),
                }
            ),
            gmail=configuration(base_url).model_copy(update={"query": None, "label_ids": ()}),
            directory_base_url=base_url,
            directory_customer_id="C-atlas",
            administrator_subject="alice@example.com",
            canary_item_limit=2,
            secret_namespace="fyralis",
            secret_name="google-workspace",
            secret_mount_root=mount,
            disabled_configuration_path=tmp_path / "reviewed.json",
            activation_directory=tmp_path / "active",
        )

        def compose():
            return compose_google_gmail_source_onboarding_runtime_v1(
                settings,
                origin="https://fyralis.example",
                store=store,
            )

        runtime = compose()
        app = runtime.mounted_app
        group = GoogleWorkspaceCurrentLifecyclesV1({"gmail": runtime.binding})

        def post(action, generation, *, mailbox=(), csrf="csrf", origin="https://fyralis.example"):
            fields = [("csrf_token", csrf), ("generation", str(generation))]
            fields += [("mailbox", value) for value in mailbox]
            return app.handle(
                "POST",
                action,
                {
                    "content-type": "application/x-www-form-urlencoded",
                    "origin": origin,
                },
                urlencode(fields).encode(),
                csrf_token="csrf",
            )

        assert app.handle("GET", "/", {}, b"", csrf_token="csrf").status == 200
        assert not requests
        assert post("/connect", 1, csrf="wrong").status == 403
        assert post("/connect", 1, origin="https://foreign.example").status == 403
        assert not requests
        # Mistaken suspended administrator receives safe feedback; same key can be corrected.
        failed = post("/connect", 1)
        assert failed.status == 400 and b"active administrator" in failed.body
        assert runtime.binding.current_lifecycle().snapshot.state is (
            SourceConnectionStateV1.AUTHORIZATION_READY
        )
        assert post("/connect", 1).status == 303
        # A process restart has no ephemeral inventory: explicit reverify, no GET provider calls.
        calls = len(requests)
        restarted = compose()
        view = restarted.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert b"Reverify and refresh mailbox discovery" in view.body
        assert len(requests) == calls
        app = restarted.mounted_app
        assert post("/connect", 1).status == 303
        assert post("/selection", 1, mailbox=("alice@example.com", "bob@example.com")).status == 303
        assert post("/activate", 1).status == 400
        for action in ("/canary", "/ready", "/activate"):
            assert post(action, 1).status == 303
        previous = app._current()  # Capture a real old closure to prove fencing after successor.
        assert load_current_gmail_configuration_v1(settings, store=store, tenant_id="tenant-atlas")
        first_bytes = settings.disabled_configuration_path.read_bytes()
        calls = len(requests)
        assert post("/selection", 1, mailbox=("alice@example.com",)).status == 400
        assert settings.disabled_configuration_path.read_bytes() == first_bytes
        assert len(requests) == calls
        # Supervisor-owned terminal state remains renderable and correctable without provider GETs.
        runtime.binding.current_lifecycle().require_action(installation_generation=1)
        calls = len(requests)
        attention = app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert (
            b"needs attention" in attention.body
            and b"Start reviewed Gmail reconnect" in attention.body
        )
        assert len(requests) == calls
        assert post("/reconnect", 1, csrf="wrong").status == 403
        assert post("/reconnect", 1).status == 303
        assert group["gmail"].snapshot.installation_generation == 2
        assert group["gmail"].snapshot.state is SourceConnectionStateV1.SETUP
        assert (
            load_current_gmail_configuration_v1(settings, store=store, tenant_id="tenant-atlas")
            is None
        )
        calls = len(requests)
        with pytest.raises(ValueError, match="no longer current"):
            previous._bridge.run_canary(installation_generation=1)
        assert len(requests) == calls
        assert post("/connect", 1).status == 400
        assert post("/connect", 2).status == 303
        assert post("/selection", 2, mailbox=("alice@example.com",)).status == 303
        for action in ("/canary", "/ready", "/activate"):
            assert post(action, 2).status == 303
        effective = google_gmail_runtime_generation_v1(settings, 2)
        assert effective.disabled_configuration_path.is_file()
        assert settings.disabled_configuration_path.read_bytes() == first_bytes
        current = load_current_gmail_configuration_v1(
            settings, store=store, tenant_id="tenant-atlas"
        )
        assert current.installation_generation == 2
        assert tuple(m.email_address for m in current.selected_mailboxes) == ("alice@example.com",)
        calls = len(requests)
        final = compose()
        view = final.mounted_app.handle("GET", "/", {}, b"", csrf_token="csrf")
        assert b"Gmail connected" in view.body and b"domainwidedelegation" in view.body
        assert final.binding.current_lifecycle().snapshot.installation_generation == 2
        assert len(requests) == calls
        assert key_path.read_text() == key
        assert b"private_key" not in view.body

        # Actual governed producer (not a hand-built replay bundle) through the existing owner.
        now = datetime(2026, 11, 16, tzinfo=UTC)
        clock = FrozenClock(now)
        acquisition = PostgresAcquisitionState(connect)
        installation = gmail_acquisition_installation_v1(current)
        acquisition.register_installation(installation, now=now)
        acquisition.register_resource(
            gmail_mailbox_resource_v1(installation, mailbox_address="alice@example.com"),
            now=now,
        )
        raw_objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()

        def load_current():
            return load_current_gmail_configuration_v1(
                settings, store=store, tenant_id="tenant-atlas"
            )

        worker = GmailGovernedAcquisitionWorker(
            state=acquisition,
            mailbox_state=PostgresGmailMailboxState(connect),
            installation=installation,
            configuration=current,
            client=GmailReadOnlyClientV1(
                current,
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
                credential_mailbox_address="alice@example.com",
                current_configuration=load_current,
            ),
            current_configuration=load_current,
            objects=raw_objects,
            broker=broker,
            owner_id="gmail-real-producer-gate",
            live_poll_interval=timedelta(minutes=5),
        )
        assert worker.process_one(now=now) is not None
        captures = [deserialize_raw_capture_message(wire) for wire in broker.messages]
        message_capture = next(c for c in captures if c.resource_kind == "gmail_message_bundle")
        body = raw_objects.read(message_capture.object_key)
        assert hashlib.sha256(body).hexdigest() == message_capture.object_content_digest
        assert json.loads(body)["installation_generation"] == 2

        def canonical():
            connection = psycopg.connect(
                dsn, user=roles["document-projection"], password=passwords["document-projection"]
            )
            bind_tenant_session(connection, "tenant-atlas")
            return connection

        evidence = EvidenceLedger(canonical, clock=clock)

        def native_reference(config):
            return gmail_document_native_reference_v1(settings, config, canonical)

        registry = ObjectRegistry(
            canonical,
            GmailStructuralEvidenceReaderV1(canonical, evidence, load_current, native_reference),
            clock=clock,
        )

        def validate_message(config, adaptation, digest):
            attributes = dict(adaptation.occurrence.attributes)
            assert_gmail_message_current_v1(
                config,
                mailbox_address=attributes["gmail_mailbox_address"],
                message_id=attributes["gmail_message_id"],
                thread_id=attributes["gmail_thread_id"],
                raw_content_digest=digest,
                connect=canonical,
            )

        capability = gmail_document_ingestion_capability_v1(
            configuration=settings.gmail,
            current_configuration=load_current,
            producer_versions=ProducerVersionsV1(
                connector_version="gmail-native-v1",
                parser_version="gmail-parser-v1",
                normalizer_version="gmail-document-v1",
            ),
            evidence=evidence,
            objects=registry,
            native_authority_reference=native_reference,
            validate_message=validate_message,
        )
        delivery = RawDeliveryV1(
            stream_name=message_capture.stream_name,
            partition=0,
            offset=0,
            message=message_capture.model_dump_json().encode(),
        )
        registration = gmail_raw_normalizer_registration_v1(
            load_configuration=load_current,
            producer_versions=ProducerVersionsV1(
                connector_version="gmail-native-v1",
                parser_version="gmail-parser-v1",
                normalizer_version="gmail-document-v1",
            ),
            legacy_normalized_at=clock.now,
        )
        outputs = registration.normalizer(message_capture, body, delivery)
        from fyralis.ingestion import deserialize_normalized_envelope

        assert len(outputs) == 1
        envelope = deserialize_normalized_envelope(outputs[0].payload).root
        capability.document_projection.authority_check(envelope.authority_assertion)
        assert capability.document_projection.projector(envelope).retrieval_ready
        with canonical() as connection:
            ids = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT evidence_id FROM evidence.document_revision_sections "
                    "WHERE tenant_id=%s",
                    ("tenant-atlas",),
                )
            )
        principal = PrincipalContext(
            tenant_id="tenant-atlas",
            principal_id=PrincipalId("gmail-grounding:" + gmail_authority_digest_v1(current)),
            policy_version=1,
        )
        assert ids and evidence.visible_ids("tenant-atlas", ids, principal) == frozenset(ids)
        assert len(evidence.get_many("tenant-atlas", ids, principal)) == len(ids)

        # Actual metadata-only provider history must preserve canonical content and reads.
        assert worker.process_one(now=now + timedelta(microseconds=1)) is not None
        latest_captures = [deserialize_raw_capture_message(wire) for wire in broker.messages]
        metadata_capture = [
            c for c in latest_captures if c.resource_kind == "gmail_message_bundle"
        ][-1]
        assert metadata_capture.object_content_digest != message_capture.object_content_digest
        metadata_body = raw_objects.read(metadata_capture.object_key)
        metadata_delivery = RawDeliveryV1(
            stream_name=metadata_capture.stream_name,
            partition=0,
            offset=1,
            message=metadata_capture.model_dump_json().encode(),
        )
        metadata_output = registration.normalizer(
            metadata_capture, metadata_body, metadata_delivery
        )
        metadata_envelope = deserialize_normalized_envelope(metadata_output[0].payload).root
        assert capability.document_projection.projector(metadata_envelope).retrieval_ready
        assert evidence.visible_ids("tenant-atlas", ids, principal) == frozenset(ids)
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM evidence.document_revision_sections WHERE tenant_id=%s",
                ("tenant-atlas",),
            ).fetchone()[0] == len(ids)
        from fyralis.workflows import DocumentRouteCoordinator

        assert DocumentRouteCoordinator(evidence, clock=clock).run_once(
            "tenant-atlas",
            "gmail-availability-gate",
            source_instance_id=current.source_instance_id,
        )
        with canonical() as connection:
            event_ids = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s",
                    ("tenant-atlas",),
                )
            )

        def downstream_connect():
            connection = psycopg.connect(
                dsn, user=roles["assimilation"], password=passwords["assimilation"]
            )
            bind_tenant_session(connection, "tenant-atlas")
            return connection

        downstream = EvidenceLedger(downstream_connect, clock=clock)
        assert downstream.claim_outbox_events(
            "tenant-atlas",
            event_ids,
            "availability-gate",
            now + timedelta(minutes=2),
        )
        downstream.release_outbox_batch("tenant-atlas", event_ids, "availability-gate")
        # The provider's actual history deletion is committed by the existing mailbox owner.
        assert worker.process_one(now=now + timedelta(minutes=6)) is not None
        deleted = PostgresGmailMailboxState(connect).current(
            current, "alice@example.com", "message-003"
        )
        assert deleted.lifecycle_state == "deleted"
        assert not evidence.get_many("tenant-atlas", ids, principal)
        assert not downstream.claim_outbox_events(
            "tenant-atlas",
            event_ids,
            "availability-gate",
            now + timedelta(minutes=6),
        )
        with pytest.raises((ValueError, PermissionError)):
            capability.document_projection.projector(metadata_envelope)
        assert not evidence.get_many("tenant-atlas", ids, principal)
        peer_capture = next(
            c
            for c in (deserialize_raw_capture_message(wire) for wire in broker.messages)
            if c.resource_kind == "gmail_message_bundle"
            and c.resource_id == "alice@example.com:message-004"
        )
        peer_delivery = RawDeliveryV1(
            stream_name=peer_capture.stream_name,
            partition=0,
            offset=2,
            message=peer_capture.model_dump_json().encode(),
        )
        peer_output = registration.normalizer(
            peer_capture,
            raw_objects.read(peer_capture.object_key),
            peer_delivery,
        )[0]

        class StickyConsumer:
            def __init__(self):
                self.position = 0
                self.receipts = []
                self.fail_commit_once = False
                self.queue = [metadata_output[0], peer_output]

            def poll(self):
                if self.position == len(self.queue):
                    return None
                output = self.queue[self.position]
                return RawDeliveryV1(
                    stream_name=output.stream_name,
                    partition=0,
                    offset=self.position,
                    message=output.payload,
                )

            def commit_durable(self, receipt):
                if self.fail_commit_once:
                    self.fail_commit_once = False
                    raise RuntimeError("injected offset acknowledgement loss")
                self.receipts.append(receipt)
                self.position += 1

        consumer = StickyConsumer()
        # Retain the actual environment factory: native current-loader and trusted journal key.
        from types import SimpleNamespace

        from psycopg.conninfo import make_conninfo

        from fyralis.app import source_document_projection_runtime_environment as factory_module
        from fyralis.app.commands import RuntimeRole
        from fyralis.app.source_onboarding_google_workspace_runtime import (
            GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
        )
        from tests.app.test_local_role_entrypoint import _environment
        from tests.app.test_source_onboarding_google_workspace_services import (
            _calendar_configuration,
            _drive_configuration,
        )

        workspace = GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
            gmail=settings,
            calendar=_calendar_configuration(base_url),
            drive=_drive_configuration(base_url),
            drive_impersonation_subject="alice@example.com",
            calendar_canary_item_limit=2,
            drive_canary_item_limit=2,
            calendar_disabled_configuration_path=tmp_path / "calendar-reviewed.json",
            calendar_activation_directory=tmp_path / "calendar-active",
            drive_disabled_configuration_path=tmp_path / "drive-reviewed.json",
            drive_activation_directory=tmp_path / "drive-active",
        )
        runtime_config = SimpleNamespace(
            tenant_id="tenant-atlas",
            slack_notion=None,
            machine_sources=(),
            google_workspace=workspace,
        )
        monkeypatch.setattr(
            factory_module, "load_source_onboarding_runtime_config_v1", lambda path: runtime_config
        )
        monkeypatch.setattr(
            factory_module,
            "compose_concrete_document_projection_role_process",
            lambda environment, **kwargs: kwargs["capabilities"],
        )
        environment = {
            **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["document-projection"], password=passwords["document-projection"]
            ),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/protected/onboarding.json",
            "FYRALIS_KAFKA_CLUSTER_ID": "gmail-trusted-normalized",
        }
        from fyralis.connectors.runtime import KafkaRuntimeConfig

        monkeypatch.setattr(
            factory_module,
            "_kafka_configuration",
            lambda env: KafkaRuntimeConfig(
                bootstrap_servers="fixture.invalid:9093",
                client_id="gmail-native",
                security_protocol="SSL",
            ),
        )

        def compose_registry():
            return factory_module.compose_environment_source_document_projection_role_process(
                environment,
                clock=clock,
                shutdown_requested=lambda: False,
                idle_wait=lambda: None,
                readiness=lambda: True,
            ).document_projections()

        registrations = compose_registry()
        from fyralis.app.evidence_coordinator import PostgresPipelineDeliveryStore
        from fyralis.app.google_gmail_current_authority import (
            gmail_deleted_message_has_known_custody_v1,
        )
        from fyralis.ingestion import serialize_normalized_envelope_v1

        assert not gmail_deleted_message_has_known_custody_v1(
            current,
            mailbox_address="alice@example.com",
            message_id="unknown",
            thread_id="thread-001",
            raw_content_digest=metadata_capture.object_content_digest,
            connect=canonical,
        )
        for output in (metadata_output[0], peer_output):
            normal = deserialize_normalized_envelope(output.payload)
            bad_normal = normal.model_copy(
                update={
                    "root": normal.root.model_copy(
                        update={
                            "raw_lineage": normal.raw_lineage.model_copy(
                                update={"raw_content_digest": "f" * 64}
                            ),
                        }
                    )
                }
            )
            untrusted = StickyConsumer()
            untrusted.queue = [
                SimpleNamespace(
                    stream_name=output.stream_name,
                    payload=serialize_normalized_envelope_v1(bad_normal),
                )
            ]
            with pytest.raises(PermissionError):
                DocumentProjectionWorkerV1(consumer=untrusted, registry=registrations).process_one()
            assert untrusted.position == 0 and not untrusted.receipts
        malformed = StickyConsumer()
        malformed.queue = [
            SimpleNamespace(stream_name=metadata_output[0].stream_name, payload=b"{}")
        ]
        with pytest.raises(ValueError):
            DocumentProjectionWorkerV1(consumer=malformed, registry=registrations).process_one()
        assert malformed.position == 0 and not malformed.receipts
        queue_worker = DocumentProjectionWorkerV1(consumer=consumer, registry=registrations)

        def journal_failure(*args, **kwargs):
            raise RuntimeError("injected terminal receipt failure")

        with monkeypatch.context() as fault:
            fault.setattr(PostgresPipelineDeliveryStore, "quarantine", journal_failure)
            with pytest.raises(RuntimeError, match="terminal receipt failure"):
                queue_worker.process_one()
        assert consumer.position == 0 and not consumer.receipts
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts"
            ).fetchone() == (0,)
        consumer.fail_commit_once = True
        with pytest.raises(RuntimeError, match="acknowledgement loss"):
            queue_worker.process_one()
        assert consumer.position == 0 and not consumer.receipts
        with canonical() as connection:
            terminal = connection.execute(
                "SELECT cluster_id,payload_digest,reason FROM ingestion.pipeline_delivery_receipts"
            ).fetchall()
        assert terminal == [
            (
                "gmail-trusted-normalized",
                hashlib.sha256(metadata_output[0].payload).hexdigest(),
                "retired_managed_gmail_delivery",
            )
        ]
        # A reviewed successor can be allocated after DB commit but before the lost ACK retries.
        assert post("/reconnect", 2).status == 303
        assert group["gmail"].snapshot.installation_generation == 3
        assert group["gmail"].snapshot.state is SourceConnectionStateV1.SETUP
        for altered_wire in (b" " + metadata_output[0].payload, b"{}"):
            altered = StickyConsumer()
            altered.queue = [
                SimpleNamespace(
                    stream_name=metadata_output[0].stream_name,
                    payload=altered_wire,
                )
            ]
            with pytest.raises(ValueError):
                DocumentProjectionWorkerV1(
                    consumer=altered, registry=compose_registry()
                ).process_one()
            assert altered.position == 0 and not altered.receipts
        # Recompose the actual factory; the same pending queue frame reuses its durable receipt.
        restarted_worker = DocumentProjectionWorkerV1(
            consumer=consumer, registry=compose_registry()
        )
        assert restarted_worker.process_one() is None
        assert consumer.position == 1 and consumer.receipts[0].outcome == "QUARANTINED"
        # The queued peer from the predecessor is also retired, never silently promoted.
        assert restarted_worker.process_one() is None
        assert consumer.position == 2 and consumer.receipts[1].outcome == "QUARANTINED"
        for action in ("/connect", "/selection", "/canary", "/ready", "/activate"):
            fields = {"mailbox": ("alice@example.com",)} if action == "/selection" else {}
            assert post(action, 3, **fields).status == 303
        current = load_current_gmail_configuration_v1(
            settings, store=store, tenant_id="tenant-atlas"
        )
        assert current.installation_generation == 3
        principal = PrincipalContext(
            tenant_id="tenant-atlas",
            principal_id=PrincipalId("gmail-grounding:" + gmail_authority_digest_v1(current)),
            policy_version=1,
        )
        installation3 = gmail_acquisition_installation_v1(current)
        acquisition.register_installation(installation3, now=now + timedelta(minutes=12))
        acquisition.register_resource(
            gmail_mailbox_resource_v1(installation3, mailbox_address="alice@example.com"),
            now=now + timedelta(minutes=12),
        )
        calls = len(requests)
        from fyralis.connectors.runtime import AcquisitionStateConflict

        with pytest.raises(AcquisitionStateConflict):
            worker.process_one(now=now + timedelta(minutes=12))
        assert len(requests) == calls
        successor_worker = GmailGovernedAcquisitionWorker(
            state=acquisition,
            mailbox_state=PostgresGmailMailboxState(connect),
            installation=installation3,
            configuration=current,
            client=GmailReadOnlyClientV1(
                current,
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic-token")),
                credential_mailbox_address="alice@example.com",
                current_configuration=load_current,
            ),
            current_configuration=load_current,
            objects=raw_objects,
            broker=broker,
            owner_id="gmail-successor-real-producer",
            live_poll_interval=timedelta(minutes=5),
        )
        assert successor_worker.process_one(now=now + timedelta(minutes=12)) is not None
        successor_capture = next(
            c
            for c in (deserialize_raw_capture_message(wire) for wire in broker.messages)
            if c.installation_generation == 3 and c.resource_kind == "gmail_message_bundle"
        )
        successor_delivery = RawDeliveryV1(
            stream_name=successor_capture.stream_name,
            partition=0,
            offset=3,
            message=successor_capture.model_dump_json().encode(),
        )
        successor_output = registration.normalizer(
            successor_capture,
            raw_objects.read(successor_capture.object_key),
            successor_delivery,
        )[0]
        consumer.queue.append(successor_output)
        assert restarted_worker.process_one().retrieval_ready
        assert consumer.position == 3
        assert not evidence.get_many("tenant-atlas", ids, principal)
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM ingestion.pipeline_delivery_receipts"
            ).fetchone() == (2,)
            all_ids = {
                row[0]
                for row in connection.execute(
                    "SELECT evidence_id FROM evidence.document_revision_sections "
                    "WHERE tenant_id=%s",
                    ("tenant-atlas",),
                )
            }
        peer_ids = tuple(all_ids - set(ids))
        assert peer_ids and evidence.visible_ids("tenant-atlas", peer_ids, principal) == frozenset(
            peer_ids
        )
        assert DocumentRouteCoordinator(evidence, clock=clock).run_once(
            "tenant-atlas",
            "gmail-peer-routes",
            source_instance_id=current.source_instance_id,
        )
        with canonical() as connection:
            peer_events = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT event_id FROM evidence.route_outbox WHERE tenant_id=%s",
                    ("tenant-atlas",),
                )
                if row[0] not in event_ids
            )
        assert peer_events and downstream.claim_outbox_events(
            "tenant-atlas",
            peer_events,
            "gmail-peer",
            now + timedelta(minutes=2),
        )


def test_gmail_provider_order_preserves_explicit_replay_contract():
    from fyralis.connectors.gmail import normalize_gmail_message_bundle_v1
    from tests.connectors.test_document_source_replay import _case

    config, raw, message, replay = _case("gmail")
    managed = replay(message, raw, configuration=config, revision_order=None)[0]
    explicit = replay(message, raw, configuration=config, revision_order=7)[0]
    assert managed.occurrence.revision_order == (
        normalize_gmail_message_bundle_v1(raw).internal_date_milliseconds
    )
    assert explicit.occurrence.revision_order == 7
    with pytest.raises(ValueError, match="nonnegative"):
        replay(message, raw, configuration=config, revision_order=-1)
