from datetime import timedelta

import pytest

from fyralis.execution.outcomes import MaintainedOutcome, ReviewObservation, assess_outcome
from tests.tools.test_dispatch import NOW


def test_revision_change_repairs_only_affected_finding_and_requires_new_acceptance():
    mandate = MaintainedOutcome(
        release="bridge-release",
        finding_ids=("F1", "F2"),
        desired="review_accepted",
        fresh_for_seconds=3600,
        ends_at=NOW + timedelta(days=1),
        max_repairs=4,
    )

    def observed(finding):
        return ReviewObservation(
            finding_id=finding,
            cursor=1,
            observed_at=NOW,
            complete=True,
            repository="bridge",
            fix_revision="R2",
            executed_revision="R2",
            test_artifact_id="test-R2",
            accepted_revision="R2",
            acceptance_source_id="auditor-response-R2",
        )

    initial = (observed("F1"), observed("F2"))
    assert assess_outcome(mandate, (), initial, NOW).condition == "ready"
    changed = initial[0].model_copy(update={"cursor": 2, "fix_revision": "R3"})
    result = assess_outcome(mandate, initial, (changed,), NOW)
    assert result.condition == "needs_work" and result.repair_findings == ("F1",)
    corrected = changed.model_copy(
        update={"cursor": 3, "executed_revision": "R3", "test_artifact_id": "test-R3"}
    )
    pending = assess_outcome(mandate, result.observations, (corrected,), NOW)
    assert pending.condition == "needs_work" and "acceptance" in pending.reasons[0]
    accepted = corrected.model_copy(
        update={
            "cursor": 4,
            "accepted_revision": "R3",
            "acceptance_source_id": "auditor-response-R3",
        }
    )
    ready = assess_outcome(mandate, pending.observations, (accepted,), NOW)
    assert ready.condition == "ready" and not ready.repair_findings
    assert ready.observations[1] == initial[1]
    assert assess_outcome(mandate, ready.observations, (changed,), NOW) == ready
    assert assess_outcome(mandate, ready.observations, (accepted,), NOW) == ready
    assert (
        assess_outcome(mandate, ready.observations, (), NOW + timedelta(days=2)).condition
        == "ended"
    )
    assert (
        assess_outcome(mandate, ready.observations, (), NOW + timedelta(hours=2)).condition
        == "unknown"
    )
    unrelated = accepted.model_copy(update={"finding_id": "outside", "cursor": 99})
    assert assess_outcome(mandate, ready.observations, (unrelated,), NOW) == ready
    with pytest.raises(ValueError, match="conflicting"):
        assess_outcome(
            mandate,
            ready.observations,
            (accepted.model_copy(update={"fix_revision": "wrong"}),),
            NOW,
        )


def test_execution_of_old_revision_cannot_make_current_fix_ready():
    mandate = MaintainedOutcome(
        release="bridge",
        finding_ids=("F1",),
        desired="review_accepted",
        fresh_for_seconds=3600,
        ends_at=NOW + timedelta(days=1),
        max_repairs=4,
    )
    observation = ReviewObservation(
        finding_id="F1",
        cursor=1,
        observed_at=NOW,
        complete=True,
        repository="bridge",
        fix_revision="R3",
        executed_revision="R2",
        test_artifact_id="test-R2",
        readiness_status="satisfied",
        accepted_revision="R3",
        acceptance_status="satisfied",
        acceptance_source_id="accept-R3",
    )
    result = assess_outcome(mandate, (), (observation,), NOW)
    assert result.condition == "needs_work"
    assert result.repair_findings == ("F1",)
