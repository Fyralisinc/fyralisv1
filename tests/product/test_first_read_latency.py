"""Bounded independent saved reads must retain exact output and fresh admission."""

from threading import Barrier, Lock
from types import SimpleNamespace as NS

import pytest

from fyralis.app import GoalGapDenied, GoalGapRead
from fyralis.product.goals import ProductGoalIndex
from fyralis.semantic_loop import GoalGraphSnapshot
from tests.product.test_context_entry_pages import setup_context


def card_service():
    service, viewer, _, _, _ = setup_context()
    snapshot = service._bootstrap(viewer, None)
    base = service._summary()
    goals = tuple(
        base.model_copy(update={"goal_id": f"g-{i}", "version_id": f"v-{i}"}) for i in range(8)
    )
    closed = base.model_copy(
        update={"goal_id": "closed", "version_id": "closed-v", "status": "closed"}
    )
    index = ProductGoalIndex(snapshot=snapshot, publication_sequence=7, goals=(*goals, closed))
    service.index = lambda *_args, **_kw: index
    service._review_items = lambda *_args, **_kw: ()
    service._read_notification_ids = lambda *_: frozenset()
    service._pinned_goal_ids = lambda *_: frozenset()
    service._decision_candidates = lambda *_: frozenset()
    service._graph = NS(read_many=lambda *_: GoalGraphSnapshot())
    return service, viewer, index


def test_saved_cards_overlap_at_most_four_fresh_reads_without_changing_order_or_admission():
    service, viewer, index = card_service()
    lock = Lock()
    active = peak = 0
    calls = []
    phase = {"gate": Barrier(4, timeout=1), "denied": False}

    def read(principal, goal_id, **kwargs):
        nonlocal active, peak
        assert principal == viewer
        assert kwargs == {
            "snapshot": index.snapshot,
            "publication_sequence": 7,
            "include_connections": False,
        }
        with lock:
            active += 1
            peak = max(peak, active)
            calls.append(goal_id)
        try:
            if not phase["denied"]:
                phase["gate"].wait()
            if phase["denied"] and goal_id == "g-3":
                raise GoalGapDenied("Source withdrawn")
            return NS(current_gap=GoalGapRead(goal_version_id="v-" + goal_id[2:]))
        finally:
            with lock:
                active -= 1

    service._gaps = NS(get=read)

    def project():
        return service.company_projection(
            viewer,
            owner_object_ids=frozenset({index.goals[0].owner_object_id}),
            include_state=False,
        )

    first = project()
    assert peak == 4
    assert sorted(calls) == [f"g-{i}" for i in range(8)]
    assert [item.goal_id for item in first.goal_gaps] == [f"g-{i}" for i in range(8)]
    assert first.goal_index == index
    phase.update(gate=Barrier(4, timeout=1), denied=True)
    with pytest.raises(GoalGapDenied):
        project()
    calls.clear()
    phase.update(gate=Barrier(4, timeout=1), denied=False)
    restored = project()
    assert restored == first
    assert sorted(calls) == [f"g-{i}" for i in range(8)]  # fresh reads after restoration
