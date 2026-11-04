"""An enabled outcome phase cannot consume Goal timers or spend on Next after failure."""

from datetime import timedelta

from fyralis.app.goal_gap_worker import GoalGapWorker
from fyralis.foundation import FrozenClock
from tests.goals.test_goal_gap_store import gap as gap
from tests.goals.test_goal_store import scenario as scenario


def test_outcome_failure_preserves_due_review_until_corrected_retry(
    gap, connection_factory, instant
):
    store, goal, viewer, freeze, _ = gap
    _, lease, _, released = freeze("initial")
    store.publish(viewer, lease, released, watches=())
    due = instant - timedelta(minutes=1)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.goal_gap_views SET next_due_at=%s WHERE goal_id=%s",
            (due, goal.goal_id),
        )
    order = []

    class Assessments:
        def request_automatic_refresh(self, principal, goal_id, command):
            order.append("enqueue")
            return store.enqueue(principal, goal, command)

        def run_refresh(self, principal, refresh_id):
            order.append("assess")
            refresh = store.get_refresh(principal, refresh_id)
            _, new_lease, _, answer = freeze(refresh.command_id)
            return store.publish(principal, new_lease, answer, watches=())

    class Outcomes:
        failed = True

        def maintain(self, principal, *, limit, goal_ids):
            assert limit == 1 and goal_ids == (goal.goal_id,)
            order.append("outcome")
            return 1, int(self.failed)

    class Next:
        def maintain(self, principal, *, limit, goal_ids):
            assert store.get_view(principal, goal.version_id).next_due_at is None
            order.append("next")
            return 0, 0

    outcomes = Outcomes()
    worker = GoalGapWorker(
        connection_factory,
        Assessments(),
        authorizer=lambda _: True,
        clock=FrozenClock(instant),
        outcome_service=outcomes,
        next_service=Next(),
    )
    before = store.get_view(viewer, goal.version_id)
    failed = worker.run_once(viewer, goal_ids=(goal.goal_id,), maintain_outcomes=True)
    assert failed.outcome_failed == failed.outcome_processed == 1
    assert failed.processed == failed.next_processed == 0
    assert order == ["outcome"]
    stopped = store.get_view(viewer, goal.version_id)
    assert stopped.next_due_at == before.next_due_at == due
    assert stopped.requested_generation == before.requested_generation

    outcomes.failed = False
    corrected = worker.run_once(viewer, goal_ids=(goal.goal_id,), maintain_outcomes=True)
    assert corrected.outcome_processed == corrected.processed == 1
    assert corrected.outcome_failed == corrected.failed == 0
    assert order == ["outcome", "outcome", "enqueue", "assess", "next"]
    current = store.get_view(viewer, goal.version_id)
    assert current.next_due_at is None
    assert current.completed_generation == current.requested_generation


def test_existing_assessment_only_worker_does_not_enable_outcome_spending(
    gap, connection_factory, instant
):
    store, goal, viewer, freeze, _ = gap
    _, lease, _, released = freeze("initial")
    store.publish(viewer, lease, released, watches=())

    class Forbidden:
        def maintain(self, *args, **kwargs):
            raise AssertionError("Outcome authority alone does not enable this maintenance phase")

    worker = GoalGapWorker(
        connection_factory,
        None,
        authorizer=lambda _: True,
        clock=FrozenClock(instant),
        outcome_service=Forbidden(),
    )
    idle = worker.run_once(viewer, goal_ids=(goal.goal_id,))
    assert idle.processed == idle.outcome_processed == idle.outcome_failed == 0
