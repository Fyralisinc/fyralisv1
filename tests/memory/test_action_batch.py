from itertools import permutations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from fyralis.foundation import EvidenceId, ObjectId, PropositionId
from fyralis.memory import MemoryEditBatch, Remember, Retire, Support


def test_batch_digest_is_order_independent() -> None:
    remember = Remember(
        meaning="Atlas approval is pending.",
        object_ids=(ObjectId("atlas"),),
        basis_evidence_ids=(EvidenceId("e1"),),
    )
    retire = Retire(
        target=PropositionId("old"),
        expected_target_version=1,
        reason="The source retracted the claim.",
        reason_evidence_ids=(EvidenceId("e2"),),
    )
    digests = {MemoryEditBatch(edits=order).digest() for order in permutations((remember, retire))}
    assert len(digests) == 1


@given(st.permutations(("a", "b", "c")))
def test_evidence_order_does_not_change_bound_edit_digest(order) -> None:  # type: ignore[no-untyped-def]
    edit = Support(
        target=PropositionId("p"),
        expected_target_version=1,
        corroborating_evidence_ids=tuple(EvidenceId(item) for item in order),
    )
    canonical = Support(
        target=PropositionId("p"),
        expected_target_version=1,
        corroborating_evidence_ids=(EvidenceId("a"), EvidenceId("b"), EvidenceId("c")),
    )
    assert MemoryEditBatch(edits=(edit,)).digest() == MemoryEditBatch(edits=(canonical,)).digest()


def test_target_can_only_be_affected_once() -> None:
    target = PropositionId("p")
    with pytest.raises(ValidationError, match="at most once"):
        MemoryEditBatch(
            edits=(
                Support(
                    target=target,
                    expected_target_version=1,
                    corroborating_evidence_ids=(EvidenceId("e1"),),
                ),
                Retire(
                    target=target,
                    expected_target_version=1,
                    reason="Retracted.",
                    reason_evidence_ids=(EvidenceId("e2"),),
                ),
            )
        )


def test_bound_edit_rejects_duplicate_ids() -> None:
    with pytest.raises(ValidationError, match="cannot contain duplicates"):
        Remember(
            meaning="Atlas approval is pending.",
            object_ids=(ObjectId("atlas"), ObjectId("atlas")),
            basis_evidence_ids=(EvidenceId("e1"),),
        )


def test_memory_contract_has_no_policy_level_size_ceiling() -> None:
    batch = MemoryEditBatch(
        edits=tuple(
            Remember(
                meaning=f"Atlas fact {index}.",
                object_ids=(ObjectId("atlas"),),
                basis_evidence_ids=tuple(EvidenceId(f"e{index}-{basis}") for basis in range(9)),
            )
            for index in range(17)
        )
    )

    assert len(batch.edits) == 17


def test_edit_union_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        MemoryEditBatch.parse_edit(
            {
                "edit": "retire",
                "target": "p",
                "expected_target_version": 1,
                "reason": "Retracted.",
                "reason_evidence_ids": ["e"],
                "new_kind": "synthesis",
            }
        )
