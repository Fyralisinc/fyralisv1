import pytest

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, RunHandle
from fyralis.semantic_loop.object_states import ObjectLocalStateSnapshot
from fyralis.semantic_loop.runtime import _required_state_review_entry_handles
from fyralis.semantic_loop.types import ObjectLocalStateContext, ObjectLocalStateEntryContext
from tests.support.semantic_loop_runtime_state_entry_routing import _target


@pytest.mark.parametrize(
    "scope,changed,required",
    [
        ("direct", False, False),
        ("direct", True, True),
        ("affected_existing", False, False),
        ("affected_existing", True, True),
        ("referenced_close_only", False, False),
        ("referenced_close_only", True, True),
        ("visible_support_only", True, False),
    ],
)
@pytest.mark.parametrize("support", ["basis", "corroboration"])
def test_mandatory_review_uses_trusted_lineage_with_hidden_support(
    scope, changed, required, support, instant
):
    evidence = EvidenceId("old-jira")
    target = _target(
        object_id=ObjectId("sara"),
        canonical_name="Sara",
        evidence_id=evidence,
        ordinal=0,
        instant=instant,
        write_scope=scope,
        synthesized=False,
    )
    raw = target.current.active_entries[0]
    if support == "corroboration":
        raw = raw.model_copy(
            update={
                "basis_evidence_ids": (EvidenceId("other-source"),),
                "corroborating_evidence_ids": (evidence,),
            }
        )
        target = target.model_copy(
            update={"current": target.current.model_copy(update={"active_entries": (raw,)})}
        )
    snapshot = ObjectLocalStateSnapshot(access_scope_digest="a" * 64, targets=(target,))
    entry = ObjectLocalStateEntryContext(
        entry=raw.handle,
        statement="A preserved qualification.",
        supporting_evidence_handles=(),
        corroborating_evidence_handles=(),
    )
    context = ObjectLocalStateContext(
        object_handle=RunHandle(token="owner", kind=HandleKind.OBJECT),
        write_scope=scope,
        entries=(entry,),
    )
    handles = _required_state_review_entry_handles(
        snapshot, (context,), frozenset((evidence,)) if changed else frozenset()
    )
    assert (entry.entry in handles) is required
    assert context.entries == (entry,)  # Review selection does not inflate displayed provenance.
    assert _required_state_review_entry_handles(snapshot, (), frozenset((evidence,))) == ()
    assert _required_state_review_entry_handles(None, (context,), frozenset((evidence,))) == ()
