import uuid
from collections.abc import Callable
from datetime import datetime

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from psycopg import Connection

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock, PropositionId, TenantId
from fyralis.memory import MemoryEditBatch, MemoryLedger, Remember, Replace, Retire, Support
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis_evaluation import ReferenceAdmission, ReferenceEvidence, ReferenceMemory
from tests.memory.conftest import commit_evidence, principal, register_object, run_context


def test_postgres_matches_independent_reference_biography(
    memory_ledger: MemoryLedger,
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    tenant: TenantId,
    instant: datetime,
    open_access: AccessLabel,
) -> None:
    maya = register_object(object_registry, tenant, "Maya Chen", "maya", kind=ObjectKind.PERSON)
    ravi = register_object(object_registry, tenant, "Ravi Shah", "ravi", kind=ObjectKind.PERSON)
    atlas = register_object(object_registry, tenant, "Atlas", "atlas")
    evidence = tuple(
        commit_evidence(evidence_ledger, tenant, f"e{index}", content)
        for index, content in enumerate(
            (
                "Maya Chen owns Atlas.",
                "A second source confirms Maya Chen owns Atlas.",
                "Ravi Shah owns Atlas.",
                "The ownership record was withdrawn.",
            ),
            start=1,
        )
    )
    reference = ReferenceMemory()
    reference_admission = ReferenceAdmission(
        evidence={
            item.evidence_id: ReferenceEvidence(item.evidence_id, open_access) for item in evidence
        },
        objects=frozenset({maya.object_id, ravi.object_id, atlas.object_id}),
    )

    remember_db = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Maya Chen owns Atlas.",
                object_ids=(maya.object_id, atlas.object_id),
                basis_evidence_ids=(evidence[0].evidence_id,),
            ),
        )
    )
    remember_ref = remember_db
    db_first = memory_ledger.apply(remember_db, run_context(tenant, object_registry, "parity-1"))
    ref_first = reference.apply(
        tenant_id=tenant,
        command_id="parity-1",
        at=instant,
        batch=remember_ref,
        admission=reference_admission,
    )
    id_map = {ref_first.created[0]: db_first.created_proposition_ids[0]}
    _assert_equivalent(memory_ledger, reference, tenant, id_map)

    support_db = MemoryEditBatch(
        edits=(
            Support(
                target=db_first.created_proposition_ids[0],
                expected_target_version=1,
                corroborating_evidence_ids=(evidence[1].evidence_id,),
            ),
        )
    )
    support_ref = MemoryEditBatch(
        edits=(
            Support(
                target=ref_first.created[0],
                expected_target_version=1,
                corroborating_evidence_ids=(evidence[1].evidence_id,),
            ),
        )
    )
    memory_ledger.apply(support_db, run_context(tenant, object_registry, "parity-2"))
    reference.apply(
        tenant_id=tenant,
        command_id="parity-2",
        at=instant,
        batch=support_ref,
        admission=reference_admission,
    )
    _assert_equivalent(memory_ledger, reference, tenant, id_map)

    replace_db = MemoryEditBatch(
        edits=(
            Replace(
                target=db_first.created_proposition_ids[0],
                expected_target_version=2,
                meaning="Ravi Shah owns Atlas.",
                object_ids=(ravi.object_id, atlas.object_id),
                basis_evidence_ids=(evidence[2].evidence_id,),
            ),
        )
    )
    replace_ref = MemoryEditBatch(
        edits=(
            Replace(
                target=ref_first.created[0],
                expected_target_version=2,
                meaning="Ravi Shah owns Atlas.",
                object_ids=(ravi.object_id, atlas.object_id),
                basis_evidence_ids=(evidence[2].evidence_id,),
            ),
        )
    )
    db_second = memory_ledger.apply(replace_db, run_context(tenant, object_registry, "parity-3"))
    ref_second = reference.apply(
        tenant_id=tenant,
        command_id="parity-3",
        at=instant,
        batch=replace_ref,
        admission=reference_admission,
    )
    id_map[ref_second.created[0]] = db_second.created_proposition_ids[0]
    _assert_equivalent(memory_ledger, reference, tenant, id_map)

    retire_db = MemoryEditBatch(
        edits=(
            Retire(
                target=db_second.created_proposition_ids[0],
                expected_target_version=1,
                reason="The ownership record was withdrawn.",
                reason_evidence_ids=(evidence[3].evidence_id,),
            ),
        )
    )
    retire_ref = MemoryEditBatch(
        edits=(
            Retire(
                target=ref_second.created[0],
                expected_target_version=1,
                reason="The ownership record was withdrawn.",
                reason_evidence_ids=(evidence[3].evidence_id,),
            ),
        )
    )
    memory_ledger.apply(retire_db, run_context(tenant, object_registry, "parity-4"))
    reference.apply(
        tenant_id=tenant,
        command_id="parity-4",
        at=instant,
        batch=retire_ref,
        admission=reference_admission,
    )
    _assert_equivalent(memory_ledger, reference, tenant, id_map)


@settings(
    max_examples=10,
    deadline=None,
    suppress_health_check=(HealthCheck.function_scoped_fixture,),
)
@given(actions=st.lists(st.sampled_from(("support", "replace")), min_size=0, max_size=8))
def test_postgres_matches_reference_under_generated_command_sequences(
    actions: list[str],
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    evidence_ledger: EvidenceLedger,
    object_registry: ObjectRegistry,
    instant: datetime,
) -> None:
    tenant = TenantId(f"generated-{uuid.uuid4().hex}")
    ledger = MemoryLedger(connection_factory, clock=FrozenClock(instant))
    atlas = register_object(object_registry, tenant, "Atlas", "generated-atlas")
    evidence = tuple(
        commit_evidence(
            evidence_ledger,
            tenant,
            f"generated-e{index}",
            f"Generated Atlas observation {index}.",
        )
        for index in range(len(actions) + 2)
    )
    access = AccessLabel(tenant_id=tenant)
    admission = ReferenceAdmission(
        evidence={
            item.evidence_id: ReferenceEvidence(item.evidence_id, access) for item in evidence
        },
        objects=frozenset({atlas.object_id}),
    )
    reference = ReferenceMemory()
    initial = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas state 0.",
                object_ids=(atlas.object_id,),
                basis_evidence_ids=(evidence[0].evidence_id,),
            ),
        )
    )
    db_commit = ledger.apply(initial, run_context(tenant, object_registry, "generated-0"))
    ref_commit = reference.apply(
        tenant_id=tenant,
        command_id="generated-0",
        at=instant,
        batch=initial,
        admission=admission,
    )
    db_current = db_commit.created_proposition_ids[0]
    ref_current = ref_commit.created[0]
    id_map = {ref_current: db_current}

    for index, action in enumerate(actions, start=1):
        db_item = ledger.get(tenant, db_current, principal(tenant))
        assert db_item is not None
        ref_item = reference.get(ref_current)
        if action == "support":
            db_batch = MemoryEditBatch(
                edits=(
                    Support(
                        target=db_current,
                        expected_target_version=db_item.proposition_version,
                        corroborating_evidence_ids=(evidence[index].evidence_id,),
                    ),
                )
            )
            ref_batch = MemoryEditBatch(
                edits=(
                    Support(
                        target=ref_current,
                        expected_target_version=ref_item.version,
                        corroborating_evidence_ids=(evidence[index].evidence_id,),
                    ),
                )
            )
        else:
            meaning = f"Atlas state {index}."
            db_batch = MemoryEditBatch(
                edits=(
                    Replace(
                        target=db_current,
                        expected_target_version=db_item.proposition_version,
                        meaning=meaning,
                        object_ids=(atlas.object_id,),
                        basis_evidence_ids=(evidence[index].evidence_id,),
                    ),
                )
            )
            ref_batch = MemoryEditBatch(
                edits=(
                    Replace(
                        target=ref_current,
                        expected_target_version=ref_item.version,
                        meaning=meaning,
                        object_ids=(atlas.object_id,),
                        basis_evidence_ids=(evidence[index].evidence_id,),
                    ),
                )
            )
        command_id = f"generated-{index}"
        db_commit = ledger.apply(
            db_batch,
            run_context(tenant, object_registry, command_id),
        )
        ref_commit = reference.apply(
            tenant_id=tenant,
            command_id=command_id,
            at=instant,
            batch=ref_batch,
            admission=admission,
        )
        if action == "replace":
            db_current = db_commit.created_proposition_ids[0]
            ref_current = ref_commit.created[0]
            id_map[ref_current] = db_current
        _assert_equivalent(ledger, reference, tenant, id_map)

    final_index = len(actions) + 1
    db_item = ledger.get(tenant, db_current, principal(tenant))
    assert db_item is not None
    ref_item = reference.get(ref_current)
    db_retire = MemoryEditBatch(
        edits=(
            Retire(
                target=db_current,
                expected_target_version=db_item.proposition_version,
                reason="Generated sequence completed.",
                reason_evidence_ids=(evidence[final_index].evidence_id,),
            ),
        )
    )
    ref_retire = MemoryEditBatch(
        edits=(
            Retire(
                target=ref_current,
                expected_target_version=ref_item.version,
                reason="Generated sequence completed.",
                reason_evidence_ids=(evidence[final_index].evidence_id,),
            ),
        )
    )
    ledger.apply(
        db_retire,
        run_context(tenant, object_registry, "generated-final"),
    )
    reference.apply(
        tenant_id=tenant,
        command_id="generated-final",
        at=instant,
        batch=ref_retire,
        admission=admission,
    )
    _assert_equivalent(ledger, reference, tenant, id_map)


def _assert_equivalent(
    memory: MemoryLedger,
    reference: ReferenceMemory,
    tenant: TenantId,
    id_map: dict[PropositionId, PropositionId],
) -> None:
    db = sorted(
        (
            item.meaning,
            frozenset(item.object_ids),
            frozenset(item.basis_evidence_ids),
            frozenset(item.corroborating_evidence_ids),
            item.proposition_version,
            item.is_current,
        )
        for reference_item in reference.propositions
        if (
            item := memory.get(
                tenant,
                id_map[reference_item.proposition_id],
                principal(tenant),
            )
        )
        is not None
    )
    expected = sorted(
        (
            item.meaning,
            frozenset(item.object_ids),
            frozenset(item.basis_evidence_ids),
            frozenset(item.corroborating_evidence_ids),
            item.version,
            item.is_current,
        )
        for item in reference.propositions
    )
    assert db == expected
