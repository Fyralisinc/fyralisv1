from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier

import psycopg
import pytest
from psycopg import Connection

from fyralis.evidence import (
    AppendDisposition,
    EvidenceCommandConflict,
    EvidenceLedger,
    EvidencePayloadConflict,
    OutboxClaimConflict,
    RevisionCapability,
    SemanticRoute,
    SourceDescriptorConflict,
    SourceDescriptorNotFound,
)
from fyralis.foundation import (
    AccessLabel,
    FrozenClock,
    PrincipalContext,
    PrincipalId,
    SourceInstanceId,
    TenantId,
)
from tests.evidence.conftest import candidate, source_descriptor


def test_source_descriptors_are_versioned_immutable_and_capability_stable(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    first = source_descriptor(tenant, "source")
    assert evidence_ledger.register_source(first) == first
    assert evidence_ledger.register_source(first) == first
    assert evidence_ledger.descriptor(tenant, SourceInstanceId("source"), 1) == first

    changed = first.model_copy(update={"authority_notes": "changed after registration"})
    with pytest.raises(SourceDescriptorConflict, match="changed immutable"):
        evidence_ledger.register_source(changed)

    changed_capability = source_descriptor(
        tenant,
        "source",
        RevisionCapability.PATCH_PREDECESSOR_CHAIN,
        version=2,
    )
    with pytest.raises(SourceDescriptorConflict, match="cannot change"):
        evidence_ledger.register_source(changed_capability)


def test_append_requires_a_registered_source(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    with pytest.raises(SourceDescriptorNotFound):
        evidence_ledger.append(candidate(tenant, "missing", "item", "r1", order=1), "c1")


def test_append_replay_duplicate_and_payload_conflicts(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    evidence_ledger.register_source(source_descriptor(tenant, "source"))
    first_candidate = candidate(tenant, "source", "item", "r1", order=1)
    first = evidence_ledger.append(first_candidate, "command-1")
    receipt_replay = evidence_ledger.append(first_candidate, "command-1")
    delivery_duplicate = evidence_ledger.append(first_candidate, "command-2")

    assert first.disposition == AppendDisposition.INSERTED_INITIAL
    assert first.semantic_route == SemanticRoute.ASSIMILATE
    assert receipt_replay == first
    assert delivery_duplicate.evidence == first.evidence
    assert delivery_duplicate.disposition == AppendDisposition.DUPLICATE
    assert delivery_duplicate.semantic_route == SemanticRoute.NONE

    changed_command = candidate(tenant, "source", "item", "r2", order=2)
    with pytest.raises(EvidenceCommandConflict, match="command replay"):
        evidence_ledger.append(changed_command, "command-1")

    changed_revision_payload = first_candidate.model_copy(
        update={
            "access": AccessLabel(
                tenant_id=tenant,
                required_compartments=frozenset({"executive"}),
            )
        }
    )
    with pytest.raises(EvidencePayloadConflict, match="different immutable"):
        evidence_ledger.append(changed_revision_payload, "command-3")

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.items") == 1
        assert _count(connection, "evidence.route_outbox") == 1
        assert _count(connection, "evidence.append_receipts") == 2
        sequence = connection.execute(
            "SELECT last_evidence_sequence FROM evidence.tenant_sequences WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
        assert sequence is not None and sequence[0] == 1


def test_latest_source_descriptor_is_bound_to_new_evidence(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    evidence_ledger.register_source(source_descriptor(tenant, "source", version=1))
    evidence_ledger.register_source(source_descriptor(tenant, "source", version=2))
    result = evidence_ledger.append(candidate(tenant, "source", "item", "r1", order=1), "command")
    assert result.evidence.source_descriptor_version == 2


def test_full_snapshot_head_historical_and_conflict_routing(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    evidence_ledger.register_source(source_descriptor(tenant, "full"))
    initial = evidence_ledger.append(candidate(tenant, "full", "item", "r2", order=2), "full-1")
    late = evidence_ledger.append(candidate(tenant, "full", "item", "r1", order=1), "full-2")
    advance = evidence_ledger.append(
        candidate(
            tenant,
            "full",
            "item",
            "r4",
            order=4,
            predecessor="unavailable-r3",
        ),
        "full-3",
    )
    equal = evidence_ledger.append(
        candidate(tenant, "full", "item", "parallel-r4", order=4), "full-4"
    )

    assert initial.semantic_route == SemanticRoute.ASSIMILATE
    assert late.disposition == AppendDisposition.INSERTED_HISTORICAL
    assert late.evidence.historical_no_semantic_route
    assert advance.disposition == AppendDisposition.INSERTED_HEAD_ADVANCE
    assert advance.semantic_route == SemanticRoute.RECONCILE
    assert equal.disposition == AppendDisposition.INSERTED_REVISION_CONFLICT
    assert equal.semantic_route == SemanticRoute.NONE
    head = evidence_ledger.head(tenant, SourceInstanceId("full"), "item")
    assert head is not None and head.revision_key == "r4"

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.items") == 4
        assert _count(connection, "evidence.route_outbox") == 2
        assert _count(connection, "evidence.revision_anomalies") == 1


def test_patch_gaps_and_branches_are_preserved_without_routing(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    evidence_ledger.register_source(
        source_descriptor(tenant, "patch", RevisionCapability.PATCH_PREDECESSOR_CHAIN)
    )
    initial = evidence_ledger.append(candidate(tenant, "patch", "item", "r1"), "patch-1")
    gap = evidence_ledger.append(
        candidate(tenant, "patch", "item", "r3", predecessor="missing-r2"),
        "patch-2",
    )
    advance = evidence_ledger.append(
        candidate(tenant, "patch", "item", "r2", predecessor="r1"), "patch-3"
    )
    branch = evidence_ledger.append(
        candidate(tenant, "patch", "item", "r2b", predecessor="r1"), "patch-4"
    )

    assert initial.semantic_route == SemanticRoute.ASSIMILATE
    assert gap.disposition == AppendDisposition.INSERTED_REVISION_GAP
    assert gap.evidence.historical_no_semantic_route
    assert advance.semantic_route == SemanticRoute.RECONCILE
    assert branch.disposition == AppendDisposition.INSERTED_REVISION_CONFLICT
    head = evidence_ledger.head(tenant, SourceInstanceId("patch"), "item")
    assert head is not None and head.revision_key == "r2"

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.items") == 4
        assert _count(connection, "evidence.route_outbox") == 2
        assert _count(connection, "evidence.revision_anomalies") == 2


def test_immutable_event_source_item_accepts_only_one_revision(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    evidence_ledger.register_source(
        source_descriptor(tenant, "events", RevisionCapability.IMMUTABLE_EVENT)
    )
    first = evidence_ledger.append(candidate(tenant, "events", "event-1", "r1"), "event-1")
    second = evidence_ledger.append(candidate(tenant, "events", "event-1", "r2"), "event-2")
    assert first.semantic_route == SemanticRoute.ASSIMILATE
    assert second.disposition == AppendDisposition.INSERTED_REVISION_CONFLICT
    assert second.semantic_route == SemanticRoute.NONE


def test_reads_enforce_tenant_compartments_and_sequence_watermark(
    evidence_ledger: EvidenceLedger,
    tenant: TenantId,
) -> None:
    evidence_ledger.register_source(source_descriptor(tenant, "source"))
    open_item = evidence_ledger.append(candidate(tenant, "source", "open", "r1", order=1), "read-1")
    legal_item = evidence_ledger.append(
        candidate(
            tenant,
            "source",
            "legal",
            "r1",
            order=1,
            compartments=frozenset({"legal"}),
        ),
        "read-2",
    )
    executive_item = evidence_ledger.append(
        candidate(
            tenant,
            "source",
            "executive",
            "r1",
            order=1,
            compartments=frozenset({"executive"}),
        ),
        "read-3",
    )
    legal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("legal-user"),
        compartments=frozenset({"legal"}),
        policy_version=1,
    )
    other_tenant = legal.model_copy(update={"tenant_id": TenantId("other")})

    assert (
        evidence_ledger.get(tenant, legal_item.evidence.evidence_id, legal) == legal_item.evidence
    )
    assert evidence_ledger.get(tenant, executive_item.evidence.evidence_id, legal) is None
    assert evidence_ledger.get(tenant, open_item.evidence.evidence_id, other_tenant) is None
    through_two = evidence_ledger.through_sequence(tenant, 2, legal)
    assert tuple(item.evidence_id for item in through_two) == (
        open_item.evidence.evidence_id,
        legal_item.evidence.evidence_id,
    )


def test_expired_outbox_claim_is_recoverable(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    first_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    first_ledger.register_source(source_descriptor(tenant, "source"))
    first_ledger.append(candidate(tenant, "source", "item", "r1", order=1), "outbox-1")

    first_claim = first_ledger.claim_outbox(tenant, "worker-1", 10, instant + timedelta(minutes=1))
    assert len(first_claim) == 1
    assert first_claim[0].attempts == 1
    assert first_ledger.claim_outbox(tenant, "worker-2", 10, instant + timedelta(minutes=1)) == ()

    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovered = recovery_ledger.claim_outbox(tenant, "worker-2", 10, later + timedelta(minutes=1))
    assert len(recovered) == 1
    assert recovered[0].attempts == 2
    assert recovered[0].claimed_by == "worker-2"
    with pytest.raises(OutboxClaimConflict):
        recovery_ledger.acknowledge_outbox(tenant, recovered[0].event_id, "worker-1")
    recovery_ledger.acknowledge_outbox(tenant, recovered[0].event_id, "worker-2")
    assert recovery_ledger.claim_outbox(tenant, "worker-3", 10, later + timedelta(minutes=1)) == ()


def test_exact_outbox_claim_recovers_only_requested_events(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    first_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    first_ledger.register_source(source_descriptor(tenant, "exact-recovery"))
    for index in range(3):
        first_ledger.append(
            candidate(tenant, "exact-recovery", f"item-{index}", "r1", order=1),
            f"exact-recovery-{index}",
        )
    with connection_factory() as connection:
        event_ids = tuple(
            row[0]
            for row in connection.execute(
                """
                SELECT event_id FROM evidence.route_outbox
                WHERE tenant_id = %s ORDER BY created_at, event_id
                """,
                (str(tenant),),
            ).fetchall()
        )

    first = first_ledger.claim_outbox_events(
        tenant,
        event_ids[:2],
        "exact-worker-1",
        instant + timedelta(minutes=1),
    )
    assert tuple(item.event_id for item in first) == event_ids[:2]
    assert (
        first_ledger.claim_outbox_events(
            tenant,
            event_ids[:2],
            "exact-worker-2",
            instant + timedelta(minutes=1),
        )
        == ()
    )

    later = instant + timedelta(minutes=2)
    recovery_ledger = EvidenceLedger(connection_factory, clock=FrozenClock(later))
    recovered = recovery_ledger.claim_outbox_events(
        tenant,
        event_ids[:2],
        "exact-worker-2",
        later + timedelta(minutes=1),
    )

    assert tuple(item.event_id for item in recovered) == event_ids[:2]
    assert all(item.attempts == 2 for item in recovered)
    fresh = recovery_ledger.claim_outbox(
        tenant,
        "fresh-worker",
        10,
        later + timedelta(minutes=1),
    )
    assert tuple(item.event_id for item in fresh) == event_ids[2:]


def test_outbox_release_is_scoped_to_the_current_claim_owner(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(source_descriptor(tenant, "owned-release"))
    ledger.append(candidate(tenant, "owned-release", "item", "r1", order=1), "owned-release")
    claimed = ledger.claim_outbox(tenant, "owner", 1, instant + timedelta(minutes=1))
    event_ids = (claimed[0].event_id,)

    ledger.release_outbox_batch(tenant, event_ids, "stale-owner")
    assert (
        ledger.claim_outbox_events(tenant, event_ids, "other", instant + timedelta(minutes=1)) == ()
    )

    ledger.release_outbox_batch(tenant, event_ids, "owner")
    reclaimed = ledger.claim_outbox_events(
        tenant, event_ids, "other", instant + timedelta(minutes=1)
    )
    assert tuple(item.event_id for item in reclaimed) == event_ids


def test_outbox_claim_can_isolate_semantic_routes(
    evidence_ledger: EvidenceLedger,
    instant: datetime,
    tenant: TenantId,
) -> None:
    evidence_ledger.register_source(source_descriptor(tenant, "routed"))
    initial = evidence_ledger.append(candidate(tenant, "routed", "item", "r1", order=1), "routed-1")
    revision = evidence_ledger.append(
        candidate(tenant, "routed", "item", "r2", order=2, predecessor="r1"),
        "routed-2",
    )

    assimilation = evidence_ledger.claim_outbox(
        tenant,
        "assimilation-worker",
        10,
        instant + timedelta(minutes=1),
        semantic_route=SemanticRoute.ASSIMILATE,
    )
    assert len(assimilation) == 1
    assert assimilation[0].evidence_id == initial.evidence.evidence_id
    evidence_ledger.acknowledge_outbox(tenant, assimilation[0].event_id, "assimilation-worker")

    reconciliation = evidence_ledger.claim_outbox(
        tenant,
        "reconciliation-worker",
        10,
        instant + timedelta(minutes=1),
        semantic_route=SemanticRoute.RECONCILE,
    )
    assert len(reconciliation) == 1
    assert reconciliation[0].evidence_id == revision.evidence.evidence_id


def test_concurrent_head_race_converges_on_highest_total_order(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(source_descriptor(tenant, "race"))
    barrier = Barrier(2)

    def append(order: int) -> AppendDisposition:
        barrier.wait()
        result = ledger.append(
            candidate(tenant, "race", "item", f"r{order}", order=order),
            f"race-{order}",
        )
        return result.disposition

    with ThreadPoolExecutor(max_workers=2) as executor:
        dispositions = tuple(executor.map(append, (1, 2)))

    head = ledger.head(tenant, SourceInstanceId("race"), "item")
    assert head is not None and head.revision_key == "r2"
    assert AppendDisposition.INSERTED_INITIAL in dispositions
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.items") == 2
        sequences = connection.execute(
            "SELECT evidence_sequence FROM evidence.items ORDER BY evidence_sequence"
        ).fetchall()
        assert sequences == [(1,), (2,)]


def test_concurrent_same_command_has_one_canonical_effect(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(source_descriptor(tenant, "same-command"))
    item = candidate(tenant, "same-command", "item", "r1", order=1)
    barrier = Barrier(2)

    def append(_: int) -> str:
        barrier.wait()
        return str(ledger.append(item, "one-command").evidence.evidence_id)

    with ThreadPoolExecutor(max_workers=2) as executor:
        evidence_ids = tuple(executor.map(append, (1, 2)))
    assert evidence_ids[0] == evidence_ids[1]
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.items") == 1
        assert _count(connection, "evidence.append_receipts") == 1
        assert _count(connection, "evidence.route_outbox") == 1


def test_competing_patch_children_create_one_head_and_one_preserved_conflict(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(
        source_descriptor(tenant, "patch-race", RevisionCapability.PATCH_PREDECESSOR_CHAIN)
    )
    ledger.append(candidate(tenant, "patch-race", "item", "r1"), "patch-race-initial")
    barrier = Barrier(2)

    def append(suffix: str) -> AppendDisposition:
        barrier.wait()
        return ledger.append(
            candidate(
                tenant,
                "patch-race",
                "item",
                f"r2-{suffix}",
                predecessor="r1",
            ),
            f"patch-race-{suffix}",
        ).disposition

    with ThreadPoolExecutor(max_workers=2) as executor:
        dispositions = tuple(executor.map(append, ("a", "b")))

    assert sorted(item.value for item in dispositions) == sorted(
        [
            AppendDisposition.INSERTED_HEAD_ADVANCE.value,
            AppendDisposition.INSERTED_REVISION_CONFLICT.value,
        ]
    )
    head = ledger.head(tenant, SourceInstanceId("patch-race"), "item")
    assert head is not None and head.revision_key in {"r2-a", "r2-b"}
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.items") == 3
        assert _count(connection, "evidence.route_outbox") == 2
        assert _count(connection, "evidence.revision_anomalies") == 1


class InjectedFailure(RuntimeError):
    pass


class FailAt:
    def __init__(self, point: str) -> None:
        self.point = point

    def hit(self, point: str) -> None:
        if point == self.point:
            raise InjectedFailure(point)


def test_source_descriptor_registration_is_atomic(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    failing = EvidenceLedger(
        connection_factory,
        clock=FrozenClock(instant),
        fault_injector=FailAt("after_source_descriptor_insert"),
    )
    descriptor = source_descriptor(tenant, "descriptor-fault")
    with pytest.raises(InjectedFailure, match="after_source_descriptor_insert"):
        failing.register_source(descriptor)
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.source_descriptors") == 0
    clean = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    assert clean.register_source(descriptor) == descriptor


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_source_item_upsert",
        "after_sequence_increment",
        "after_evidence_insert",
        "after_head_update",
        "after_outbox_insert",
        "after_receipt_insert",
    ],
)
def test_initial_append_is_atomic_at_every_write_boundary(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    clean = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    clean.register_source(source_descriptor(tenant, "fault"))
    failing = EvidenceLedger(
        connection_factory,
        clock=FrozenClock(instant),
        fault_injector=FailAt(fault_point),
    )
    item = candidate(tenant, "fault", "item", "r1", order=1)
    with pytest.raises(InjectedFailure, match=fault_point):
        failing.append(item, "fault-command")

    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.source_items") == 0
        assert _count(connection, "evidence.tenant_sequences") == 0
        assert _count(connection, "evidence.items") == 0
        assert _count(connection, "evidence.route_outbox") == 0
        assert _count(connection, "evidence.append_receipts") == 0

    recovered = clean.append(item, "fault-command")
    assert recovered.evidence.evidence_sequence == 1
    assert recovered.semantic_route == SemanticRoute.ASSIMILATE


def test_anomaly_insert_is_atomic(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    clean = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    clean.register_source(
        source_descriptor(tenant, "anomaly", RevisionCapability.PATCH_PREDECESSOR_CHAIN)
    )
    clean.append(candidate(tenant, "anomaly", "item", "r1"), "anomaly-1")
    failing = EvidenceLedger(
        connection_factory,
        clock=FrozenClock(instant),
        fault_injector=FailAt("after_anomaly_insert"),
    )
    gap = candidate(tenant, "anomaly", "item", "r3", predecessor="missing")
    with pytest.raises(InjectedFailure, match="after_anomaly_insert"):
        failing.append(gap, "anomaly-2")
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "evidence.items") == 1
        assert _count(connection, "evidence.revision_anomalies") == 0
        sequence = connection.execute(
            "SELECT last_evidence_sequence FROM evidence.tenant_sequences WHERE tenant_id = %s",
            (str(tenant),),
        ).fetchone()
        assert sequence is not None and sequence[0] == 1

    recovered = clean.append(gap, "anomaly-2")
    assert recovered.evidence.evidence_sequence == 2
    assert recovered.disposition == AppendDisposition.INSERTED_REVISION_GAP


def _count(connection: Connection[tuple[object, ...]], table: str) -> int:
    row = connection.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])
