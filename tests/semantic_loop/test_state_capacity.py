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


def test_state_entry_rejects_1981_characters_or_sixty_five_evidence_handles() -> None:
    with pytest.raises(ValidationError, match="at most 1980 characters"):
        StateEntryAdd(

            dimension="execution status",
            statement="x" * 1_981,
            basis_evidence_handles=_evidence_handles(1),
        )
    with pytest.raises(ValidationError, match="at most 64 items"):
        StateEntryAdd(

            dimension="execution status",
            statement="current",
            basis_evidence_handles=_evidence_handles(65),
        )


def test_object_state_accepts_8000_rendered_characters_and_rejects_8001() -> None:
    object_handle = RunHandle(kind=HandleKind.OBJECT, token="atlas")
    exact = (
        _entry(1, "a" * 1_980),
        _entry(2, "b" * 1_980),
        _entry(3, "c" * 1_980),
        _entry(4, "d" * 1_980),
        _entry(5, "e" * 76),
    )

    context = ObjectLocalStateContext(object_handle=object_handle, entries=exact)
    assert sum(len(item.statement) for item in context.entries) + len(context.entries) - 1 == 8_000

    with pytest.raises(ValidationError, match="character limit"):
        ObjectLocalStateContext(
            object_handle=object_handle,
            entries=(*exact[:-1], _entry(5, "e" * 77)),
        )
