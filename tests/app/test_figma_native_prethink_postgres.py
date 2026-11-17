"""Figma F0: exact-file bytes through existing custody and the native READY boundary."""

import json
from datetime import timedelta
from typing import cast

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app import source_activation_figma as activation
from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.figma_authority import FigmaAuthorizationProjector, current_figma_authority_v1
from fyralis.app.figma_folder_inventory import FigmaFolderInventoryProjector
from fyralis.app.figma_ingestion_capability import build_persisted_figma_ingestion_capability
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.source_activation_figma import FigmaActivationBindingProviderV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_native_runner import GovernedNativeAcquisitionRunnerV1
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.connectors.figma import FigmaError, authority_digest, decode_page
from fyralis.connectors.runtime import (
    AcquisitionLaneV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawCaptureMessageV3,
    RawDeliveryV1,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import IngestionCoordinator, deserialize_normalized_envelope
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest, SourceReferenceInput
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.app.test_source_activation_figma import NOW, Client
from tests.connectors.test_figma_native import FILE, PROJECT, authority
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("folder", (False, True), ids=("exact_file_F0", "folder_membership_F1"))
def test_figma_exact_file_native_correction_current_reads_and_restart(monkeypatch, folder):
    project_bytes = [PROJECT]
    file_bytes = [FILE]

    class ScopedClient(Client):
        def read(self, read, *, project_inventory=None, inventory_custody=None):
            if read.kind == "project":
                return decode_page(self.authority, read, project_bytes[0])
            return decode_page(
                self.authority, read, file_bytes[0], project_inventory=project_inventory
            )

    monkeypatch.setattr(activation, "FigmaClientV1", ScopedClient)
    with _disposable_database() as (dsn, roles, passwords):

        def connection(role, tenant="tenant-a"):
            def connect():
                value = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                bind_tenant_session(value, tenant)
                return value

            return connect

        source = connection("source-runtime")
        current_authority = connection("identity-repair-redrive")
        canonical = connection("evidence-coordinator")
        publication = EvidenceLedger(connection("assimilation"), clock=FrozenClock(NOW))
        for role in ("source-runtime", "identity-repair-redrive", "evidence-coordinator"):
            with connection(role)() as c:
                assert c.execute("SELECT current_user").fetchone() == (roles[role],)
                assert c.info.transaction_status.name == "INTRANS"
        a = authority(
            enabled=True,
            tenant_id="tenant-a",
            **(
                {
                    "file_keys": (),
                    "project_ids": ("Folder",),
                    "selected_scopes": ("file_content:read", "folders:read"),
                }
                if folder
                else {}
            ),
        )
        selected_key = "Discovered" if folder else "Selected"
        current = [a]
        clock = FrozenClock(NOW)
        store = PostgresSourceConnectionStoreV1(source, tenant_id=a.tenant_id)
        state = PostgresAcquisitionState(source)
        objects, raw = InMemoryRawObjectStore(), InMemoryRawBroker()
        ledger = EvidenceLedger(canonical, clock=clock)
        reader = EvidenceLedger(current_authority, clock=clock)
        descriptor = reader.register_source(
            SourceDescriptor(
                tenant_id=a.tenant_id,
                source_instance_id=a.source_instance_id,
                source_type="figma",
                descriptor_version=1,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                semantic_role="selected Figma file",
                authority_notes="native exact approved root",
                freshness_notes="bounded snapshot",
            )
        )

        def activate():
            value = current[0]
            g = value.installation_generation
            lifecycle = store.load(
                connector_installation_id=value.connector_installation_id, installation_generation=g
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=value.connector_installation_id,
                    installation_generation=g,
                    canary_item_limit=1,
                    commit_transition=store.commit_transition,
                )
            lifecycle.record_authorization_ready(
                installation_generation=g,
                secret_reference=SourceSecretReferenceV1(secret_id=value.credential_reference),
            )
            lifecycle.record_authority_verified(
                installation_generation=g,
                authority_reference=f"organization:{value.organization_id}",
            )
            lifecycle.record_scope_selected(
                installation_generation=g,
                scope_ids=tuple(
                    sorted(
                        [f"file:{key}" for key in value.file_keys]
                        + [f"project:{key}" for key in value.project_ids]
                    )
                ),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=g, item_count=1)
            lifecycle.record_ready(installation_generation=g)
            lifecycle.activate(installation_generation=g)
            return lifecycle

        lifecycle = activate()
        offsets = [0]
        deliveries = []
        controls = []

        def capability():
            return build_persisted_figma_ingestion_capability(
                connect=source,
                state=state,
                reader=objects,
                load_authority=lambda: current[0],
                descriptor_loader=lambda _: descriptor,
                coordinator=IngestionCoordinator(
                    canonical,
                    ledger,
                    clock=clock.now,
                    accepted_normalizer_version="figma-file-snapshot-v2",
                ),
                authority_connect=current_authority,
            )

        def new_runner():
            provider = FigmaActivationBindingProviderV1(
                state=state,
                load_enabled=lambda: current[0],
                load_lifecycle=lambda _: lifecycle,
                resolve_credential=lambda _: SecretStr("synthetic-token"),
                objects=objects,
                reader=objects,
                broker=raw,
                owner_id="figma-f0",
                now=clock.now,
            )
            return cast(GovernedNativeAcquisitionRunnerV1, provider()[0].runner)

        def capture(*, inventory_only=False, file_only=False, before_normalize=None):
            runner = new_runner()
            runner.process_once(on_initial_backfill_complete=lambda: None)
            if folder and not inventory_only and not file_only:
                runner.process_once(on_initial_backfill_complete=lambda: None)
            if before_normalize is not None:
                before_normalize()
            caps = StaticIngestionCapabilitiesV1((capability(),))
            count = 2 if folder and not inventory_only and not file_only else 1
            for wire in raw.messages[-count:]:
                message = RawCaptureMessageV3.model_validate_json(wire, strict=True)
                broker = InMemoryNormalizationBroker()
                consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name=message.stream_name,
                        partition=0,
                        offset=offsets[0],
                        message=wire,
                    )
                )
                assert (
                    RawNormalizerWorker(
                        consumer=consumer,
                        objects=objects,
                        broker=broker,
                        registry=caps.raw_normalizers(),
                    ).process_one()
                    is not None
                )
                assert len(consumer.commits) == 1
                for output in broker.messages:
                    delivery = RawDeliveryV1(
                        stream_name=output.stream_name,
                        partition=0,
                        offset=offsets[0],
                        message=output.payload,
                    )
                    offsets[0] += 1
                    consumer = _EvidenceConsumer(delivery)
                    result = EvidenceCoordinatorWorker(
                        consumer=consumer,
                        registry=caps.evidence_capabilities(),
                        non_evidence_store=PostgresPipelineDeliveryStore(
                            canonical, clock=clock.now
                        ),
                        control_handlers={
                            "figma": FigmaFolderInventoryProjector(
                                canonical, lambda: current[0], authority_connect=current_authority
                            ).observe_control
                        },
                        cluster_id="figma-f0",
                    ).process_one()
                    assert len(consumer.commits) == 1
                    if output.kind.value == "control":
                        assert result.outcome == "CONTROL_COMPLETE"
                        controls.append(delivery)
                        # Lost ACK/restart replays the same original control idempotently.
                        FigmaFolderInventoryProjector(
                            canonical, lambda: current[0], authority_connect=current_authority
                        ).observe_control(delivery.message)
                    else:
                        assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING", result
                        deliveries.append(delivery)

        premature_controls = []
        if folder:

            class PublicationBoundaryBroker(InMemoryRawBroker):
                def publish_confirmed(self, **values):
                    receipt = super().publish_confirmed(**values)
                    wire = self.messages[-1]
                    message = RawCaptureMessageV3.model_validate_json(wire, strict=True)
                    if message.resource_kind == "figma_project":
                        caps = StaticIngestionCapabilitiesV1((capability(),))
                        normalized = InMemoryNormalizationBroker()
                        raw_consumer = _RawConsumer(
                            RawDeliveryV1(
                                stream_name=message.stream_name,
                                partition=0,
                                offset=10000 + len(premature_controls),
                                message=wire,
                            )
                        )
                        RawNormalizerWorker(
                            consumer=raw_consumer,
                            objects=objects,
                            broker=normalized,
                            registry=caps.raw_normalizers(),
                        ).process_one()
                        output = normalized.messages[0]
                        consumer = _EvidenceConsumer(
                            RawDeliveryV1(
                                stream_name=output.stream_name,
                                partition=0,
                                offset=10000 + len(premature_controls),
                                message=output.payload,
                            )
                        )
                        worker = EvidenceCoordinatorWorker(
                            consumer=consumer,
                            registry=caps.evidence_capabilities(),
                            non_evidence_store=PostgresPipelineDeliveryStore(
                                canonical, clock=clock.now
                            ),
                            control_handlers={
                                "figma": FigmaFolderInventoryProjector(
                                    canonical,
                                    lambda: current[0],
                                    authority_connect=current_authority,
                                ).observe_control
                            },
                            cluster_id="figma-f1-publication-race",
                        )
                        with pytest.raises(PermissionError, match="latest complete custody"):
                            worker.process_one()
                        assert consumer.commits == []
                        premature_controls.append(message.capture_id)
                    return receipt

            raw = PublicationBoundaryBroker()

        capture()
        principal = PrincipalContext(
            tenant_id=a.tenant_id,
            principal_id=PrincipalId("figma-ingestion"),
            policy_version=1,
            compartments=a.required_compartments,
        )
        with canonical() as c:
            evidence_id, work_id, route_id = c.execute(
                "SELECT evidence_id,grounding_work_id,route_event_id "
                "FROM ingestion.grounding_readiness_work"
            ).fetchone()
            assert c.execute(
                "SELECT source_grounding_policy_version FROM ingestion.grounding_readiness_work"
            ).fetchone() == ("figma-file-v1",)
        registry = ObjectRegistry(current_authority, reader, clock=clock)
        auth = AuthorizationCoordinator(current_authority, clock=clock)

        def managed(load=None):
            return ManagedSourcePreThinkWorker(
                current_authority,
                tenant_id=a.tenant_id,
                source_instance_id=a.source_instance_id,
                connector_installation_id=a.connector_installation_id,
                clock=clock,
                source_type="figma",
                load_figma_authority=load or (lambda: current[0]),
            )

        def ground():
            return ExactGroundingWorker(
                current_authority,
                reader,
                clock=clock,
                max_workers=1,
                tenant_id=a.tenant_id,
                source_instance_id=a.source_instance_id,
            ).run_batch(
                worker_id="figma-f0", limit=5, lease_until=clock.now() + timedelta(minutes=1)
            )

        # A mistaken file reference parks with actionable exact-reference feedback;
        # explicit correction registers the selected source identity and redrives same work.
        assert ground().identity_parked == 1
        registry.register(
            RegisterObjectRequest(
                tenant_id=a.tenant_id,
                kind=ObjectKind.DOCUMENT,
                canonical_name="Selected Figma file",
                source_reference=SourceReferenceInput(
                    source_instance_id=a.source_instance_id,
                    namespace="figma.file.key",
                    value=selected_key,
                ),
            ),
            "figma-selected-file",
        )
        ExactGroundingWorker(current_authority, reader, clock=clock).redrive(
            tenant_id=a.tenant_id,
            grounding_work_id=work_id,
            requested_by="approved-admin",
            reason="explicit selected file identity correction",
        )
        assert ground().completed_pending_authorization == 1
        assert (
            auth.evaluate(
                tenant_id=a.tenant_id, grounding_work_id=work_id, principal=principal
            ).decision
            == "READY_FOR_THINK"
        )

        def reads(allowed, *, deny_all=True):
            value = reader.get(a.tenant_id, evidence_id, principal)
            assert (value is not None) is allowed
            if value is not None:
                assert value.candidate.content == "Figma file: Design\n\nhello"
            assert len(reader.get_many(a.tenant_id, (evidence_id,), principal)) == int(allowed)
            assert len(reader.visible_ids(a.tenant_id, (evidence_id,), principal)) == int(allowed)
            assert (
                auth.route_is_currently_authorized(
                    tenant_id=a.tenant_id, route_event_id=route_id, principal=principal
                )
                is allowed
            )
            claimed = publication.claim_outbox_events(
                a.tenant_id, (route_id,), "f0", NOW + timedelta(days=1)
            )
            assert len(claimed) == int(allowed)
            if not allowed and deny_all:
                assert (
                    publication.claim_outbox(a.tenant_id, "denied-f0", 5, NOW + timedelta(days=1))
                    == ()
                )
            if claimed:
                publication.release_outbox_batch(a.tenant_id, (route_id,), "f0")

        reads(True)
        assert managed().process_one()["ready"] == 1
        with pytest.raises(PermissionError, match="bound native source"):
            managed(
                lambda: current[0].model_copy(update={"source_instance_id": "figma:foreign"})
            ).process_one()
        lifecycle.pause(installation_generation=1)
        reads(False)
        lifecycle.resume_to_ready(installation_generation=1)
        lifecycle.activate(installation_generation=1)
        reads(True)
        with connection("identity-repair-redrive", "foreign")() as c:
            assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        auth.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=a.tenant_id,
                source_instance_id=a.source_instance_id,
                scope_kind="primary",
                reference_namespace="figma.file.key",
                reference_value=selected_key,
                authority_version=100,
                access_state="revoked",
                required_compartments=a.required_compartments,
                installation_generation=1,
            )
        )
        reads(False)
        observer = capability().evidence_capability.authority_observer
        envelope = deserialize_normalized_envelope(deliveries[0].message)
        observer(envelope, current_figma_authority_v1(current_authority, a))
        reads(False)  # Same-generation observer restart cannot undo explicit denial.
        lifecycle.disconnect(installation_generation=1)
        store.start_successor(
            connector_installation_id=a.connector_installation_id, predecessor_generation=1
        )
        current[0] = a.model_copy(update={"installation_generation": 2})
        clock = FrozenClock(NOW + timedelta(minutes=1))
        lifecycle = activate()
        for patch in (
            {"organization_id": "foreign"},
            {"required_compartments": frozenset({"foreign"})},
        ):
            with pytest.raises(PermissionError, match="exact current native approval"):
                FigmaAuthorizationProjector(
                    current_authority, lambda: current[0]
                ).prepare_current_authority(current[0].model_copy(update=patch))
        capture()
        assert ground().claimed == 0  # Identical canonical bytes reuse the original work identity.
        assert (
            auth.evaluate(
                tenant_id=a.tenant_id, grounding_work_id=work_id, principal=principal
            ).decision
            == "READY_FOR_THINK"
        )
        reads(True)
        with pytest.raises(FigmaError, match="current generation"):
            capability().evidence_capability.authority_loader(envelope.authority_assertion)
        with pytest.raises(PermissionError, match="not current approved authority"):
            observer(
                envelope,
                current_figma_authority_v1(current_authority, current[0]).model_copy(
                    update={
                        "installation": current_figma_authority_v1(
                            current_authority, current[0]
                        ).installation.model_copy(update={"installation_generation": 1})
                    }
                ),
            )
        with canonical() as c:
            assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
        assert authority_digest(current[0]) != authority_digest(a)

        if folder:
            # A real newly completed inventory capture fences the omitted file before any
            # inventory-control consumer, identity projector or pre-Think worker runs.
            clock = FrozenClock(NOW + timedelta(minutes=2))
            installation = current[0].acquisition_installation()
            resource = state.registered_resource(
                installation, resource_id="Folder", lane=AcquisitionLaneV1.LIVE
            )
            state.wake_resource(installation, resource, now=clock.now())
            project_bytes[0] = b'{"name":"Selected folder","files":[]}'

            def before_inventory_control():
                reads(False)
                with pytest.raises(PermissionError, match="pending"):
                    managed().process_one()

            capture(inventory_only=True, before_normalize=before_inventory_control)
            assert (
                current_figma_authority_v1(current_authority, current[0]).allowed_primary_references
                == ()
            )
            projector = FigmaAuthorizationProjector(current_authority, lambda: current[0])
            projector.prepare_current_authority(current[0])
            assert managed().process_one()["ready"] == 0
            reads(False)
            with current_authority() as c:
                assert c.execute(
                    "SELECT lifecycle_state FROM ingestion.primary_lifecycle_heads "
                    "WHERE reference_namespace='figma.file.key'"
                ).fetchone() == ("removed",)
            handler = FigmaFolderInventoryProjector(
                canonical, lambda: current[0], authority_connect=current_authority
            ).observe_control
            with pytest.raises(PermissionError, match="latest complete custody"):
                handler(
                    controls[-2].message
                )  # Retained original control cannot restore membership.
            forged = json.loads(controls[-1].message)
            forged["raw_digest"] = "0" * 64
            with pytest.raises(PermissionError, match="exact custody"):
                handler(json.dumps(forged).encode())
            reads(False)
            # Explicitly reviewed successor plus fresh original folder control corrects
            # the removed membership and restores the unchanged canonical file identity.
            lifecycle.disconnect(installation_generation=2)
            store.start_successor(
                connector_installation_id=a.connector_installation_id, predecessor_generation=2
            )
            current[0] = a.model_copy(update={"installation_generation": 3})
            clock = FrozenClock(NOW + timedelta(minutes=3))
            lifecycle = activate()
            project_bytes[0] = PROJECT
            capture()
            assert ground().claimed == 0
            assert (
                auth.evaluate(
                    tenant_id=a.tenant_id, grounding_work_id=work_id, principal=principal
                ).decision
                == "READY_FOR_THINK"
            )
            reads(True)
            with canonical() as c:
                assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
                assert c.execute(
                    "SELECT count(*) FROM connector_runtime.figma_folder_inventory_heads"
                ).fetchone() == (3,)
            assert len(premature_controls) == 4

        # F2: actual changed provider bytes advance the sole canonical file head and
        # the new route; the superseded revision can no longer use current-native reads.
        clock = FrozenClock(NOW + timedelta(minutes=4))
        changed = json.loads(FILE)
        changed["version"] = "8"
        changed["lastModified"] = clock.now().isoformat()
        changed["document"]["children"][0]["children"][0]["characters"] = "edited"
        file_bytes[0] = json.dumps(changed).encode()
        installation = current[0].acquisition_installation()
        resource = state.registered_resource(
            installation, resource_id=selected_key, lane=AcquisitionLaneV1.LIVE
        )
        state.wake_resource(installation, resource, now=clock.now())
        if folder:
            # Mistaken early file-only poll gets no provider call, no cursor movement
            # and no conflicting recapture. Explicitly refresh its selected root to correct.
            old_messages = len(raw.messages)
            old_cursor = state.cursor(installation, resource)
            new_runner().process_once(on_initial_backfill_complete=lambda: None)
            assert len(raw.messages) == old_messages
            new_cursor = state.cursor(installation, resource)
            assert (
                new_cursor.cursor_value,
                new_cursor.cursor_version,
                new_cursor.cycle_complete,
            ) == (old_cursor.cursor_value, old_cursor.cursor_version, old_cursor.cycle_complete)
            root_resource = state.registered_resource(
                installation, resource_id="Folder", lane=AcquisitionLaneV1.LIVE
            )
            state.wake_resource(installation, root_resource, now=clock.now())
            capture()
        else:
            capture(file_only=True)
        assert managed().process_one()["grounded"] == 1
        with canonical() as c:
            new_id, new_work, new_route = c.execute(
                "SELECT evidence_id,grounding_work_id,route_event_id FROM "
                "ingestion.grounding_readiness_work WHERE evidence_id<>%s",
                (evidence_id,),
            ).fetchone()
        assert (
            auth.evaluate(
                tenant_id=a.tenant_id, grounding_work_id=new_work, principal=principal
            ).decision
            == "READY_FOR_THINK"
        )
        reads(False, deny_all=False)
        value = reader.get(a.tenant_id, new_id, principal)
        assert value is not None and value.candidate.content == "Figma file: Design\n\nedited"
        assert len(reader.get_many(a.tenant_id, (evidence_id, new_id), principal)) == 1
        assert reader.visible_ids(a.tenant_id, (evidence_id, new_id), principal) == frozenset(
            {new_id}
        )
        claimed = publication.claim_outbox_events(
            a.tenant_id, (new_route,), "f2", NOW + timedelta(days=1)
        )
        assert len(claimed) == 1
        publication.release_outbox_batch(a.tenant_id, (new_route,), "f2")

        # A bounded unchanged recapture after the corrected cycle preserves IDs and routes.
        clock = FrozenClock(NOW + timedelta(minutes=5))
        root_key = "Folder" if folder else selected_key
        root_resource = state.registered_resource(
            installation, resource_id=root_key, lane=AcquisitionLaneV1.LIVE
        )
        state.wake_resource(installation, root_resource, now=clock.now())
        capture()
        assert ground().claimed == 0
        assert (
            auth.evaluate(
                tenant_id=a.tenant_id, grounding_work_id=new_work, principal=principal
            ).decision
            == "READY_FOR_THINK"
        )
        assert reader.get(a.tenant_id, new_id, principal) is not None
        with canonical() as c:
            assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)
