"""Miro G0: actual nonowner V3 custody, canonical owner and native current-use correction."""

import hashlib
from datetime import timedelta
from types import SimpleNamespace
from typing import cast

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app import source_evidence_runtime_environment as evidence_runtime
from fyralis.app import source_prethink as prethink_runtime
from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.commands import RuntimeRole
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.miro_authority import MiroAuthorizationProjector
from fyralis.app.miro_ingestion_capability import build_persisted_miro_ingestion_capability
from fyralis.app.miro_runtime_checkpoint import PostgresMiroCheckpointStore
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.settings import load_role_settings
from fyralis.app.source_activation_miro import MiroNativeAcquisitionRunnerV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    MiroSourceOnboardingRuntimeConfigV1,
    miro_runtime_generation_v1,
)
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.app.worker import RoleProcess
from fyralis.connectors.miro import (
    MiroCheckpointV1,
    MiroReadOnlyClientV1,
    authority_digest,
    trusted_miro_authority_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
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
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.app.test_source_activation_miro import NOW, Client, _artifact, _raw
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("publication_race", (False, True), ids=("baseline", "publication_race"))
def test_miro_v3_native_canonical_grounding_current_reads_and_successor_correction(
    tmp_path, monkeypatch, publication_race
):
    with _disposable_database() as (dsn, roles, passwords):

        def connection(role):
            def connect():
                value = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                bind_tenant_session(value, "tenant-a")
                return value

            return connect

        source_connect = connection("source-runtime")
        authority_connect = connection("identity-repair-redrive")
        evidence_connect = connection("evidence-coordinator")
        raw_connect = source_connect
        for name, connect in [
            ("source-runtime", source_connect),
            ("identity-repair-redrive", authority_connect),
            ("evidence-coordinator", evidence_connect),
        ]:
            with connect() as value:
                assert value.execute("SELECT current_user").fetchone() == (roles[name],)
        current = [_artifact()]
        clock = FrozenClock(NOW)
        store = PostgresSourceConnectionStoreV1(source_connect, tenant_id="tenant-a")
        ledger = EvidenceLedger(evidence_connect, clock=clock)
        publication = EvidenceLedger(connection("assimilation"), clock=clock)
        descriptor_ledger = EvidenceLedger(authority_connect, clock=clock)
        reader = descriptor_ledger
        descriptor = descriptor_ledger.register_source(
            SourceDescriptor(
                tenant_id=current[0].tenant_id,
                source_instance_id=current[0].source_instance_id,
                source_type="miro",
                descriptor_version=1,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                semantic_role="selected Miro board work",
                authority_notes="approved team/user/board scope",
                freshness_notes="bounded native snapshot",
            )
        )

        def activate(generation):
            a = current[0]
            lifecycle = store.load(
                connector_installation_id=a.connector_installation_id,
                installation_generation=generation,
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=generation,
                    canary_item_limit=10,
                    commit_transition=store.commit_transition,
                )
            lifecycle.record_authorization_ready(
                installation_generation=generation,
                secret_reference=SourceSecretReferenceV1(
                    secret_id="secret://kubernetes/fyralis/miro-token/credential"
                ),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation,
                authority_reference=f"team:{a.team_id}:user:{a.user_id}",
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=tuple(f"board:{b}" for b in a.selected_board_ids),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=4)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            PostgresAcquisitionState(source_connect).register_installation(
                AcquisitionInstallationV1(
                    tenant_id=a.tenant_id,
                    source_instance_id=a.source_instance_id,
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=generation,
                    source_type="miro",
                    authority_digest=authority_digest(a),
                    credential_reference="secret://synthetic/miro-g0",
                    enabled=True,
                ),
                now=clock.now(),
            )
            return lifecycle

        lifecycle = activate(3)
        config = MiroSourceOnboardingRuntimeConfigV1(
            source_instance_id=current[0].source_instance_id,
            connector_installation_id=current[0].connector_installation_id,
            installation_generation=3,
            canary_item_limit=10,
            secret_namespace="fyralis",
            secret_name="miro-token",
            secret_mount_root=tmp_path / "mount",
            artifact_directory=tmp_path / "artifacts",
            required_compartments=current[0].required_compartments,
            native_credential_reference=current[0].credential_reference,
            run_id="g0",
            oauth_client_id="miro-client",
            oauth_client_secret_reference={"variable_name": "MIRO_CLIENT_SECRET"},
        )
        configured = SimpleNamespace(
            tenant_id="tenant-a",
            github=None,
            jira=None,
            slack_notion=None,
            machine_sources=(config,),
        )
        for module in (evidence_runtime, prethink_runtime):
            monkeypatch.setattr(
                module, "load_source_onboarding_runtime_config_v1", lambda _: configured
            )
        captured = {}

        def compose_concrete(environment, **values):
            captured.update(values)
            return RoleProcess(
                settings=load_role_settings(RuntimeRole.EVIDENCE_COORDINATOR, environment)
            )

        monkeypatch.setattr(
            evidence_runtime, "compose_concrete_evidence_coordinator_role_process", compose_concrete
        )
        environment = {
            "FYRALIS_ROLE_ENABLED": "true",
            "FYRALIS_RELEASE_VERSION": "0.1.0",
            "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": str(tmp_path / "config.json"),
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["evidence-coordinator"], password=passwords["evidence-coordinator"]
            ),
            "FYRALIS_AUTHORITY_DATABASE_URL": make_conninfo(
                dsn,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            ),
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
        }
        shared = dict(
            clock=clock,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        evidence_runtime.compose_environment_native_evidence_role_process(
            dict(environment, FYRALIS_ROLE=RuntimeRole.EVIDENCE_COORDINATOR.value), **shared
        )
        registration = captured["capabilities"].evidence_capabilities().resolve("miro")
        prethink_process = prethink_runtime.compose_managed_prethink_role_process(
            dict(
                environment,
                FYRALIS_ROLE=RuntimeRole.IDENTITY_REPAIR_REDRIVE.value,
                FYRALIS_DATABASE_URL=environment["FYRALIS_AUTHORITY_DATABASE_URL"],
            ),
            **shared,
        )
        assert prethink_process.runtime is not None

        def write_approved(installation):
            selected = miro_runtime_generation_v1(config, installation.installation_generation)
            _, approved_path, enabled_path, _ = selected.artifact_paths()
            approved_path.parent.mkdir(parents=True, exist_ok=True)
            for path, artifact in (
                (approved_path, installation.model_copy(update={"enabled": False})),
                (enabled_path, installation),
            ):
                path.write_text(artifact.model_dump_json())
                path.chmod(0o600)

        write_approved(current[0])

        def capability():
            return build_persisted_miro_ingestion_capability(
                connect=raw_connect,
                authority_connect=authority_connect,
                load_authority=lambda: current[0],
                descriptor_loader=lambda authority: descriptor,
                coordinator=IngestionCoordinator(
                    evidence_connect,
                    ledger,
                    clock=clock.now,
                    accepted_normalizer_version="miro-evidence-v2",
                ),
            )

        offsets = [0]
        evidence_deliveries = []

        def capture_and_coordinate(run_id):
            a = current[0]
            checkpoints = PostgresMiroCheckpointStore(source_connect, a, now=clock.now)
            checkpoints.initialize(
                MiroCheckpointV1(
                    authority_digest=authority_digest(a), run_id=run_id, captured_at=clock.now()
                )
            )
            objects, raw = InMemoryRawObjectStore(), InMemoryRawBroker()
            caps = StaticIngestionCapabilitiesV1((capability(),))
            immediate_commits = []
            if publication_race:

                class ImmediateBroker(InMemoryRawBroker):
                    crashed = False

                    def publish_confirmed(self, **values):
                        # A restarted Kafka publisher may append the same wire at a new offset.
                        self._receipts.pop(values["message_key"], None)
                        receipt = super().publish_confirmed(**values)
                        message = RawCaptureMessageV3.model_validate_json(
                            self.messages[-1], strict=True
                        )
                        consumer = _RawConsumer(
                            RawDeliveryV1(
                                stream_name=message.stream_name,
                                partition=0,
                                offset=len(self.messages) - 1,
                                message=self.messages[-1],
                            )
                        )
                        result = RawNormalizerWorker(
                            consumer=consumer,
                            objects=objects,
                            broker=InMemoryNormalizationBroker(),
                            registry=caps.raw_normalizers(),
                        ).process_one()
                        assert result is not None and len(consumer.commits) == 1
                        immediate_commits.append(consumer.commits[0])
                        if message.resource_kind == "miro_board" and not self.crashed:
                            self.crashed = True
                            raise RuntimeError("synthetic producer crash after publication")
                        return receipt

                raw = ImmediateBroker()
            client = Client(a)
            client.responses[3] = _raw(
                {
                    "data": [
                        {
                            "id": "item-a",
                            "modifiedAt": NOW.isoformat(),
                            "type": "sticky_note",
                            "data": {"content": "Synthetic Miro G0 work"},
                        }
                    ],
                    "size": 1,
                    "limit": 10,
                }
            )
            runner = MiroNativeAcquisitionRunnerV1(
                a,
                checkpoints,
                cast(MiroReadOnlyClientV1, client),
                objects,
                objects,
                raw,
                lambda: current[0],
                run_id,
                clock.now,
            )
            for _ in range(4):
                try:
                    runner.process_once(on_initial_backfill_complete=lambda: None)
                except RuntimeError as error:
                    if (
                        not publication_race
                        or str(error) != "synthetic producer crash after publication"
                    ):
                        raise
                    calls = len(client.calls)
                    runner.store = PostgresMiroCheckpointStore(source_connect, a, now=clock.now)
                    runner.process_once(on_initial_backfill_complete=lambda: None)
                    assert len(client.calls) == calls  # exact sealed bytes survive producer restart
            indices = tuple(
                i
                for i, wire in enumerate(raw.messages)
                if RawCaptureMessageV3.model_validate_json(wire, strict=True).resource_kind
                in {"miro_board", "miro_items"}
            )
            if publication_race:
                assert len(raw.messages) == len(immediate_commits) == 5
                assert raw.messages[2] == raw.messages[3] and len(client.calls) == 4
            for index in indices:
                message = RawCaptureMessageV3.model_validate_json(raw.messages[index], strict=True)
                assert (
                    hashlib.sha256(objects.read(message.object_key)).hexdigest()
                    == message.object_content_digest
                )
                normalized = InMemoryNormalizationBroker()
                consumer = _RawConsumer(
                    RawDeliveryV1(
                        stream_name=message.stream_name,
                        partition=0,
                        offset=offsets[0],
                        message=raw.messages[index],
                    )
                )
                worker = RawNormalizerWorker(
                    consumer=consumer,
                    objects=objects,
                    broker=normalized,
                    registry=caps.raw_normalizers(),
                )
                assert worker.process_one() is not None and len(consumer.commits) == 1
                assert [output.kind.value for output in normalized.messages] == [
                    "normalized_envelope",
                    "control",
                ]
                output = normalized.messages[0]
                delivery = RawDeliveryV1(
                    stream_name=output.stream_name,
                    partition=0,
                    offset=offsets[0],
                    message=output.payload,
                )
                offsets[0] += 1
                evidence_deliveries.append(delivery)
                consumer = _EvidenceConsumer(delivery)
                worker = EvidenceCoordinatorWorker(
                    consumer=consumer,
                    registry=caps.evidence_capabilities(),
                    non_evidence_store=PostgresPipelineDeliveryStore(
                        evidence_connect, clock=clock.now
                    ),
                    cluster_id="miro-g0",
                )
                result = worker.process_one()
                assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
                assert len(consumer.commits) == 1

        capture_and_coordinate("initial")
        first_envelope = deserialize_normalized_envelope(evidence_deliveries[0].message)
        assert registration.authority_loader(
            first_envelope.authority_assertion
        ) == trusted_miro_authority_v1(current[0])
        assert prethink_process.runtime.process_one() is True

        def prethink():
            a = current[0]
            return ManagedSourcePreThinkWorker(
                authority_connect,
                tenant_id=a.tenant_id,
                source_instance_id=a.source_instance_id,
                connector_installation_id=a.connector_installation_id,
                source_type="miro",
                clock=clock,
                load_miro_authority=lambda: current[0],
            )

        assert prethink().process_one()["ready"] == 2
        a = current[0]
        principal = PrincipalContext(
            tenant_id=a.tenant_id,
            principal_id=PrincipalId("miro-ingestion"),
            compartments=a.required_compartments,
            policy_version=1,
        )
        with evidence_connect() as value:
            rows = value.execute(
                "SELECT evidence_id,author_locator FROM evidence.items ORDER BY source_item_key"
            ).fetchall()
            ids = tuple(row[0] for row in rows)
            assert len(ids) == 2 and all(row[1] is None for row in rows)
            assert value.execute(
                "SELECT DISTINCT source_grounding_policy_version "
                "FROM ingestion.grounding_readiness_work"
            ).fetchall() == [("miro-board-v1",)]
        with authority_connect() as value:
            assert value.execute("SELECT object_kind FROM objects.objects").fetchall() == [
                ("other",)
            ]

        def reads(allowed):
            assert all((reader.get(a.tenant_id, e, principal) is not None) == allowed for e in ids)
            assert len(reader.get_many(a.tenant_id, ids, principal)) == (2 if allowed else 0)
            assert len(reader.visible_ids(a.tenant_id, ids, principal)) == (2 if allowed else 0)
            with authority_connect() as value:
                routes = value.execute(
                    "SELECT route_event_id FROM ingestion.grounding_readiness_work"
                ).fetchall()
            if allowed:
                claimed = publication.claim_outbox(a.tenant_id, "g0", 2, NOW + timedelta(days=1))
                assert len(claimed) == 2
                publication.release_outbox_batch(
                    a.tenant_id, tuple(c.event_id for c in claimed), "g0"
                )
            else:
                assert (
                    publication.claim_outbox(a.tenant_id, "denied", 2, NOW + timedelta(days=1))
                    == ()
                )
                assert (
                    publication.claim_outbox_events(
                        a.tenant_id, tuple(r[0] for r in routes), "denied", NOW + timedelta(days=1)
                    )
                    == ()
                )
            auth = AuthorizationCoordinator(authority_connect, clock=clock)
            for route in routes:
                assert (
                    auth.route_is_currently_authorized(
                        tenant_id=a.tenant_id, route_event_id=route[0], principal=principal
                    )
                    is allowed
                )

        reads(True)
        if publication_race:
            # The duplicate at a new Kafka offset retained exactly two canonical IDs.
            assert len(ids) == 2
            return
        # No projector tick is allowed to be necessary for an immediate native pause fence.
        lifecycle.pause(installation_generation=3)
        reads(False)
        lifecycle.resume_to_ready(installation_generation=3)
        lifecycle.activate(installation_generation=3)
        reads(True)
        auth = AuthorizationCoordinator(authority_connect, clock=clock)
        auth.record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=a.tenant_id,
                source_instance_id=a.source_instance_id,
                scope_kind="primary",
                reference_namespace="miro.board.id",
                reference_value="board-a",
                authority_version=100,
                access_state="revoked",
                required_compartments=a.required_compartments,
                installation_generation=3,
            )
        )
        reads(False)
        assert prethink().process_one()["ready"] == 0
        observe = capability().evidence_capability.authority_observer
        assert observe is not None
        observe(
            deserialize_normalized_envelope(evidence_deliveries[0].message),
            trusted_miro_authority_v1(a),
        )
        reads(False)  # Same-grant replay/restart must preserve independent explicit denial.
        lifecycle.disconnect(installation_generation=3)
        store.start_successor(
            connector_installation_id=a.connector_installation_id, predecessor_generation=3
        )
        reads(False)
        # The already composed factories observe SETUP and never fall back to floor artifacts.
        with pytest.raises(ValueError, match="unavailable"):
            registration.authority_loader(first_envelope.authority_assertion)
        assert prethink_process.runtime.process_one() is True
        current[0] = a.model_copy(update={"installation_generation": 4})
        clock = FrozenClock(NOW + timedelta(minutes=1))
        activate(4)
        approved = current[0]
        write_approved(approved)
        for patch in (
            {"tenant_id": "foreign-tenant"},
            {"required_compartments": frozenset({"unapproved"})},
        ):
            write_approved(approved.model_copy(update=patch))
            with pytest.raises(PermissionError):
                registration.authority_loader(first_envelope.authority_assertion)
            # The shared role skips one rejected source so peers can continue. The
            # direct canonical loader above still rejects the unapproved artifact.
            assert prethink_process.runtime.process_one() is True
        write_approved(approved)
        projector = MiroAuthorizationProjector(authority_connect, lambda: current[0])
        for update in (
            {"tenant_id": "foreign-tenant"},
            {"user_id": "foreign-user"},
            {"selected_board_ids": ("foreign-board",)},
            {"required_compartments": frozenset({"unapproved"})},
        ):
            current[0] = approved.model_copy(update=update)
            with pytest.raises(PermissionError, match="exact current native approval"):
                projector.prepare_current_authority(current[0])
            with authority_connect() as value:
                assert value.execute(
                    "SELECT installation_generation FROM ingestion.installation_authorization_heads"
                ).fetchall() == [(3,)]
        current[0] = approved
        # Rejected assertions leave old denial heads intact; explicit correction then works.
        capture_and_coordinate("successor")
        latest_envelope = deserialize_normalized_envelope(evidence_deliveries[-1].message)
        assert registration.authority_loader(
            latest_envelope.authority_assertion
        ) == trusted_miro_authority_v1(current[0])
        assert prethink_process.runtime.process_one() is True
        assert prethink().process_one()["ready"] == 2
        reads(True)
        # An in-flight predecessor and a restarted successor retain distinct authority.
        with pytest.raises(PermissionError, match="not current approved authority"):
            observe(
                deserialize_normalized_envelope(evidence_deliveries[0].message),
                trusted_miro_authority_v1(a),
            )
        with pytest.raises(PermissionError, match="exact current native approval"):
            projector.prepare_current_authority(a)
        restarted = capability().evidence_capability.authority_observer
        assert restarted is not None
        restarted(
            deserialize_normalized_envelope(evidence_deliveries[-1].message),
            trusted_miro_authority_v1(current[0]),
        )
        assert prethink().process_one()["ready"] == 2
        reads(True)
        with evidence_connect() as value:
            assert value.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)
            assert value.execute(
                "SELECT count(*) FROM ingestion.normalized_delivery_receipts "
                "WHERE validated_authority->>'installation_generation'='4'"
            ).fetchone() == (2,)
        # ACTION_REQUIRED also fences already READY reads and both publication claim APIs
        # immediately, without waiting for either the source projector or pre-Think tick.
        latest_lifecycle = store.load(
            connector_installation_id=a.connector_installation_id, installation_generation=4
        )
        latest_lifecycle.require_action(installation_generation=4)
        reads(False)


@pytest.mark.parametrize("family", ("evidence", "prethink"))
def test_managed_miro_factories_reject_multiple_source_configurations(monkeypatch, family):
    module = evidence_runtime if family == "evidence" else prethink_runtime
    monkeypatch.setattr(
        module,
        "load_source_onboarding_runtime_config_v1",
        lambda _: SimpleNamespace(
            tenant_id="tenant-a",
            github=None,
            jira=None,
            slack_notion=None,
            machine_sources=(
                SimpleNamespace(source_key="miro"),
                SimpleNamespace(source_key="miro"),
            ),
        ),
    )
    role = (
        RuntimeRole.EVIDENCE_COORDINATOR
        if family == "evidence"
        else RuntimeRole.IDENTITY_REPAIR_REDRIVE
    )
    compose = (
        module.compose_environment_native_evidence_role_process
        if family == "evidence"
        else module.compose_managed_prethink_role_process
    )
    environment = {
        "FYRALIS_ROLE": role.value,
        "FYRALIS_ROLE_ENABLED": "true",
        "FYRALIS_RELEASE_VERSION": "0.1.0",
        "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
        "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
        "FYRALIS_THINK_ENABLED": "false",
        "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
        "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/not-read.json",
        "FYRALIS_DATABASE_URL": "not-connected",
    }
    with pytest.raises(ValueError, match="one configured Miro source"):
        compose(
            environment,
            clock=FrozenClock(NOW),
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
