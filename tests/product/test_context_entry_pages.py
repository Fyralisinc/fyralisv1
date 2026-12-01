"""A shared owner must not turn a Goal's context into an unbounded company dump."""

from datetime import UTC, datetime
from types import SimpleNamespace as NS

import pytest

from fyralis.app.goal_gaps import GoalGapConditionRead
from fyralis.foundation import ObjectId, RunId, TenantId
from fyralis.product.goals import ProductGoalImpact, ProductGoalService, ProductGoalSummary
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import GoalStoreConflict
from tests.retrieval.conftest import principal


def setup_context(count=1100, objects=1):
    viewer = principal(TenantId("context-pages"))
    snapshot = RetrievalSnapshot(
        scope_id=RunId("context-test"),
        frozen_at=datetime.now(UTC),
        evidence_cutoff_sequence=1,
        semantic_cutoff_version=1,
        object_cutoff_version=1,
        binding_cutoff_sequence=1,
        access_policy_version=1,
        access_scope_digest="0" * 64,
    )
    goal = NS(
        goal_id="goal-1",
        version_id="goal-v1",
        owner_object_id=ObjectId("company"),
        grounded_object_ids=tuple(ObjectId(f"object-{i:02}") for i in range(1, objects)),
        contextual_object_ids=(),
    )
    summary = ProductGoalSummary(
        goal_id=goal.goal_id,
        version_id=goal.version_id,
        owner_object_id=goal.owner_object_id,
        desired_state="Launch Atlas",
        standing="declared",
        status="active",
        grounded_object_ids=goal.grounded_object_ids,
        updated_at=snapshot.frozen_at.isoformat(),
        creation_method="externally_declared",
        presentation_condition="unknown",
    )
    entries = [
        NS(
            entry_version_id=f"entry-{i:04}",
            created_at=snapshot.frozen_at,
            predecessor_version_id=None,
            statement=f"Company fact {i}",
            full_support_evidence_ids=(f"source-{i}",),
            capability=None,
        )
        for i in range(count)
    ]
    targets = [
        NS(
            object_id=object_id,
            canonical_name=str(object_id),
            current=NS(
                active_entries=tuple(
                    entries
                    if i == 0
                    else [NS(**{**vars(entries[i]), "entry_version_id": f"object-entry-{i}"})]
                )
            ),
        )
        for i, object_id in enumerate((goal.owner_object_id, *goal.grounded_object_ids))
    ]
    service = object.__new__(ProductGoalService)
    service._bootstrap = lambda _, existing: existing or snapshot
    service._goals = NS(
        load=lambda *_args, **_kw: NS(goals=(goal,)), active_catalog=lambda *_: (goal,)
    )
    service._states = NS(
        load=lambda _t, _p, _s, ids: NS(targets=tuple(t for t in targets if t.object_id in ids))
    )
    service._authorizer = lambda *_: True
    service._creation_methods = lambda *_: {goal.goal_id: "externally_declared"}
    service._summary = lambda *_: summary
    check = GoalGapConditionRead(
        condition_id="check",
        label="Launch",
        summary="Evidence needed",
        status="unknown",
        evidence_ids=("source-2",),
    )
    impact = ProductGoalImpact(
        goal_id=goal.goal_id,
        goal_version_id=goal.version_id,
        goal_title="Launch Atlas",
        assessment_id="gap-1",
        conditions=(check,),
    )
    impacts = {e.entry_version_id: (impact,) for e in entries[2:5]}
    service._state_goal_impacts = lambda *_: impacts
    return service, viewer, goal, targets, impacts


def pages(service, viewer, goal_id=None, limit=2):
    cursor = None
    while True:
        page = service.context(
            viewer,
            owner_object_ids=frozenset({ObjectId("company")}),
            goal_id=goal_id,
            cursor=cursor,
            limit=limit,
        )
        assert len(page.state_changes) + len(page.capabilities) <= limit
        yield page
        cursor = page.next_cursor
        if cursor is None:
            break


def test_goal_uses_actual_impact_not_shared_owner_and_pages_entries():
    service, viewer, goal, targets, impacts = setup_context()
    targets[0].current.active_entries[2].capability = NS(strength="observed", confidence="high")
    result = list(pages(service, viewer, goal.goal_id))
    assert len(result) == 2 and result[-1].complete
    assert {c.change_id for p in result for c in p.state_changes} == {
        "state-entry:" + key for key in impacts
    }
    assert sum(len(p.capabilities) for p in result) == 1
    assert all(p.trajectory is None for p in result)
    impacts.clear()
    empty = list(pages(service, viewer, goal.goal_id))
    assert (
        len(empty) == 1
        and empty[0].complete
        and not empty[0].state_changes
        and not empty[0].capabilities
    )


def test_company_continues_entries_then_objects_without_loss():
    service, viewer, _goal, targets, _ = setup_context(count=30, objects=25)
    result = list(pages(service, viewer, limit=7))
    records = [(c.object_id, c.change_id) for p in result for c in p.state_changes]
    expected = {
        (t.object_id, "state-entry:" + e.entry_version_id)
        for t in targets
        for e in t.current.active_entries
    }
    assert len(records) == len(set(records)) and set(records) == expected
    assert result[-1].complete and all(not p.complete for p in result[:-1])


def test_continuation_reauthorizes_and_rejects_scope_or_version_change():
    service, viewer, goal, targets, _impacts = setup_context()
    first = next(pages(service, viewer, goal.goal_id, limit=1))
    kwargs = dict(
        owner_object_ids=frozenset({goal.owner_object_id}), cursor=first.next_cursor, limit=1
    )
    with pytest.raises(ValueError, match="cursor"):
        service.context(viewer, goal_id="another-goal", **kwargs)
    # New access results, not the first page's private text, supply continuation.
    targets[0].current.active_entries = ()
    assert not service.context(viewer, goal_id=goal.goal_id, **kwargs).state_changes
    goal.version_id = "goal-v2"
    with pytest.raises(GoalStoreConflict):
        service.context(viewer, goal_id=goal.goal_id, **kwargs)
