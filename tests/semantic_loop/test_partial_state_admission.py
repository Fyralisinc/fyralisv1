"""Selected State bodies retain complete authorized conflict checks and membership."""

from datetime import UTC, datetime

import pytest

from fyralis.semantic_loop import (
    StateEntryAdd,
    StateEntryRevision,
    TrustedAdmission,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryConflict,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateEntryRecord,
    ObjectLocalStateFormationContext,
    ObjectLocalStateRecord,
    ObjectLocalStateRevisionSupportMode,
    ObjectLocalStateSnapshot,
    ObjectLocalStateTarget,
    normalize_object_local_state_dimension,
    object_local_state_active_entry_set_digest,
    object_local_state_statement_digest,
    render_object_local_state_entries,
)
from tests.memory.conftest import register_object
from tests.semantic_loop.test_trusted_admission import commit_evidence
from tests.support.semantic_loop_trusted_admission import _context, _evidence_handle, _object_handle


@pytest.mark.parametrize("operation", ["add_dimension", "add_statement", "revise_statement"])
def test_partial_state_conflict_rejects_then_explicit_correction_preserves_untouched_entries(
    evidence_ledger,
    object_registry,
    tenant,
    operation,
):
    atlas = register_object(object_registry, tenant, "Atlas", "partial-state-atlas")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        "partial-state-source",
        "Atlas uses Straße for delivery. Atlas awaits legal review. "
        "Atlas has a regulatory blocker.",
    )
    context = _context(
        tenant,
        object_registry,
        "partial-state-run",
        evidence=(("e", source),),
        objects=(("atlas", atlas.object_id),),
        trigger_evidence_token="e",
    )
    entries = tuple(
        ObjectLocalStateEntryRecord(
            handle=ObjectLocalStateEntryHandle(token=f"entry-{index}"),
            entry_id=f"entry-{index}",
            entry_version=1,
            entry_version_id=f"version-{index}",
            dimension=dimension,
            statement=statement,
            basis_evidence_ids=(source.evidence_id,),
            grounded_object_ids=(atlas.object_id,),
            entry_version_digest=str(index + 1) * 64,
            created_at=datetime(2026, 10, 28, tzinfo=UTC),
        )
        for index, (dimension, statement) in enumerate(
            (
                ("legal review status", "Atlas awaits legal review."),
                ("delivery route", "Atlas uses Straße for delivery."),
            )
        )
    )
    membership = tuple(entry.entry_version_id for entry in entries)
    conflicts = tuple(
        ObjectLocalStateEntryConflict(
            entry_version_id=entry.entry_version_id,
            dimension=normalize_object_local_state_dimension(entry.dimension),
            statement_digest=object_local_state_statement_digest(entry.statement),
        )
        for entry in entries
    )

    def snapshot(visible):
        return ObjectLocalStateSnapshot(
            access_scope_digest="0" * 64,
            targets=(
                ObjectLocalStateTarget(
                    object_id=atlas.object_id,
                    object_version=atlas.object_version,
                    current=ObjectLocalStateRecord(
                        object_id=atlas.object_id,
                        object_version=atlas.object_version,
                        state_version=1,
                        state_contract_version=2,
                        summary=render_object_local_state_entries(visible),
                        supporting_evidence_ids=(source.evidence_id,),
                        active_entry_version_ids=membership,
                        active_entry_set_digest=object_local_state_active_entry_set_digest(
                            membership
                        ),
                        active_entries=visible,
                        active_entry_conflicts=conflicts,
                        effect_digest="4" * 64,
                        created_at=datetime(2026, 10, 28, tzinfo=UTC),
                    ),
                ),
            ),
        )

    partial, complete = snapshot(entries[:1]), snapshot(entries)
    formation = ObjectLocalStateFormationContext(
        turn_request_digest="1" * 64,
        model_evidence_ids=(source.evidence_id,),
        trigger_evidence_ids=(source.evidence_id,),
    )
    duplicate = "Atlas uses STRASSE for delivery."
    if operation == "revise_statement":
        bad = UpdateObjectStateCall(
            object=_object_handle("atlas"),
            revise=(
                StateEntryRevision(
                    entry=entries[0].handle,
                    support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                    statement=duplicate,
                    basis_evidence_handles=(_evidence_handle("e"),),
                ),
            ),
        )
        corrected = bad.model_copy(
            update={
                "revise": (
                    bad.revise[0].model_copy(
                        update={
                            "statement": "Atlas has a regulatory blocker.",
                        }
                    ),
                )
            }
        )
        error = "statement already exists"
    else:
        bad = UpdateObjectStateCall(
            object=_object_handle("atlas"),
            add=(
                StateEntryAdd(
                    dimension=" DELIVERY route "
                    if operation == "add_dimension"
                    else "delivery status",
                    statement=(
                        "Atlas has a regulatory blocker."
                        if operation == "add_dimension"
                        else duplicate
                    ),
                    basis_evidence_handles=(_evidence_handle("e"),),
                ),
            ),
        )
        corrected = bad.model_copy(
            update={
                "add": (
                    bad.add[0].model_copy(
                        update={
                            "dimension": "regulatory blocker",
                            "statement": "Atlas has a regulatory blocker.",
                        }
                    ),
                )
            }
        )
        error = (
            "dimension already has an active entry"
            if operation == "add_dimension"
            else "statement already exists"
        )
    admission = TrustedAdmission(evidence_ledger, object_registry)
    for view in (partial, complete):
        with pytest.raises(ValueError, match=error):
            admission.bind_object_states((bad,), context, view, formation)
    actual = admission.bind_object_states((corrected,), context, partial, formation)
    fresh = admission.bind_object_states((corrected,), context, complete, formation)
    assert actual == fresh
    assert "version-1" in actual[0].active_entry_version_ids
    assert len(actual[0].entry_mutations) == 1
    assert len(actual[0].active_entry_version_ids) == (2 if operation == "revise_statement" else 3)
    assert actual[0].entry_mutations[0].statement == "Atlas has a regulatory blocker."


def test_statement_conflict_digest_preserves_existing_unicode_and_whitespace_equality():
    assert object_local_state_statement_digest("Atlas uses Straße.\n") == (
        object_local_state_statement_digest(" ATLAS   uses STRASSE. ")
    )
    assert object_local_state_statement_digest("Atlas uses Straße.") != (
        object_local_state_statement_digest("Atlas does not use Straße.")
    )
