from fyralis.foundation import EvidenceId, ObjectId
from fyralis.retrieval.postgres import _reference_records


def test_equal_start_references_have_stable_order_across_query_plans():
    rows = [
        dict(
            binding_id="long",
            evidence_id="e",
            object_id="adapter",
            mention_text="Harbor feed adapter",
            mention_start=0,
            mention_end=19,
            resolution_kind="resolved",
        ),
        dict(
            binding_id="short",
            evidence_id="e",
            object_id="harbor",
            mention_text="Harbor",
            mention_start=0,
            mention_end=6,
            resolution_kind="resolved",
        ),
    ]
    objects = {ObjectId("adapter"): None, ObjectId("harbor"): None}
    forward = _reference_records(rows, objects, {})
    backward = _reference_records(list(reversed(rows)), objects, {})
    assert forward == backward
    assert [r.text for r in forward[EvidenceId("e")]] == ["Harbor", "Harbor feed adapter"]
