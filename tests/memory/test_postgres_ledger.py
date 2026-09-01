from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from typing import Any, ClassVar, Self

import psycopg
import pytest
from psycopg import Connection
from psycopg.abc import Params, Query

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PropositionId, TenantId
from fyralis.memory import (
    MAX_MEMORY_READ_PAGE_SIZE,
    MemoryDuplicateConflict,
    MemoryEditBatch,
    MemoryLedger,
    MemoryOutboxClaimConflict,
    MemoryRunConflict,
    MemoryTargetConflict,
    Remember,
    Replace,
    Retire,
    Support,
)
from fyralis.objects import ObjectKind, ObjectRegistry
from tests.memory.conftest import commit_evidence, principal, register_object, run_context


class _CountingCursor(psycopg.Cursor[Any]):
    execution_count: ClassVar[int] = 0

    def execute(
        self,
        query: Query,
        params: Params | None = None,
        *,
        prepare: bool | None = None,
        binary: bool | None = None,
    ) -> Self:
        type(self).execution_count += 1
        return super().execute(query, params, prepare=prepare, binary=binary)


def test_full_lifecycle_access_history_and_outbox(
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
) -> None:
    maya = register_object(object_registry, tenant, "Maya Chen", "maya", kind=ObjectKind.PERSON)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    ravi = register_object(object_registry, tenant, "Ravi Shah", "ravi", kind=ObjectKind.PERSON)
    basis = commit_evidence(evidence_ledger, tenant, "basis", "Maya owns Atlas.")
    private_support = commit_evidence(
        evidence_ledger,
        tenant,
        "support",
        "Private confirmation.",
        compartments=frozenset({"legal"}),
    )
    replacement = commit_evidence(evidence_ledger, tenant, "replacement", "Ravi owns Atlas.")
    retirement = commit_evidence(evidence_ledger, tenant, "retirement", "Record withdrawn.")

    created = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Maya Chen owns Atlas.",
                    object_ids=(maya.object_id, atlas.object_id),
                    basis_evidence_ids=(basis.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "remember"),
    )
    proposition_id = created.created_proposition_ids[0]
    proposition = memory_ledger.get(tenant, proposition_id, principal(tenant))
    assert proposition is not None
    assert proposition.object_ids == frozenset({maya.object_id, atlas.object_id})
    assert proposition.basis_evidence_ids == frozenset({basis.evidence_id})
    assert proposition.proposition_version == 1

    supported = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Support(
                    target=proposition_id,
                    expected_target_version=1,
                    corroborating_evidence_ids=(private_support.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "support", compartments=("legal",)),
    )
    assert supported.semantic_version == 2
    public_read = memory_ledger.get(tenant, proposition_id, principal(tenant))
    legal_read = memory_ledger.get(tenant, proposition_id, principal(tenant, "legal"))
    assert public_read is not None and public_read.corroborating_evidence_ids == frozenset()
    assert legal_read is not None
    assert legal_read.corroborating_evidence_ids == frozenset({private_support.evidence_id})
    assert legal_read.access.required_compartments == frozenset()

    replaced = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Replace(
                    target=proposition_id,
                    expected_target_version=2,
                    meaning="Ravi Shah owns Atlas.",
                    object_ids=(ravi.object_id, atlas.object_id),
                    basis_evidence_ids=(replacement.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "replace"),
    )
    successor_id = replaced.created_proposition_ids[0]
    assert memory_ledger.current(tenant, principal(tenant))[0].proposition_id == successor_id
    predecessor = memory_ledger.get(tenant, proposition_id, principal(tenant))
    assert predecessor is not None
    assert predecessor.superseded_by == successor_id
    assert predecessor.proposition_version == 3

    memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Retire(
                    target=successor_id,
                    expected_target_version=1,
                    reason="The ownership record was withdrawn.",
                    reason_evidence_ids=(retirement.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "retire"),
    )
    assert memory_ledger.current(tenant, principal(tenant)) == ()
    history = memory_ledger.history(tenant, proposition_id, principal(tenant))
    assert tuple(item.proposition_id for item in history.propositions) == (
        proposition_id,
        successor_id,
    )
    assert history.propositions[1].retired_at == instant
    assert (
        memory_ledger.current_for_objects(tenant, frozenset({atlas.object_id}), principal(tenant))
        == ()
    )
    assert {
        item.proposition_id
        for item in memory_ledger.by_evidence(
            tenant,
            frozenset({basis.evidence_id, replacement.evidence_id}),
            principal(tenant),
        )
    } == {proposition_id, successor_id}

    events = memory_ledger.claim_outbox(
        tenant,
        "memory-worker",
        10,
        instant + timedelta(minutes=1),
    )
    assert len(events) == 4
    for event in events:
        memory_ledger.acknowledge_outbox(tenant, event.event_id, "memory-worker")


def test_large_memory_reads_are_set_based_and_support_explicit_keyset_pages(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "large-read-atlas")
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "large-read",
        "Atlas has many independently supported facts.",
    )
    row_count = MAX_MEMORY_READ_PAGE_SIZE + 5
    proposition_ids = tuple(PropositionId(f"large-read-{index:04d}") for index in range(row_count))
    with connection_factory() as connection, connection.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO memory.propositions (
                tenant_id,
                proposition_id,
                meaning,
                normalized_meaning,
                access_compartments,
                proposition_version,
                created_by_run,
                created_at,
                created_semantic_version
            ) VALUES (%s, %s, %s, %s, '{}', 1, 'large-read-run', %s, 1)
            """,
            (
                (
                    str(tenant),
                    str(proposition_id),
                    f"Atlas fact {index}.",
                    f"atlas fact {index}.",
                    instant,
                )
                for index, proposition_id in enumerate(proposition_ids)
            ),
        )
        cursor.executemany(
            """
            INSERT INTO memory.proposition_objects (tenant_id, proposition_id, object_id)
            VALUES (%s, %s, %s)
            """,
            (
                (str(tenant), str(proposition_id), str(atlas.object_id))
                for proposition_id in proposition_ids
            ),
        )
        cursor.execute(
            """
            UPDATE memory.propositions
            SET access_compartments = '{legal}'
            WHERE tenant_id = %s AND proposition_id = %s
            """,
            (str(tenant), str(proposition_ids[0])),
        )

        cursor.executemany(
            """
            INSERT INTO memory.proposition_evidence (
                tenant_id,
                proposition_id,
                evidence_id,
                role,
                linked_at,
                linked_semantic_version
            ) VALUES (%s, %s, %s, 'basis', %s, 1)
            """,
            (
                (str(tenant), str(proposition_id), str(evidence.evidence_id), instant)
                for proposition_id in proposition_ids
            ),
        )

    visible_proposition_ids = proposition_ids[1:]
    _CountingCursor.execution_count = 0

    def counted_connect() -> Connection[tuple[object, ...]]:
        return psycopg.connect(postgres_database_url, cursor_factory=_CountingCursor)

    ledger = MemoryLedger(counted_connect, clock=FrozenClock(instant))
    unbounded = ledger.current(tenant, principal(tenant))
    assert tuple(item.proposition_id for item in unbounded) == visible_proposition_ids
    assert _CountingCursor.execution_count == 1

    _CountingCursor.execution_count = 0
    selected = ledger.get_many(
        tenant,
        frozenset({proposition_ids[0], proposition_ids[1], proposition_ids[-1]}),
        principal(tenant),
    )
    assert tuple(item.proposition_id for item in selected) == (
        proposition_ids[1],
        proposition_ids[-1],
    )
    assert _CountingCursor.execution_count == 1

    _CountingCursor.execution_count = 0
    paged: list[PropositionId] = []
    after: PropositionId | None = None
    while True:
        page = ledger.current(
            tenant,
            principal(tenant),
            limit=137,
            after=after,
        )
        if not page:
            break
        paged.extend(item.proposition_id for item in page)
        after = page[-1].proposition_id
    assert tuple(paged) == visible_proposition_ids
    assert _CountingCursor.execution_count == (len(visible_proposition_ids) // 137) + 2

    _CountingCursor.execution_count = 0
    assert (
        len(
            ledger.current_for_objects(
                tenant,
                frozenset({atlas.object_id}),
                principal(tenant),
                limit=11,
            )
        )
        == 11
    )
    assert _CountingCursor.execution_count == 1

    _CountingCursor.execution_count = 0
    assert (
        len(
            ledger.by_evidence(
                tenant,
                frozenset({evidence.evidence_id}),
                principal(tenant),
                limit=13,
            )
        )
        == 13
    )
    assert _CountingCursor.execution_count == 1


def test_memory_read_pages_reject_implicit_or_oversized_bounds(
    memory_ledger: MemoryLedger,
    tenant: TenantId,
) -> None:
    with pytest.raises(ValueError, match="after requires"):
        memory_ledger.current(
            tenant,
            principal(tenant),
            after=PropositionId("cursor"),
        )
    with pytest.raises(ValueError, match=str(MAX_MEMORY_READ_PAGE_SIZE)):
        memory_ledger.current(
            tenant,
            principal(tenant),
            limit=MAX_MEMORY_READ_PAGE_SIZE + 1,
        )


def test_replay_exact_duplicate_and_changed_run_payload(
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    evidence = commit_evidence(evidence_ledger, tenant, "one", "Atlas is approved.")
    batch = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas is approved.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(evidence.evidence_id,),
            ),
        )
    )
    context = run_context(tenant, object_registry, "same-run")
    first = memory_ledger.apply(batch, context)
    assert memory_ledger.apply(batch, context) == first

    changed = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas approval changed.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(evidence.evidence_id,),
            ),
        )
    )
    with pytest.raises(MemoryRunConflict, match="changed"):
        memory_ledger.apply(changed, context)
    with pytest.raises(MemoryDuplicateConflict, match="exact current"):
        memory_ledger.apply(batch, run_context(tenant, object_registry, "other-run"))


def test_basis_access_is_exact_and_cross_tenant_resources_fail_closed(
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    legal = commit_evidence(
        evidence_ledger,
        tenant,
        "legal",
        "Atlas is approved.",
        compartments=frozenset({"legal"}),
    )
    batch = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas is approved.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(legal.evidence_id,),
            ),
        )
    )
    commit = memory_ledger.apply(
        batch,
        run_context(tenant, object_registry, "legal-run", compartments=("legal",)),
    )
    proposition_id = commit.created_proposition_ids[0]
    assert memory_ledger.get(tenant, proposition_id, principal(tenant)) is None
    visible = memory_ledger.get(tenant, proposition_id, principal(tenant, "legal"))
    assert visible is not None
    assert visible.access.required_compartments == frozenset({"legal"})


def test_same_meaning_can_replace_invalid_basis_with_surviving_corroboration(
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "basis-replacement-atlas")
    invalidated = commit_evidence(
        evidence_ledger,
        tenant,
        "basis-replacement-old",
        "The first approval record says Atlas is approved.",
    )
    surviving = commit_evidence(
        evidence_ledger,
        tenant,
        "basis-replacement-surviving",
        "An independent approval record says Atlas is approved.",
    )
    first = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas is approved.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(invalidated.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "basis-replacement-create"),
    )
    predecessor_id = first.created_proposition_ids[0]
    memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Support(
                    target=predecessor_id,
                    expected_target_version=1,
                    corroborating_evidence_ids=(surviving.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "basis-replacement-support"),
    )
    replacement = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Replace(
                    target=predecessor_id,
                    expected_target_version=2,
                    meaning="Atlas is approved.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(surviving.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "basis-replacement-replace"),
    )

    current = memory_ledger.current(tenant, principal(tenant))
    assert len(current) == 1
    assert current[0].proposition_id == replacement.created_proposition_ids[0]
    assert current[0].meaning == "Atlas is approved."
    assert current[0].basis_evidence_ids == frozenset({surviving.evidence_id})
    assert current[0].corroborating_evidence_ids == frozenset()
    predecessor = memory_ledger.get(tenant, predecessor_id, principal(tenant))
    assert predecessor is not None
    assert predecessor.superseded_by == current[0].proposition_id


def test_outbox_expired_lease_is_recovered_without_duplicate_event(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "outbox-atlas")
    evidence = commit_evidence(evidence_ledger, tenant, "outbox", "Atlas is approved.")
    commit = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas is approved.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(evidence.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "outbox-run"),
    )
    first = memory_ledger.claim_outbox(
        tenant,
        "worker-one",
        1,
        instant + timedelta(minutes=1),
    )
    assert len(first) == 1 and first[0].attempts == 1

    recovered_ledger = MemoryLedger(
        connection_factory,
        clock=FrozenClock(instant + timedelta(minutes=2)),
    )
    recovered = recovered_ledger.claim_outbox(
        tenant,
        "worker-two",
        1,
        instant + timedelta(minutes=3),
    )
    assert len(recovered) == 1
    assert recovered[0].event_id == commit.outbox_event_id
    assert recovered[0].attempts == 2
    with pytest.raises(MemoryOutboxClaimConflict):
        recovered_ledger.acknowledge_outbox(tenant, recovered[0].event_id, "worker-one")
    recovered_ledger.acknowledge_outbox(tenant, recovered[0].event_id, "worker-two")
    assert (
        recovered_ledger.claim_outbox(
            tenant,
            "worker-three",
            1,
            instant + timedelta(minutes=4),
        )
        == ()
    )


def test_invalid_multi_edit_batch_leaves_no_partial_remember(
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    postgres_database_url: str,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "invalid-batch-atlas")
    evidence = commit_evidence(evidence_ledger, tenant, "invalid-batch", "Atlas is approved.")
    batch = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas is approved.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(evidence.evidence_id,),
            ),
            Support(
                target=PropositionId("same-batch-or-invented-target"),
                expected_target_version=1,
                corroborating_evidence_ids=(evidence.evidence_id,),
            ),
        )
    )
    with pytest.raises(MemoryTargetConflict, match="absent"):
        memory_ledger.apply(
            batch,
            run_context(tenant, object_registry, "invalid-multi-edit"),
        )
    assert memory_ledger.current(tenant, principal(tenant)) == ()
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "memory.propositions") == 0
        assert _count(connection, "memory.memory_commits") == 0
        assert _count(connection, "memory.memory_outbox") == 0


def test_as_of_reconstructs_currentness_and_versions(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    first_evidence = commit_evidence(evidence_ledger, tenant, "first", "Atlas is pending.")
    second_evidence = commit_evidence(evidence_ledger, tenant, "second", "Atlas is complete.")
    retirement = commit_evidence(evidence_ledger, tenant, "withdrawn", "Status withdrawn.")
    t1 = instant + timedelta(minutes=1)
    t2 = instant + timedelta(minutes=2)
    t3 = instant + timedelta(minutes=3)
    first_ledger = MemoryLedger(connection_factory, clock=FrozenClock(t1))
    first = first_ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas is pending.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(first_evidence.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "t1"),
    )
    old_id = first.created_proposition_ids[0]
    second_ledger = MemoryLedger(connection_factory, clock=FrozenClock(t2))
    second = second_ledger.apply(
        MemoryEditBatch(
            edits=(
                Replace(
                    target=old_id,
                    expected_target_version=1,
                    meaning="Atlas is complete.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(second_evidence.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "t2"),
    )
    new_id = second.created_proposition_ids[0]
    third_ledger = MemoryLedger(connection_factory, clock=FrozenClock(t3))
    third_ledger.apply(
        MemoryEditBatch(
            edits=(
                Retire(
                    target=new_id,
                    expected_target_version=1,
                    reason="Status withdrawn.",
                    reason_evidence_ids=(retirement.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "t3"),
    )

    at_t1 = first_ledger.current(tenant, principal(tenant), as_of=t1)
    at_t2 = first_ledger.current(tenant, principal(tenant), as_of=t2)
    at_t3 = first_ledger.current(tenant, principal(tenant), as_of=t3)
    assert tuple(item.proposition_id for item in at_t1) == (old_id,)
    assert at_t1[0].proposition_version == 1
    assert tuple(item.proposition_id for item in at_t2) == (new_id,)
    assert at_t3 == ()


def test_by_evidence_as_of_does_not_select_a_proposition_through_a_future_link(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "as-of-evidence-atlas")
    basis = commit_evidence(evidence_ledger, tenant, "basis", "Atlas is approved.")
    support_evidence = commit_evidence(
        evidence_ledger,
        tenant,
        "support",
        "A later report confirms the Atlas approval.",
    )
    t1 = instant + timedelta(minutes=1)
    t2 = instant + timedelta(minutes=2)
    first_ledger = MemoryLedger(connection_factory, clock=FrozenClock(t1))
    created = first_ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas is approved.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(basis.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "as-of-evidence-create"),
    )
    proposition_id = created.created_proposition_ids[0]
    second_ledger = MemoryLedger(connection_factory, clock=FrozenClock(t2))
    second_ledger.apply(
        MemoryEditBatch(
            edits=(
                Support(
                    target=proposition_id,
                    expected_target_version=1,
                    corroborating_evidence_ids=(support_evidence.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "as-of-evidence-support"),
    )

    assert (
        first_ledger.by_evidence(
            tenant,
            frozenset({support_evidence.evidence_id}),
            principal(tenant),
            as_of=t1,
        )
        == ()
    )
    at_t2 = first_ledger.by_evidence(
        tenant,
        frozenset({support_evidence.evidence_id}),
        principal(tenant),
        as_of=t2,
    )
    assert [item.proposition_id for item in at_t2] == [proposition_id]


def test_concurrent_successor_has_one_winner_and_no_partial_loser(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
    postgres_database_url: str,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    initial_evidence = commit_evidence(evidence_ledger, tenant, "initial", "Atlas is pending.")
    evidence_a = commit_evidence(evidence_ledger, tenant, "a", "Atlas is complete.")
    evidence_b = commit_evidence(evidence_ledger, tenant, "b", "Atlas is approved.")
    first = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas is pending.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(initial_evidence.evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "initial"),
    )
    target = first.created_proposition_ids[0]
    barrier = Barrier(2)

    def replace(index: int):  # type: ignore[no-untyped-def]
        barrier.wait()
        ledger = MemoryLedger(connection_factory, clock=FrozenClock(instant))
        evidence = evidence_a if index == 1 else evidence_b
        meaning = "Atlas is complete." if index == 1 else "Atlas is approved."
        return ledger.apply(
            MemoryEditBatch(
                edits=(
                    Replace(
                        target=target,
                        expected_target_version=1,
                        meaning=meaning,
                        object_ids=(atlas.object_id,),
                        basis_evidence_ids=(evidence.evidence_id,),
                    ),
                )
            ),
            run_context(tenant, object_registry, f"replace-{index}"),
        )

    successes = []
    failures = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(replace, index) for index in (1, 2)]
        for future in futures:
            try:
                successes.append(future.result(timeout=10))
            except MemoryTargetConflict as error:
                failures.append(error)
    assert len(successes) == 1
    assert len(failures) == 1
    with psycopg.connect(postgres_database_url) as connection:
        assert _count(connection, "memory.proposition_links") == 1
        assert _count(connection, "memory.memory_commits") == 2
        assert _count(connection, "memory.memory_outbox") == 2


def test_opposite_multi_target_batches_do_not_deadlock(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "deadlock-atlas")
    evidence = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            f"deadlock-{index}",
            f"Atlas fact {index}.",
        )
        for index in range(6)
    )
    seeded = memory_ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas fact zero.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(evidence[0].evidence_id,),
                ),
                Remember(
                    meaning="Atlas fact one.",
                    object_ids=(atlas.object_id,),
                    basis_evidence_ids=(evidence[1].evidence_id,),
                ),
            )
        ),
        run_context(tenant, object_registry, "deadlock-seed"),
    )
    first, second = seeded.created_proposition_ids
    barrier = Barrier(2)

    def support(index: int):  # type: ignore[no-untyped-def]
        order = (first, second) if index == 1 else (second, first)
        offsets = (2, 3) if index == 1 else (4, 5)
        batch = MemoryEditBatch(
            edits=tuple(
                Support(
                    target=target,
                    expected_target_version=1,
                    corroborating_evidence_ids=(evidence[offset].evidence_id,),
                )
                for target, offset in zip(order, offsets, strict=True)
            )
        )
        barrier.wait()
        return MemoryLedger(connection_factory, clock=FrozenClock(instant)).apply(
            batch,
            run_context(tenant, object_registry, f"deadlock-{index}"),
        )

    successes = []
    failures = []
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(support, index) for index in (1, 2)]
        for future in futures:
            try:
                successes.append(future.result(timeout=10))
            except MemoryTargetConflict as error:
                failures.append(error)
    assert len(successes) == 1
    assert len(failures) == 1
    assert all(
        item.proposition_version == 2 for item in memory_ledger.current(tenant, principal(tenant))
    )


def _count(connection: Connection[tuple[object, ...]], table: str) -> int:
    row = connection.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])
