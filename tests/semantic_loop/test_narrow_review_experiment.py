import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop.object_states import ObjectLocalStateEntryHandle
from fyralis.semantic_loop.runtime import _required_state_review_entry_handles
from fyralis.semantic_loop.types import ObjectLocalStateContext, ObjectLocalStateEntryContext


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
def test_mandatory_review_requires_source_link_or_reconciliation(scope, changed, required):
    evidence = RunHandle(token="evidence", kind=HandleKind.EVIDENCE)
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="entry"),
        statement="A preserved qualification.",
        supporting_evidence_handles=(evidence,),
    )
    context = ObjectLocalStateContext(
        object_handle=RunHandle(token="owner", kind=HandleKind.OBJECT),
        write_scope=scope,
        entries=(entry,),
    )
    handles = _required_state_review_entry_handles(
        (context,), frozenset((evidence,)) if changed else frozenset()
    )
    assert (entry.entry in handles) is required
    assert context.entries == (entry,)  # Optional State stays available, with unchanged content.
