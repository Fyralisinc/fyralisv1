from datetime import datetime

import pytest

from fyralis.evaluation import ReferenceAdmission, ReferenceEvidence, ReferenceMemory
from fyralis.foundation import (
    AccessLabel,
    ContractConflict,
    EvidenceId,
    ObjectId,
    PropositionId,
    TenantId,
)
from fyralis.memory import MemoryEditBatch, Remember, Replace, Retire, Support


def _admission(tenant: TenantId, access: AccessLabel) -> ReferenceAdmission:
    del tenant
    return ReferenceAdmission(
        evidence={
            EvidenceId("e1"): ReferenceEvidence(EvidenceId("e1"), access),
            EvidenceId("e2"): ReferenceEvidence(EvidenceId("e2"), access),
            EvidenceId("e3"): ReferenceEvidence(EvidenceId("e3"), access),
        },
        objects=frozenset({ObjectId("maya"), ObjectId("ravi"), ObjectId("atlas")}),
    )


def _remember() -> MemoryEditBatch:
    return MemoryEditBatch(
        edits=(
            Remember(
                meaning="Maya owns Atlas.",
                object_ids=(ObjectId("maya"), ObjectId("atlas")),
                basis_evidence_ids=(EvidenceId("e1"),),
            ),
        )
    )


def test_replace_grounds_new_meaning_without_inheriting_target_objects(
    tenant: TenantId,
    instant: datetime,
    open_access: AccessLabel,
) -> None:
    memory = ReferenceMemory()
    admission = _admission(tenant, open_access)
    remembered = memory.apply(
        tenant_id=tenant,
        command_id="c1",
        at=instant,
        batch=_remember(),
        admission=admission,
    )
    old_id = remembered.created[0]

    replaced = memory.apply(
        tenant_id=tenant,
        command_id="c2",
        at=instant,
        batch=MemoryEditBatch(
            edits=(
                Replace(
                    target=old_id,
                    expected_target_version=1,
                    meaning="Ravi owns Atlas.",
                    object_ids=(ObjectId("ravi"), ObjectId("atlas")),
                    basis_evidence_ids=(EvidenceId("e2"),),
                ),
            )
        ),
        admission=admission,
    )
    successor = memory.get(replaced.created[0])
    predecessor = memory.get(old_id)

    assert successor.object_ids == frozenset({ObjectId("ravi"), ObjectId("atlas")})
    assert ObjectId("maya") not in successor.object_ids
    assert predecessor.superseded_by == successor.proposition_id
    assert memory.current(tenant) == (successor,)


def test_retiring_successor_never_resurrects_predecessor(
    tenant: TenantId,
    instant: datetime,
    open_access: AccessLabel,
) -> None:
    memory = ReferenceMemory()
    admission = _admission(tenant, open_access)
    first = memory.apply(
        tenant_id=tenant,
        command_id="c1",
        at=instant,
        batch=_remember(),
        admission=admission,
    )
    second = memory.apply(
        tenant_id=tenant,
        command_id="c2",
        at=instant,
        batch=MemoryEditBatch(
            edits=(
                Replace(
                    target=first.created[0],
                    expected_target_version=1,
                    meaning="Ravi owns Atlas.",
                    object_ids=(ObjectId("ravi"), ObjectId("atlas")),
                    basis_evidence_ids=(EvidenceId("e2"),),
                ),
            )
        ),
        admission=admission,
    )
    memory.apply(
        tenant_id=tenant,
        command_id="c3",
        at=instant,
        batch=MemoryEditBatch(
            edits=(
                Retire(
                    target=second.created[0],
                    expected_target_version=1,
                    reason="The ownership record was withdrawn.",
                    reason_evidence_ids=(EvidenceId("e3"),),
                ),
            )
        ),
        admission=admission,
    )

    retired = memory.get(second.created[0])
    assert memory.current(tenant) == ()
    assert not memory.get(first.created[0]).is_current
    assert retired.retirement_reason == "The ownership record was withdrawn."
    assert retired.retirement_evidence_ids == frozenset({EvidenceId("e3")})


def test_support_changes_corroboration_not_basis_access(
    tenant: TenantId,
    instant: datetime,
    open_access: AccessLabel,
) -> None:
    memory = ReferenceMemory()
    admission = _admission(tenant, open_access)
    first = memory.apply(
        tenant_id=tenant,
        command_id="c1",
        at=instant,
        batch=_remember(),
        admission=admission,
    )
    proposition_id = first.created[0]
    restricted = AccessLabel(tenant_id=tenant, required_compartments=frozenset({"executive"}))
    admission.evidence[EvidenceId("restricted")] = ReferenceEvidence(
        EvidenceId("restricted"), restricted
    )
    memory.apply(
        tenant_id=tenant,
        command_id="c2",
        at=instant,
        batch=MemoryEditBatch(
            edits=(
                Support(
                    target=proposition_id,
                    expected_target_version=1,
                    corroborating_evidence_ids=(EvidenceId("restricted"),),
                ),
            )
        ),
        admission=admission,
    )
    updated = memory.get(proposition_id)
    assert updated.access == open_access
    assert updated.basis_evidence_ids == frozenset({EvidenceId("e1")})
    assert updated.corroborating_evidence_ids == frozenset({EvidenceId("restricted")})


def test_replay_is_idempotent_but_changed_payload_conflicts(
    tenant: TenantId,
    instant: datetime,
    open_access: AccessLabel,
) -> None:
    memory = ReferenceMemory()
    admission = _admission(tenant, open_access)
    batch = _remember()
    first = memory.apply(
        tenant_id=tenant, command_id="same", at=instant, batch=batch, admission=admission
    )
    replay = memory.apply(
        tenant_id=tenant, command_id="same", at=instant, batch=batch, admission=admission
    )
    assert replay == first
    assert len(memory.propositions) == 1

    changed = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Changed payload.",
                object_ids=(ObjectId("atlas"),),
                basis_evidence_ids=(EvidenceId("e2"),),
            ),
        )
    )
    with pytest.raises(ContractConflict, match="changed"):
        memory.apply(
            tenant_id=tenant,
            command_id="same",
            at=instant,
            batch=changed,
            admission=admission,
        )


def test_failed_batch_is_atomic(
    tenant: TenantId,
    instant: datetime,
    open_access: AccessLabel,
) -> None:
    memory = ReferenceMemory()
    admission = _admission(tenant, open_access)
    batch = MemoryEditBatch(
        edits=(
            _remember().edits[0],
            Support(
                target=PropositionId("absent"),
                expected_target_version=1,
                corroborating_evidence_ids=(EvidenceId("e2"),),
            ),
        )
    )
    with pytest.raises(ContractConflict, match="unknown target"):
        memory.apply(
            tenant_id=tenant,
            command_id="c1",
            at=instant,
            batch=batch,
            admission=admission,
        )
    assert memory.propositions == ()
