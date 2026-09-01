from collections.abc import Callable
from datetime import datetime

import psycopg
import pytest
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, TenantId
from fyralis.memory import MemoryEditBatch, MemoryLedger, Remember, Replace, Retire, Support
from fyralis.objects import ObjectRegistry
from tests.memory.conftest import commit_evidence, register_object, run_context


class InjectedMemoryFailure(RuntimeError):
    pass


class FailAt:
    def __init__(self, point: str) -> None:
        self.point = point

    def hit(self, point: str) -> None:
        if point == self.point:
            raise InjectedMemoryFailure(point)


def _ledger(
    factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    fault: str | None = None,
) -> MemoryLedger:
    return MemoryLedger(
        factory,
        clock=FrozenClock(instant),
        fault_injector=None if fault is None else FailAt(fault),
    )


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_semantic_version",
        "after_proposition_insert",
        "after_proposition_objects_insert",
        "after_proposition_evidence_insert",
        "after_memory_commit_insert",
        "after_memory_commit_action_insert",
        "after_memory_outbox_insert",
    ],
)
def test_remember_rolls_back_every_write_boundary(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
    postgres_database_url: str,
) -> None:
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    evidence = commit_evidence(evidence_ledger, tenant, "remember", "Atlas is approved.")
    batch = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas is approved.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(evidence.evidence_id,),
            ),
        )
    )
    context = run_context(tenant, object_registry, "remember-fault")
    with pytest.raises(InjectedMemoryFailure, match=fault_point):
        _ledger(connection_factory, instant, fault_point).apply(batch, context)
    _assert_counts(postgres_database_url, _empty_counts())

    recovered = _ledger(connection_factory, instant).apply(batch, context)
    assert recovered.semantic_version == 1


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_semantic_version",
        "after_support_evidence_insert",
        "after_target_version_update",
        "after_memory_commit_insert",
        "after_memory_commit_action_insert",
        "after_memory_outbox_insert",
    ],
)
def test_support_rolls_back_link_version_commit_and_event(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
    postgres_database_url: str,
) -> None:
    clean = _ledger(connection_factory, instant)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    basis = commit_evidence(evidence_ledger, tenant, "basis", "Atlas is approved.")
    corroboration = commit_evidence(evidence_ledger, tenant, "corroboration", "Confirmation.")
    target = _seed(clean, object_registry, tenant, atlas.object_id, basis.evidence_id)
    batch = MemoryEditBatch(
        edits=(
            Support(
                target=target,
                expected_target_version=1,
                corroborating_evidence_ids=(corroboration.evidence_id,),
            ),
        )
    )
    context = run_context(tenant, object_registry, "support-fault")
    baseline = _seeded_counts()
    with pytest.raises(InjectedMemoryFailure, match=fault_point):
        _ledger(connection_factory, instant, fault_point).apply(batch, context)
    _assert_counts(postgres_database_url, baseline)
    recovered = clean.apply(batch, context)
    assert recovered.semantic_version == 2


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_semantic_version",
        "after_proposition_insert",
        "after_proposition_objects_insert",
        "after_proposition_evidence_insert",
        "after_proposition_link_insert",
        "after_target_version_update",
        "after_memory_commit_insert",
        "after_memory_commit_action_insert",
        "after_memory_outbox_insert",
    ],
)
def test_replace_rolls_back_successor_history_version_commit_and_event(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
    postgres_database_url: str,
) -> None:
    clean = _ledger(connection_factory, instant)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    basis = commit_evidence(evidence_ledger, tenant, "basis", "Atlas is pending.")
    replacement = commit_evidence(evidence_ledger, tenant, "replacement", "Atlas is complete.")
    target = _seed(clean, object_registry, tenant, atlas.object_id, basis.evidence_id)
    batch = MemoryEditBatch(
        edits=(
            Replace(
                target=target,
                expected_target_version=1,
                meaning="Atlas is complete.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(replacement.evidence_id,),
            ),
        )
    )
    context = run_context(tenant, object_registry, "replace-fault")
    with pytest.raises(InjectedMemoryFailure, match=fault_point):
        _ledger(connection_factory, instant, fault_point).apply(batch, context)
    _assert_counts(postgres_database_url, _seeded_counts())
    recovered = clean.apply(batch, context)
    assert recovered.semantic_version == 2


@pytest.mark.parametrize(
    "fault_point",
    [
        "after_semantic_version",
        "after_proposition_retirement_insert",
        "after_retirement_evidence_insert",
        "after_target_version_update",
        "after_memory_commit_insert",
        "after_memory_commit_action_insert",
        "after_memory_outbox_insert",
    ],
)
def test_retire_rolls_back_reason_history_version_commit_and_event(
    fault_point: str,
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
    postgres_database_url: str,
) -> None:
    clean = _ledger(connection_factory, instant)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    basis = commit_evidence(evidence_ledger, tenant, "basis", "Atlas is pending.")
    retirement = commit_evidence(evidence_ledger, tenant, "retirement", "Status withdrawn.")
    target = _seed(clean, object_registry, tenant, atlas.object_id, basis.evidence_id)
    batch = MemoryEditBatch(
        edits=(
            Retire(
                target=target,
                expected_target_version=1,
                reason="Status withdrawn.",
                reason_evidence_ids=(retirement.evidence_id,),
            ),
        )
    )
    context = run_context(tenant, object_registry, "retire-fault")
    with pytest.raises(InjectedMemoryFailure, match=fault_point):
        _ledger(connection_factory, instant, fault_point).apply(batch, context)
    _assert_counts(postgres_database_url, _seeded_counts())
    recovered = clean.apply(batch, context)
    assert recovered.semantic_version == 2


def _seed(
    ledger: MemoryLedger,
    registry: ObjectRegistry,
    tenant: TenantId,
    object_id,  # type: ignore[no-untyped-def]
    evidence_id,  # type: ignore[no-untyped-def]
):  # type: ignore[no-untyped-def]
    commit = ledger.apply(
        MemoryEditBatch(
            edits=(
                Remember(
                    meaning="Atlas is pending.",
                    object_ids=(object_id,),
                    basis_evidence_ids=(evidence_id,),
                ),
            )
        ),
        run_context(tenant, registry, "seed"),
    )
    return commit.created_proposition_ids[0]


def _empty_counts() -> dict[str, int]:
    return {
        "memory.tenant_versions": 0,
        "memory.propositions": 0,
        "memory.proposition_objects": 0,
        "memory.proposition_evidence": 0,
        "memory.proposition_links": 0,
        "memory.proposition_retirements": 0,
        "memory.proposition_retirement_evidence": 0,
        "memory.memory_commits": 0,
        "memory.memory_commit_actions": 0,
        "memory.memory_outbox": 0,
    }


def _seeded_counts() -> dict[str, int]:
    counts = _empty_counts()
    counts.update(
        {
            "memory.tenant_versions": 1,
            "memory.propositions": 1,
            "memory.proposition_objects": 1,
            "memory.proposition_evidence": 1,
            "memory.memory_commits": 1,
            "memory.memory_commit_actions": 1,
            "memory.memory_outbox": 1,
        }
    )
    return counts


def _assert_counts(database_url: str, expected: dict[str, int]) -> None:
    with psycopg.connect(database_url) as connection:
        for table, count in expected.items():
            row = connection.execute(f"SELECT count(*) FROM {table}").fetchone()
            assert row is not None and int(row[0]) == count, table
