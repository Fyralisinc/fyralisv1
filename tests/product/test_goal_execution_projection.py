"""Execution coverage remains a backend projection over explicit condition targets."""

from datetime import UTC, datetime
from types import SimpleNamespace

from fyralis.app import GoalGapConditionRead, GoalGapRead
from fyralis.foundation import ObjectId, TenantId
from fyralis.product.goals import ProductGoalService, ProductGoalWorkstream
from fyralis.semantic_loop import ObjectLocalStateConflict
from tests.retrieval.conftest import principal


def test_execution_coverage_does_not_infer_work_from_condition_prose():
    gap = GoalGapRead(
        goal_version_id="goal-v1",
        conditions=(
            GoalGapConditionRead(
                condition_id="gap-1:condition:1",
                label="Legal approval",
                summary="Legal approval remains blocked.",
                status="blocked",
                evidence_ids=("e1",),
            ),
            GoalGapConditionRead(
                condition_id="gap-1:condition:2",
                label="Rollback verified",
                summary="Verification is underway.",
                status="unsatisfied",
                evidence_ids=("e2",),
            ),
            GoalGapConditionRead(
                condition_id="gap-1:condition:3",
                label="Customer readiness",
                summary="Current readiness is not established.",
                status="unknown",
                evidence_ids=("e3",),
            ),
        ),
    )
    work = ProductGoalWorkstream(
        workstream_id="next:1",
        goal_id="goal-1",
        title="Verify rollback",
        actor_object_ids=("maya",),
        summary="Run production rollback verification.",
        status="moving",
        target_condition_ids=("gap-1:condition:2",),
    )

    coverage = ProductGoalService._coverage(gap, (work,))

    assert [item.coverage for item in coverage] == ["uncovered", "covered", "unknown"]
    assert coverage[0].workstream_ids == ()
    assert coverage[1].workstream_ids == ("next:1",)
    assert coverage[0].blocker_summary == "Legal approval remains blocked."


def test_workstream_evolution_uses_authorized_state_entry_lineage():
    first = SimpleNamespace(
        entry_id="rollback-work",
        entry_version_id="rollback-v1",
        statement="Rollback verification started.",
        created_at=datetime(2026, 9, 17, tzinfo=UTC),
        full_support_evidence_ids=("e1",),
    )
    revised = SimpleNamespace(
        entry_id="rollback-work",
        entry_version_id="rollback-v2",
        statement="Rollback verification reached production testing.",
        created_at=datetime(2026, 9, 18, tzinfo=UTC),
        full_support_evidence_ids=("e2",),
    )
    historical = SimpleNamespace(active_entries=(first,))
    current = SimpleNamespace(active_entries=(revised,))

    class States:
        def load(self, *_args):
            return SimpleNamespace(
                targets=(SimpleNamespace(current=current),),
            )

        def load_history(self, *_args):
            return (historical,)

    service = object.__new__(ProductGoalService)
    service._states = States()
    actor = principal(TenantId("workstream-evolution"))
    goal = SimpleNamespace(
        owner_object_id=ObjectId("atlas"),
        grounded_object_ids=(),
        contextual_object_ids=(),
    )

    evolution = service._state_entry_evolution(
        actor,
        SimpleNamespace(),
        goal,
        "rollback-v1",
    )

    assert [event.kind for event in evolution] == ["observed_work", "work_state_changed"]
    assert [event.summary for event in evolution] == [
        "Rollback verification started.",
        "Rollback verification reached production testing.",
    ]
    assert evolution[1].evidence_ids == ("e2",)


def test_trajectory_uses_current_state_before_goal_start_without_history_read():
    current = SimpleNamespace(
        object_id=ObjectId("atlas"),
        state_version=3,
        summary="Atlas was awaiting approval.",
        active_entries=(),
        created_at=datetime(2026, 9, 17, tzinfo=UTC),
        supporting_evidence_ids=("e1",),
    )

    class States:
        def load(self, *_args):
            return SimpleNamespace(
                targets=(
                    SimpleNamespace(
                        object_id=ObjectId("atlas"),
                        canonical_name="Atlas",
                        current=current,
                    ),
                ),
            )

        def load_history(self, *_args, **_kwargs):
            raise AssertionError("Current State already supplies the goal-start baseline")

    service = object.__new__(ProductGoalService)
    service._states = States()
    actor = principal(TenantId("trajectory-visible-state"))
    goal = SimpleNamespace(
        owner_object_id=ObjectId("atlas"),
        grounded_object_ids=(),
        contextual_object_ids=(),
        created_at=datetime(2026, 9, 18, tzinfo=UTC),
    )

    trajectory = service._trajectory(actor, SimpleNamespace(), goal, (goal,))

    assert trajectory.baseline_status == "available"
    assert trajectory.start_states[0].summary == "Atlas was awaiting approval."
    assert trajectory.current_states == trajectory.start_states


def test_trajectory_requests_one_authorized_baseline_before_goal_start():
    started_at = datetime(2026, 9, 18, tzinfo=UTC)
    current = SimpleNamespace(
        object_id=ObjectId("atlas"),
        state_version=3,
        summary="Atlas is ready for approval.",
        active_entries=(),
        created_at=datetime(2026, 9, 20, tzinfo=UTC),
        supporting_evidence_ids=("e2",),
    )
    historical = SimpleNamespace(
        object_id=ObjectId("atlas"),
        state_version=1,
        summary="Atlas was awaiting approval.",
        active_entries=(),
        created_at=datetime(2026, 9, 17, tzinfo=UTC),
        supporting_evidence_ids=("e1",),
    )
    reads = []

    class States:
        def load(self, *_args):
            return SimpleNamespace(
                targets=(
                    SimpleNamespace(
                        object_id=ObjectId("atlas"),
                        canonical_name="Atlas",
                        current=current,
                    ),
                )
            )

        def load_history(self, *_args, before=None, max_candidates=256):
            reads.append((before, max_candidates))
            return (historical,)

    service = object.__new__(ProductGoalService)
    service._states = States()
    actor = principal(TenantId("trajectory-bounded-baseline"))
    goal = SimpleNamespace(
        owner_object_id=ObjectId("atlas"),
        grounded_object_ids=(),
        contextual_object_ids=(),
        created_at=started_at,
    )
    trajectory = service._trajectory(actor, SimpleNamespace(), goal, (goal,))
    assert reads == [(started_at, 1)]
    assert trajectory.baseline_status == "available"
    assert trajectory.start_states[0].summary == historical.summary
    assert trajectory.current_states[0].summary == current.summary


def test_trajectory_preserves_current_when_historical_baseline_is_inaccessible():
    current = SimpleNamespace(
        object_id=ObjectId("atlas"),
        state_version=3,
        summary="Atlas is ready for approval.",
        active_entries=(),
        created_at=datetime(2026, 9, 20, tzinfo=UTC),
        supporting_evidence_ids=("e2",),
    )

    class States:
        def load(self, *_args):
            return SimpleNamespace(
                targets=(
                    SimpleNamespace(
                        object_id=ObjectId("atlas"),
                        canonical_name="Atlas",
                        current=current,
                    ),
                )
            )

        def load_history(self, *_args, **_kwargs):
            raise ObjectLocalStateConflict("history belongs to another access scope")

    service = object.__new__(ProductGoalService)
    service._states = States()
    actor = principal(TenantId("trajectory-private-baseline"))
    goal = SimpleNamespace(
        owner_object_id=ObjectId("atlas"),
        grounded_object_ids=(),
        contextual_object_ids=(),
        created_at=datetime(2026, 9, 18, tzinfo=UTC),
    )
    trajectory = service._trajectory(actor, SimpleNamespace(), goal, (goal,))
    assert trajectory.baseline_status == "unavailable"
    assert not trajectory.start_states
    assert trajectory.current_states[0].summary == current.summary


def test_company_change_read_exposes_authorized_state_revision_without_claiming_goal_impact():
    first = SimpleNamespace(
        entry_version_id="forecast-v1",
        predecessor_version_id=None,
        statement="Engineering forecast is October 15.",
        created_at=datetime(2026, 9, 16, tzinfo=UTC),
        full_support_evidence_ids=("source-one",),
    )
    revised = SimpleNamespace(
        entry_version_id="forecast-v2",
        predecessor_version_id="forecast-v1",
        statement="Engineering forecast is October 10.",
        created_at=datetime(2026, 10, 2, tzinfo=UTC),
        full_support_evidence_ids=("source-two",),
    )
    current = SimpleNamespace(active_entries=(revised,))

    class States:
        def load_history(self, *_args):
            return (SimpleNamespace(active_entries=(first,)),)

    service = object.__new__(ProductGoalService)
    service._states = States()
    actor = principal(TenantId("state-change-read"))
    index = SimpleNamespace(
        snapshot=SimpleNamespace(),
        goals=(
            SimpleNamespace(
                goal_id="atlas-goal",
                status="active",
                grounded_object_ids=(ObjectId("atlas"),),
                contextual_object_ids=(),
            ),
        ),
    )
    view = SimpleNamespace(
        targets=(
            SimpleNamespace(
                object_id=ObjectId("atlas"),
                canonical_name="Atlas",
                current=current,
            ),
        ),
    )

    from contextlib import contextmanager

    @contextmanager
    def no_assessments():
        yield SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchall=lambda: []))

    service._connect = no_assessments
    index.snapshot.frozen_at = revised.created_at
    changes = service._state_changes(actor, index, view)

    assert len(changes) == 1
    assert changes[0].previous_statement == first.statement
    assert changes[0].current_statement == revised.statement
    assert changes[0].goal_impacts == ()
    assert changes[0].evidence_ids == ("source-two",)
