import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateRevisionSupportMode,
)
from fyralis.semantic_loop.runtime import (
    _PendingRepair,
    _recombine_repair,
    _StructuralResponse,
)
from fyralis.semantic_loop.tools import (
    StateEntryEpistemicForm,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import (
    NoChangeCall,
    SemanticIssue,
    SemanticRepairScope,
    SemanticToolName,
)

_INVALID_ORDINALS = (5, 6, 7, 9, 13)
_DIAGNOSTIC = "object_state_synthesis_requires_independent_sources"


def _revision_call(ordinal: int) -> UpdateObjectStateCall:
    return UpdateObjectStateCall(
        object=RunHandle(kind=HandleKind.OBJECT, token=f"project-{ordinal}"),
        revise=(
            StateEntryRevision(
                entry=ObjectLocalStateEntryHandle(token=f"state-entry-{ordinal}"),
                support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                epistemic_form=StateEntryEpistemicForm.QUALIFIED_SYNTHESIS,
                statement=f"Project {ordinal} has unresolved predecessor and current reports.",
                basis_evidence_handles=(
                    RunHandle(kind=HandleKind.EVIDENCE, token=f"evidence-{ordinal}"),
                ),
            ),
        ),
    )


def _pending() -> _PendingRepair:
    invalid_calls = tuple(_revision_call(ordinal) for ordinal in _INVALID_ORDINALS)
    invalid_by_ordinal = dict(zip(_INVALID_ORDINALS, invalid_calls, strict=True))
    original_calls = tuple(
        invalid_by_ordinal.get(
            ordinal,
            NoChangeCall(reason=f"Accepted frozen sibling {ordinal}."),
        )
        for ordinal in range(1, 14)
    )
    full_detail = ",".join(
        f"call_{ordinal}:{_DIAGNOSTIC}" for ordinal in _INVALID_ORDINALS
    )
    truncated_detail = full_detail[:160]
    return _PendingRepair(
        original_calls=original_calls,
        scope=SemanticRepairScope(
            original_ordinals=_INVALID_ORDINALS,
            invalid_calls=invalid_calls,
            issues=(SemanticIssue(code=truncated_detail),),
            allowed_replacement_tools=(SemanticToolName.UPDATE_OBJECT_STATE,),
        ),
        error_code=(
            "semantic_repair[5,6,7,9,13]|"
            f"{truncated_detail}"
        ),
    )


def _attributed_replacements() -> tuple[UpdateObjectStateCall, ...]:
    return tuple(
        call.model_copy(
            update={
                "revise": (
                    call.revise[0].model_copy(
                        update={
                            "statement": f"Source reports Project {ordinal} is blocked.",
                            "epistemic_form": StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                        }
                    ),
                )
            }
        )
        for ordinal, call in (
            (ordinal, _revision_call(ordinal)) for ordinal in _INVALID_ORDINALS
        )
    )


def test_synthesis_repair_preserves_exact_signal_100_state_topology() -> None:
    pending = _pending()

    combined = _recombine_repair(pending, _attributed_replacements())

    assert len(combined) == 13
    for ordinal in _INVALID_ORDINALS:
        original = pending.original_calls[ordinal - 1]
        replacement = combined[ordinal - 1]
        assert isinstance(original, UpdateObjectStateCall)
        assert isinstance(replacement, UpdateObjectStateCall)
        assert replacement.object == original.object
        assert replacement.revise[0].entry == original.revise[0].entry
        assert replacement.revise[0].support_mode == original.revise[0].support_mode
        assert (
            replacement.revise[0].basis_evidence_handles
            == original.revise[0].basis_evidence_handles
        )
        assert (
            replacement.revise[0].epistemic_form
            == StateEntryEpistemicForm.ATTRIBUTED_REPORT
        )


def test_synthesis_repair_rejects_exact_signal_100_extend_to_replace_drift() -> None:
    replacements = list(_attributed_replacements())
    first = replacements[0]
    replacements[0] = first.model_copy(
        update={
            "revise": (
                first.revise[0].model_copy(
                    update={"support_mode": ObjectLocalStateRevisionSupportMode.REPLACE}
                ),
            )
        }
    )

    with pytest.raises(
        _StructuralResponse,
        match="state_synthesis_repair_changed_frozen_semantics",
    ):
        _recombine_repair(_pending(), tuple(replacements))
