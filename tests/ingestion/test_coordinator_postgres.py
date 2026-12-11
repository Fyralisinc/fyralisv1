import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

from fyralis.evidence import EvidenceLedger, SemanticRoute, SourceDescriptor
from fyralis.foundation import FrozenClock, SourceInstanceId, TenantId
from fyralis.ingestion import (
    AdaptedEvidenceCommandV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    IngestionCoordinatorError,
    NormalizedDeliveryV1,
    NormalizedEnvelopeV1,
    NoRouteCompleteV1,
    QuarantinedIngestionDeliveryV1,
    TrustedJiraAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)
from fyralis.ingestion.jira import adapt_jira_snapshot_v1
from tests.connectors.test_jira_normalization_delivery import _authority as jira_authority
from tests.evidence.conftest import candidate, source_descriptor

ROOT = Path(__file__).parents[2]
FIXTURES = ROOT / "tests" / "ingestion" / "fixtures" / "jira" / "adapter_v1"
NORMALIZED = (
    ROOT
    / "tests"
    / "connectors"
    / "fixtures"
    / "jira"
    / "acquisition_v1"
    / "expected_normalized_page_1.json"
)
NOW = datetime(2026, 9, 4, 9, 0, tzinfo=UTC)


def _ledger(connection_factory) -> EvidenceLedger:
    return EvidenceLedger(connection_factory, clock=FrozenClock(NOW))


def _authority() -> TrustedJiraAuthorityV1:
    return jira_authority()


def _descriptor() -> SourceDescriptor:
    descriptor = SourceDescriptor.model_validate_json(
        (FIXTURES / "source_descriptor.json").read_bytes(), strict=True
    )
    return descriptor.model_copy(
        update={
            "tenant_id": TenantId("tenant-synthetic"),
            "source_instance_id": SourceInstanceId("jira:synthetic"),
        }
    )


def _delivery(*, offset: int = 5, payload: bytes | None = None) -> NormalizedDeliveryV1:
    return NormalizedDeliveryV1(
        cluster_id="synthetic-cluster",
        stream_name="normalized.jira.synthetic.v1",
        partition=0,
        offset=offset,
        envelope_bytes=NORMALIZED.read_bytes().rstrip(b"\n") if payload is None else payload,
    )


def _snapshot_wire(*, revision_key: str, revision_order: int, content: str) -> bytes:
    envelope = deserialize_normalized_envelope(NORMALIZED.read_bytes())
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    payload = envelope.root.payload.model_copy(
        update={
            "revision_key": revision_key,
            "revision_order": revision_order,
            "source_updated_at": datetime.fromisoformat(revision_key),
            "content": content,
        }
    )
    command = derive_evidence_append_command_assertion_v1(
        _authority().installation,
        source_item_key=payload.source_item_key,
        revision_key=payload.revision_key,
    )
    return serialize_normalized_envelope_v1(
        NormalizedEnvelopeV1(
            root=envelope.root.model_copy(
                update={
                    "payload": payload,
                    "command_id_assertion": str(command.command_id),
                }
            )
        )
    )


def _normalizer_version_wire(version: str) -> bytes:
    envelope = deserialize_normalized_envelope(NORMALIZED.read_bytes())
    return serialize_normalized_envelope_v1(
        NormalizedEnvelopeV1(
            root=envelope.root.model_copy(
                update={
                    "producer_versions": envelope.producer_versions.model_copy(
                        update={"normalizer_version": version}
                    )
                }
            )
        )
    )


def _recaptured_wire() -> bytes:
    envelope = deserialize_normalized_envelope(NORMALIZED.read_bytes())
    return serialize_normalized_envelope_v1(
        NormalizedEnvelopeV1(
            root=envelope.root.model_copy(
                update={
                    "raw_lineage": envelope.raw_lineage.model_copy(
                        update={
                            "raw_object_key": "raw/v1/jira/recaptured/second.json",
                            "raw_content_digest": "f" * 64,
                            "delivery_id": "jira-recapture-second",
                        }
                    )
                }
            )
        )
    )


def _recaptured_generation_wire(installation_generation: int) -> bytes:
    envelope = deserialize_normalized_envelope(_recaptured_wire())
    assert isinstance(envelope.root, EvidenceSnapshotEnvelopeV1)
    return serialize_normalized_envelope_v1(
        NormalizedEnvelopeV1(
            root=envelope.root.model_copy(
                update={
                    "authority_assertion": envelope.authority_assertion.model_copy(
                        update={"installation_generation": installation_generation}
                    )
                }
            )
        )
    )


def _counts(url: str) -> dict[str, int]:
    with psycopg.connect(url) as connection:
        return {
            name: connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            for name in (
                "evidence.items",
                "evidence.route_outbox",
                "evidence.route_readiness",
                "ingestion.command_receipts",
                "ingestion.grounding_readiness_work",
                "ingestion.normalized_delivery_receipts",
            )
        }


def test_first_delivery_persists_pending_custody_but_route_is_unclaimable(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)

    receipt = coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )

    assert isinstance(receipt, EvidenceStoredPendingGroundingV1)
    assert receipt.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert receipt.readiness_state == "PENDING_GROUNDING"
    assert receipt.route_readiness_policy == "source_ingestion_v1"
    assert _counts(postgres_database_url) == {
        "evidence.items": 1,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 1,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 1,
    }
    with psycopg.connect(postgres_database_url) as connection:
        work = connection.execute(
            """
            SELECT source_instance_id, connector_installation_id,
                   source_descriptor_version, installation_generation,
                   source_authority_version, primary_object_claim,
                   arrival_access_assertion
            FROM ingestion.grounding_readiness_work
            """
        ).fetchone()
        delivery_receipt = connection.execute(
            "SELECT producer_versions, raw_lineage FROM ingestion.normalized_delivery_receipts"
        ).fetchone()
    assert work is not None
    assert work[:5] == ("jira:synthetic", "installation-synthetic", 1, 7, 1)
    assert work[5]["reference_value"] == "10001"
    assert work[6]["required_compartments"] == ["jira.project:10001"]
    assert delivery_receipt is not None
    assert delivery_receipt[0]["normalizer_version"] == "jira-normalizer-v1"
    assert delivery_receipt[1]["raw_object_key"].startswith("raw/v1/")
    assert (
        ledger.claim_outbox(
            TenantId("tenant-synthetic"),
            "worker",
            1,
            NOW + timedelta(minutes=1),
            semantic_route=SemanticRoute.ASSIMILATE,
        )
        == ()
    )
    assert (
        ledger.claim_outbox_events(
            TenantId("tenant-synthetic"),
            (receipt.route_event_id,),
            "worker",
            NOW + timedelta(minutes=1),
        )
        == ()
    )


def test_duplicate_delivery_resumes_one_work_and_adds_only_new_lineage(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    first = coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    replay = coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    second_location = coordinator.coordinate_jira_v1(
        _delivery(offset=6), authority=_authority(), active_descriptor=_descriptor()
    )

    assert replay == first
    assert second_location.grounding_work_id == first.grounding_work_id
    assert second_location.evidence_id == first.evidence_id
    assert _counts(postgres_database_url) == {
        "evidence.items": 1,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 1,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 2,
    }


def test_explicit_recovery_namespace_preserves_canonical_handoff_and_delivery_fence(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    historical = _delivery()
    first = coordinator.coordinate_jira_v1(
        historical, authority=_authority(), active_descriptor=_descriptor()
    )
    current = _delivery(payload=_recaptured_wire())
    with pytest.raises(IngestionCoordinatorError, match=r"delivery position.*different"):
        coordinator.coordinate_jira_v1(
            current, authority=_authority(), active_descriptor=_descriptor()
        )
    assert _counts(postgres_database_url)["ingestion.normalized_delivery_receipts"] == 1
    corrected = current.model_copy(update={"cluster_id": "reviewed-recovery"})
    for _ in range(2):
        cold = IngestionCoordinator(
            connection_factory, _ledger(connection_factory), clock=lambda: NOW
        )
        recovered = cold.coordinate_jira_v1(
            corrected, authority=_authority(), active_descriptor=_descriptor()
        )
        assert recovered.evidence_id == first.evidence_id
        assert recovered.grounding_work_id == first.grounding_work_id
    assert _counts(postgres_database_url) == {
        "evidence.items": 1,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 1,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 2,
    }
    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            "SELECT cluster_id, normalized_wire_digest FROM ingestion.normalized_delivery_receipts "
            "ORDER BY cluster_id"
        ).fetchall()
        pointer = connection.execute(
            "SELECT recovery_pointer FROM ingestion.grounding_readiness_work"
        ).fetchone()
    from fyralis.ingestion import normalized_wire_digest

    assert rows == [
        ("reviewed-recovery", normalized_wire_digest(corrected.envelope_bytes)),
        ("synthetic-cluster", normalized_wire_digest(historical.envelope_bytes)),
    ]
    assert pointer == (
        deserialize_normalized_envelope(historical.envelope_bytes).raw_lineage.raw_object_key,
    )


def test_duplicate_recapture_preserves_first_recovery_pointer_and_adds_new_lineage(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    first = coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )

    recaptured = coordinator.coordinate_jira_v1(
        _delivery(offset=6, payload=_recaptured_wire()),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )

    assert isinstance(first, EvidenceStoredPendingGroundingV1)
    assert isinstance(recaptured, EvidenceStoredPendingGroundingV1)
    assert recaptured.evidence_id == first.evidence_id
    assert recaptured.grounding_work_id == first.grounding_work_id
    with psycopg.connect(postgres_database_url) as connection:
        recovery_pointer = connection.execute(
            "SELECT recovery_pointer FROM ingestion.grounding_readiness_work"
        ).fetchone()
        lineages = connection.execute(
            """
            SELECT raw_lineage->>'raw_object_key'
            FROM ingestion.normalized_delivery_receipts
            ORDER BY offset_id
            """
        ).fetchall()
    assert recovery_pointer == (
        deserialize_normalized_envelope(NORMALIZED.read_bytes()).raw_lineage.raw_object_key,
    )
    assert lineages == [
        (deserialize_normalized_envelope(NORMALIZED.read_bytes()).raw_lineage.raw_object_key,),
        ("raw/v1/jira/recaptured/second.json",),
    ]
    assert _counts(postgres_database_url) == {
        "evidence.items": 1,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 1,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 2,
    }


def test_duplicate_recapture_from_new_generation_preserves_original_grounding_work(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    first_authority = _authority()
    first = coordinator.coordinate_jira_v1(
        _delivery(), authority=first_authority, active_descriptor=_descriptor()
    )
    next_generation = first_authority.installation.installation_generation + 1
    next_authority = first_authority.model_copy(
        update={
            "installation": first_authority.installation.model_copy(
                update={"installation_generation": next_generation}
            )
        }
    )

    recaptured = coordinator.coordinate_jira_v1(
        _delivery(
            offset=6,
            payload=_recaptured_generation_wire(next_generation),
        ),
        authority=next_authority,
        active_descriptor=_descriptor(),
    )

    assert isinstance(first, EvidenceStoredPendingGroundingV1)
    assert isinstance(recaptured, EvidenceStoredPendingGroundingV1)
    assert recaptured.evidence_id == first.evidence_id
    assert recaptured.grounding_work_id == first.grounding_work_id
    with psycopg.connect(postgres_database_url) as connection:
        stored_generation = connection.execute(
            "SELECT installation_generation FROM ingestion.grounding_readiness_work"
        ).fetchone()
        lineages = connection.execute(
            """
            SELECT raw_lineage->>'raw_object_key'
            FROM ingestion.normalized_delivery_receipts
            ORDER BY offset_id
            """
        ).fetchall()
    assert stored_generation == (first_authority.installation.installation_generation,)
    assert lineages == [
        (deserialize_normalized_envelope(NORMALIZED.read_bytes()).raw_lineage.raw_object_key,),
        ("raw/v1/jira/recaptured/second.json",),
    ]


def test_crash_after_append_replays_to_complete_handoff(connection_factory) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())

    class CrashOnce:
        crashed = False

        def hit(self, point: str) -> None:
            if point == "after_evidence_append" and not self.crashed:
                self.crashed = True
                raise RuntimeError("synthetic crash")

    with pytest.raises(RuntimeError, match="synthetic crash"):
        IngestionCoordinator(
            connection_factory, ledger, clock=lambda: NOW, fault_injector=CrashOnce()
        ).coordinate_jira_v1(_delivery(), authority=_authority(), active_descriptor=_descriptor())
    assert (
        ledger.claim_outbox(
            TenantId("tenant-synthetic"),
            "worker",
            1,
            NOW + timedelta(minutes=1),
        )
        == ()
    )
    receipt = IngestionCoordinator(
        connection_factory, ledger, clock=lambda: NOW
    ).coordinate_jira_v1(_delivery(), authority=_authority(), active_descriptor=_descriptor())
    assert receipt.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"


@pytest.mark.parametrize(
    "fault_point",
    ("after_command_receipt", "after_readiness_work", "after_delivery_receipt"),
)
def test_transactional_handoff_crash_rolls_back_and_replays_exactly_once(
    fault_point: str, postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())

    class CrashOnce:
        crashed = False

        def hit(self, point: str) -> None:
            if point == fault_point and not self.crashed:
                self.crashed = True
                raise RuntimeError("synthetic crash")

    with pytest.raises(RuntimeError, match="synthetic crash"):
        IngestionCoordinator(
            connection_factory, ledger, clock=lambda: NOW, fault_injector=CrashOnce()
        ).coordinate_jira_v1(_delivery(), authority=_authority(), active_descriptor=_descriptor())
    receipt = IngestionCoordinator(
        connection_factory, ledger, clock=lambda: NOW
    ).coordinate_jira_v1(_delivery(), authority=_authority(), active_descriptor=_descriptor())
    assert receipt.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert _counts(postgres_database_url) == {
        "evidence.items": 1,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 1,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 1,
    }


def test_same_position_changed_wire_and_stale_generation_fail_closed(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    decoded = json.loads(NORMALIZED.read_text())
    decoded["normalized_at"] = "2026-09-04T09:00:00.000001+00:00"
    changed_wire = json.dumps(
        decoded, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    with pytest.raises(IngestionCoordinatorError, match="delivery position"):
        coordinator.coordinate_jira_v1(
            _delivery(payload=changed_wire),
            authority=_authority(),
            active_descriptor=_descriptor(),
        )

    stale = _authority()
    stale = stale.model_copy(
        update={
            "installation": stale.installation.model_copy(update={"installation_generation": 8})
        }
    )
    quarantined = coordinator.coordinate_jira_v1(
        _delivery(offset=7), authority=stale, active_descriptor=_descriptor()
    )
    assert isinstance(quarantined, QuarantinedIngestionDeliveryV1)
    assert quarantined.reason == "adapter_rejected:stale_installation_generation"
    assert _counts(postgres_database_url)["evidence.items"] == 1


def test_normalized_delivery_position_cannot_be_reused_across_tenants(
    connection_factory,
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    other_tenant = TenantId("tenant-other")
    base_authority = _authority()
    other_authority = base_authority.model_copy(
        update={
            "installation": base_authority.installation.model_copy(
                update={"tenant_id": other_tenant}
            ),
            "accepted_project_access": tuple(
                item.model_copy(
                    update={"access": item.access.model_copy(update={"tenant_id": other_tenant})}
                )
                for item in base_authority.accepted_project_access
            ),
        }
    )
    other_descriptor = _descriptor().model_copy(update={"tenant_id": other_tenant})

    with pytest.raises(IngestionCoordinatorError, match="delivery position"):
        coordinator.coordinate_jira_v1(
            _delivery(), authority=other_authority, active_descriptor=other_descriptor
        )


def test_same_revision_changed_content_is_durably_quarantined_without_a_second_evidence(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    decoded = json.loads(NORMALIZED.read_text())
    decoded["payload"]["content"] = "Café deployment is delayed 🚧"
    changed = json.dumps(
        decoded, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()
    outcome = coordinator.coordinate_jira_v1(
        _delivery(offset=8, payload=changed),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )
    assert isinstance(outcome, QuarantinedIngestionDeliveryV1)
    assert outcome.reason == "evidence_payload_conflict"
    assert _counts(postgres_database_url)["evidence.items"] == 1


def test_unpinned_normalizer_version_is_quarantined_before_evidence(connection_factory) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    outcome = IngestionCoordinator(
        connection_factory, ledger, clock=lambda: NOW
    ).coordinate_jira_v1(
        _delivery(payload=_normalizer_version_wire("jira-normalizer-v2")),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )

    assert isinstance(outcome, QuarantinedIngestionDeliveryV1)
    assert outcome.reason == "normalizer_version_mismatch"


def test_command_receipt_exact_basis_conflict_is_durably_quarantined(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    with psycopg.connect(postgres_database_url) as connection:
        connection.execute(
            "UPDATE ingestion.command_receipts SET command_basis = %s::jsonb",
            ('{"synthetic":"different-basis"}',),
        )

    outcome = coordinator.coordinate_jira_v1(
        _delivery(offset=9), authority=_authority(), active_descriptor=_descriptor()
    )

    assert isinstance(outcome, QuarantinedIngestionDeliveryV1)
    assert outcome.reason == "command_or_handoff_conflict"
    assert _counts(postgres_database_url) == {
        "evidence.items": 1,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 1,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 2,
    }


def test_historical_revision_is_durably_complete_without_grounding_work(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )

    outcome = coordinator.coordinate_jira_v1(
        _delivery(
            offset=10,
            payload=_snapshot_wire(
                revision_key="2026-08-31T20:30:00.000000+00:00",
                revision_order=1788208200000000,
                content="Earlier sanitized snapshot",
            ),
        ),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )

    assert isinstance(outcome, NoRouteCompleteV1)
    assert outcome.outcome == "NO_ROUTE_COMPLETE"
    assert outcome.append_disposition == "inserted_historical"
    assert _counts(postgres_database_url) == {
        "evidence.items": 2,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 2,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 2,
    }


def test_equal_revision_order_with_distinct_revision_is_a_no_route_conflict(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )

    outcome = coordinator.coordinate_jira_v1(
        _delivery(
            offset=12,
            payload=_snapshot_wire(
                revision_key="2026-08-31T21:30:01.000000+00:00",
                revision_order=1788211800000000,
                content="Conflicting sanitized snapshot",
            ),
        ),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )

    assert isinstance(outcome, NoRouteCompleteV1)
    assert outcome.append_disposition == "inserted_revision_conflict"
    with psycopg.connect(postgres_database_url) as connection:
        assert (
            connection.execute("SELECT count(*) FROM evidence.revision_anomalies").fetchone()[0]
            == 1
        )


def test_newer_revision_creates_one_unclaimable_reconciliation_handoff(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )

    outcome = coordinator.coordinate_jira_v1(
        _delivery(
            offset=11,
            payload=_snapshot_wire(
                revision_key="2026-08-31T22:30:00.000000+00:00",
                revision_order=1788215400000000,
                content="Later sanitized snapshot",
            ),
        ),
        authority=_authority(),
        active_descriptor=_descriptor(),
    )

    assert isinstance(outcome, EvidenceStoredPendingGroundingV1)
    assert outcome.append_disposition == "inserted_head_advance"
    assert outcome.semantic_route == "reconcile"
    assert (
        ledger.claim_outbox_events(
            TenantId("tenant-synthetic"),
            (outcome.route_event_id,),
            "worker",
            NOW + timedelta(minutes=1),
        )
        == ()
    )
    assert _counts(postgres_database_url) == {
        "evidence.items": 2,
        "evidence.route_outbox": 2,
        "evidence.route_readiness": 2,
        "ingestion.command_receipts": 2,
        "ingestion.grounding_readiness_work": 2,
        "ingestion.normalized_delivery_receipts": 2,
    }


@pytest.mark.parametrize(
    ("work_state", "route_decision"),
    (
        ("GROUNDING_IN_PROGRESS", None),
        ("GROUNDING_COMPLETE_PENDING_AUTHORIZATION", None),
        ("IDENTITY_PARKED", None),
        ("ACCESS_PARKED", None),
        ("QUARANTINED", None),
        ("READY_FOR_THINK", "READY_FOR_THINK"),
    ),
)
def test_duplicate_resume_is_independent_of_mutable_readiness(
    work_state: str, route_decision: str | None, postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    first = coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )
    with psycopg.connect(postgres_database_url) as connection:
        connection.execute(
            """
            UPDATE ingestion.grounding_readiness_work
            SET current_state = %s,
                lease_owner = CASE WHEN %s = 'GROUNDING_IN_PROGRESS' THEN 'test-worker' END,
                lease_expires_at = CASE
                    WHEN %s = 'GROUNDING_IN_PROGRESS' THEN %s::timestamptz
                END
            """,
            (work_state, work_state, work_state, NOW + timedelta(minutes=2)),
        )
        connection.execute(
            "UPDATE evidence.route_readiness SET current_decision = %s, updated_at = %s",
            (route_decision, NOW + timedelta(minutes=1)),
        )

    replay = coordinator.coordinate_jira_v1(
        _delivery(), authority=_authority(), active_descriptor=_descriptor()
    )

    assert replay == first
    assert replay.grounding_work_id == first.grounding_work_id


def test_two_concurrent_deliveries_converge_on_one_complete_handoff(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = tuple(
            executor.map(
                lambda _: coordinator.coordinate_jira_v1(
                    _delivery(), authority=_authority(), active_descriptor=_descriptor()
                ),
                range(2),
            )
        )

    assert outcomes[0] == outcomes[1]
    assert _counts(postgres_database_url) == {
        "evidence.items": 1,
        "evidence.route_outbox": 1,
        "evidence.route_readiness": 1,
        "ingestion.command_receipts": 1,
        "ingestion.grounding_readiness_work": 1,
        "ingestion.normalized_delivery_receipts": 1,
    }


def test_malformed_delivery_is_durably_quarantined_and_replays_exactly(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    coordinator = IngestionCoordinator(connection_factory, ledger, clock=lambda: NOW)
    delivery = _delivery(payload=b"not-json")

    first = coordinator.coordinate_jira_v1(
        delivery, authority=_authority(), active_descriptor=_descriptor()
    )
    replay = coordinator.coordinate_jira_v1(
        delivery, authority=_authority(), active_descriptor=_descriptor()
    )

    assert first == replay
    assert first.reason == "invalid_normalized_envelope"
    assert _counts(postgres_database_url) == {
        "evidence.items": 0,
        "evidence.route_outbox": 0,
        "evidence.route_readiness": 0,
        "ingestion.command_receipts": 0,
        "ingestion.grounding_readiness_work": 0,
        "ingestion.normalized_delivery_receipts": 1,
    }


def test_preexisting_same_revision_under_another_command_is_quarantined(
    postgres_database_url: str, connection_factory
) -> None:
    ledger = _ledger(connection_factory)
    ledger.register_source(_descriptor())
    envelope = deserialize_normalized_envelope(NORMALIZED.read_bytes())
    adapted = adapt_jira_snapshot_v1(
        envelope, authority=_authority(), active_descriptor=_descriptor()
    )
    assert isinstance(adapted, AdaptedEvidenceCommandV1)
    ledger.append(adapted.candidate, "synthetic-alternate-command")

    outcome = IngestionCoordinator(
        connection_factory, ledger, clock=lambda: NOW
    ).coordinate_jira_v1(_delivery(), authority=_authority(), active_descriptor=_descriptor())

    assert isinstance(outcome, QuarantinedIngestionDeliveryV1)
    assert outcome.reason == "evidence_command_identity_conflict"
    assert _counts(postgres_database_url)["evidence.items"] == 1


def test_existing_route_without_ingestion_policy_remains_claimable(connection_factory) -> None:
    ledger = _ledger(connection_factory)
    tenant = TenantId("tenant-legacy")
    legacy_descriptor = source_descriptor(tenant, "legacy-source")
    ledger.register_source(legacy_descriptor)
    result = ledger.append(candidate(tenant, "legacy-source", "legacy", "r1", order=1), "legacy")
    claimed = ledger.claim_outbox_events(
        legacy_descriptor.tenant_id,
        ("route_placeholder",),
        "worker",
        NOW + timedelta(minutes=1),
    )
    assert result.semantic_route == SemanticRoute.ASSIMILATE
    assert claimed == ()  # wrong exact ID remains atomic
    claimed = ledger.claim_outbox(
        legacy_descriptor.tenant_id,
        "worker",
        1,
        NOW + timedelta(minutes=1),
    )
    assert len(claimed) == 1
