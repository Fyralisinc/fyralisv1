from __future__ import annotations

import pytest
from pydantic import ValidationError

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from fyralis.semantic_loop.tools import StateEntryAdd
from fyralis.semantic_loop.types import ObjectLocalStateContext, ObjectLocalStateEntryContext


def _evidence_handles(count: int) -> tuple[RunHandle, ...]:
    return tuple(
        RunHandle(kind=HandleKind.EVIDENCE, token=f"evidence-{ordinal}")
        for ordinal in range(1, count + 1)
    )


def _entry(ordinal: int, statement: str) -> ObjectLocalStateEntryContext:
    return ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token=f"entry-{ordinal}"),
        dimension=f"dimension {ordinal}",
        statement=statement,
    )


def test_state_entry_accepts_1980_characters_and_sixty_four_evidence_handles() -> None:
    entry = StateEntryAdd(
        dimension="execution status",
        statement="x" * 1_980,
        basis_evidence_handles=_evidence_handles(64),
    )

    assert len(entry.statement) == 1_980
    assert len(entry.basis_evidence_handles) == 64


@pytest.mark.parametrize("size", [1980, 1981, 8000, 16000])
def test_state_entry_has_no_character_cap_but_bounds_evidence_count(size) -> None:
    entry = StateEntryAdd(
        dimension="execution status",
        statement="x" * size,
        basis_evidence_handles=_evidence_handles(1),
    )
    assert len(entry.statement) == size
    with pytest.raises(ValidationError, match="at most 64 items"):
        StateEntryAdd(
            dimension="execution status",
            statement="current",
            basis_evidence_handles=_evidence_handles(65),
        )


@pytest.mark.parametrize("entry_count", [5, 16, 64])
def test_object_state_has_no_aggregate_character_cap(entry_count: int) -> None:
    entries = tuple(_entry(i, "x" * 1_980) for i in range(entry_count))
    context = ObjectLocalStateContext(
        object_handle=RunHandle(kind=HandleKind.OBJECT, token="atlas"), entries=entries
    )
    assert context.entries == entries
    assert sum(len(item.statement) for item in context.entries) > 8_000
