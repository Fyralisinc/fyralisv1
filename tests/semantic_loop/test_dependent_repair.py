"""Accountable State repair: preservation, reconsideration, abort and journal reconstruction."""

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateRevisionSupportMode,
)
from fyralis.semantic_loop.runtime import (
    _pending_from_error,
    _recombine_repair,
    _repair_needed,
    _StructuralResponse,
)
from fyralis.semantic_loop.tools import (
    StateEntryKeep,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import AbstainCall, SemanticToolName


def proposal():
    return UpdateObjectStateCall(
        object=RunHandle(kind=HandleKind.OBJECT, token="review"),
        revise=(
            StateEntryRevision(
                entry=ObjectLocalStateEntryHandle(token="due-date"),
                support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                statement="Review is due two days before launch, now October 18.",
                basis_evidence_handles=(
                    RunHandle(kind=HandleKind.EVIDENCE, token="launch-change"),
                ),
            ),
        ),
    )


def pending():
    return _repair_needed(
        (
            UpdateObjectStateCall(
                object=RunHandle(kind=HandleKind.OBJECT, token="archive"),
                keep=(
                    StateEntryKeep(
                        entry=ObjectLocalStateEntryHandle(token="retention"),
                        reason="Independent retention period.",
                    ),
                ),
            ),
            proposal(),
        ),
        (2,),
        "call_2:object_state_epistemic_overclaim",
        (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
    ).pending


@pytest.mark.parametrize("restart", [False, True])
def test_repair_must_resolve_proposed_change_even_after_journal_reconstruction(restart):
    repair = pending()
    if restart:
        repair = _pending_from_error(
            repair.original_calls,
            repair.error_code,
            repair.scope.allowed_replacement_tools,
        )
    call = proposal()
    kept = call.model_copy(
        update={
            "revise": (),
            "keep": (
                StateEntryKeep(
                    entry=call.revise[0].entry,
                    reason="Old support still exists.",
                ),
            ),
        }
    )
    for dropped in [(), (kept,)]:
        with pytest.raises(_StructuralResponse, match="repair_state_change_unresolved"):
            _recombine_repair(repair, dropped)
    assessed = kept.model_copy(
        update={
            "keep": (
                kept.keep[0].model_copy(
                    update={
                        "reconsidered_evidence_handles": call.revise[0].basis_evidence_handles,
                        "reason": "The new announcement explicitly leaves this review date fixed.",
                    }
                ),
            )
        }
    )
    assert (
        _recombine_repair(
            repair, (assessed,), trigger_evidence_handles=call.revise[0].basis_evidence_handles
        )[-1]
        == assessed
    )
    assert _recombine_repair(repair, (call,))[-1] == call
    abort = AbstainCall(reason="Cannot yet resolve the dependency.")
    assert _recombine_repair(repair, (abort,)) == (abort,)
