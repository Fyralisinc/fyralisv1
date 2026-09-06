import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateRevisionSupportMode,
)
from fyralis.semantic_loop.prompts import trusted_instructions
from fyralis.semantic_loop.runtime import (
    _PendingRepair,
    _recombine_repair,
    _StructuralResponse,
)
from fyralis.semantic_loop.tools import (
    StateEntryAdd,
    StateEntryKeep,
    StateEntryRevision,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.types import (
    NoChangeCall,
    RunMode,
    SemanticIssue,
    SemanticRepairScope,
    SemanticToolName,
)

_DIAGNOSTIC = "object_state_basis_does_not_address_dimension"


def _revision_call(ordinal: int) -> UpdateObjectStateCall:
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token=f"evidence-{ordinal}")
    return UpdateObjectStateCall(
        object=RunHandle(kind=HandleKind.OBJECT, token=f"project-{ordinal}"),
        add=(
            StateEntryAdd(

                dimension="release_owner",
                statement=f"Project {ordinal} has an assigned release owner.",
                basis_evidence_handles=(evidence,),
            ),
        ),
        revise=(
            StateEntryRevision(
                entry=ObjectLocalStateEntryHandle(token=f"state-entry-{ordinal}"),
                support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
                statement=f"Project {ordinal} received a separate operational label.",
                basis_evidence_handles=(evidence,),
            ),
        ),
        keep=(
            StateEntryKeep(
                entry=ObjectLocalStateEntryHandle(token=f"unchanged-entry-{ordinal}"),
                reason="This independent answer remains current.",
            ),
        ),
    )


def _pending() -> _PendingRepair:
    invalid_ordinals = (2, 4)
    invalid_calls = tuple(_revision_call(ordinal) for ordinal in invalid_ordinals)
    invalid_by_ordinal = dict(zip(invalid_ordinals, invalid_calls, strict=True))
    original_calls = tuple(
        invalid_by_ordinal.get(ordinal, NoChangeCall(reason=f"frozen sibling {ordinal}"))
        for ordinal in range(1, 6)
    )
    detail = ",".join(f"call_{ordinal}:{_DIAGNOSTIC}" for ordinal in invalid_ordinals)
    return _PendingRepair(
        original_calls=original_calls,
        scope=SemanticRepairScope(
            original_ordinals=invalid_ordinals,
            invalid_calls=invalid_calls,
            issues=(SemanticIssue(code=detail),),
            allowed_replacement_tools=(SemanticToolName.UPDATE_OBJECT_STATE,),
        ),
        error_code=f"semantic_repair[2,4]|{detail}",
    )


def _replacement(call: UpdateObjectStateCall, *, add: bool) -> UpdateObjectStateCall:
    revision = call.revise[0]
    additions = call.add + (
        (
            StateEntryAdd(

                dimension="project_operational_status",
                statement="The project has a separately reported operational status.",
                basis_evidence_handles=revision.basis_evidence_handles,
            ),
        )
        if add
        else ()
    )
    return call.model_copy(
        update={
            "add": additions,
            "revise": (),
            "keep": (
                *call.keep,
                StateEntryKeep(
                    entry=revision.entry,
                    reason="The Evidence does not answer this entry's exact question.",
                ),
            ),
        }
    )


def test_dimension_repair_keeps_entry_and_preserves_each_original_call_slot() -> None:
    pending = _pending()
    replacements = tuple(
        _replacement(call, add=index == 0)
        for index, call in enumerate(pending.scope.invalid_calls)
        if isinstance(call, UpdateObjectStateCall)
    )

    combined = _recombine_repair(pending, replacements)

    assert len(combined) == 5
    assert combined[0] is pending.original_calls[0]
    assert combined[2] is pending.original_calls[2]
    assert combined[4] is pending.original_calls[4]
    assert combined[1] == replacements[0]
    assert combined[3] == replacements[1]
    assert replacements[0].add[0] == pending.scope.invalid_calls[0].add[0]
    assert replacements[0].keep[0] == pending.scope.invalid_calls[0].keep[0]


def test_dimension_repair_accepts_required_keep_before_frozen_keeps() -> None:
    pending = _pending()
    replacements = tuple(
        _replacement(call, add=index == 0)
        for index, call in enumerate(pending.scope.invalid_calls)
        if isinstance(call, UpdateObjectStateCall)
    )
    prepended = tuple(
        replacement.model_copy(
            update={"keep": (replacement.keep[-1], *replacement.keep[:-1])}
        )
        for replacement in replacements
    )

    combined = _recombine_repair(pending, prepended)

    assert isinstance(combined[1], UpdateObjectStateCall)
    assert isinstance(combined[3], UpdateObjectStateCall)
    assert combined[1] == prepended[0]
    assert combined[3] == prepended[1]
    assert prepended[0].keep[1:] == pending.scope.invalid_calls[0].keep
    assert prepended[1].keep[1:] == pending.scope.invalid_calls[1].keep


def test_dimension_repair_rejects_new_question_with_different_evidence() -> None:
    pending = _pending()
    first = _replacement(pending.scope.invalid_calls[0], add=True)
    wrong_add = first.add[-1].model_copy(
        update={
            "basis_evidence_handles": (
                RunHandle(kind=HandleKind.EVIDENCE, token="different-evidence"),
            )
        }
    )
    replacements = (
        first.model_copy(update={"add": (*first.add[:-1], wrong_add)}),
        _replacement(pending.scope.invalid_calls[1], add=False),
    )

    with pytest.raises(_StructuralResponse, match="state_dimension_repair_changed_basis_evidence"):
        _recombine_repair(pending, replacements)


def test_dimension_repair_fails_closed_when_one_call_has_multiple_revisions() -> None:
    pending = _pending()
    original = pending.scope.invalid_calls[0]
    assert isinstance(original, UpdateObjectStateCall)
    extra_revision = original.revise[0].model_copy(
        update={"entry": ObjectLocalStateEntryHandle(token="second-state-entry")}
    )
    ambiguous = original.model_copy(update={"revise": (*original.revise, extra_revision)})
    original_calls = list(pending.original_calls)
    original_calls[1] = ambiguous
    ambiguous_pending = _PendingRepair(
        original_calls=tuple(original_calls),
        scope=pending.scope.model_copy(
            update={"invalid_calls": (ambiguous, pending.scope.invalid_calls[1])}
        ),
        error_code=pending.error_code,
    )

    with pytest.raises(
        _StructuralResponse,
        match="state_dimension_repair_requires_single_revision",
    ):
        _recombine_repair(
            ambiguous_pending,
            (
                _replacement(ambiguous, add=False),
                _replacement(pending.scope.invalid_calls[1], add=False),
            ),
        )


def test_dimension_repair_prompt_exposes_only_keep_or_one_separate_add() -> None:
    prompt = trusted_instructions(RunMode.ASSIMILATE, f"call_2:{_DIAGNOSTIC}")

    assert "Replace the invalid REVISE with KEEP for that exact entry" in prompt
    assert "add at most one new entry" in prompt
    assert "using exactly the revision's Evidence handles" in prompt
    assert "Preserve the Object, call slot, and every valid sibling operation exactly" in prompt
    assert "do not force the new meaning into the old dimension" in prompt
