"""G0: original Grafana custody bytes through exact nonowner canonical/current authority."""

import hashlib
from datetime import timedelta

import psycopg
import pytest

from fyralis.app.authorization import AuthorizationCoordinator, ScopeAuthorizationV1
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.grafana_authority import load_current_grafana_configuration_v1
from fyralis.app.grafana_ingestion_capability import build_grafana_ingestion_capability
from fyralis.app.grounding import ExactGroundingWorker
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import GrafanaSourceOnboardingRuntimeConfigV1
from fyralis.connectors.grafana import (
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaResourceAudienceV1,
    capture_grafana_raw_page_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import IngestionCoordinator, deserialize_normalized_envelope
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.connectors.test_grafana_governed_runtime import FIXTURES, _delivery
from tests.deployment.test_database_access_postgres import _disposable_database
from tests.ingestion.test_grafana_adapter import NOW, _configuration, _descriptor


@pytest.mark.postgres
@pytest.mark.parametrize("surface", ("alert", "annotation"))
def test_grafana_actual_custody_canonical_ready_native_fences_and_successor(surface, tmp_path):
    with _disposable_database() as (dsn, roles, passwords):

        def connect(role):
            def factory():
                c = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                bind_tenant_session(c, "tenant-synthetic")
                return c

            return factory

        source = connect("source-runtime")
        authority = connect("identity-repair-redrive")
        evidence = connect("evidence-coordinator")
        for role, factory in (
            ("source-runtime", source),
            ("identity-repair-redrive", authority),
            ("evidence-coordinator", evidence),
        ):
            with factory() as c:
                assert c.execute("SELECT current_user").fetchone() == (roles[role],)
        audiences = tuple(
            GrafanaResourceAudienceV1(
                resource_kind=kind,
                resource_uid=uid,
                required_compartments=frozenset({"grafana.organization:42"}),
            )
            for kind, uid in (
                ("folder", "folder-ops"),
                ("dashboard", "dashboard-checkout"),
                ("alert_rule", "rule-checkout-latency"),
            )
        )
        current = [_configuration(resource_audiences=audiences)]
        runtime_config = GrafanaSourceOnboardingRuntimeConfigV1(
            source_instance_id=current[0].source_instance_id,
            connector_installation_id=current[0].connector_installation_id,
            installation_generation=3,
            canary_item_limit=10,
            secret_namespace="synthetic",
            secret_name="grafana",
            secret_mount_root=tmp_path / "mount",
            artifact_directory=tmp_path / "artifacts",
            credential_variable_name="FYRALIS_GRAFANA_TOKEN",
            webhook_signing_secret_variable_name="FYRALIS_GRAFANA_WEBHOOK_SECRET",
            webhook_secret_namespace="synthetic",
            webhook_secret_name="grafana-webhook",
            webhook_secret_mount_root=tmp_path / "webhook-mount",
        )

        def write_pair():
            a = current[0]
            directory = runtime_config.artifact_directory
            if a.installation_generation != 3:
                directory = directory / f"generation-{a.installation_generation}"
            directory.mkdir(parents=True, exist_ok=True)
            for name, artifact in (
                ("disabled.json", a.model_copy(update={"enabled": False})),
                ("enabled.json", a),
            ):
                path = directory / name
                path.write_text(artifact.model_dump_json())
                path.chmod(0o600)
            return directory

        clock = FrozenClock(NOW)
        store = PostgresSourceConnectionStoreV1(source, tenant_id="tenant-synthetic")
        ledger = EvidenceLedger(evidence, clock=clock)
        reader = EvidenceLedger(authority, clock=clock)
        publication = EvidenceLedger(connect("assimilation"), clock=clock)
        reader.register_source(_descriptor())
        principal = PrincipalContext(
            tenant_id="tenant-synthetic",
            principal_id=PrincipalId("grafana-ingestion"),
            compartments=frozenset({"grafana.organization:42"}),
            policy_version=1,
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
                    secret_id="secret://kubernetes/synthetic/grafana/credential"
                ),
            )
            lifecycle.record_authority_verified(
                installation_generation=generation, authority_reference="org:42"
            )
            lifecycle.record_scope_selected(
                installation_generation=generation,
                scope_ids=(
                    "alert:rule-checkout-latency",
                    "dashboard:dashboard-checkout",
                    "folder:folder-ops",
                ),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
            lifecycle.record_ready(installation_generation=generation)
            lifecycle.activate(installation_generation=generation)
            PostgresAcquisitionState(source).register_installation(
                AcquisitionInstallationV1(
                    tenant_id=a.tenant_id,
                    source_instance_id=a.source_instance_id,
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=generation,
                    source_type="grafana",
                    authority_digest=grafana_authority_digest_v1(a),
                    credential_reference="secret://kubernetes/synthetic/grafana/credential",
                    enabled=True,
                ),
                now=NOW,
            )
            write_pair()
            return lifecycle

        lifecycle = activate(3)
        capability = build_grafana_ingestion_capability(
            connect=source,
            authority_connect=authority,
            load_authority=lambda: load_current_grafana_configuration_v1(
                runtime_config, store=store, tenant_id="tenant-synthetic"
            ),
            descriptor_loader=lambda _: _descriptor(),
            coordinator=IngestionCoordinator(
                evidence,
                ledger,
                clock=clock.now,
                source_grounding_policy_version="grafana-occurrence-v1",
                accepted_normalizer_version="grafana-normalizer-v2",
            ),
            now=clock.now,
        )
        caps = StaticIngestionCapabilitiesV1((capability,))
        wires = []

        def capture(*, window_delta=0, changed=False):
            a = current[0]
            if surface == "alert":
                _, objects, delivery, message = _delivery(a)
            else:
                raw = (FIXTURES / "annotations.json").read_bytes()
                if changed:
                    raw = raw.replace(b"release 482", b"release 483")
                page = GrafanaRawPageV1(
                    installation_generation=a.installation_generation,
                    authority_digest=grafana_authority_digest_v1(a),
                    kind=GrafanaRawPageKindV1.ANNOTATIONS,
                    resource_id=grafana_annotation_scope_resource_id_v1(a.annotation_scopes[0]),
                    window_from_milliseconds=1_793_699_000_000,
                    window_to_milliseconds=1_793_701_000_000 + window_delta,
                    item_count=1,
                    raw_response=raw,
                    raw_digest=hashlib.sha256(raw).hexdigest(),
                )
                objects, raw_broker = InMemoryRawObjectStore(), InMemoryRawBroker()
                receipt = capture_grafana_raw_page_v1(
                    a, page, current_configuration=lambda: a, objects=objects, broker=raw_broker
                )
                delivery = RawDeliveryV1(
                    stream_name=receipt.broker_receipt.stream_name,
                    partition=0,
                    offset=0,
                    message=raw_broker.messages[0],
                )
                message = deserialize_raw_capture_message(delivery.message)
            assert (
                hashlib.sha256(objects.read(message.object_key)).hexdigest()
                == message.object_content_digest
            )
            broker = InMemoryNormalizationBroker()
            raw_consumer = _RawConsumer(delivery)
            RawNormalizerWorker(
                consumer=raw_consumer,
                objects=objects,
                broker=broker,
                registry=caps.raw_normalizers(),
            ).process_one()
            assert len(raw_consumer.commits) == 1
            output = broker.messages[0]
            normalized_delivery = RawDeliveryV1(
                stream_name=output.stream_name,
                partition=0,
                offset=len(wires),
                message=output.payload,
            )
            wires.append(output.payload)
            consumer = _EvidenceConsumer(normalized_delivery)
            result = EvidenceCoordinatorWorker(
                consumer=consumer,
                registry=caps.evidence_capabilities(),
                non_evidence_store=PostgresPipelineDeliveryStore(evidence, clock=clock.now),
                cluster_id="grafana-g0",
            ).process_one()
            assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
            assert len(consumer.commits) == 1

        def ready():
            ExactGroundingWorker(authority, reader, clock=clock).run_batch(
                worker_id="grafana-g0", limit=10, lease_until=NOW + timedelta(minutes=1)
            )
            with authority() as c:
                rows = c.execute(
                    "SELECT grounding_work_id,evidence_id,route_event_id FROM "
                    "ingestion.grounding_readiness_work"
                ).fetchall()
            assert len(rows) == 1
            decision = AuthorizationCoordinator(authority, clock=clock).evaluate(
                tenant_id="tenant-synthetic", grounding_work_id=rows[0][0], principal=principal
            )
            return rows[0], decision

        # Origin and audience were historically omitted from the raw authority digest.
        # Exact reviewed pair validation must reject each altered enabled artifact.
        directory = write_pair()
        approved = current[0]
        for patch in ({"base_url": "https://foreign.example.invalid"}, {"resource_audiences": ()}):
            altered = approved.model_copy(update=patch)
            assert grafana_authority_digest_v1(altered) == grafana_authority_digest_v1(approved)
            (directory / "enabled.json").write_text(altered.model_dump_json())
            with pytest.raises(PermissionError, match="reviewed authority"):
                load_current_grafana_configuration_v1(
                    runtime_config, store=store, tenant_id="tenant-synthetic"
                )
        write_pair()
        capture()
        row, decision = ready()
        assert decision.decision == "READY_FOR_THINK"
        original_id = row[1]

        def reads(allowed):
            assert (reader.get("tenant-synthetic", original_id, principal) is not None) is allowed
            assert len(reader.get_many("tenant-synthetic", (original_id,), principal)) == int(
                allowed
            )
            assert len(reader.visible_ids("tenant-synthetic", (original_id,), principal)) == int(
                allowed
            )
            assert (
                AuthorizationCoordinator(authority).route_is_currently_authorized(
                    tenant_id="tenant-synthetic", route_event_id=row[2], principal=principal
                )
                is allowed
            )

            if not allowed:
                assert (
                    publication.claim_outbox(
                        "tenant-synthetic", "denied", 1, NOW + timedelta(days=1)
                    )
                    == ()
                )
                assert (
                    publication.claim_outbox_events(
                        "tenant-synthetic", (row[2],), "denied", NOW + timedelta(days=1)
                    )
                    == ()
                )

        reads(True)
        claimed = publication.claim_outbox("tenant-synthetic", "g0", 1, NOW + timedelta(days=1))
        assert len(claimed) == 1
        publication.release_outbox_batch(
            "tenant-synthetic", tuple(c.event_id for c in claimed), "g0"
        )
        if surface == "annotation":
            capture(window_delta=1000)  # later polling window, identical semantic body
            assert ready()[1].decision == "READY_FOR_THINK"
            reads(True)
        lifecycle.pause(installation_generation=3)
        reads(False)
        with pytest.raises(PermissionError):
            capability.evidence_capability.authority_loader(
                deserialize_normalized_envelope(wires[0]).authority_assertion
            )
        lifecycle.resume_to_ready(installation_generation=3)
        lifecycle.activate(installation_generation=3)
        reads(True)
        claim = deserialize_normalized_envelope(wires[0]).root.payload.primary_object_claim
        AuthorizationCoordinator(authority).record_scope_access(
            ScopeAuthorizationV1(
                tenant_id="tenant-synthetic",
                source_instance_id=current[0].source_instance_id,
                scope_kind="primary",
                reference_namespace=claim.reference_namespace,
                reference_value=claim.reference_value,
                authority_version=100,
                access_state="revoked",
                required_compartments=frozenset(),
                installation_generation=3,
            )
        )
        reads(False)
        capture()  # replay/restarted projector cannot erase same-grant explicit denial
        assert ready()[1].decision == "ACCESS_PARKED"
        reads(False)
        lifecycle.disconnect(installation_generation=3)
        store.start_successor(
            connector_installation_id=current[0].connector_installation_id, predecessor_generation=3
        )
        current[0] = current[0].model_copy(update={"installation_generation": 4})
        activate(4)
        with pytest.raises(PermissionError):
            capability.evidence_capability.authority_loader(
                deserialize_normalized_envelope(wires[0]).authority_assertion
            )
        approved = current[0]
        for changes in (
            {"tenant_id": "foreign"},
            {"selected_alert_rule_uids": ()},
            {"resource_audiences": ()},
        ):
            current[0] = approved.model_copy(update=changes)
            write_pair()
            with pytest.raises(PermissionError):
                capability.evidence_capability.authority_loader(
                    deserialize_normalized_envelope(wires[0]).authority_assertion
                )
        current[0] = approved
        write_pair()
        capture()  # explicit corrected successor proves original bytes can complete again
        latest_row, decision = ready()
        assert latest_row[1] == original_id and decision.decision == "READY_FOR_THINK"
        reads(True)

        if surface == "annotation":
            capture(window_delta=2000, changed=True)
            ExactGroundingWorker(authority, reader, clock=clock).run_batch(
                worker_id="grafana-updated", limit=10, lease_until=NOW + timedelta(minutes=1)
            )
            with evidence() as c:
                revisions = c.execute(
                    "SELECT evidence_id,revision_key,predecessor_revision_key "
                    "FROM evidence.items ORDER BY evidence_sequence"
                ).fetchall()
                work = c.execute(
                    "SELECT grounding_work_id FROM ingestion.grounding_readiness_work "
                    "WHERE evidence_id=%s",
                    (revisions[-1][0],),
                ).fetchone()
            assert len(revisions) == 2 and revisions[1][2] == revisions[0][1]
            assert (
                AuthorizationCoordinator(authority, clock=clock)
                .evaluate(
                    tenant_id="tenant-synthetic", grounding_work_id=work[0], principal=principal
                )
                .decision
                == "READY_FOR_THINK"
            )
            assert reader.get("tenant-synthetic", revisions[-1][0], principal) is not None
            assert reader.get("tenant-synthetic", original_id, principal) is None
            capture(window_delta=3000)  # old semantic revision observed after the current edit
            assert (
                AuthorizationCoordinator(authority, clock=clock)
                .evaluate(
                    tenant_id="tenant-synthetic", grounding_work_id=work[0], principal=principal
                )
                .decision
                == "READY_FOR_THINK"
            )
            assert reader.get("tenant-synthetic", revisions[-1][0], principal) is not None
            assert reader.get("tenant-synthetic", original_id, principal) is None
            with evidence() as c:
                assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)
