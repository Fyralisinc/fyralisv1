"""D0: existing Drive custody/hydration under the intended managed principals."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
)
from fyralis.app.google_drive_initial_hydration import (
    GoogleDriveInitialHydrationWorker,
    PostgresGoogleDriveInitialHydrationWork,
)
from fyralis.connectors import (
    GoogleDriveGovernedAcquisitionWorker,
    GoogleDrivePermissionBindingV1,
    GoogleDriveProviderFreeClientV1,
    GoogleDriveSecretReferenceV1,
    PostgresGoogleDriveDocumentState,
    PostgresGoogleDriveRootCustody,
    google_drive_acquisition_installation_v1,
    google_drive_authority_digest_v1,
    google_drive_selected_root_resources_v1,
)
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    deserialize_raw_capture_message_v2,
)
from tests.connectors.test_google_drive_file_content_custody import _sheet_payload
from tests.connectors.test_google_drive_governed_worker_postgres import _registered_state
from tests.connectors.test_google_drive_inventory_document_read import _drive_responses
from tests.connectors.test_google_drive_permission_entitlement import _policy
from tests.connectors.test_google_drive_permission_fence import _permission
from tests.connectors.test_google_drive_provider_free_inventory import (
    _authority,
    _config,
    _file,
    _raw,
)
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database

NOW = datetime(2026, 11, 16, tzinfo=UTC)


class AppendOnlyBroker(InMemoryRawBroker):
    """Match Kafka confirmation: repeated message keys receive new durable offsets."""

    def publish_confirmed(self, **kwargs):
        self._receipts.pop(kwargs["message_key"], None)
        return super().publish_confirmed(**kwargs)


class AppendOnlyNormalizationBroker(InMemoryNormalizationBroker):
    def publish_confirmed(self, output):
        self._receipts.pop((output.kind, output.message_key), None)
        return super().publish_confirmed(output)


@pytest.mark.postgres
def test_drive_native_root_custody_uses_source_runtime_nonowner():
    with _disposable_database() as (dsn, roles, passwords):

        def source():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, _authority().tenant_id)
            return connection

        authority, installation, acquisition, _ = _registered_state(source)
        roots = PostgresGoogleDriveRootCustody(source)
        objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
        with mock_source(_drive_responses()[:5]) as (url, requests):
            worker = GoogleDriveGovernedAcquisitionWorker(
                state=acquisition,
                custody_state=roots,
                installation=installation,
                authority=authority,
                client=GoogleDriveProviderFreeClientV1(
                    _config(url),
                    SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                    current_authority=lambda: authority,
                ),
                objects=objects,
                broker=broker,
                owner_id="drive-D0",
            )
            receipt = worker.process_one(now=NOW)
        assert receipt is not None
        assert roots.current(authority, "folder-root") == receipt
        assert len(requests) == objects.write_count == broker.publish_count == 5


KEYREF = "secret://kubernetes/fyralis/google-workspace/service-account.json"


def _capture_doc_and_sheet(source, *, generation=None, objects=None, broker=None, now=NOW):
    authority = _authority()
    if generation is not None:
        authority = authority.model_copy(update={"installation_generation": generation})
    installation = google_drive_acquisition_installation_v1(
        authority,
        authority_digest=google_drive_authority_digest_v1(authority),
        credential_reference=GoogleDriveSecretReferenceV1(secret_id=KEYREF),
    )
    acquisition = PostgresAcquisitionState(source)
    acquisition.register_installation(installation, now=now)
    for resource in google_drive_selected_root_resources_v1(installation, authority=authority):
        acquisition.register_resource(resource, now=now)
    roots = PostgresGoogleDriveRootCustody(source)
    objects = InMemoryRawObjectStore() if objects is None else objects
    broker = AppendOnlyBroker() if broker is None else broker
    doc = _file("doc-child", "Child", "application/vnd.google-apps.document", parent="folder-root")
    sheet = _file(
        "sheet-child", "Child", "application/vnd.google-apps.spreadsheet", parent="folder-root"
    )
    root_responses = _drive_responses()[:5]
    root_responses[3] = (200, {}, _raw({"files": [doc, sheet]}))
    permission = _permission(authority.provider_principal_id, "user", "reader", inherited=False)
    permission["emailAddress"] = "alice@example.com"
    permission_page = (200, {}, _raw({"kind": "drive#permissionList", "permissions": [permission]}))
    responses = list(root_responses)
    for metadata in (doc, sheet):
        responses += [
            (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
            permission_page,
            (200, {}, _raw(metadata)),
            (200, {}, _raw(metadata)),
            permission_page,
        ]
    document = json.loads(
        Path("tests/connectors/fixtures/google_drive/google_doc_structural_v1.json").read_bytes()
    )
    document["documentId"] = "doc-child"
    with (
        mock_source(responses) as (url, requests),
        mock_source([(200, {}, _raw(document))]) as (docs_url, _),
        mock_source([(200, {}, _raw(_sheet_payload()))]) as (sheets_url, _),
    ):
        config = _config(url).model_copy(
            update={
                "authority": authority,
                "docs_base_url": docs_url,
                "sheets_base_url": sheets_url,
            }
        )
        client = GoogleDriveProviderFreeClientV1(
            config,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda root: roots.current(authority, root),
        )
        root = GoogleDriveGovernedAcquisitionWorker(
            state=acquisition,
            custody_state=roots,
            installation=installation,
            authority=authority,
            client=client,
            objects=objects,
            broker=broker,
            owner_id="D0-root",
        ).process_one(now=now)
        assert root is not None
        policy = _policy(
            authority,
            root.authority_digest,
            GoogleDrivePermissionBindingV1(
                permission_id=authority.provider_principal_id,
                grantee_type="user",
                fyralis_subject_id="principal-alice",
                provider_email_address="alice@example.com",
            ),
        )
        policy = policy.model_copy(
            update={
                "policy_version": f"workspace-dwd-generation-{authority.installation_generation}"
            }
        )
        documents = PostgresGoogleDriveDocumentState(source)

        def hydration():
            return GoogleDriveInitialHydrationWorker(
                authority=authority,
                permission_policy=policy,
                roots=roots,
                work=PostgresGoogleDriveInitialHydrationWork(source),
                acquisition=GoogleDriveCurrentFileAcquisitionService(
                    client=client,
                    roots=roots,
                    documents=documents,
                    objects=objects,
                    broker=broker,
                ),
                objects=objects,
                owner_id="D0-hydration",
            )

        worker = hydration()
        assert not worker.initial_sync_complete()
        completed = [worker.process_one(now=now), worker.process_one(now=now)]
        assert [item.claim.file_id for item in completed] == ["doc-child", "sheet-child"]
        assert all(item.outcome == "selected" for item in completed)
        assert worker.initial_sync_complete()
        assert hydration().process_one(now=now) is None
        assert hydration().initial_sync_complete()
        assert len(requests) == 15
    return authority, config, policy, objects, broker, documents


@pytest.mark.postgres
def test_drive_native_doc_and_sheet_permission_fenced_hydration_restart():
    with _disposable_database() as (dsn, roles, passwords):

        def source():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, _authority().tenant_id)
            return connection

        authority, _, _, objects, _, documents = _capture_doc_and_sheet(source)
        for file_id in ("doc-child", "sheet-child"):
            assert documents.current_selection(authority, file_id, objects=objects) is not None


@pytest.mark.postgres
def test_drive_native_current_read_closes_on_managed_pause(tmp_path, monkeypatch):
    from fyralis.app.document_projection_worker import (
        DocumentProjectionWorkerV1,
    )
    from fyralis.app.google_workspace_ingestion_capability import (
        google_drive_raw_normalizer_registration_v1,
    )
    from fyralis.app.source_connection_lifecycle import (
        SourceConnectionLifecycleV1,
        SourceSecretReferenceV1,
    )
    from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
    from fyralis.connectors.runtime import RawDeliveryV1
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
    from fyralis.ingestion import ProducerVersionsV1

    with _disposable_database() as (dsn, roles, passwords):

        def connect(role):
            connection = psycopg.connect(dsn, user=roles[role], password=passwords[role])
            bind_tenant_session(connection, _authority().tenant_id)
            return connection

        def source():
            return connect("source-runtime")

        def canonical():
            return connect("document-projection")

        def reader():
            return connect("document-projection")

        authority, config, policy, objects, broker, documents = _capture_doc_and_sheet(source)
        workspace = _workspace(tmp_path, config)
        from fyralis.app.source_onboarding import write_private_contract

        write_private_contract(
            workspace.drive_disabled_configuration_path,
            config.model_copy(
                update={"authority": authority.model_copy(update={"enabled": False})}
            ),
        )
        write_private_contract(
            workspace.drive_activation_directory / "google-drive-installation.json", config
        )
        write_private_contract(
            workspace.drive_activation_directory / "google-drive-permission-policy.json", policy
        )
        from fyralis.app.google_drive_native_current_authority import (
            drive_native_authority_reference_v1,
            load_current_drive_approval_v1,
        )

        store = PostgresSourceConnectionStoreV1(source, tenant_id=authority.tenant_id)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        generation = authority.installation_generation
        lifecycle.record_authorization_ready(
            installation_generation=generation,
            secret_reference=SourceSecretReferenceV1(secret_id=KEYREF),
        )
        lifecycle.record_authority_verified(
            installation_generation=generation,
            authority_reference=drive_native_authority_reference_v1(workspace),
        )
        lifecycle.record_scope_selected(
            installation_generation=generation, scope_ids=("folder-root",)
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=2)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        versions = ProducerVersionsV1(
            connector_version="google_drive-native-v1",
            parser_version="google_drive-parser-v1",
            normalizer_version="google-drive-document-v1",
        )
        raw_normalizer = google_drive_raw_normalizer_registration_v1(
            load_configuration=lambda: (
                None if current_approval() is None else current_approval().configuration
            ),
            producer_versions=versions,
            legacy_normalized_at=lambda: clock.now(),
            validate_current_selection=lambda adaptation: validate_raw_selection(adaptation),
        )
        clock = FrozenClock(NOW)

        def current_approval():
            return load_current_drive_approval_v1(
                workspace, store=store, tenant_id=authority.tenant_id
            )

        assert current_approval() is not None

        def validate_raw_selection(adaptation):
            from fyralis.app.google_drive_native_current_authority import (
                assert_drive_current_selection_v1,
            )

            approval = current_approval()
            assert approval is not None
            try:
                assert_drive_current_selection_v1(source, approval, adaptation)
            except PermissionError as error:
                raise ValueError("Drive raw selected lineage is no longer current") from error

        from psycopg.conninfo import make_conninfo

        from fyralis.app import source_document_projection_runtime_environment as module
        from fyralis.app.commands import RuntimeRole
        from fyralis.connectors.runtime import KafkaRuntimeConfig
        from tests.app.test_local_role_entrypoint import _environment

        runtime = SimpleNamespace(
            tenant_id=authority.tenant_id,
            google_workspace=workspace,
            slack_notion=None,
            machine_sources=(),
        )
        monkeypatch.setattr(module, "load_source_onboarding_runtime_config_v1", lambda _: runtime)
        monkeypatch.setattr(
            module,
            "compose_concrete_document_projection_role_process",
            lambda _env, **kw: kw["capabilities"],
        )
        monkeypatch.setattr(
            module,
            "_kafka_configuration",
            lambda _: KafkaRuntimeConfig(
                bootstrap_servers="unused.internal:9093", client_id="DriveD0"
            ),
        )
        env = {
            **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["document-projection"], password=passwords["document-projection"]
            ),
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(tmp_path / "onboarding.json"),
            "FYRALIS_KAFKA_CLUSTER_ID": "drive-D0",
            "FYRALIS_DOCUMENT_ROUTES_OWNER_ID": "drive-D0",
        }

        def compose():
            return module.compose_environment_source_document_projection_role_process(
                env,
                clock=clock,
                shutdown_requested=lambda: False,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        capability = compose()
        deliveries = []
        from fyralis.app.raw_normalizer import RawNormalizerWorker, StaticRawNormalizerRegistry

        raw_pending, raw_commits = [], []
        normalized = AppendOnlyNormalizationBroker()

        class RawConsumer:
            def poll(self):
                return raw_pending[0] if raw_pending else None

            def commit(self, receipt):
                raw_commits.append(receipt)
                raw_pending.pop(0)

        raw_worker = RawNormalizerWorker(
            consumer=RawConsumer(),
            objects=objects,
            broker=normalized,
            registry=StaticRawNormalizerRegistry((raw_normalizer,)),
        )

        def process_captures(start):
            first_output = len(normalized.messages)
            outcomes = []
            for offset in range(start, len(broker.messages)):
                raw_pending.append(
                    RawDeliveryV1(
                        stream_name="fyralis.v1.raw.google_drive",
                        partition=0,
                        offset=offset,
                        message=broker.messages[offset],
                    )
                )
            while raw_pending:
                outcomes.append(raw_worker.process_one().outcome)
            outputs = normalized.messages[first_output:]
            for offset, output in enumerate(outputs, start=first_output):
                if output.stream_name == "fyralis.v1.normalized.google_drive":
                    deliveries.append(
                        RawDeliveryV1(
                            stream_name=output.stream_name,
                            partition=0,
                            offset=offset,
                            message=output.payload,
                        )
                    )
            return outcomes, outputs

        outcomes, _ = process_captures(0)
        assert outcomes.count("normalized") == 2 and "dlq" not in outcomes
        initial_frames = tuple(deliveries)
        doc_commits = []
        fail_ack = [False]

        class Consumer:
            def poll(self):
                return deliveries[0] if deliveries else None

            def commit_durable(self, receipt):
                if fail_ack[0]:
                    fail_ack[0] = False
                    raise RuntimeError("synthetic Drive lost ACK")
                doc_commits.append(receipt)
                deliveries.pop(0)

        worker = DocumentProjectionWorkerV1(
            consumer=Consumer(),
            registry=capability.document_projections(),
        )
        while deliveries:
            assert worker.process_one().retrieval_ready
        principal = PrincipalContext(
            tenant_id=authority.tenant_id,
            principal_id=PrincipalId("principal-alice"),
            compartments=authority.selected_roots[0].access_ceiling.required_compartments,
            policy_version=1,
        )
        with canonical() as connection:
            ids = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT evidence_id FROM evidence.items "
                    "WHERE tenant_id=%s AND source_instance_id=%s",
                    (authority.tenant_id, authority.source_instance_id),
                )
            )
        current = EvidenceLedger(reader, clock=clock)
        assert ids and len(current.get_many(authority.tenant_id, ids, principal)) == len(ids)
        lifecycle.pause(installation_generation=generation)
        assert not current.get_many(authority.tenant_id, ids, principal)
        from fyralis.app import document_route_runtime_environment as routes_module

        monkeypatch.setattr(
            routes_module, "load_source_onboarding_runtime_config_v1", lambda _: runtime
        )

        def routes():
            return routes_module.compose_environment_document_routes_role_process(
                env,
                clock=clock,
                shutdown_requested=lambda: False,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        assert routes().runtime.process_one() is None
        lifecycle.resume_to_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        assert len(current.get_many(authority.tenant_id, ids, principal)) == len(ids)
        assert routes().runtime.process_one()
        assert routes().runtime.process_one() is None
        prethink = EvidenceLedger(lambda: connect("assimilation"), clock=clock)
        assert len(prethink.get_many(authority.tenant_id, ids, principal)) == len(ids)
        with canonical() as connection:
            assert connection.execute(
                "SELECT count(*) FROM evidence.route_outbox "
                "WHERE tenant_id=%s AND status='pending'",
                (authority.tenant_id,),
            ).fetchone()[0] == len(ids)
        for deleted, minute in ((True, 2), (False, 4)):
            clock._instant = NOW + timedelta(minutes=minute)
            before = len(broker.messages)
            _refresh_doc(
                source,
                authority,
                policy,
                objects,
                broker,
                documents,
                deleted=deleted,
                observed_at=NOW + timedelta(minutes=minute),
            )
            if deleted:
                remaining = current.get_many(authority.tenant_id, ids, principal)
                assert len(remaining) < len(ids)
            outcomes, outputs = process_captures(before)
            assert "dlq" not in outcomes
            if deleted:
                assert not deliveries
                assert outputs and all(
                    output.stream_name == "fyralis.v1.control.google_drive" for output in outputs
                )
                negative_wire = broker.messages[-1]
                negative_message = deserialize_raw_capture_message_v2(negative_wire)
                negative_raw = objects.read(negative_message.object_key)
                raw_delivery = RawDeliveryV1(
                    stream_name=negative_message.stream_name,
                    partition=0,
                    offset=len(broker.messages) - 1,
                    message=negative_wire,
                )
                for invalid in (
                    negative_message.model_copy(update={"tenant_id": "tenant-foreign"}),
                    negative_message.model_copy(update={"object_content_digest": "0" * 64}),
                ):
                    with pytest.raises(ValueError):
                        raw_normalizer.normalizer(invalid, negative_raw, raw_delivery)
                malformed = json.loads(negative_raw)
                malformed["adaptation"]["occurrence"]["entitlement"]["allowed_principal_ids"] = [
                    "invalid-negative-allow"
                ]
                bad_raw = _raw(malformed)
                import hashlib

                bad_message = negative_message.model_copy(
                    update={
                        "object_content_digest": hashlib.sha256(bad_raw).hexdigest(),
                        "object_content_length": len(bad_raw),
                    }
                )
                with pytest.raises(ValueError):
                    raw_normalizer.normalizer(bad_message, bad_raw, raw_delivery)

            else:
                assert deliveries
                while deliveries:
                    assert worker.process_one().retrieval_ready
                assert len(current.get_many(authority.tenant_id, ids, principal)) == len(ids)
        # A real older unavailable frame cannot borrow the restored selected epoch.
        repeated = broker.publish_confirmed(
            stream_name="fyralis.v1.raw.google_drive",
            message_key=next(
                receipt.message_key
                for receipt in broker._receipts.values()
                if receipt.message_digest == hashlib.sha256(negative_wire).hexdigest()
            ),
            message=negative_wire,
        )
        raw_pending.append(
            RawDeliveryV1(
                stream_name=repeated.stream_name,
                partition=repeated.partition,
                offset=repeated.offset,
                message=negative_wire,
            )
        )
        assert raw_worker.process_one().outcome == "dlq"
        assert len(current.get_many(authority.tenant_id, ids, principal)) == len(ids)
        assert routes().runtime.process_one() is None

        # A producer retry appends the exact old normalized frame at a NEW Kafka offset.
        old_output = next(
            output for output in normalized.messages if output.payload == initial_frames[0].message
        )
        repeated_normalized = normalized.publish_confirmed(old_output)
        stale_frame = initial_frames[0].model_copy(update={"offset": repeated_normalized.offset})
        deliveries.append(stale_frame)

        def terminal_rows():
            with canonical() as connection:
                return connection.execute(
                    "SELECT reason,payload_digest "
                    "FROM ingestion.pipeline_delivery_receipts "
                    "WHERE cluster_id=%s AND stream_name=%s AND partition_id=%s AND offset_id=%s",
                    (
                        "drive-D0",
                        stale_frame.stream_name,
                        stale_frame.partition,
                        stale_frame.offset,
                    ),
                ).fetchall()

        from fyralis.ingestion import (
            NormalizedEnvelopeV1,
            deserialize_normalized_envelope,
            serialize_normalized_envelope_v1,
        )

        envelope = deserialize_normalized_envelope(stale_frame.message).root
        foreign = envelope.model_copy(
            update={
                "authority_assertion": envelope.authority_assertion.model_copy(
                    update={"tenant_id": "tenant-foreign"}
                )
            }
        )
        malformed = json.loads(envelope.payload.projection_json)
        malformed["occurrence"]["title"] = "altered body without custody"
        malformed_json = json.dumps(
            malformed, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        corrupted = envelope.model_copy(
            update={
                "payload": envelope.payload.model_copy(
                    update={
                        "projection_json": malformed_json,
                        "projection_digest": hashlib.sha256(malformed_json.encode()).hexdigest(),
                    }
                )
            }
        )
        before_commits = len(doc_commits)
        for invalid in (foreign, corrupted):
            deliveries[0] = stale_frame.model_copy(
                update={"message": serialize_normalized_envelope_v1(NormalizedEnvelopeV1(invalid))}
            )
            with pytest.raises(ValueError):
                worker.process_one()
            assert len(doc_commits) == before_commits and not terminal_rows()
        deliveries[0] = stale_frame
        real_quarantine = module.PostgresPipelineDeliveryStore.quarantine

        def fail_terminal(*_args, **_kwargs):
            raise RuntimeError("synthetic Drive terminal receipt failure")

        monkeypatch.setattr(module.PostgresPipelineDeliveryStore, "quarantine", fail_terminal)
        with pytest.raises(RuntimeError, match="terminal receipt failure"):
            worker.process_one()
        assert len(doc_commits) == before_commits and not terminal_rows()
        monkeypatch.setattr(module.PostgresPipelineDeliveryStore, "quarantine", real_quarantine)
        fail_ack[0] = True
        with pytest.raises(RuntimeError, match="lost ACK"):
            worker.process_one()
        assert len(doc_commits) == before_commits and deliveries[0] is stale_frame
        assert len(terminal_rows()) == 1
        assert terminal_rows()[0][0] == "superseded_managed_drive_delivery"

        lifecycle.disconnect(installation_generation=generation)
        successor = store.start_successor(
            connector_installation_id=authority.connector_installation_id,
            predecessor_generation=generation,
        )
        assert current_approval() is None
        # SAME position after allocation now classifies as a retired generation. A header
        # mutation still conflicts with its committed terminal receipt and cannot ACK.
        altered = envelope.model_copy(
            update={"normalized_at": envelope.normalized_at + timedelta(seconds=1)}
        )
        deliveries[0] = stale_frame.model_copy(
            update={"message": serialize_normalized_envelope_v1(NormalizedEnvelopeV1(altered))}
        )
        with pytest.raises(ValueError, match="different payload or outcome"):
            worker.process_one()
        assert len(doc_commits) == before_commits and len(terminal_rows()) == 1
        deliveries[0] = stale_frame
        assert not current.get_many(authority.tenant_id, ids, principal)
        assert not prethink.get_many(authority.tenant_id, ids, principal)
        from fyralis.app.google_drive_native_current_authority import (
            google_drive_runtime_generation_v1,
        )

        selected = google_drive_runtime_generation_v1(workspace, generation + 1)
        next_authority = authority.model_copy(update={"installation_generation": generation + 1})
        next_config = config.model_copy(update={"authority": next_authority})
        next_policy = policy.model_copy(
            update={
                "installation_generation": generation + 1,
                "authority_digest": google_drive_authority_digest_v1(next_authority),
                "policy_version": f"workspace-dwd-generation-{generation + 1}",
            }
        )
        write_private_contract(
            selected.drive_disabled_configuration_path,
            next_config.model_copy(
                update={"authority": next_authority.model_copy(update={"enabled": False})}
            ),
        )
        write_private_contract(
            selected.drive_activation_directory / "google-drive-installation.json", next_config
        )
        write_private_contract(
            selected.drive_activation_directory / "google-drive-permission-policy.json", next_policy
        )
        successor.record_authorization_ready(
            installation_generation=generation + 1,
            secret_reference=SourceSecretReferenceV1(secret_id=KEYREF),
        )
        successor.record_authority_verified(
            installation_generation=generation + 1,
            authority_reference=drive_native_authority_reference_v1(selected),
        )
        successor.record_scope_selected(
            installation_generation=generation + 1, scope_ids=("folder-root",)
        )
        successor.record_bounded_canary_passed(installation_generation=generation + 1, item_count=2)
        successor.record_ready(installation_generation=generation + 1)
        successor.activate(installation_generation=generation + 1)
        before = len(broker.messages)
        clock._instant = NOW + timedelta(minutes=6)
        captured, _, captured_policy, _, _, documents = _capture_doc_and_sheet(
            source, generation=generation + 1, objects=objects, broker=broker, now=clock.now()
        )
        assert captured == next_authority and captured_policy == next_policy
        outcomes, _ = process_captures(before)
        assert outcomes.count("normalized") == 2 and "dlq" not in outcomes
        # A restarted consumer completes the SAME terminal position idempotently, then
        # publishes the fresh successor already queued behind it.
        recovered = DocumentProjectionWorkerV1(
            consumer=Consumer(), registry=compose().document_projections()
        )
        assert recovered.process_one() is None
        assert doc_commits[-1].outcome == "QUARANTINED" and len(terminal_rows()) == 1
        while deliveries:
            assert recovered.process_one().retrieval_ready
        assert len(current.get_many(authority.tenant_id, ids, principal)) == len(ids)
        assert len(prethink.get_many(authority.tenant_id, ids, principal)) == len(ids)
        assert routes().runtime.process_one() is None
        with canonical() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM evidence.document_revisions WHERE tenant_id=%s",
                    (authority.tenant_id,),
                ).fetchone()[0]
                == 2
            )
        # A fresh process resolves that same current authorization without a new content revision.
        restarted = DocumentProjectionWorkerV1(
            consumer=Consumer(), registry=compose().document_projections()
        )
        for offset, payload in enumerate(broker.messages[before:], start=before):
            message = deserialize_raw_capture_message_v2(payload)
            if message.resource_kind == "google_drive_document_adaptation":
                outputs = raw_normalizer.normalizer(
                    message,
                    objects.read(message.object_key),
                    RawDeliveryV1(
                        stream_name=message.stream_name, partition=0, offset=offset, message=payload
                    ),
                )
                for output in outputs:
                    deliveries.append(
                        RawDeliveryV1(
                            stream_name=output.stream_name,
                            partition=0,
                            offset=offset,
                            message=output.payload,
                        )
                    )
        fresh_frames = tuple(deliveries)
        while deliveries:
            assert restarted.process_one().retrieval_ready
        assert len(current.get_many(authority.tenant_id, ids, principal)) == len(ids)
        assert routes().runtime.process_one() is None
        # A current-scope pause is temporary, never a terminal supersession.
        current_output = next(
            output for output in normalized.messages if output.payload == fresh_frames[0].message
        )
        paused_receipt = normalized.publish_confirmed(current_output)
        paused_frame = fresh_frames[0].model_copy(update={"offset": paused_receipt.offset})
        deliveries.append(paused_frame)
        active = store.load(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=generation + 1,
        )
        active.pause(installation_generation=generation + 1)
        paused_commits = len(doc_commits)
        with pytest.raises(ValueError):
            restarted.process_one()
        assert len(doc_commits) == paused_commits and deliveries[0] is paused_frame
        with canonical() as connection:
            assert not connection.execute(
                "SELECT 1 FROM ingestion.pipeline_delivery_receipts "
                "WHERE cluster_id=%s "
                "AND stream_name=%s AND partition_id=%s AND offset_id=%s",
                ("drive-D0", paused_frame.stream_name, paused_frame.partition, paused_frame.offset),
            ).fetchall()
        active.resume_to_ready(installation_generation=generation + 1)
        active.activate(installation_generation=generation + 1)
        assert restarted.process_one().retrieval_ready
        assert len(current.get_many(authority.tenant_id, ids, principal)) == len(ids)

        # Changed content under the SAME provider stamp remains an immutable conflict.
        clock._instant = NOW + timedelta(minutes=8)
        before = len(broker.messages)
        _refresh_doc(
            source,
            next_authority,
            next_policy,
            objects,
            broker,
            documents,
            deleted=False,
            observed_at=clock.now(),
            changed_body=True,
        )
        outcomes, _ = process_captures(before)
        assert "dlq" not in outcomes and outcomes.count("normalized") == 1
        from fyralis.evidence import DocumentRevisionConflict

        with pytest.raises(DocumentRevisionConflict, match="semantic content"):
            restarted.process_one()
        assert len(current.get_many(authority.tenant_id, ids, principal)) < len(ids)


def _workspace(tmp_path, config):
    from fyralis.app.source_onboarding_google_gmail_runtime import (
        GoogleGmailSourceOnboardingRuntimeConfigV1,
    )
    from fyralis.app.source_onboarding_google_workspace_runtime import (
        GoogleWorkspaceSourceOnboardingRuntimeConfigV1,
    )
    from fyralis.connectors import GoogleDriveDirectoryBindingV1, GoogleDriveOnboardingTemplateV1
    from fyralis.connectors.gmail import GmailAuthorizationModeV1
    from fyralis.connectors.google_workspace.dwd import GoogleWorkspaceDwdKeyReferenceV1
    from tests.app.test_source_onboarding_google_workspace_services import _calendar_configuration
    from tests.connectors.test_document_source_replay import _case
    from tests.connectors.test_google_workspace_dwd import authority as dwd_authority

    authority = config.authority
    delegated = dwd_authority(
        tenant_id=authority.tenant_id,
        key_reference=GoogleWorkspaceDwdKeyReferenceV1(secret_id=KEYREF),
    )
    gmail = _case("gmail")[0].model_copy(
        update={
            "tenant_id": authority.tenant_id,
            "enabled": False,
            "authorization_mode": GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        }
    )
    settings = GoogleGmailSourceOnboardingRuntimeConfigV1(
        authority=delegated,
        gmail=gmail,
        directory_customer_id="C-fixture",
        administrator_subject="alice@example.com",
        canary_item_limit=2,
        secret_namespace="fyralis",
        secret_name="google-workspace",
        secret_mount_root=tmp_path / "key",
        disabled_configuration_path=tmp_path / "gmail-reviewed.json",
        activation_directory=tmp_path / "gmail",
    )
    drive = GoogleDriveOnboardingTemplateV1(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        root_access_ceiling=authority.selected_roots[0].access_ceiling,
        directory_bindings=(
            GoogleDriveDirectoryBindingV1(
                email_address="alice@example.com",
                grantee_type="user",
                fyralis_subject_id="principal-alice",
            ),
        ),
        drive_base_url=config.drive_base_url,
        docs_base_url=config.docs_base_url,
        sheets_base_url=config.sheets_base_url,
        http_limits=config.http_limits,
        crawl_limits=config.crawl_limits,
    )
    calendar = _calendar_configuration("https://www.googleapis.com").model_copy(
        update={"tenant_id": authority.tenant_id}
    )
    return GoogleWorkspaceSourceOnboardingRuntimeConfigV1(
        gmail=settings,
        calendar=calendar,
        drive=drive,
        drive_impersonation_subject="alice@example.com",
        calendar_canary_item_limit=2,
        drive_canary_item_limit=2,
        calendar_disabled_configuration_path=tmp_path / "calendar-reviewed.json",
        calendar_activation_directory=tmp_path / "calendar",
        drive_disabled_configuration_path=tmp_path / "drive-reviewed.json",
        drive_activation_directory=tmp_path / "drive",
    )


@pytest.mark.postgres
def test_drive_root_restart_recovers_selected_bundle_with_append_only_broker():
    """Real Kafka returns new offsets for repeats; it does not deduplicate capture keys."""

    with _disposable_database() as (dsn, roles, passwords):

        def source():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, _authority().tenant_id)
            return connection

        authority, installation, acquisition, _ = _registered_state(source)
        roots = PostgresGoogleDriveRootCustody(source)
        objects, broker = InMemoryRawObjectStore(), AppendOnlyBroker()
        with mock_source(_drive_responses()[:5] * 2) as (url, requests):
            client = GoogleDriveProviderFreeClientV1(
                _config(url),
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                current_authority=lambda: authority,
            )

            def worker(after_stage=None):
                return GoogleDriveGovernedAcquisitionWorker(
                    state=acquisition,
                    custody_state=roots,
                    installation=installation,
                    authority=authority,
                    client=client,
                    objects=objects,
                    broker=broker,
                    owner_id="D0-restart",
                    after_stage=after_stage,
                )

            def interrupt(stage):
                if stage == "bundle_selected":
                    raise RuntimeError("synthetic after-selected interruption")

            with pytest.raises(RuntimeError, match="synthetic after-selected"):
                worker(interrupt).process_one(now=NOW)
            original = roots.current(authority, "folder-root")
            assert original is not None
            recovered = worker().process_one(now=NOW)
        assert recovered == original
        assert roots.current(authority, "folder-root") == original
        assert len(requests) == 10
        assert broker.publish_count == 10
        assert broker.messages[:5] == broker.messages[5:10]
        assert tuple(
            page.custody_receipt.broker_receipt.offset for page in original.pages
        ) == tuple(range(5))
        assert max(receipt.offset for receipt in broker._receipts.values()) == 9
        changed = _drive_responses()[:5]
        changed[3] = (
            200,
            {},
            _raw(
                {
                    "files": [
                        _file(
                            "doc-child",
                            "Reviewed new name",
                            "application/vnd.google-apps.document",
                            parent="folder-root",
                        )
                    ]
                }
            ),
        )
        from fyralis.connectors import custody_google_drive_root_capture_v1

        with mock_source(changed) as (url, _):
            client = GoogleDriveProviderFreeClientV1(
                _config(url),
                SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
                current_authority=lambda: authority,
            )
            receipt = custody_google_drive_root_capture_v1(
                client.capture_selected_root_consistently("folder-root"),
                authority,
                objects=objects,
                broker=broker,
            )
        updated = roots.select_current(
            authority,
            receipt,
            expected_previous_digest=original.stable_inventory_digest,
            objects=objects,
            now=NOW,
        )
        assert (
            updated == receipt
            and updated.stable_inventory_digest != original.stable_inventory_digest
        )
        with source() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM connector_runtime.google_drive_root_custody"
                ).fetchone()[0]
                == 2
            )
        future = installation.model_copy(
            update={"installation_generation": authority.installation_generation + 1}
        )
        acquisition.register_installation(future, now=NOW)
        from fyralis.connectors import GoogleDriveAcquisitionError

        with pytest.raises(GoogleDriveAcquisitionError, match="not current"):
            roots.select_current(
                authority,
                original,
                expected_previous_digest=updated.stable_inventory_digest,
                objects=objects,
                now=NOW,
            )


def _refresh_doc(
    source,
    authority,
    policy,
    objects,
    broker,
    documents,
    *,
    deleted,
    observed_at,
    changed_body=False,
):
    roots = PostgresGoogleDriveRootCustody(source)
    root = roots.current(authority, "folder-root")
    original = documents.current_selection(authority, "doc-child", objects=objects)
    assert root is not None and original is not None
    metadata = _file(
        "doc-child", "Child", "application/vnd.google-apps.document", parent="folder-root"
    )
    permission = _permission(authority.provider_principal_id, "user", "reader", inherited=False)
    permission["emailAddress"] = "alice@example.com"
    permission["deleted"] = deleted
    page = (200, {}, _raw({"kind": "drive#permissionList", "permissions": [permission]}))
    responses = [
        (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
        page,
        (200, {}, _raw(metadata)),
        (200, {}, _raw(metadata)),
        page,
    ]
    document = json.loads(
        Path("tests/connectors/fixtures/google_drive/google_doc_structural_v1.json").read_bytes()
    )
    if changed_body:
        document["title"] = "Changed content without provider stamp"
    with (
        mock_source(responses) as (url, _),
        mock_source([(200, {}, _raw(document))]) as (docs_url, _),
    ):
        client = GoogleDriveProviderFreeClientV1(
            _config(url).model_copy(update={"authority": authority, "docs_base_url": docs_url}),
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda _: roots.current(authority, "folder-root"),
        )
        result = GoogleDriveCurrentFileAcquisitionService(
            client=client, roots=roots, documents=documents, objects=objects, broker=broker
        ).acquire(
            authority=authority,
            root_receipt=root,
            file_id="doc-child",
            permission_policy=policy,
            observed_at=observed_at,
            expected_previous_digest=original.selection_digest,
            now=observed_at,
        )
    assert result.outcome == "selected"


@pytest.mark.postgres
def test_drive_successor_ignores_old_pointers_then_captures_and_restarts():
    with _disposable_database() as (dsn, roles, passwords):

        def source():
            connection = psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            bind_tenant_session(connection, _authority().tenant_id)
            return connection

        original, _, _, objects, broker, documents = _capture_doc_and_sheet(source)
        future = original.model_copy(
            update={"installation_generation": original.installation_generation + 1}
        )
        state = PostgresAcquisitionState(source)
        installation = google_drive_acquisition_installation_v1(
            future,
            authority_digest=google_drive_authority_digest_v1(future),
            credential_reference=GoogleDriveSecretReferenceV1(secret_id=KEYREF),
        )
        state.register_installation(installation, now=NOW)
        roots = PostgresGoogleDriveRootCustody(source)
        assert roots.current(future, "folder-root") is None
        for file_id in ("doc-child", "sheet-child"):
            assert documents.current_selection(future, file_id, objects=objects) is None
            assert documents.current_selection_adaptation(future, file_id, objects=objects) is None
            with documents.locked_current_selection_adaptation(
                future, file_id, objects=objects
            ) as selection:
                assert selection is None
        current, _, _, objects, broker, documents = _capture_doc_and_sheet(
            source, generation=future.installation_generation, objects=objects, broker=broker
        )
        assert roots.current(current, "folder-root") is not None
        restarted = PostgresGoogleDriveDocumentState(source)
        for file_id in ("doc-child", "sheet-child"):
            selected = restarted.current_selection(current, file_id, objects=objects)
            assert (
                selected is not None
                and selected.installation_generation == future.installation_generation
            )
            assert restarted.current_selection(original, file_id, objects=objects) is None
        with source() as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM connector_runtime.google_drive_root_custody"
                ).fetchone()[0]
                == 2
            )
            assert (
                connection.execute(
                    "SELECT count(*) FROM connector_runtime.google_drive_document_state"
                ).fetchone()[0]
                == 4
            )
