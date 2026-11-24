"""Keep the failed fence before a successful explicit store recovery erases it."""

import json
from datetime import datetime

import pytest

from fyralis.answering.goal_gap_types import GoalGapLeaseLost
from tests.goals.test_goal_gap_store import gap as gap
from tests.goals.test_goal_store import scenario as scenario


@pytest.mark.parametrize(
    "failure",
    ["owner_changed", "generation_changed", "refresh_changed", "expiry_missing", "expired"],
)
def test_lease_fence_records_exact_failure_then_valid_lease_publishes(
    gap, connection_factory, failure
):
    store, _, principal, freeze, _ = gap
    refresh, lease, _, released = freeze()
    bad = lease
    if failure == "owner_changed":
        bad = lease.model_copy(update={"owner": "other-worker"})
    elif failure == "generation_changed":
        bad = lease.model_copy(update={"lease_generation": lease.lease_generation + 1})
    elif failure == "refresh_changed":
        bad = lease.model_copy(update={"refresh_id": "other-refresh"})
    else:
        with connection_factory() as connection:
            connection.execute(
                "UPDATE semantic_runs.goal_gap_views SET lease_until="
                + (
                    "NULL"
                    if failure == "expiry_missing"
                    else "clock_timestamp()-interval '1 second'"
                )
                + " WHERE tenant_id=%s AND view_id=%s",
                (str(principal.tenant_id), lease.view_id),
            )
    with pytest.raises(GoalGapLeaseLost, match="Goal gap refresh lease lost") as lost:
        if failure == "refresh_changed":
            # Publication rejects a nonexistent refresh before fencing. Renewal is
            # the existing direct fence consumer for a mistaken refresh token.
            store.renew(principal, bad)
        else:
            store.publish(principal, bad, released, watches=())
    original_error = str(lost.value)
    details = json.loads(original_error.split("diagnostics=", 1)[1])
    assert details["failures"] == [failure]
    assert details["view_id"] == lease.view_id
    assert details["expected_owner"] == bad.owner
    assert details["actual_owner"] == lease.owner
    assert details["expected_generation"] == bad.lease_generation
    assert details["actual_generation"] == lease.lease_generation
    assert details["expected_refresh_id"] == bad.refresh_id
    assert details["actual_refresh_id"] == lease.refresh_id
    assert datetime.fromisoformat(details["expected_lease_until"]) == lease.lease_until
    database_now = datetime.fromisoformat(details["database_now"])
    if failure == "expiry_missing":
        assert details["lease_until"] is None
    elif failure == "expired":
        assert datetime.fromisoformat(details["lease_until"]) <= database_now
    else:
        assert datetime.fromisoformat(details["lease_until"]) > database_now
    assert store.get_refresh(principal, refresh.refresh_id).assessment_id is None

    # Recovery gets no extra duration or a bypass: reclaim only an actually expired
    # lease, otherwise use the still valid lease that the mistaken caller did not hold.
    valid = (
        store.claim(principal, refresh.refresh_id)
        if failure in {"expired", "expiry_missing"}
        else lease
    )
    assert valid is not None
    assessment = store.publish(principal, valid, released, watches=())
    assert assessment.outcome == "published"
    saved = store.get_refresh(principal, refresh.refresh_id)
    assert saved is not None and saved.assessment_id == assessment.assessment_id
    assert store.publish(principal, valid, released, watches=()) == assessment
    assert str(lost.value) == original_error
