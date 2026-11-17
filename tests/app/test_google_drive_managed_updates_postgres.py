"""Real changed Docs/Sheets custody reaches the existing managed document owner."""

import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import source_document_projection_runtime_environment as document_runtime
from fyralis.app import source_raw_normalizer_runtime_environment as raw_runtime
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.document_projection_worker import DocumentProjectionWorkerV1
from fyralis.app.google_drive_current_file_acquisition import (
    GoogleDriveCurrentFileAcquisitionService,
)
from fyralis.app.google_drive_native_current_authority import drive_native_authority_reference_v1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.connectors import GoogleDriveProviderFreeClientV1, PostgresGoogleDriveRootCustody
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.connectors.runtime import InMemoryNormalizationBroker, RawDeliveryV1
from fyralis.evidence import DocumentHeadConflict, DocumentRevisionConflict, EvidenceLedger
from tests.app.test_google_drive_native_document_d0_postgres import (
    KEYREF,
    NOW,
    _capture_doc_and_sheet,
    _workspace,
)
from tests.app.test_local_role_entrypoint import _environment
from tests.app.test_source_raw_normalizer_runtime_environment import _environment as raw_environment
from tests.connectors.test_google_drive_file_content_custody import _sheet_payload
from tests.connectors.test_google_drive_permission_fence import _permission
from tests.connectors.test_google_drive_provider_free_inventory import _file, _raw
from tests.connectors.test_google_workspace_dwd import MutableClock
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


def _capture_update(
    source, authority, config, policy, objects, broker, documents, *, stamp, word, cell, now
):
    """The native current-file API receives its exact current CAS witness, not a reset."""
    metadata = [
        _file("doc-child", "Child", "application/vnd.google-apps.document", parent="folder-root"),
        _file(
            "sheet-child", "Child", "application/vnd.google-apps.spreadsheet", parent="folder-root"
        ),
    ]
    permission = _permission(authority.provider_principal_id, "user", "reader", inherited=False)
    permission["emailAddress"] = "alice@example.com"
    page = (200, {}, _raw({"kind": "drive#permissionList", "permissions": [permission]}))
    responses = []
    for item in metadata:
        item["modifiedTime"] = stamp
        responses.extend(
            [
                (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
                page,
                (200, {}, _raw(item)),
                (200, {}, _raw(item)),
                page,
            ]
        )
    doc = json.loads(
        Path("tests/connectors/fixtures/google_drive/google_doc_structural_v1.json").read_bytes()
    )
    doc["documentId"] = "doc-child"

    def change(value):
        if isinstance(value, dict):
            if isinstance(value.get("textRun"), dict):
                value["textRun"]["content"] = value["textRun"]["content"].replace("Launch", word)
            for child in value.values():
                change(child)
        elif isinstance(value, list):
            for child in value:
                change(child)

    change(doc)
    sheet = _sheet_payload()
    sheet["sheets"][0]["data"][0]["rowData"][1]["values"][1]["formattedValue"] = cell
    with (
        mock_source(responses) as (origin, requests),
        mock_source([(200, {}, _raw(doc))]) as (docs, _),
        mock_source([(200, {}, _raw(sheet))]) as (sheets, _),
    ):
        # These origins replace only the provider HTTP boundary, not approved authority/policy.
        transport = config.model_copy(
            update={"drive_base_url": origin, "docs_base_url": docs, "sheets_base_url": sheets}
        )
        roots = PostgresGoogleDriveRootCustody(source)
        client = GoogleDriveProviderFreeClientV1(
            transport,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda root: roots.current(authority, root),
        )
        acquisition = GoogleDriveCurrentFileAcquisitionService(
            client=client, roots=roots, documents=documents, objects=objects, broker=broker
        )
        for file_id in ("doc-child", "sheet-child"):
            previous = documents.current_selection(authority, file_id, objects=objects)
            assert previous is not None
            result = acquisition.acquire(
                authority=authority,
                root_receipt=roots.current(authority, "folder-root"),
                file_id=file_id,
                permission_policy=policy,
                observed_at=now,
                expected_previous_digest=previous.selection_digest,
                now=now,
            )
            assert result.outcome == "selected"
        assert len(requests) == 10 and not responses


def _refresh_root_and_hydrate(
    source, authority, config, policy, objects, broker, documents, *, now
):
    from fyralis.app.google_drive_initial_hydration import (
        GoogleDriveInitialHydrationWorker,
        PostgresGoogleDriveInitialHydrationWork,
    )
    from fyralis.connectors import (
        GoogleDriveGovernedAcquisitionWorker,
        GoogleDriveSecretReferenceV1,
        google_drive_acquisition_installation_v1,
        google_drive_authority_digest_v1,
    )
    from fyralis.connectors.runtime import PostgresAcquisitionState
    from tests.connectors.test_google_drive_inventory_document_read import _drive_responses

    metadata = [
        _file("doc-child", "Child", "application/vnd.google-apps.document", parent="folder-root"),
        _file("doc-new", "New Child", "application/vnd.google-apps.document", parent="folder-root"),
        _file(
            "sheet-child", "Child", "application/vnd.google-apps.spreadsheet", parent="folder-root"
        ),
    ]
    for item in metadata:
        item["modifiedTime"] = "2026-10-06T04:06:06.123Z"
    root_pages = _drive_responses()[:5]
    root_pages[1] = (200, {}, _raw({"kind": "drive#startPageToken", "startPageToken": "token-30"}))
    root_pages[3] = (200, {}, _raw({"files": metadata}))
    root_pages[4] = (
        200,
        {},
        _raw({"kind": "drive#changeList", "changes": [], "newStartPageToken": "token-31"}),
    )
    changes = (
        200,
        {},
        _raw(
            {
                "kind": "drive#changeList",
                "changes": [
                    {"changeType": "file", "fileId": "doc-child", "removed": False},
                    {"changeType": "file", "fileId": "doc-new", "removed": False},
                ],
                "newStartPageToken": "token-21",
            }
        ),
    )
    permission = _permission(authority.provider_principal_id, "user", "reader", inherited=False)
    permission["emailAddress"] = "alice@example.com"
    permissions = (200, {}, _raw({"kind": "drive#permissionList", "permissions": [permission]}))
    responses = [changes, *root_pages]
    for item in metadata:
        responses.extend(
            [
                (200, {}, _raw({"user": {"permissionId": authority.provider_principal_id}})),
                permissions,
                (200, {}, _raw(item)),
                (200, {}, _raw(item)),
                permissions,
            ]
        )
    document = json.loads(
        Path("tests/connectors/fixtures/google_drive/google_doc_structural_v1.json").read_bytes()
    )
    doc = json.loads(json.dumps(document).replace("Launch", "Deploy"))
    doc["documentId"] = "doc-child"
    newdoc = json.loads(json.dumps(document).replace("Launch", "Deploy"))
    newdoc["documentId"] = "doc-new"
    newdoc["title"] = "New Child"
    sheet = _sheet_payload()
    sheet["sheets"][0]["data"][0]["rowData"][1]["values"][1]["formattedValue"] = "3"
    with (
        mock_source(responses) as (url, requests),
        mock_source([(200, {}, _raw(doc)), (200, {}, _raw(newdoc))]) as (docs, _),
        mock_source([(200, {}, _raw(sheet))]) as (sheets, _),
    ):
        transport = config.model_copy(
            update={"drive_base_url": url, "docs_base_url": docs, "sheets_base_url": sheets}
        )
        roots = PostgresGoogleDriveRootCustody(source)
        prior = roots.current(authority, "folder-root")
        client = GoogleDriveProviderFreeClientV1(
            transport,
            SourceRuntimeCredentialV1(secret=SecretStr("synthetic")),
            current_authority=lambda: authority,
            current_custody=lambda root: roots.current(authority, root),
        )
        installation = google_drive_acquisition_installation_v1(
            authority,
            authority_digest=google_drive_authority_digest_v1(authority),
            credential_reference=GoogleDriveSecretReferenceV1(secret_id=KEYREF),
        )
        worker = GoogleDriveGovernedAcquisitionWorker(
            state=PostgresAcquisitionState(source),
            custody_state=roots,
            installation=installation,
            authority=authority,
            client=client,
            objects=objects,
            broker=broker,
            owner_id="drive-update-root",
        )
        assert worker.process_one(now=now) is not None  # real due change-page cursor
        assert worker.process_one(now=now + timedelta(microseconds=1)) is not None
        assert roots.current(authority, "folder-root") != prior
        assert documents.current_selection(authority, "doc-child", objects=objects) is None
        hydration = GoogleDriveInitialHydrationWorker(
            authority=authority,
            permission_policy=policy,
            roots=roots,
            work=PostgresGoogleDriveInitialHydrationWork(source),
            acquisition=GoogleDriveCurrentFileAcquisitionService(
                client=client, roots=roots, documents=documents, objects=objects, broker=broker
            ),
            objects=objects,
            owner_id="drive-update-rehydration",
        )
        completed = [hydration.process_one(now=now + timedelta(seconds=i + 1)) for i in range(3)]
        assert [v.claim.file_id for v in completed] == ["doc-child", "doc-new", "sheet-child"]
        assert all(v.outcome == "selected" for v in completed)
        assert hydration.initial_sync_complete() and len(requests) == 21 and not responses


@pytest.mark.postgres
@pytest.mark.parametrize("refresh_root", (False, True), ids=("mutable", "root_refresh"))
def test_native_drive_changed_doc_sheet_updates_restart_and_current_reattest(
    tmp_path, monkeypatch, refresh_root
):
    with _disposable_database() as (dsn, roles, passwords):
        tenant = "tenant-synthetic"

        def connect(role):
            c = psycopg.connect(dsn, user=roles[role], password=passwords[role])
            bind_tenant_session(c, tenant)
            return c

        def source():
            return connect("source-runtime")

        def canonical():
            return connect("document-projection")

        authority, config, policy, objects, broker, documents = _capture_doc_and_sheet(source)
        workspace = _workspace(tmp_path, config)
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
        store = PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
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
        runtime = SimpleNamespace(
            tenant_id=tenant,
            google_workspace=workspace,
            github=None,
            jira=None,
            telegram=None,
            slack_notion=None,
            machine_sources=(),
        )
        clock = MutableClock(NOW)
        for module in (raw_runtime, document_runtime):
            monkeypatch.setattr(
                module, "load_source_onboarding_runtime_config_v1", lambda _: runtime
            )
        monkeypatch.setattr(
            raw_runtime,
            "compose_concrete_raw_normalizer_role_process",
            lambda _env, **v: v["capabilities"],
        )
        monkeypatch.setattr(
            document_runtime,
            "compose_concrete_document_projection_role_process",
            lambda _env, **v: v["capabilities"],
        )
        env = {
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(tmp_path / "config.json"),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            ),
            "FYRALIS_KAFKA_CLUSTER_ID": "drive-updates",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused.internal:9093",
            "FYRALIS_RAW_S3_BUCKET": "unused-raw",
            "FYRALIS_RAW_S3_REGION": "us-east-1",
            "FYRALIS_RAW_S3_RETENTION_CLASS": "raw-30d",
        }
        raw = raw_runtime.compose_environment_source_raw_normalizer_role_process(
            {**raw_environment(enabled=True), **env},
            now=clock.now,
            shutdown_requested=lambda: False,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )

        def compose():
            return document_runtime.compose_environment_source_document_projection_role_process(
                {
                    **_environment(RuntimeRole.EVIDENCE_COORDINATOR),
                    **env,
                    "FYRALIS_DATABASE_URL": make_conninfo(
                        dsn,
                        user=roles["document-projection"],
                        password=passwords["document-projection"],
                    ),
                },
                clock=clock,
                shutdown_requested=lambda: False,
                idle_wait=lambda: None,
                readiness=lambda: True,
            )

        capabilities = compose()
        normalized = InMemoryNormalizationBroker()
        pending = []
        raw_pending = []
        commits = []

        class RawConsumer:
            def poll(self):
                return raw_pending[0] if raw_pending else None

            def commit(self, receipt):
                raw_pending.pop(0)

        class Consumer:
            def poll(self):
                return pending[0] if pending else None

            def commit_durable(self, receipt):
                commits.append(receipt)
                pending.pop(0)

        raw_worker = RawNormalizerWorker(RawConsumer(), objects, normalized, raw.raw_normalizers())
        worker = DocumentProjectionWorkerV1(
            consumer=Consumer(), registry=capabilities.document_projections()
        )

        def normalize(start, *, enqueue=True):
            before = len(normalized.messages)
            raw_pending.extend(
                RawDeliveryV1(
                    stream_name="fyralis.v1.raw.google_drive",
                    partition=0,
                    offset=i,
                    message=broker.messages[i],
                )
                for i in range(start, len(broker.messages))
            )
            while raw_pending:
                assert raw_worker.process_one().outcome != "dlq"
            frames = [
                RawDeliveryV1(stream_name=o.stream_name, partition=0, offset=i, message=o.payload)
                for i, o in enumerate(normalized.messages[before:], start=before)
                if o.stream_name == "fyralis.v1.normalized.google_drive"
            ]
            if enqueue:
                pending.extend(frames)
            return frames

        def project():
            while pending:
                assert worker.process_one().retrieval_ready

        def heads():
            with canonical() as c:
                return dict(
                    c.execute(
                        "SELECT document_key,current_revision_key FROM evidence.document_heads "
                        "WHERE tenant_id=%s AND source_instance_id=%s",
                        (tenant, authority.source_instance_id),
                    ).fetchall()
                )

        def current_reads(expected):
            from fyralis.foundation import PrincipalContext, PrincipalId

            principal = PrincipalContext(
                tenant_id=tenant,
                principal_id=PrincipalId("principal-alice"),
                compartments=authority.selected_roots[0].access_ceiling.required_compartments,
                policy_version=1,
            )
            ledger = EvidenceLedger(canonical, clock=clock)
            for key in expected:
                manifest = ledger.document_manifest(
                    tenant, authority.source_instance_id, key, principal
                )
                assert manifest is not None and manifest.sections
                ids = tuple(section.evidence_id for section in manifest.sections)
                assert all(ledger.get(tenant, key, principal) is not None for key in ids)
                assert len(ledger.get_many(tenant, ids, principal)) == len(ids)
                assert ledger.visible_ids(tenant, ids, principal) == frozenset(ids)

        normalize(0)
        project()
        initial = heads()
        assert len(initial) == 2
        start = len(broker.messages)
        clock.instant += timedelta(minutes=1)
        _capture_update(
            source,
            authority,
            config,
            policy,
            objects,
            broker,
            documents,
            stamp="2026-10-06T04:06:06.123Z",
            word="Deploy",
            cell="3",
            now=clock.now(),
        )
        frames = normalize(start)
        project()  # named RED: adapters supply no active predecessor
        updated = heads()
        assert set(updated) == set(initial) and all(updated[k] != initial[k] for k in updated)
        current_reads(updated)
        # A fresh owner replays the same genuine normalized body at new Kafka offsets.
        worker = DocumentProjectionWorkerV1(
            consumer=Consumer(), registry=compose().document_projections()
        )
        pending.extend(d.model_copy(update={"offset": d.offset + 1000}) for d in frames)
        project()
        assert heads() == updated
        start = len(broker.messages)
        clock.instant += timedelta(minutes=1)
        _capture_update(
            source,
            authority,
            config,
            policy,
            objects,
            broker,
            documents,
            stamp="2026-10-06T04:06:06.123Z",
            word="Deploy",
            cell="3",
            now=clock.now(),
        )
        normalize(start)
        project()
        assert heads() == updated  # same revision, new truthful custody
        current_reads(updated)

        if refresh_root:
            start = len(broker.messages)
            clock.instant = NOW + timedelta(minutes=6)
            _refresh_root_and_hydrate(
                source, authority, config, policy, objects, broker, documents, now=clock.now()
            )
            normalize(start)
            project()
            current = heads()
            assert len(current) == 3 and all(current[k] == updated[k] for k in updated)
            assert "google-drive:file:doc-new" in current
            current_reads(current)
            return

        # The source-owned writer rejects a contradictory explicit predecessor;
        # the input is actual current custody, not a fabricated adaptation fixture.
        from fyralis.app.google_drive_documents import GoogleDriveDocumentProjectionService
        from fyralis.app.google_drive_native_current_authority import load_current_drive_approval_v1
        from fyralis.foundation import PrincipalContext, PrincipalId

        actual = documents.current_adaptation(authority, "doc-child", objects=objects)
        approval = load_current_drive_approval_v1(workspace, store=store, tenant_id=tenant)
        assert actual is not None and approval is not None
        occurrence = actual.occurrence
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=PrincipalId(occurrence.entitlement.allowed_principal_ids[0]),
            compartments=occurrence.access.required_compartments,
            policy_version=1,
        )
        contradictory = actual.model_copy(
            update={
                "occurrence": occurrence.model_copy(
                    update={"predecessor_revision_key": "not-the-trusted-head"}
                )
            }
        )
        with pytest.raises(DocumentRevisionConflict, match="predecessor contradicts"):
            GoogleDriveDocumentProjectionService(
                EvidenceLedger(canonical, clock=clock)
            ).project_managed_current(
                contradictory,
                principal=principal,
                command_id="contradictory-pointer",
                approval=approval,
                connect=canonical,
            )
        assert heads() == updated

        # Isolated adversarial deliveries retain their own failed frames without ACK.
        # This does not claim automatic repair of a provider's invalid revision clock.
        for stamp, word, cell, error in (
            ("2026-10-06T04:05:36.123Z", "Before", "1", DocumentHeadConflict),
            ("2026-10-06T04:06:06.123Z", "Change", "4", DocumentRevisionConflict),
        ):
            start = len(broker.messages)
            clock.instant += timedelta(minutes=1)
            _capture_update(
                source,
                authority,
                config,
                policy,
                objects,
                broker,
                documents,
                stamp=stamp,
                word=word,
                cell=cell,
                now=clock.now(),
            )
            rejected = normalize(start, enqueue=False)
            assert len(rejected) == 2
            for frame in rejected:

                class RejectedConsumer:
                    def __init__(self, delivery):
                        self.held = [delivery]
                        self.acks = []

                    def poll(self):
                        return self.held[0]

                    def commit_durable(self, receipt):
                        self.acks.append(receipt)
                        self.held.pop(0)

                consumer = RejectedConsumer(frame)
                negative = DocumentProjectionWorkerV1(
                    consumer=consumer, registry=capabilities.document_projections()
                )
                with pytest.raises(error):
                    negative.process_one()
                assert consumer.held == [frame] and not consumer.acks
            assert heads() == updated
