"""Actual HR SDK -> native custody -> sole canonical owner -> exact current reads."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.authorization import AuthorizationCoordinator
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import (
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
)
from fyralis.app.hr_source_ingestion_capability import build_persisted_hr_ingestion_capability_v1
from fyralis.app.ingestion_composition import StaticIngestionCapabilitiesV1
from fyralis.app.source_activation_ashby import AshbyActivationBindingProviderV1
from fyralis.app.source_activation_hibob import HiBobActivationBindingProviderV1
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.connectors.runtime import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message_v3,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import IngestionCoordinator
from tests.app.test_figma_grafana_sdk_native_transport_postgres import HttpOpener, activate
from tests.app.test_jira_v3_ingestion_capability import _EvidenceConsumer, _RawConsumer
from tests.connectors.test_ashby_native import RAW
from tests.connectors.test_ashby_native import authority as ashby_authority
from tests.connectors.test_hibob_native import METADATA, PEOPLE
from tests.connectors.test_hibob_native import authority as hibob_authority
from tests.deployment.test_database_access_postgres import _disposable_database

NOW = datetime(2026, 11, 17, 6, tzinfo=UTC)


@pytest.mark.postgres
@pytest.mark.parametrize("source", ["ashby", "hibob"])
def test_hr_full_native_canonical_grounding_current_pause_and_successor(source, monkeypatch):
    import fyralis.connectors.http as http
    from fyralis.app.raw_normalizer import RawNormalizerWorker
    from fyralis.connectors.ashby import native as ashby_native
    from fyralis.connectors.hibob.native import hibob_reviewed_scope_ids_v1

    initial = (
        ashby_authority(enabled=True).model_copy(
            update={"credential_reference": "secret://synthetic/source-runtime"}
        )
        if source == "ashby"
        else hibob_authority(enabled=True).model_copy(update={"selected_employee_ids": ("101",)})
    )
    raw_people = json.dumps(
        {
            "employees": [
                p for p in json.loads(PEOPLE)["employees"] if p["/root/id"]["value"] == "101"
            ]
        }
    ).encode()
    opener = HttpOpener([])
    monkeypatch.setattr(
        ashby_native if source == "ashby" else http, "build_opener", lambda *_: opener
    )
    with _disposable_database() as (dsn, roles, passwords):
        current = [initial]
        clock = FrozenClock(NOW)

        def role(name):
            def connect():
                c = psycopg.connect(dsn, user=roles[name], password=passwords[name])
                bind_tenant_session(c, initial.tenant_id)
                assert c.info.transaction_status.name == "IDLE"
                return c

            return connect

        source_connect = role("source-runtime")
        authority_connect = role("identity-repair-redrive")
        evidence_connect = role("evidence-coordinator")
        publication = EvidenceLedger(role("assimilation"), clock=clock)
        reader = EvidenceLedger(authority_connect, clock=clock)
        ledger = EvidenceLedger(evidence_connect, clock=clock)
        store = PostgresSourceConnectionStoreV1(source_connect, tenant_id=initial.tenant_id)
        descriptor = reader.register_source(
            SourceDescriptor(
                tenant_id=initial.tenant_id,
                source_instance_id=initial.source_instance_id,
                source_type=source,
                descriptor_version=1,
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
                semantic_role="bounded native HR record",
                authority_notes="exact administrator-attested current scope",
                freshness_notes="bounded current snapshot",
            )
        )
        lifecycle = activate(
            store,
            initial,
            f"organization:{initial.organization_id}"
            if source == "ashby"
            else f"company:{initial.company_id}:service-user:{initial.service_user_id}",
            ("jobs:read",) if source == "ashby" else hibob_reviewed_scope_ids_v1(initial),
        )
        objects, raw = InMemoryRawObjectStore(), InMemoryRawBroker()
        offsets = [0]

        def capability():
            return build_persisted_hr_ingestion_capability_v1(
                source=source,
                connect=source_connect,
                authority_connect=authority_connect,
                load_authority=lambda: current[0],
                descriptor_loader=lambda _: descriptor,
                coordinator=IngestionCoordinator(
                    evidence_connect,
                    ledger,
                    clock=clock.now,
                    accepted_normalizer_version=f"{source}-envelope-v2",
                ),
            )

        def capture(body=None):
            opener.responses = (
                [(200, {"Ashby-Version": "2026-01-01"}, body or RAW)]
                if source == "ashby"
                else [(200, {}, METADATA), (200, {}, body or raw_people)]
            )
            values = dict(
                state=PostgresAcquisitionState(source_connect),
                load_enabled=lambda: current[0],
                load_lifecycle=lambda _: lifecycle,
                resolve_credential=lambda _: SecretStr("synthetic-key"),
                objects=objects,
                reader=objects,
                broker=raw,
                owner_id="hr-full-native",
                now=clock.now,
            )
            if source == "hibob":
                values["expected_secret_reference"] = "secret://synthetic/source-runtime"
            binding = (
                AshbyActivationBindingProviderV1
                if source == "ashby"
                else HiBobActivationBindingProviderV1
            )(**values)()[0]
            start = len(raw.messages)
            for _ in range(1 if source == "ashby" else 2):
                binding.runner.process_once(on_initial_backfill_complete=lambda: None)
            caps = StaticIngestionCapabilitiesV1((capability(),))
            for index in range(start, len(raw.messages)):
                wire = raw.messages[index]
                message = deserialize_raw_capture_message_v3(wire)
                normalized = InMemoryNormalizationBroker()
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
                        broker=normalized,
                        registry=caps.raw_normalizers(),
                    ).process_one()
                    is not None
                )
                assert consumer.commits
                for output in normalized.messages:
                    if output.kind.value != "normalized_envelope":
                        continue
                    delivery = RawDeliveryV1(
                        stream_name=output.stream_name,
                        partition=0,
                        offset=offsets[0],
                        message=output.payload,
                    )
                    sink = _EvidenceConsumer(delivery)
                    result = EvidenceCoordinatorWorker(
                        consumer=sink,
                        registry=caps.evidence_capabilities(),
                        non_evidence_store=PostgresPipelineDeliveryStore(
                            evidence_connect, clock=clock.now
                        ),
                        cluster_id="hr-full-native",
                    ).process_one()
                    assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING", result.model_dump(
                        exclude={"producer_versions", "raw_lineage"}
                    )
                    assert sink.commits
                    offsets[0] += 1

        def ground_and_authorize(expected=1):
            from fyralis.app.source_prethink import ManagedSourcePreThinkWorker

            result = ManagedSourcePreThinkWorker(
                authority_connect,
                tenant_id=initial.tenant_id,
                source_instance_id=initial.source_instance_id,
                connector_installation_id=initial.connector_installation_id,
                source_type=source,
                clock=clock,
                load_hr_authority=lambda: current[0],
            ).process_one()
            assert result["ready"] == expected

        principal = PrincipalContext(
            tenant_id=initial.tenant_id,
            principal_id=PrincipalId(f"{source}-ingestion"),
            compartments=initial.required_compartments,
            policy_version=1,
        )
        capture()
        ground_and_authorize()
        with evidence_connect() as c:
            rows = c.execute(
                "SELECT evidence_id,stable_payload_digest,revision_order FROM "
                "evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall()
        assert len(rows) == 1
        evidence_id = rows[0][0]
        assert reader.get(initial.tenant_id, evidence_id, principal) is not None
        assert reader.get_many(initial.tenant_id, (evidence_id,), principal)
        assert reader.visible_ids(initial.tenant_id, (evidence_id,), principal)
        # Immediate current-use guard: a stopped projector cannot leave an authorized read.
        lifecycle.pause(installation_generation=1)
        assert reader.get(initial.tenant_id, evidence_id, principal) is None
        assert reader.get_many(initial.tenant_id, (evidence_id,), principal) == ()
        assert not reader.visible_ids(initial.tenant_id, (evidence_id,), principal)
        assert (
            publication.claim_outbox(
                initial.tenant_id, "denied", 1, clock.now() + timedelta(minutes=1)
            )
            == ()
        )

        with authority_connect() as c:
            routes = tuple(
                r[0]
                for r in c.execute(
                    "SELECT route_event_id FROM ingestion.grounding_readiness_work WHERE "
                    "tenant_id=%s AND source_instance_id=%s",
                    (initial.tenant_id, initial.source_instance_id),
                ).fetchall()
            )
        assert (
            publication.claim_outbox_events(
                initial.tenant_id, routes, "denied", clock.now() + timedelta(minutes=1)
            )
            == ()
        )
        lifecycle.resume_to_ready(installation_generation=1)
        lifecycle.activate(installation_generation=1)
        assert reader.get(initial.tenant_id, evidence_id, principal) is not None
        # A cold repeated ordinary cycle retains the semantic identity, order and payload.
        clock._instant += timedelta(minutes=6)
        capture()
        ground_and_authorize()
        with evidence_connect() as c:
            repeated = c.execute(
                "SELECT evidence_id,stable_payload_digest,revision_order FROM "
                "evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall()
        assert repeated == rows
        from fyralis.app.authorization import ScopeAuthorizationV1

        namespace = "ashby.job.id" if source == "ashby" else "hibob.employee.id"
        with authority_connect() as c:
            primary = c.execute(
                "SELECT reference_value,authority_version FROM "
                "ingestion.scope_authorization_heads WHERE tenant_id=%s AND "
                "source_instance_id=%s AND scope_kind='primary'",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchone()
        AuthorizationCoordinator(authority_connect, clock=clock).record_scope_access(
            ScopeAuthorizationV1(
                tenant_id=initial.tenant_id,
                source_instance_id=initial.source_instance_id,
                scope_kind="primary",
                reference_namespace=namespace,
                reference_value=primary[0],
                authority_version=primary[1] + 1,
                access_state="revoked",
                required_compartments=initial.required_compartments,
                installation_generation=1,
            )
        )
        assert reader.get(initial.tenant_id, evidence_id, principal) is None
        clock._instant += timedelta(minutes=6)
        capture()
        ground_and_authorize(expected=0)
        assert reader.get(initial.tenant_id, evidence_id, principal) is None
        # Only a newly reviewed generation and fresh native raw witness can restore access.
        lifecycle.disconnect(installation_generation=1)
        store.start_successor(
            connector_installation_id=initial.connector_installation_id, predecessor_generation=1
        )
        current[0] = initial.model_copy(update={"installation_generation": 2})
        lifecycle = activate(
            store,
            current[0],
            f"organization:{initial.organization_id}"
            if source == "ashby"
            else f"company:{initial.company_id}:service-user:{initial.service_user_id}",
            ("jobs:read",) if source == "ashby" else hibob_reviewed_scope_ids_v1(current[0]),
        )
        assert reader.get(initial.tenant_id, evidence_id, principal) is None
        clock._instant += timedelta(minutes=6)
        capture()
        ground_and_authorize()
        assert reader.get(initial.tenant_id, evidence_id, principal) is not None
        with evidence_connect() as c:
            successor = c.execute(
                "SELECT evidence_id,stable_payload_digest,revision_order FROM "
                "evidence.items WHERE tenant_id=%s AND source_instance_id=%s",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall()
        assert successor == rows
        # A real provider body edit advances exactly one head, with its original predecessor.
        clock._instant += timedelta(minutes=6)
        if source == "ashby":
            changed = json.loads(RAW)
            changed["results"][0].update(
                title="Corrected native job", updatedAt=clock.now().isoformat()
            )
        else:
            changed = json.loads(raw_people)
            changed["employees"][0]["/root/firstName"]["value"] = "Corrected employee"
        capture(json.dumps(changed).encode())
        ground_and_authorize()
        with evidence_connect() as c:
            revisions = c.execute(
                "SELECT "
                "evidence_id,revision_key,predecessor_revision_key,revision_order,content "
                "FROM evidence.items WHERE tenant_id=%s AND source_instance_id=%s ORDER "
                "BY evidence_sequence",
                (initial.tenant_id, initial.source_instance_id),
            ).fetchall()
        assert len(revisions) == 2
        assert revisions[1][2] == revisions[0][1]
        assert revisions[1][3] > revisions[0][3]
        assert revisions[0][0] == evidence_id
        assert reader.get(initial.tenant_id, evidence_id, principal) is None
        assert reader.get(initial.tenant_id, revisions[1][0], principal) is not None
        assert (
            len(reader.get_many(initial.tenant_id, (evidence_id, revisions[1][0]), principal)) == 1
        )
        assert reader.visible_ids(
            initial.tenant_id, (evidence_id, revisions[1][0]), principal
        ) == frozenset({revisions[1][0]})
        claimed = publication.claim_outbox(
            initial.tenant_id, "current", 10, clock.now() + timedelta(minutes=1)
        )
        assert len(claimed) == 1
        publication.release_outbox_batch(
            initial.tenant_id, tuple(c.event_id for c in claimed), "current"
        )
        lifecycle.require_action(installation_generation=2)
        assert reader.get(initial.tenant_id, revisions[1][0], principal) is None
        assert (
            publication.claim_outbox(
                initial.tenant_id, "fenced", 10, clock.now() + timedelta(minutes=1)
            )
            == ()
        )
