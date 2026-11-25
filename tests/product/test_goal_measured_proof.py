"""Measured success criteria use the declared comparison and exact original."""

from types import SimpleNamespace

import pytest

from fyralis.app.goal_pursuit import GoalPursuitCoordinator
from fyralis.app.goal_pursuit_closure import (
    GoalAchievementEvidenceMissing,
    _require_no_measured_contradiction,
)
from fyralis.semantic_loop.goals import GoalSuccessCriterion


@pytest.mark.parametrize("wording", (
    "Raise enterprise conversion from 18% to at least 25%.",
    "Enterprise conversion must be at least 25%.",
    "Get enterprise conversion to 25% or higher.",
))
def test_legacy_measured_goal_rejects_the_same_contradiction(wording):
    measured = SimpleNamespace(candidate=SimpleNamespace(content="conversion=18%; cohort=enterprise"))
    with pytest.raises(GoalAchievementEvidenceMissing):
        _require_no_measured_contradiction(wording, (measured,))
    qualified = SimpleNamespace(candidate=SimpleNamespace(content="conversion=26%; cohort=enterprise"))
    _require_no_measured_contradiction(wording, (qualified,))


def test_declared_threshold_checks_eligible_current_measurement():
    criterion = GoalSuccessCriterion.model_validate_json(
        '{"key":"conversion","statement":"At least 25% in the enterprise cohort",'
        '"proof_source":"crm-audit","proof_item_key":"completion",'
        '"proof_fields":{"/cohort":"enterprise"},'
        '"measurement":{"path":"/conversion_pct","relation":"at_least","value":"25"}}'
    )
    assert GoalSuccessCriterion.model_validate_json(criterion.model_dump_json()) == criterion
    head = SimpleNamespace(evidence_id="current")
    service = SimpleNamespace(
        runtime=SimpleNamespace(evidence=SimpleNamespace(head=lambda *_: head)),
        host=SimpleNamespace(clock=SimpleNamespace(now=lambda: None)),
    )
    goal = SimpleNamespace(operation_evidence_ids=(), supporting_evidence_ids=())

    def accepted(content, *, evidence_id="current", source="crm-audit"):
        candidate = SimpleNamespace(
            tenant_id="company", source_instance_id=source, source_item_key="completion",
            content=content,
        )
        original = SimpleNamespace(candidate=candidate, evidence_id=evidence_id)
        return GoalPursuitCoordinator.criterion_has_witness(service, goal, criterion, (original,))

    assert not accepted('{"cohort":"enterprise","conversion_pct":18}')
    assert not accepted('{"cohort":"retail","conversion_pct":26}')
    assert not accepted('{"cohort":"enterprise","conversion_pct":true}')
    assert not accepted('{"cohort":"enterprise","conversion_pct":26}', evidence_id="superseded")
    assert accepted('{"cohort":"enterprise","conversion_pct":25}')
