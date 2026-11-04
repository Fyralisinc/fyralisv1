"""Shared scenario builders; contains no test cases."""

from datetime import datetime

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.semantic_loop import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateEntryRecord,
    ObjectLocalStateRecord,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateTarget,
    ObjectLocalStateWriteScope,
    object_local_state_active_entry_set_digest,
    render_object_local_state_entries,
)


def _target(
    *,
    object_id: ObjectId,
    canonical_name: str,
    evidence_id: EvidenceId,
    ordinal: int,
    instant: datetime,
    write_scope: ObjectLocalStateWriteScope,
    synthesized: bool,
) -> ObjectLocalStateTarget:
    entry_id = f"state-entry-{ordinal:02d}"
    entry_version_id = f"state-entry-version-{ordinal:02d}"
    entry = ObjectLocalStateEntryRecord(
        handle=ObjectLocalStateEntryHandle(token=entry_id),
        entry_id=entry_id,
        entry_version=1,
        entry_version_id=entry_version_id,
        dimension="current status" if ordinal == 0 else f"office room {ordinal:02d}",
        statement=(
            f"Project {ordinal:02d} has an active status entry."
            if ordinal == 0
            else f"Project {ordinal:02d} occupies office room {ordinal:02d}."
        ),
        basis_evidence_ids=(evidence_id,),
        grounded_object_ids=(object_id,),
        formation_mode="synthesized" if synthesized else "observed",
        basis_state_entry_version_ids=("basis-a", "basis-b") if synthesized else (),
        learning_receipt_digest="2" * 64 if synthesized else None,
        entry_version_digest="3" * 64,
        created_at=instant,
    )
    return ObjectLocalStateTarget(
        object_id=object_id,
        object_version=1,
        canonical_name=canonical_name,
        aliases=(f"P{ordinal:02d}",),
        write_scope=write_scope,
        state_complete=True,
        current=ObjectLocalStateRecord(
            object_id=object_id,
            object_version=1,
            state_version=1,
            state_contract_version=2,
            summary=render_object_local_state_entries((entry,)),
            supporting_evidence_ids=(evidence_id,),
            active_entry_version_ids=(entry_version_id,),
            active_entry_set_digest=object_local_state_active_entry_set_digest((entry_version_id,)),
            active_entries=(entry,),
            effect_digest="4" * 64,
            created_at=instant,
        ),
    )
