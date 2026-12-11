"""State-to-Goal links require exact input versions and explicit current assessment basis."""

from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.answering import GroundedAnswer
from fyralis.app import GoalGapDenied, GoalHostPolicy
from fyralis.app.goal_gaps import GoalGapConditionRead
from fyralis.foundation import TenantId
from fyralis.product import ProductGoalApiHttpApp
from fyralis.product.goals import ProductGoalService
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    SemanticTurnResponse,
)
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import principal


@pytest.mark.parametrize(
    "case",
    [
        "current",
        "stale",
        "unavailable",
        "denied",
        "wrong-assessment",
        "wrong-goal-version",
        "wrong-gap-version",
        "unread-entry",
        "partial-source",
        "no-condition",
        "denied-goal",
    ],
)
def test_exact_assessed_basis_is_required(case, monkeypatch):
    viewer = principal(TenantId("impact-contract"))
    check = GoalGapConditionRead(
        condition_id="check-1",
        label="Certificate validity",
        summary="The original says the certificate was revoked, so this requirement is unmet.",
        status="unsatisfied",
        evidence_ids=("original-one", "original-two"),
    )
    entry = SimpleNamespace(
        entry_version_id="state-v2", full_support_evidence_ids=("original-one", "original-two")
    )
    gap = SimpleNamespace(
        assessment_id="assessment-1",
        goal_version_id="goal-v1",
        freshness="current",
        brief=None,
        conditions=(check,),
    )
    goal = SimpleNamespace(
        goal_id="goal-1",
        version_id="goal-v1",
        status="active",
        desired_state="Launch with a valid certificate",
    )
    input_ids = [entry.entry_version_id]
    if case in {"stale", "unavailable"}:
        gap.freshness = case
    if case == "wrong-assessment":
        gap.assessment_id = "assessment-2"
    if case == "wrong-goal-version":
        goal.version_id = "goal-v2"
    if case == "wrong-gap-version":
        gap.goal_version_id = "goal-v0"
    if case == "unread-entry":
        input_ids = ["state-v1"]
    if case == "partial-source":
        gap.conditions = (check.model_copy(update={"evidence_ids": ("original-one",)}),)
    if case == "no-condition":
        gap.conditions = ()

    citations = tuple(
        SimpleNamespace(handle=f"handle-{evidence_id}", evidence_id=evidence_id)
        for evidence_id in check.evidence_ids
    )
    saved = SimpleNamespace(
        segments=(SimpleNamespace(citations=citations),),
        goal_gap=SimpleNamespace(
            conditions=tuple(
                SimpleNamespace(
                    basis_evidence=tuple(f"handle-{eid}" for eid in condition.evidence_ids)
                )
                for condition in gap.conditions
            )
        ),
    )
    monkeypatch.setattr(GroundedAnswer, "model_validate_json", lambda _record: saved)
    authorized_reads = []

    @contextmanager
    def connect():
        yield SimpleNamespace(
            execute=lambda *_: SimpleNamespace(
                fetchall=lambda: [("goal-1", "assessment-1", input_ids, {})]
            )
        )

    def get(*_, **kwargs):
        assert kwargs["include_connections"] is False
        authorized_reads.append(case)
        if case == "denied":
            raise GoalGapDenied("No access")
        return SimpleNamespace(goal=goal, current_gap=gap)

    service = object.__new__(ProductGoalService)
    service._connect = connect
    service._gaps = SimpleNamespace(get=get)
    service._authorizer = lambda *_: case != "denied-goal"
    index = SimpleNamespace(
        snapshot=SimpleNamespace(frozen_at=datetime.now(UTC)),
        publication_sequence=3,
        goals=(SimpleNamespace(goal_id="goal-1", version_id="goal-v1", status="active"),),
    )
    state = SimpleNamespace(
        targets=(SimpleNamespace(current=SimpleNamespace(active_entries=(entry,))),)
    )
    result = service._state_goal_impacts(viewer, index, state)
    expected_reads = [] if case in {"unread-entry", "partial-source", "no-condition"} else [case]
    assert authorized_reads == expected_reads
    if case == "current":
        (impact,) = result["state-v2"]
        assert impact.goal_id == "goal-1" and impact.assessment_id == "assessment-1"
        assert impact.conditions == (check,)
        assert impact.goal_title == goal.desired_state
    else:
        assert result == {}


def test_native_assessment_links_explain_sources_and_respect_refresh_and_revocation(
    maintained,
    monkeypatch,
):
    runtime, model, viewer, goal = maintained
    original = model.deliberate

    def assess(request):
        if not request.allow_goal_gap or not request.search_results:
            return original(request)
        entry = next(
            entry
            for state in request.object_local_states
            for entry in state.entries
            if entry.supporting_evidence_handles
            and set(entry.supporting_evidence_handles) <= set(request.model_evidence_handles)
        )
        support = entry.supporting_evidence_handles
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=entry.statement,
                            factual=True,
                            citation_handles=support,
                            state_entry_version_ids=(entry.entry_version_id,),
                        ),
                    ),
                    coverage_statement="One exact current State and its original support.",
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title="Launch Atlas", position=entry.statement, basis_evidence=support
                        ),
                        conditions=(
                            GoalGapCondition(
                                label="Recorded launch requirement",
                                summary=entry.statement,
                                status="unknown",
                                basis_evidence=support,
                            ),
                        ),
                    ),
                ),
            )
        )

    model.deliberate = assess
    assessed = runtime.goal_gaps.refresh(viewer, goal.goal_id, "impact-initial")
    policy = GoalHostPolicy(
        principal=viewer, product_goal_owner_object_ids=frozenset({goal.owner_object_id})
    )
    app = ProductGoalApiHttpApp(runtime, bearer_secret=SecretStr(TOKEN), policy=policy)

    def read(path="/company/context"):
        before = len(model.requests)
        status, payload = invoke(app, path=path)
        assert status == 200, payload
        assert len(model.requests) == before
        return payload["state_changes"]

    linked = [change for change in read() if change["goal_impacts"]]
    assert linked
    change = linked[0]
    (impact,) = change["goal_impacts"]
    assert impact["goal_id"] == goal.goal_id
    assert impact["assessment_id"] == assessed.assessment_id
    assert impact["conditions"][0]["summary"] == change["current_statement"]
    assert set(change["evidence_ids"]) <= set(impact["conditions"][0]["evidence_ids"])
    assert "related_goal_ids" not in change
    assert any(item["goal_impacts"] for item in read(f"/goals/{goal.goal_id}/context"))
    assert any(item["goal_impacts"] for item in read("/company/projection"))
    source_id = change["evidence_ids"][0]
    assert invoke(app, path=f"/evidence/{source_id}")[0] == 200

    runtime.goal_gaps.request_refresh(viewer, goal.goal_id, "impact-pending")
    with monkeypatch.context() as pending:
        pending.setattr(
            runtime.goal_gaps,
            "get",
            lambda *a, **k: pytest.fail(
                "An assessment awaiting refresh can never supply a current impact"
            ),
        )
        assert not any(item["goal_impacts"] for item in read())
    refreshed = runtime.goal_gaps.refresh(viewer, goal.goal_id, "impact-corrected")
    assert refreshed.assessment_id != assessed.assessment_id
    assert any(item["goal_impacts"] for item in read())
    with runtime.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(viewer.tenant_id), source_id),
        )
    assert invoke(app, path=f"/evidence/{source_id}")[0] == 404
    assert not any(item["goal_impacts"] for item in read())
    with runtime.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(viewer.tenant_id), source_id),
        )
    assert invoke(app, path=f"/evidence/{source_id}")[0] == 200
    assert any(item["goal_impacts"] for item in read())
